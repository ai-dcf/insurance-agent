import asyncio
import unittest
from unittest.mock import patch
from uuid import UUID

import httpx
from fastapi import FastAPI
from starlette.responses import Response
from structlog.contextvars import bound_contextvars, get_contextvars, merge_contextvars
from structlog.testing import capture_logs

from app.core.logging import get_logger
from app.middleware.access_log import AccessLogMiddleware


def make_app(**options):
    app = FastAPI()
    app.add_middleware(AccessLogMiddleware, **options)

    @app.post("/echo/{item_id}")
    async def echo(item_id: str, data: dict):
        await asyncio.sleep(0)
        get_logger(__name__).info("业务处理", size=len(data))
        return data

    @app.get("/failure")
    async def fail():
        raise RuntimeError("private details")

    @app.get("/file")
    async def download():
        return Response(
            b'{"title":"private"}',
            media_type="application/json",
            headers={"Content-Disposition": "attachment"},
        )

    return app


class AccessLogTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.logs = self.enterContext(capture_logs(processors=[merge_contextvars]))

    async def client(self, **options):
        transport = httpx.ASGITransport(app=make_app(**options), raise_app_exceptions=False)
        return await self.enterAsyncContext(
            httpx.AsyncClient(transport=transport, base_url="http://test")
        )

    async def test_parallel_request_ids_and_private_defaults(self):
        client = await self.client()
        with bound_contextvars(request_id="outer"):
            replies = await asyncio.gather(
                *[
                    client.post(
                        "/echo/private?token=secret",
                        json={"title": "private"},
                        headers={"Authorization": "secret", "x-request-id": "spoofed"},
                    )
                    for _ in range(2)
                ]
            )
            self.assertEqual(get_contextvars()["request_id"], "outer")
        ids = {r.headers["x-request-id"] for r in replies}
        self.assertEqual(len(ids), 2)
        for rid in ids:
            self.assertEqual(UUID(rid).version, 4)
            events = [e for e in self.logs if e["request_id"] == rid]
            self.assertEqual(
                [e["event"] for e in events], ["收到接口请求", "业务处理", "接口响应完成"]
            )
            self.assertEqual(events[-1]["path"], "/echo/{item_id}")
            self.assertEqual(events[-1]["status_code"], 200)
            self.assertNotIn("request_body", events[-1])
            self.assertNotIn("response_body", events[-1])
        for value in ("private", "secret", "spoofed"):
            self.assertNotIn(value, str(self.logs))

    async def test_masked_json_and_independent_switches(self):
        data = {"title": "隐私", "password": "secret", "nested": {"phone": "secret"}}
        for req, res in [(True, False), (False, True), (True, True)]:
            client = await self.client(request_body=req, response_body=res)
            reply = await client.post("/echo/1", json=data)
            self.assertEqual(reply.json(), data)
            event = self.logs[-1]
            for key, enabled in [("request_body", req), ("response_body", res)]:
                if enabled:
                    self.assertEqual(event[key], {"title": "***", "title_length": 2})
                else:
                    self.assertNotIn(key, event)
            self.assertEqual(event["response_bytes"], len(reply.content))
        self.assertNotIn("secret", str(self.logs))
        self.assertNotIn("隐私", str(self.logs))

    async def test_limit_invalid_json_and_attachment(self):
        client = await self.client(request_body=True, response_body=True, body_max_length=32)
        data = {"title": "隐私" * 10}
        reply = await client.post("/echo/1", json=data)
        self.assertEqual(reply.json(), data)
        self.assertEqual(self.logs[-1]["request_body"], "[超过上限]")
        self.assertEqual(self.logs[-1]["response_body"], "[超过上限]")
        reply = await client.post(
            "/echo/1", content=b'{"private"', headers={"Content-Type": "application/json"}
        )
        self.assertEqual(reply.status_code, 422)
        self.assertEqual(self.logs[-1]["request_body"], "[无效 JSON]")
        self.assertEqual(self.logs[-1]["log_level"], "warning")
        self.assertEqual(reply.headers["x-request-id"], self.logs[-1]["request_id"])
        await client.get("/file")
        self.assertNotIn("response_body", self.logs[-1])
        self.assertNotIn("private", str(self.logs))
        self.assertNotIn("隐私", str(self.logs))

    async def test_failure_and_context_cleanup(self):
        client = await self.client()
        with bound_contextvars(request_id="outer"):
            reply = await client.get("/failure")
            self.assertEqual(get_contextvars()["request_id"], "outer")
        self.assertEqual(reply.status_code, 500)
        self.assertEqual(self.logs[-1]["status_code"], 500)
        self.assertEqual(self.logs[-1]["error_type"], "RuntimeError")
        self.assertEqual(self.logs[-1]["log_level"], "error")
        self.assertNotIn("private details", str(self.logs))

    async def test_stream_and_split_request_are_forwarded_immediately(self):
        chunks = iter([b'{"tit', b'le":"secret"}'])
        sent = []

        async def receive():
            chunk = next(chunks)
            return {"type": "http.request", "body": chunk, "more_body": not chunk.endswith(b"}")}

        async def send(message):
            sent.append(message)

        async def stream(scope, receive, send):
            self.assertEqual((await receive())["body"], b'{"tit')
            self.assertEqual((await receive())["body"], b'le":"secret"}')
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [(b"content-type", b"text/event-stream")],
                }
            )
            await send(
                {"type": "http.response.body", "body": b"data: private\n\n", "more_body": True}
            )
            self.assertEqual(sent[-1]["body"], b"data: private\n\n")
            await send({"type": "http.response.body", "body": b"data: end\n\n"})

        app = AccessLogMiddleware(stream, request_body=True, response_body=True)
        scope = {
            "type": "http",
            "method": "POST",
            "headers": [(b"content-type", b"application/json")],
        }
        with patch("app.middleware.access_log.perf_counter", side_effect=[0, 1.5, 5]):
            await app(scope, receive, send)
        event = self.logs[-1]
        self.assertEqual(event["first_body_ms"], 1500)
        self.assertEqual(event["duration_ms"], 5000)
        self.assertEqual(event["response_bytes"], len(b"data: private\n\ndata: end\n\n"))
        self.assertEqual(event["request_body"]["title_length"], 6)
        self.assertNotIn("response_body", event)
        self.assertNotIn("private", str(self.logs))

    async def test_split_json_response_and_existing_headers(self):
        sent = []

        async def send(message):
            sent.append(message)

        async def stream(scope, receive, send):
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [
                        (b"content-type", b"application/problem+json"),
                        (b"vary", b"origin"),
                    ],
                }
            )
            await send({"type": "http.response.body", "body": b'{"sta', "more_body": True})
            await send({"type": "http.response.body", "body": b'tus":"ok"}'})

        app = AccessLogMiddleware(stream, response_body=True)
        await app({"type": "http", "method": "GET"}, None, send)
        self.assertEqual(self.logs[-1]["response_body"], {"status": "ok"})
        self.assertIn((b"vary", b"origin"), sent[0]["headers"])
        self.assertEqual(len(sent), 3)

    async def test_interrupted_stream_preserves_status_and_exception(self):
        async def send(message):
            pass

        async def stream(scope, receive, send):
            await send({"type": "http.response.start", "status": 200})
            await send({"type": "http.response.body", "body": b"part", "more_body": True})
            raise RuntimeError("disconnected")

        with self.assertRaises(RuntimeError):
            await AccessLogMiddleware(stream)({"type": "http", "method": "GET"}, None, send)
        self.assertEqual(self.logs[-1]["status_code"], 200)
        self.assertEqual(self.logs[-1]["event"], "接口处理未完成")
        self.assertEqual(self.logs[-1]["error_type"], "RuntimeError")

    async def test_non_http_passes_through(self):
        async def passthrough(scope, receive, send):
            self.assertEqual(scope["type"], "lifespan")

        await AccessLogMiddleware(passthrough)({"type": "lifespan"}, None, None)
        self.assertEqual(self.logs, [])
