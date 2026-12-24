import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ml_integration_hub.core.config import get_settings
from ml_integration_hub.core.logging import bind_log_context
from ml_integration_hub.integrations.demo_cv import AdapterExecutionError, DemoCVAdapter
from ml_integration_hub.integrations.image_storage import ImageStorage
from ml_integration_hub.integrations.ssdlite import SSDLiteAdapter
from ml_integration_hub.models import InferenceTask, MLModel, TaskStatus

logger = logging.getLogger(__name__)


async def execute_inference_task(
    task_id: str, session_factory: async_sessionmaker[AsyncSession]
) -> dict | None:
    parsed_id = uuid.UUID(task_id)
    async with session_factory() as session:
        task = await session.get(InferenceTask, parsed_id)
        if task is None:
            raise LookupError(f"Task {task_id} does not exist")
        if task.status in (TaskStatus.SUCCEEDED.value, TaskStatus.FAILED.value):
            return task.result
        correlation_id = task.correlation_id

    with bind_log_context(correlation_id=correlation_id, task_id=task_id):
        return await _execute(task_id, parsed_id, session_factory)


async def _execute(
    task_id: str, parsed_id: uuid.UUID, session_factory: async_sessionmaker[AsyncSession]
) -> dict | None:
    async with session_factory() as session:
        task = await session.get(InferenceTask, parsed_id)
        if task is None:
            raise LookupError(f"Task {task_id} does not exist")
        if task.status in (TaskStatus.SUCCEEDED.value, TaskStatus.FAILED.value):
            return task.result
        model = await session.get(MLModel, task.model_id)
        if model is None:
            task.status = TaskStatus.FAILED.value
            task.error_message = "Registered model no longer exists"
            task.finished_at = datetime.now(UTC)
            await session.commit()
            return None

        adapter_type = model.adapter_type
        model_name = model.name
        model_parameters = dict(model.parameters)
        input_data = dict(task.input_data)
        task.status = TaskStatus.PROCESSING.value
        task.started_at = task.started_at or datetime.now(UTC)
        task.error_message = None
        await session.commit()

    logger.info(
        "inference_task_started",
        extra={"model_name": model_name, "adapter_type": adapter_type},
    )
    try:
        if adapter_type == "demo_cv":
            result = DemoCVAdapter().predict(input_data, model_parameters)
        elif adapter_type == "ssdlite":
            image_data = input_data.get("image")
            if not isinstance(image_data, dict) or not image_data.get("storage_key"):
                raise AdapterExecutionError("В задаче отсутствуют метаданные изображения")
            settings = get_settings()
            image_path = ImageStorage(settings.uploads_dir).resolve(image_data["storage_key"])
            if not image_path.is_file():
                raise AdapterExecutionError("Файл изображения не найден в общем хранилище")
            result = SSDLiteAdapter().predict(Path(image_path), model_parameters)
            result["image"]["sha256"] = image_data.get("sha256")
        else:
            raise AdapterExecutionError(
                "HTTP adapter execution is not enabled yet; register demo_cv or ssdlite"
            )
    except AdapterExecutionError as exc:
        async with session_factory() as session:
            task = await session.get(InferenceTask, parsed_id)
            if task is not None:
                task.status = TaskStatus.FAILED.value
                task.error_message = str(exc)[:2000]
                task.finished_at = datetime.now(UTC)
                await session.commit()
        logger.error("inference_task_failed", extra={"event": str(exc)})
        return None

    async with session_factory() as session:
        task = await session.get(InferenceTask, parsed_id)
        if task is None:
            raise LookupError(f"Task {task_id} disappeared during processing")
        task.status = TaskStatus.SUCCEEDED.value
        task.result = result
        task.error_message = None
        task.finished_at = datetime.now(UTC)
        await session.commit()
    logger.info(
        "inference_task_succeeded",
        extra={
            "model_name": model_name,
            "adapter_type": adapter_type,
            "detection_count": result.get("count", 0),
        },
    )
    return result
