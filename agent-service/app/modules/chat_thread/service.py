from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.chat_thread.models import ChatThread
from app.modules.chat_thread.repository import ChatThreadRepository

logger = get_logger(__name__)


class ChatThreadService:

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ChatThreadRepository(session)

    async def list_threads(self, user_id: int) -> list[ChatThread]:
        return await self.repository.list_by_user(user_id)

    async def add_chat(self, user_id: int, title: str) -> ChatThread:
        async with self.session.begin():
            chat_thread = ChatThread(user_id=user_id, title=title)
            await self.repository.add_chat(chat_thread)
        logger.info("会话创建成功", thread_id=str(chat_thread.id))
        return chat_thread
