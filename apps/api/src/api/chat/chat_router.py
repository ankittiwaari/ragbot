from core.services.chat_service import get_chat_response
from fastapi import APIRouter

from api.deps import DB, CurrentUser

router = APIRouter(prefix="/api/v1/chat")


@router.post("/")
async def chat_response(message: str, db: DB, user: CurrentUser):
    await get_chat_response(message=message, db=db, user_id=user.id)
