from pathlib import Path

import pytest

from ml_integration_hub.core.config import get_settings
from ml_integration_hub.integrations.ssdlite import SSDLiteAdapter
from ml_integration_hub.models import InferenceTask, MLModel, TaskStatus
from ml_integration_hub.services.task_processor import execute_inference_task


@pytest.mark.asyncio
async def test_demo_cv_task_is_processed_and_result_is_persisted(session_factory) -> None:
    async with session_factory() as session:
        model = MLModel(
            model_key="processor-model-1",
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
async def test_ssdlite_task_uses_uploaded_file_and_persists_result(
    session_factory, monkeypatch, tmp_path
) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    storage_key = "a" * 32 + ".jpg"
    (upload_dir / storage_key).write_bytes(b"test-image")
    monkeypatch.setenv("UPLOADS_DIR", str(upload_dir))
    get_settings.cache_clear()

    expected_result = {
        "engine": "torchvision",
        "model": "SSDLite320_MobileNet_V3_Large",
        "simulated": False,
        "count": 1,
        "detections": [{"label": "person", "confidence": 0.9, "bbox": [1, 2, 20, 30]}],
        "image": {"width": 48, "height": 36},
    }

    def fake_predict(self, image_path: Path, parameters: dict):
        assert image_path == upload_dir / storage_key
        assert parameters["confidence_threshold"] == 0.5
        return dict(expected_result)

    monkeypatch.setattr(SSDLiteAdapter, "predict", fake_predict)

    async with session_factory() as session:
        model = MLModel(
            model_key="ssdlite-processor-model-1",
            name="ssdlite-processor-model",
            version="1.0.0",
            task_type="object_detection",
            adapter_type="ssdlite",
            parameters={"confidence_threshold": 0.5},
            is_active=True,
        )
        session.add(model)
        await session.flush()
        task = InferenceTask(
            model_id=model.id,
            status=TaskStatus.QUEUED.value,
            correlation_id="processor-trace-001",
            input_data={
                "image": {
                    "storage_key": storage_key,
                    "sha256": "f" * 64,
                    "width": 48,
                    "height": 36,
                }
            },
        )
        session.add(task)
        await session.commit()
        task_id = str(task.id)

    try:
        result = await execute_inference_task(task_id, session_factory)
        assert result == {
            **expected_result,
            "image": {**expected_result["image"], "sha256": "f" * 64},
        }
        async with session_factory() as session:
            saved = await session.get(InferenceTask, task.id)
            assert saved is not None
            assert saved.status == TaskStatus.SUCCEEDED.value
            assert saved.result == result
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_http_adapter_task_fails_explicitly(session_factory) -> None:
    async with session_factory() as session:
        model = MLModel(
            model_key="http-worker-model-1",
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
            model_key="invalid-demo-model-1",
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
