from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: Annotated[str, Field(min_length=1, max_length=1000)]


class ChatAnswer(BaseModel):
    text: str
    session_id: UUID


class ChatResponse(BaseModel):
    data: ChatAnswer
    error: None | str
    message: str


class SessionItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class SessionList(BaseModel):
    data: list[SessionItem]
    error: None | str = None
    message: str
