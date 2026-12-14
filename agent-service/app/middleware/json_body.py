import json
from uuid import UUID

from starlette.datastructures import Headers


class JsonBody:
    """只缓存限额以内的 JSON。无法完整解析时不输出原文。"""

    def __init__(self, headers: Headers, limit: int):
        media_type = headers.get("content-type", "").split(";")[0].strip().lower()
        self.enabled = (
            (media_type == "application/json" or media_type.endswith("+json"))
            and "content-encoding" not in headers
            and "content-disposition" not in headers
        )
        self.limit = limit
        self.buffer = bytearray()
        self.too_large = False

    def feed(self, chunk: bytes) -> None:
        if not self.enabled or self.too_large:
            return
        if len(self.buffer) + len(chunk) > self.limit:
            self.too_large = True
            self.buffer.clear()
            return
        self.buffer.extend(chunk)

    def summary(self) -> dict | str | None:
        if self.too_large:
            return "[超过上限]"
        if not self.buffer:
            return None
        try:
            data = json.loads(self.buffer)
        except ValueError, RecursionError:
            return "[无效 JSON]"

        # 只放行确定安全的字段。未知字段、嵌套对象和自由文本不写入日志。
        if isinstance(data, list):
            return {"count": len(data)}
        if not isinstance(data, dict):
            return "[已隐藏]"
        result = {}
        if isinstance(data.get("title"), str):
            result.update(title="***", title_length=len(data["title"]))
        if isinstance(data.get("id"), str):
            try:
                result["id"] = str(UUID(data["id"]))
            except ValueError:
                pass
        if isinstance(data.get("history_available"), bool):
            result["history_available"] = data["history_available"]
        if data.get("status") == "ok":
            result["status"] = "ok"
        return result
