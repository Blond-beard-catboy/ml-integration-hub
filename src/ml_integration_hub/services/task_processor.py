import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ml_integration_hub.integrations.demo_cv import AdapterExecutionError, DemoCVAdapter
from ml_integration_hub.models import InferenceTask, MLModel, TaskStatus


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

        model = await session.get(MLModel, task.model_id)
        if model is None:
            task.status = TaskStatus.FAILED.value
            task.error_message = "Registered model no longer exists"
            task.finished_at = datetime.now(UTC)
            await session.commit()
            return None

        adapter_type = model.adapter_type
        model_parameters = dict(model.parameters)
        input_data = dict(task.input_data)
        task.status = TaskStatus.PROCESSING.value
        task.started_at = task.started_at or datetime.now(UTC)
        task.error_message = None
        await session.commit()

    try:
        if adapter_type != "demo_cv":
            raise AdapterExecutionError(
                "HTTP adapter execution is not enabled yet; register a demo_cv model"
            )
        result = DemoCVAdapter().predict(input_data, model_parameters)
    except AdapterExecutionError as exc:
        async with session_factory() as session:
            task = await session.get(InferenceTask, parsed_id)
            if task is not None:
                task.status = TaskStatus.FAILED.value
                task.error_message = str(exc)[:2000]
                task.finished_at = datetime.now(UTC)
                await session.commit()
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
    return result
