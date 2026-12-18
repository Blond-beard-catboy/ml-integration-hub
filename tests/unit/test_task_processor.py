import pytest

from ml_integration_hub.models import InferenceTask, MLModel, TaskStatus
from ml_integration_hub.services.task_processor import execute_inference_task


@pytest.mark.asyncio
async def test_demo_cv_task_is_processed_and_result_is_persisted(session_factory) -> None:
    async with session_factory() as session:
        model = MLModel(
            name="processor-model",
            version="1.0.0",
            task_type="object_detection",
            adapter_type="demo_cv",
            parameters={"confidence_threshold": 0.5},
            is_active=True,
        )
        session.add(model)
        await session.flush()
        task = InferenceTask(
            model_id=model.id,
            status=TaskStatus.QUEUED.value,
            input_data={
                "detections": [
                    {"label": "car", "confidence": 0.93, "bbox": [0, 0, 10, 10]},
                    {"label": "cat", "confidence": 0.2, "bbox": [1, 1, 2, 2]},
                ]
            },
        )
        session.add(task)
        await session.commit()
        task_id = str(task.id)

    result = await execute_inference_task(task_id, session_factory)

    assert result is not None
    assert result["simulated"] is True
    assert result["count"] == 1
    assert result["detections"][0]["label"] == "car"

    async with session_factory() as session:
        saved = await session.get(InferenceTask, task.id)
        assert saved is not None
        assert saved.status == TaskStatus.SUCCEEDED.value
        assert saved.result == result
        assert saved.finished_at is not None


@pytest.mark.asyncio
async def test_http_adapter_task_fails_explicitly(session_factory) -> None:
    async with session_factory() as session:
        model = MLModel(
            name="http-worker-model",
            version="1.0.0",
            task_type="object_detection",
            adapter_type="http",
            endpoint_url="http://localhost:9001/predict",
            parameters={},
            is_active=True,
        )
        session.add(model)
        await session.flush()
        task = InferenceTask(
            model_id=model.id,
            status=TaskStatus.QUEUED.value,
            input_data={},
        )
        session.add(task)
        await session.commit()
        task_id = str(task.id)

    result = await execute_inference_task(task_id, session_factory)
    assert result is None

    async with session_factory() as session:
        saved = await session.get(InferenceTask, task.id)
        assert saved is not None
        assert saved.status == TaskStatus.FAILED.value
        assert "not enabled yet" in (saved.error_message or "")


@pytest.mark.asyncio
async def test_invalid_demo_configuration_marks_task_failed(session_factory) -> None:
    async with session_factory() as session:
        model = MLModel(
            name="invalid-demo-model",
            version="1.0.0",
            task_type="object_detection",
            adapter_type="demo_cv",
            parameters={"confidence_threshold": "not-a-number"},
            is_active=True,
        )
        session.add(model)
        await session.flush()
        task = InferenceTask(
            model_id=model.id,
            status=TaskStatus.QUEUED.value,
            input_data={},
        )
        session.add(task)
        await session.commit()
        task_id = str(task.id)

    result = await execute_inference_task(task_id, session_factory)
    assert result is None

    async with session_factory() as session:
        saved = await session.get(InferenceTask, task.id)
        assert saved is not None
        assert saved.status == TaskStatus.FAILED.value
        assert saved.error_message == "confidence_threshold must be numeric"
