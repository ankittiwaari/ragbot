import logging

from core.app_logger import correlation_id
from core.db.models.document import Document
from core.db.session import SessionLocal
from core.ingestion.chunker import FileChunker
from core.messaging.message import IngestDocument
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class PermanentError(Exception):
    """Retrying won't help: corrupt file, unsupported format, etc."""


async def handle_ingest(body: bytes, db: AsyncSession) -> None:
    try:
        payload = IngestDocument.model_validate_json(body)
    except ValueError as e:
        logger.error("Invalid message body")
        raise PermanentError("bad message") from e

    token = correlation_id.set(str(payload.document_id))
    try:
        async with SessionLocal() as db:
            doc = await db.get(Document, payload.document_id)
            if doc is None or doc.status == "ready":
                logger.info("Skipping: document missing or already ready")
                return

            doc.status = "indexing"
            await db.commit()
            logger.info("Ingest started: %s", doc.source)

            try:
                await FileChunker.embed_file(
                    doc.source, payload.document_id, doc.tenant_id, db
                )
            except PermanentError as e:
                doc.status, doc.error = "failed", str(e)
                await db.commit()
                raise

            doc.status, doc.error = "ready", None
            await db.commit()
            logger.info("Ingest complete")
    except PermanentError:
        logger.exception("Permanent failure, sending to DLQ")
        raise
    except Exception:
        logger.exception("Transient failure, will retry")
        raise
    finally:
        correlation_id.reset(token)
