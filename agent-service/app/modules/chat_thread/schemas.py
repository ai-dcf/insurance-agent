from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.common.schemas import CreateAtMixin, UpdateAtMixin


class ChatThreadCreate(BaseModel):
    """创建会话请求"""
    title: str = Field(default="新会话", min_length=1, max_length=200)

    @field_validator('title', mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        return value.strip()


class ChatThreadUpdate(BaseModel):
    """修改会话请求"""
    title: str = Field(default="新会话", min_length=1, max_length=200)

    @field_validator('title', mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        return value.strip()


class ChatThreadResponse(BaseModel, CreateAtMixin, UpdateAtMixin):
    """会话响应"""
    id: UUID
    title: str
