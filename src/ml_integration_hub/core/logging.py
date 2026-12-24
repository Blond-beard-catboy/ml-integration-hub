import contextvars
import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

correlation_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "correlation_id", default=None
)
task_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("task_id", default=None)


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "correlation_id"):
            record.correlation_id = correlation_id_var.get()
        if not hasattr(record, "task_id"):
            record.task_id = task_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    EXTRA_FIELDS = (
        "method",
        "path",
        "status_code",
        "duration_ms",
        "model_name",
        "adapter_type",
        "inference_ms",
        "detection_count",
        "image_width",
        "image_height",
        "image_bytes",
        "event",
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        correlation_id = getattr(record, "correlation_id", None) or correlation_id_var.get()
        task_id = getattr(record, "task_id", None) or task_id_var.get()
        if correlation_id:
            payload["correlation_id"] = correlation_id
        if task_id:
            payload["task_id"] = task_id
        for field in self.EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None and isinstance(value, (str, int, float, bool)):
                payload[field] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


@contextmanager
def bind_log_context(
    correlation_id: str | None = None, task_id: str | None = None
) -> Iterator[None]:
    correlation_token = correlation_id_var.set(correlation_id) if correlation_id else None
    task_token = task_id_var.set(task_id) if task_id else None
    try:
        yield
    finally:
        if task_token is not None:
            task_id_var.reset(task_token)
        if correlation_token is not None:
            correlation_id_var.reset(correlation_token)


def current_correlation_id() -> str | None:
    return correlation_id_var.get()


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(ContextFilter())
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "celery"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
