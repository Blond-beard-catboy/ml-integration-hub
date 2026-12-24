import io
import uuid

import pytest
from httpx import AsyncClient
from PIL import Image

MODEL = {
    "name": "task-api-model",
    "version": "1.0.0",
    "task_type": "object_detection",
    "adapter_type": "demo_cv",
    "parameters": {"confidence_threshold": 0.5},
}


def image_bytes() -> bytes:
    stream = io.BytesIO()
    Image.new("RGB", (48, 36), (100, 130, 170)).save(stream, format="PNG")
    return stream.getvalue()


@pytest.mark.asyncio
async def test_task_submission_idempotency_and_listing(client: AsyncClient) -> None:
    model_response = await client.post(
        "/api/v1/models", json={**MODEL, "model_key": "task-api-key"}
    )
    assert model_response.status_code == 201
    model_id = model_response.json()["id"]
    assert model_response.json()["model_key"] == "task-api-key"
    payload = {
        "model_key": "task-api-key",
        "input_data": {
            "detections": [
                {"label": "car", "confidence": 0.91, "bbox": [1, 2, 30, 40]},
                {"label": "person", "confidence": 0.2, "bbox": [5, 6, 9, 20]},
            ]
        },
    }
    headers = {"Idempotency-Key": "task-api-test-001"}

    first = await client.post("/api/v1/tasks", json=payload, headers=headers)
    assert first.status_code == 202
    task_id = first.json()["id"]
    assert first.json()["status"] == "queued"
    assert first.json()["correlation_id"] == first.headers["x-correlation-id"]
    assert first.json()["model_id"] == model_id

    duplicate = await client.post("/api/v1/tasks", json=payload, headers=headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == task_id

    conflicting = await client.post(
        "/api/v1/tasks",
        json={"model_key": "task-api-key", "input_data": {"different": True}},
        headers=headers,
    )
    assert conflicting.status_code == 409

    fetched = await client.get(f"/api/v1/tasks/{task_id}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == task_id

    listing = await client.get("/api/v1/tasks?status=queued")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1


@pytest.mark.asyncio
async def test_task_requires_existing_model(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/tasks",
        json={"model_id": str(uuid.uuid4()), "input_data": {}},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_task_payload_is_limited_to_one_mib(client: AsyncClient) -> None:
    model_response = await client.post("/api/v1/models", json=MODEL)
    model_id = model_response.json()["id"]
    response = await client.post(
        "/api/v1/tasks",
        json={"model_id": model_id, "input_data": {"blob": "x" * (1024 * 1024 + 1)}},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_ssdlite_image_upload_is_saved_and_task_is_queued(client: AsyncClient) -> None:
    model_payload = {
        **MODEL,
        "name": "image-model",
        "model_key": "image-model-key",
        "adapter_type": "ssdlite",
    }
    registered = await client.post("/api/v1/models", json=model_payload)
    assert registered.status_code == 201
    assert registered.json()["model_key"] == "image-model-key"

    response = await client.post(
        "/api/v1/tasks/image",
        data={"model_key": "image-model-key"},
        files={"image": ("sample.png", image_bytes(), "image/png")},
        headers={"Idempotency-Key": "image-task-001", "X-Correlation-ID": "trace-image-001"},
    )

    assert response.status_code == 202, response.text
    task = response.json()
    assert task["status"] == "queued"
    assert task["correlation_id"] == "trace-image-001"
    image_info = task["input_data"]["image"]
    assert image_info["media_type"] == "image/png"
    assert image_info["width"] == 48
    assert image_info["height"] == 36
    assert len(image_info["sha256"]) == 64

    upload_dir = client._transport.app.state.settings.uploads_dir
    assert (upload_dir / image_info["storage_key"]).is_file()


@pytest.mark.asyncio
async def test_ssdlite_image_upload_idempotency_does_not_leave_duplicate_files(
    client: AsyncClient,
) -> None:
    await client.post(
        "/api/v1/models",
        json={
            **MODEL,
            "name": "idempotent-image-model",
            "model_key": "idempotent-image",
            "adapter_type": "ssdlite",
        },
    )
    headers = {"Idempotency-Key": "same-upload"}
    files = {"image": ("sample.png", image_bytes(), "image/png")}

    first = await client.post(
        "/api/v1/tasks/image", data={"model_key": "idempotent-image"}, files=files, headers=headers
    )
    second = await client.post(
        "/api/v1/tasks/image",
        data={"model_key": "idempotent-image"},
        files={"image": ("sample.png", image_bytes(), "image/png")},
        headers=headers,
    )

    assert first.status_code == 202
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    upload_dir = client._transport.app.state.settings.uploads_dir
    assert len(list(upload_dir.iterdir())) == 1


@pytest.mark.asyncio
async def test_ssdlite_image_upload_rejects_invalid_file(client: AsyncClient) -> None:
    await client.post(
        "/api/v1/models",
        json={
            **MODEL,
            "name": "invalid-image-model",
            "model_key": "invalid-image",
            "adapter_type": "ssdlite",
        },
    )
    response = await client.post(
        "/api/v1/tasks/image",
        data={"model_key": "invalid-image"},
        files={"image": ("fake.png", b"not-an-image", "image/png")},
    )
    assert response.status_code == 415
