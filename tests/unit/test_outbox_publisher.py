from datetime import UTC, datetime, timedelta

import pytest

from ml_integration_hub.models import OutboxEvent
from ml_integration_hub.workers.outbox_publisher import publish_pending_once


@pytest.mark.asyncio
async def test_outbox_publisher_marks_successful_events(session_factory) -> None:
    async with session_factory() as session:
        event = OutboxEvent(
            event_type="inference.task.requested",
            payload={"task_id": "test-task-id"},
            available_at=datetime.now(UTC) - timedelta(seconds=1),
        )
        session.add(event)
        await session.commit()
        event_id = event.id

    published = []
    count = await publish_pending_once(session_factory, publish=published.append)

    assert count == 1
    assert published == [{"task_id": "test-task-id"}]
    async with session_factory() as session:
        saved = await session.get(OutboxEvent, event_id)
        assert saved is not None
        assert saved.published_at is not None
        assert saved.attempts == 1
        assert saved.last_error is None


@pytest.mark.asyncio
async def test_outbox_publisher_schedules_retry_on_failure(session_factory) -> None:
    async with session_factory() as session:
        event = OutboxEvent(
            event_type="inference.task.requested",
            payload={"task_id": "retry-task"},
            available_at=datetime.now(UTC) - timedelta(seconds=1),
        )
        session.add(event)
        await session.commit()
        event_id = event.id

    def fail_publish(payload):
        raise ConnectionError("broker unavailable")

    count = await publish_pending_once(session_factory, publish=fail_publish)
    assert count == 0
    async with session_factory() as session:
        saved = await session.get(OutboxEvent, event_id)
        assert saved is not None
        assert saved.published_at is None
        assert saved.attempts == 1
        assert saved.last_error == "broker unavailable"
