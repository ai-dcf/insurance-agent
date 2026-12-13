from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.chat_threads.models import ChatThread


class ChatThreadRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def add_chat(self, chat_thread: ChatThread):
        """
        新建会话
        :param chat_thread:
        :return:
        """
        self.session.add(chat_thread)
