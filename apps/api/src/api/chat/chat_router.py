from uuid import UUID

from core.services.chat_service import (
    get_chat_response,
    get_session_messages,
    get_sessions,
)
from fastapi import APIRouter

from api.chat.request_models import ChatMessage, ChatResponse, SessionList
from api.deps import DB, CurrentUser
from apps.api.src.api.middlewares.response_envelop import format_response

router = APIRouter(prefix="/api/v1/chat", tags=["Chat"])


@router.post("/", response_model=ChatResponse)
async def chat_response(
    chat: ChatMessage,
    db: DB,
    user: CurrentUser,
    session_id: UUID | None = None,
):
    response = await get_chat_response(
        message=chat.message, db=db, user_id=user.id, session_id=session_id
    )
    return format_response(data=response, message="Message listing successful")


@router.get("/", response_model=SessionList)
async def list_chats(user: CurrentUser, db: DB):
    sessions = await get_sessions(user_id=user.id, db=db)
    return sessions


@router.get("/{session_id}")
async def get_chat(session_id: UUID, db: DB, user: CurrentUser):
    chat_messages = await get_session_messages(
        session_id=session_id, user_id=user.id, db=db
    )
    return format_response(data=chat_messages, message="Session listing successful")
