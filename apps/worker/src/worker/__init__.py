import asyncio
import logging

import aio_pika
from aio_pika.abc import AbstractIncomingMessage
from core.app_logger import setup_logging
from core.config import settings
from core.db.session import SessionLocal
from core.messaging.topology import declare_topology

from worker.ingest import PermanentError, handle_ingest

setup_logging("worker")
logger = logging.getLogger(__name__)


async def on_message(message: AbstractIncomingMessage) -> None:
    try:
        async with SessionLocal() as db:
            await handle_ingest(message.body, db)
    except PermanentError:
        await message.reject(requeue=False)
    except Exception:
        logger.error("Ingestion failed!")
        await message.nack(requeue=False)
    else:
        await message.ack()


async def run() -> None:
    connection = await aio_pika.connect_robust(settings.rabbitmq_url.get_secret_value())
    async with connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=settings.worker_prefetch)
        topology = await declare_topology(channel)

        await topology.ingest_queue.consume(on_message)
        await asyncio.Future()


def main() -> None:
    logger.info("Started")
    asyncio.run(run())
