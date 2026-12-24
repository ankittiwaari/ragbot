from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models.chunk import Chunk
from core.services.ai_service import AI_Service


async def get_chat_response(message: str, db: AsyncSession, user_id: UUID):
    embedded_message: list[float] = await AI_Service.embed_one(message)
    dist = Chunk.embedding.cosine_distance(embedded_message).label("dist")
    q = select(Chunk, dist).order_by(dist).limit(5)
    hits = (await db.execute(q)).all()
    fetched_context: list[str] = []
    for chunk, dist in hits:
        fetched_context.append(
            f"Heading:{chunk.heading_path}\n Found on pages:{chunk.pages}\n Found as:{chunk.item_types}\n Summary:{chunk.embed_text}\n Content:{chunk.content} "
        )

    final = "\n".join(fetched_context)
    print(final)
