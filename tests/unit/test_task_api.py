import uuid

import pytest
from httpx import AsyncClient

MODEL = {
    "name": "task-api-model",
    "version": "1.0.0",
    "task_type": "object_detection",
    "adapter_type": "demo_cv",
    "parameters": {"confidence_threshold": 0.5},
}


@pytest.mark.asyncio
async def test_task_submission_idempotency_and_listing(client: AsyncClient) -> None:
    model_response = await client.post("/api/v1/models", json=MODEL)
    assert model_response.status_code == 201
    model_id = model_response.json()["id"]
    payload = {
        "model_id": model_id,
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

    duplicate = await client.post("/api/v1/tasks", json=payload, headers=headers)
    assert duplicate.status_code == 200
    assert duplicate.json()["id"] == task_id

    conflicting = await client.post(
        "/api/v1/tasks",
        json={"model_id": model_id, "input_data": {"different": True}},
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
