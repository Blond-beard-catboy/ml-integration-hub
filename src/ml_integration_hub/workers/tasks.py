import asyncio

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ml_integration_hub.core.config import get_settings
from ml_integration_hub.core.logging import configure_logging
from ml_integration_hub.services.task_processor import execute_inference_task
from ml_integration_hub.workers.celery_app import celery_app


async def _process(task_id: str) -> dict | None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        return await execute_inference_task(task_id, session_factory)
    finally:
        await engine.dispose()


@celery_app.task(
    bind=True,
    name="ml_integration_hub.process_inference_task",
    acks_late=True,
    autoretry_for=(SQLAlchemyError, ConnectionError, TimeoutError),
    retry_kwargs={"max_retries": 3},
    retry_backoff=True,
    retry_backoff_max=60,
)
def process_inference_task(self, task_id: str) -> dict | None:
    return asyncio.run(_process(task_id))
