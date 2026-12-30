from uuid import UUID

from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.chat_thread.exceptions import ChatThreadNotFoundError
from app.modules.chat_thread.models import ChatThread
from app.modules.chat_thread.repository import ChatThreadRepository
from app.modules.chat_thread.schemas import ChatHistoryResponse, ChatMessageResponse

logger = get_logger(__name__)


class ChatThreadService:

    def __init__(self, session: AsyncSession, agent: CompiledStateGraph, ):
        """让会话服务和仓储共用当前请求的数据库会话。"""
        self.session = session
        self.repository = ChatThreadRepository(session)
        self.agent = agent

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

    async def rename(self, thread_id: UUID, user_id: int, title: str) -> ChatThread:
        """在同一事务中核对会话归属并更新标题，提交成功后记录会话 ID。

        :param thread_id: 待重命名的会话 ID。
        :param user_id: 当前用户的 ID。
        :param title: 经过校验的新标题。
        :return: 从数据库刷新后的会话对象。
        :raises ChatThreadNotFoundError: 会话不存在或不属于当前用户。
        """
        async with self.session.begin():
            thread = await self.repository.find_owned(thread_id, user_id)
            if thread is None:
                # 两种情况统一处理，避免向调用方透露其他用户的会话是否存在。
                raise ChatThreadNotFoundError

            thread.title = title

            # 当前会话配置了 autoflush=False，先执行 UPDATE，避免 refresh 覆盖未写入的标题。
            await self.session.flush()
            # 重新读取数据库中的字段，包括更新时生成的 updated_at。
            await self.session.refresh(thread)

        logger.info("会话重命名成功", thread_id=str(thread.id))
        return thread

    async def delete_chat(self, thread_id: UUID, user_id: int) -> None:
        """
        删除会话的功能
        :param thread_id: 会话id
        :param user_id: 用户id
        :return:
        """
        async with self.session.begin():
            # 1.校验会话归属
            thread = await self.repository.find_owned(thread_id, user_id)
            if thread is None:
                raise ChatThreadNotFoundError

            # 2.删除Checkpointer中的会话状态
            await self.agent.checkpointer.adelete_thread(str(thread_id))

            return await self.repository.delete(thread)

    async def get_history(
            self,
            thread_id: UUID,
            user_id: int,
    ) -> ChatHistoryResponse:
        # 1.校验会话归属
        thread = await self.repository.find_owned(thread_id, user_id)
        if thread is None:
            raise ChatThreadNotFoundError

        # 2.读取Agent最新状态
        config = {"configurable": {"thread_id": str(thread_id)}}
        snapshot = await self.agent.aget_state(config)

        # 3.只保留用户消息和AI消息
        messages = []
        for message in snapshot.values.get("messages", []):
            if isinstance(message, HumanMessage):
                role = "user"
            elif isinstance(message, AIMessage):
                role = "assistant"
            else:
                continue

            if message.text:
                messages.append(
                    ChatMessageResponse(
                        role=role,
                        content=message.text,
                    )
                )

        return ChatHistoryResponse(
            thread_id=thread_id,
            messages=messages,
        )
