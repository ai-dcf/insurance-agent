from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.chat_threads.models import ChatThread
from app.modules.chat_threads.repository import ChatThreadRepository
from app.modules.chat_threads.schemas import ChatThreadResponse


class ChatThreadService:

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ChatThreadRepository(session)

    async def add_chat(self, user_id: int, title: str) -> ChatThreadResponse:
        async with self.session.begin():
            chat_thread = ChatThread(user_id=user_id, title=title)
            await self.repository.add_chat(chat_thread)
            return chat_thread
