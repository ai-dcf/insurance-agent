from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from .schemas import ChatThreadCreate, ChatThreadResponse, ChatHistoryResponse
from .service import ChatThreadService

router = APIRouter(prefix="/api/v1/chat-threads", tags=["会话管理的接口"])


def get_service(request: Request, session: AsyncSession = Depends(get_session)):
    """用当前请求的数据库会话创建会话服务，供路由依赖注入。"""
    return ChatThreadService(session=session, agent=request.app.state.agent)


@router.get("", response_model=list[ChatThreadResponse])
async def list_chat_threads(
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    """按最近更新时间查询当前用户的会话"""
    return await service.list_threads(user_id)


@router.post("", response_model=ChatThreadResponse)
async def create_chat_thread(
        request: ChatThreadCreate,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    """创建会话"""

    return await service.add_chat(user_id, request.title)


@router.patch("/{thread_id}", response_model=ChatThreadResponse)
async def rename(
        thread_id: UUID,
        request: ChatThreadCreate,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    """重命名会话"""

    return await service.rename(thread_id, user_id, request.title)


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT, )
async def delete(
        thread_id: UUID,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    """删除会话"""

    return await service.delete_chat(thread_id, user_id)


@router.get("/{thread_id}/messages", response_model=ChatHistoryResponse)
async def get_chat_history(
        thread_id: UUID,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    """查询指定会话的历史消息"""

    return await service.get_history(thread_id, user_id)
