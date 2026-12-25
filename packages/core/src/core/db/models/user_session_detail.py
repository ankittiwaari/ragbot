import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db.base import Base

if TYPE_CHECKING:
    from core.db.models.user_session import User_Session


class User_Session_Detail(Base):
    """One message in a session: a user prompt or an assistant response.

    Assistant rows are filled from the LLM Response object; user rows only
    need role + content.
    """

    __tablename__ = "user_session_details"
    __table_args__ = (
        Index("user_session_details_session_idx", "session_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
        primary_key=True,
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_sessions.id", ondelete="CASCADE"),
    )
    # user | assistant
    role: Mapped[str] = mapped_column(Text)
    # user prompt, or the assistant's output_text
    content: Mapped[str] = mapped_column(Text, server_default="")
    # assistant only: ResponseReasoningItem text, if the model returned any
    reasoning: Mapped[str | None] = mapped_column(Text)
    # sources/chunks used as context (doc_id, version, chunk_index, ...)
    citations: Mapped[list[Any] | None] = mapped_column(JSON)

    # --- from Response (assistant rows) ---
    response_id: Mapped[str | None] = mapped_column(Text, index=True)
    model: Mapped[str | None] = mapped_column(Text)
    # completed | failed | incomplete | in_progress | cancelled
    status: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    incomplete_reason: Mapped[str | None] = mapped_column(Text)
    # Response.created_at / completed_at are unix epoch floats: convert before saving
    response_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    response_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    # --- from Response.usage ---
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    reasoning_tokens: Mapped[int | None] = mapped_column(Integer)
    cached_tokens: Mapped[int | None] = mapped_column(Integer)
    total_tokens: Mapped[int | None] = mapped_column(Integer)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    session: Mapped["User_Session"] = relationship(
        back_populates="details", lazy="raise"
    )
