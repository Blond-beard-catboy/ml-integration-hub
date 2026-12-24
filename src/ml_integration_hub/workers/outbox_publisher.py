import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ml_integration_hub.core.config import get_settings
from ml_integration_hub.core.logging import bind_log_context, configure_logging
from ml_integration_hub.models import OutboxEvent
from ml_integration_hub.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def publish_task_event(payload: dict[str, Any]) -> None:
    task_id = payload["task_id"]
    celery_app.send_task(
        "ml_integration_hub.process_inference_task",
        args=[task_id],
        task_id=task_id,
    )


async def publish_pending_once(
    session_factory: async_sessionmaker[AsyncSession],
    publish: Callable[[dict[str, Any]], None] = publish_task_event,
    batch_size: int = 50,
) -> int:
    published = 0
    now = datetime.now(UTC)
    async with session_factory() as session:
        events = list(
            (
                await session.scalars(
                    select(OutboxEvent)
                    .where(
                        OutboxEvent.published_at.is_(None),
                        OutboxEvent.available_at <= now,
                    )
                    .order_by(OutboxEvent.created_at)
                    .limit(batch_size)
                    .with_for_update(skip_locked=True)
                )
            ).all()
        )
        for event in events:
            event.attempts += 1
            task_id = str(event.payload.get("task_id", ""))
            correlation_id = event.payload.get("correlation_id")
            with bind_log_context(correlation_id=correlation_id, task_id=task_id):
                try:
                    await asyncio.to_thread(publish, event.payload)
                    event.published_at = datetime.now(UTC)
                    event.last_error = None
                    published += 1
                    logger.info("outbox_event_published")
                except Exception as exc:  # noqa: BLE001
                    event.last_error = str(exc)[:2000]
                    event.available_at = datetime.now(UTC) + timedelta(
                        seconds=min(2**event.attempts, 60)
                    )
                    logger.warning("outbox_publish_failed_retry_scheduled", exc_info=exc)
        await session.commit()
    return published


async def run_forever() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        while True:
            await publish_pending_once(session_factory)
            await asyncio.sleep(1)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run_forever())
