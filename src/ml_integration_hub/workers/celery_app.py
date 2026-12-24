from celery import Celery
from celery.signals import setup_logging

from ml_integration_hub.core.config import get_settings
from ml_integration_hub.core.logging import configure_logging

settings = get_settings()
celery_app = Celery(
    "ml_integration_hub",
    broker=settings.rabbitmq_url,
    include=["ml_integration_hub.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)


@setup_logging.connect
def configure_worker_logging(**kwargs) -> None:
    """Use the same JSON formatter for Celery bootstrap, tasks and shutdown logs."""
    configure_logging(settings.log_level)
