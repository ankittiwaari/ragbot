from datetime import UTC, datetime
from uuid import UUID

from api.middlewares.response_envelop import format_response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models.chunk import Chunk
from core.db.models.user_session import User_Session
from core.db.models.user_session_detail import User_Session_Detail
from core.services.ai_service import AI_Service


async def get_chat_response(
    message: str, db: AsyncSession, user_id: UUID, session_id: UUID | None = None
):
    session = None
    if session_id is None:
        session = get_session_from_db(message=message, user_id=user_id, db=db)
    else:
        result = await db.execute(
            select(User_Session).where(
                User_Session.id == session_id,
                User_Session.tenant_id == user_id,
            )
        )
        session = result.scalar_one_or_none()

    if session is None:
        session = get_session_from_db(message=message, user_id=user_id, db=db)

    context = await get_context(
        message=message, db=db, user_id=user_id, session_id=session_id
    )
    print(context)
    response = await AI_Service.get_chat_response(context=context, question=message)
    output_text = _extract_output_text(response)
    usage = response.usage
    response_entry = User_Session_Detail(
        session_id=session.id,
        role="assistant",
        content=output_text,
        reasoning=_extract_reasoning(response),
        response_id=response.id,
        model=response.model,
        status=response.status,
        error=response.error.message if response.error else None,
        incomplete_reason=(
            response.incomplete_details.reason if response.incomplete_details else None
        ),
        response_created_at=_from_epoch(response.created_at),
        response_completed_at=_from_epoch(response.completed_at),
        input_tokens=usage.input_tokens if usage else None,
        output_tokens=usage.output_tokens if usage else None,
        reasoning_tokens=(
            usage.output_tokens_details.reasoning_tokens
            if usage and usage.output_tokens_details
            else None
        ),
        cached_tokens=(
            usage.input_tokens_details.cached_tokens
            if usage and usage.input_tokens_details
            else None
        ),
        total_tokens=usage.total_tokens if usage else None,
        cost=getattr(usage, "cost", None),
    )
    db.add(response_entry)
    await db.commit()
    return {"text": output_text, "session_id": session.id}


def _from_epoch(ts: float | None) -> datetime | None:
    return datetime.fromtimestamp(ts, tz=UTC) if ts is not None else None


def _extract_output_text(response) -> str:
    """Join the text of every output_text part in every message item."""
    parts: list[str] = []
    for item in response.output:
        if item.type != "message":
            continue
        parts.extend(c.text for c in item.content if c.type == "output_text")
    return "\n".join(parts)


def _extract_reasoning(response) -> str | None:
    """Join reasoning text; OpenRouter may return a str or a list of {text} parts."""
    parts: list[str] = []
    for item in response.output:
        if item.type not in ("reasoning", "reasoning_text"):
            continue
        content = getattr(item, "content", None)
        if isinstance(content, str):
            parts.append(content)
        elif content:
            parts.extend(c.text for c in content)
        elif getattr(item, "summary", None):
            parts.extend(s.text for s in item.summary)
    return "\n".join(parts) or None


async def get_context(
    message: str, db: AsyncSession, user_id: UUID, session_id: UUID
) -> str:
    embedded_message: list[float] = await AI_Service.embed_one(message)
    dist = Chunk.embedding.cosine_distance(embedded_message).label("dist")
    q = select(Chunk, dist).where(Chunk.tenant_id == user_id).order_by(dist).limit(5)
    hits = (await db.execute(q)).all()
    fetched_context: list[str] = []
    for chunk, dist in hits:
        fetched_context.append(
            f"Heading:{chunk.heading_path}\n Found on pages:{chunk.pages}\n Found as:{chunk.item_types}\n Summary:{chunk.embed_text}\n Content:{chunk.content} "
        )

    final = "\n".join(fetched_context)
    context = [{"role": "user", "message": final}]
    history = await get_session_messages(session_id=session_id, user_id=user_id, db=db)
    message_history = [
        {"role": message.role, "message": message.content} for message in history
    ]
    return context + message_history


async def get_sessions(user_id: UUID, db: AsyncSession):
    session_list = await db.scalars(
        select(User_Session)
        .where(User_Session.tenant_id == user_id)
        .order_by(User_Session.created_at.desc())
    )

    data = [compose_list(session) for session in session_list.all()]
    return format_response(data=data, message="Listing successfull")


async def get_session_messages(session_id: UUID, user_id: UUID, db: AsyncSession):
    # Join on the parent session so a user can only read their own messages.
    result = await db.scalars(
        select(User_Session_Detail)
        .join(User_Session, User_Session.id == User_Session_Detail.session_id)
        .where(
            User_Session_Detail.session_id == session_id,
            User_Session.tenant_id == user_id,
        )
        .order_by(User_Session_Detail.created_at.asc())
    )
    return result.all()


def compose_list(session):

    return {
        "id": session.id,
        "tenant_id": session.tenant_id,
        "title": session.title,
        "created_at": session.created_at,
        "updated_at": session.updated_at,
    }


async def get_session_from_db(
    message: str, user_id: UUID, db: AsyncSession
) -> User_Session:
    session = User_Session(
        tenant_id=user_id,
        title=message,
        details=[
            User_Session_Detail(
                role="user",
                content=message,
                status="in_progress",
            )
        ],
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session
