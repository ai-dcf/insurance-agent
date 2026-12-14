from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.chat_thread.models import ChatThread
from app.modules.chat_thread.repository import ChatThreadRepository

logger = get_logger(__name__)


class ChatThreadService:

    def __init__(self, session: AsyncSession):
        """让会话服务和仓储共用当前请求的数据库会话。"""
        self.session = session
        self.repository = ChatThreadRepository(session)

    async def list_threads(self, user_id: int) -> list[ChatThread]:
        """查询用户的会话列表。

        :param user_id: 当前用户的 ID。
        :return: 按最近更新时间降序排列的会话列表。
        """
        return await self.repository.list_by_user(user_id)

    async def add_chat(self, user_id: int, title: str) -> ChatThread:
        """在事务中创建会话，提交成功后记录会话 ID。

        :param user_id: 会话所属用户的 ID。
        :param title: 经过校验的会话标题。
        :return: 已写入数据库的会话对象，包含生成的会话 ID 和时间戳。
        """
        async with self.session.begin():
            chat_thread = ChatThread(user_id=user_id, title=title)
            await self.repository.add_chat(chat_thread)
        logger.info("会话创建成功", thread_id=str(chat_thread.id))
        return chat_thread
