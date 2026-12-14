from time import perf_counter
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from structlog.contextvars import bound_contextvars

from app.core.logging import get_logger

from .json_body import JsonBody

logger = get_logger(__name__)


class AccessLogMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        request_body: bool = False,
        response_body: bool = False,
        body_max_length: int = 2048,
    ):
        """配置访问日志中间件。

        :param app: 接收请求的下游 ASGI 应用。
        :param request_body: 是否记录脱敏后的 JSON 请求摘要。
        :param response_body: 是否记录脱敏后的 JSON 响应摘要。
        :param body_max_length: 请求和响应各自允许缓存的最大字节数。
        """
        self.app = app
        self.request_body = request_body
        self.response_body = response_body
        self.limit = body_max_length

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """为 HTTP 请求绑定独立的请求 ID，记录响应状态、耗时和异常类型。

        非 HTTP 请求直接交给下游。发生异常时记录已发送的状态码，
        若尚未收到响应头则记为 500，随后将异常交给上层处理。

        :param scope: ASGI 连接信息，包含请求类型、方法和路由等信息。
        :param receive: 从服务器接收请求消息的异步函数。
        :param send: 向服务器发送响应消息的异步函数。
        """
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # 中间件实例由所有请求共享，计时器、状态和缓冲区必须属于本次调用。
        start = perf_counter()
        request_id = uuid4().hex
        status: int | None = None
        first_body_ms: float | None = None
        duration_ms: float | None = None
        response_bytes = 0
        request = None
        if self.request_body:
            request = JsonBody(Headers(raw=list(scope.get("headers", []))), self.limit)
        response: JsonBody | None = None
        fields: dict[str, object] = {}

        def elapsed_ms() -> float:
            """返回从请求进入中间件到当前时刻的毫秒数，保留两位小数。"""
            return round((perf_counter() - start) * 1000, 2)

        async def receive_wrapper() -> Message:
            """按下游读取顺序原样返回请求分块，收齐后按配置生成正文摘要。"""
            message = await receive()
            if request is not None and message["type"] == "http.request":
                request.feed(message.get("body", b""))
                if not message.get("more_body", False) and request.enabled:
                    fields["request_body"] = request.summary()
            return message

        async def send_wrapper(message: Message) -> None:
            """在响应头中写入请求 ID，逐块转发正文并统计字节数和耗时。

            首段耗时以首个非空块转发完成为准，总耗时以最后一块转发完成为准。
            """
            nonlocal status, response, response_bytes, first_body_ms, duration_ms
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", [])
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                if self.response_body:
                    response = JsonBody(headers, self.limit)

            # 每一块都立即转发，不能等整段 SSE 结束再返回。
            await send(message)
            if message["type"] == "http.response.body":
                chunk = message.get("body", b"")
                if chunk and first_body_ms is None:
                    first_body_ms = elapsed_ms()
                response_bytes += len(chunk)
                if response is not None:
                    response.feed(chunk)
                if not message.get("more_body", False):
                    duration_ms = elapsed_ms()
                    if response is not None and response.enabled:
                        fields["response_body"] = response.summary()

        with bound_contextvars(request_id=request_id, method=scope["method"]):
            logger.info("收到接口请求")
            try:
                await self.app(scope, receive_wrapper, send_wrapper)
            except Exception as exc:
                # 响应开始后即使流中断，也要保留已发出的状态码。
                fields["error_type"] = type(exc).__name__
                if status is None:
                    status = 500
                raise
            finally:
                # 路由匹配后才能得到模板，避免记录原始路径中的个人信息。
                path = getattr(scope.get("route"), "path", "<unmatched>")
                if "error_type" in fields or (status and status >= 500):
                    log = logger.error
                elif duration_ms is None or (status and status >= 400):
                    log = logger.warning
                else:
                    log = logger.info
                log(
                    "接口响应完成" if duration_ms is not None else "接口处理未完成",
                    path=path,
                    status_code=status,
                    duration_ms=duration_ms if duration_ms is not None else elapsed_ms(),
                    first_body_ms=first_body_ms,
                    response_bytes=response_bytes,
                    **fields,
                )
