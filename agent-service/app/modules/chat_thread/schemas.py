from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ChatThreadCreate(BaseModel):
    """创建会话请求"""
    title: str = Field(default="新会话", min_length=1, max_length=200)

    @field_validator('title', mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        """在校验标题长度前去掉首尾空白，避免创建只有空白字符的标题。"""
        return value.strip()


class ChatThreadUpdate(BaseModel):
    """修改会话请求"""
    title: str = Field(default="新会话", min_length=1, max_length=200)

    @field_validator('title', mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        """在校验新标题长度前去掉首尾空白，避免将标题改为空字符串。"""
        return value.strip()


class ChatThreadResponse(BaseModel):
    """会话响应"""
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
    history_available: bool = Field(default=False, description="是否支持读取该会话的历史消息")


class ChatMessageResponse(BaseModel):
    """历史消息"""
    role: Literal['user', 'assistant']
    content: str


class ChatHistoryResponse(BaseModel):
    """会话历史响应"""
    thread_id: UUID
    messages: list[ChatMessageResponse]
