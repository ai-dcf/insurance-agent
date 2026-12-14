from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.chat_thread.models import ChatThread


class ChatThreadRepository:

    def __init__(self, session: AsyncSession):
        """使用业务层传入的数据库会话，参与同一事务。"""
        self.session = session

    async def list_by_user(self, user_id: int) -> list[ChatThread]:
        """查询指定用户的会话，更新时间相同时按会话 ID 降序排列。

        :param user_id: 会话所属用户的 ID。
        :return: 按更新时间从新到旧排列的会话列表。
        """
        threads = await self.session.scalars(
            select(ChatThread)
            .where(ChatThread.user_id == user_id)
            .order_by(ChatThread.updated_at.desc(), ChatThread.id.desc())
        )
        return list(threads)

    async def add_chat(self, chat_thread: ChatThread):
        """将新会话加入数据库会话，由业务层负责提交事务。

        :param chat_thread: 等待写入的会话对象。
        """
        self.session.add(chat_thread)
