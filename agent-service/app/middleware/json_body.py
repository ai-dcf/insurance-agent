import json
from uuid import UUID

from starlette.datastructures import Headers


class JsonBody:
    """只缓存限额以内的 JSON。无法完整解析时不输出原文。"""

    def __init__(self, headers: Headers, limit: int):
        """根据报文头判断是否收集 JSON，跳过带内容编码或下载声明的报文。

        :param headers: 当前请求或响应的 HTTP 头。
        :param limit: 允许缓存的正文总字节数。
        """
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
        """追加一段原始字节。累计超限时清空缓存，并忽略后续分块。"""
        if not self.enabled or self.too_large:
            return
        if len(self.buffer) + len(chunk) > self.limit:
            self.too_large = True
            self.buffer.clear()
            return
        self.buffer.extend(chunk)

    def summary(self) -> dict | str | None:
        """在正文接收完毕后生成日志摘要。

        :return: 对象仅保留允许记录的字段，数组仅返回元素个数。
            超限、解析失败或标量值返回提示文本，没有缓存内容时返回 None。
        """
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
