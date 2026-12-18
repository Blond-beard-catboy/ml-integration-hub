import uuid

import pytest
from httpx import AsyncClient

HTTP_MODEL = {
    "name": "vehicle-detector",
    "version": "1.0.0",
    "task_type": "object_detection",
    "adapter_type": "http",
    "endpoint_url": "http://localhost:9001/predict",
    "parameters": {"confidence_threshold": 0.65},
}


@pytest.mark.asyncio
async def test_register_and_get_model(client: AsyncClient) -> None:
    create_response = await client.post("/api/v1/models", json=HTTP_MODEL)

    assert create_response.status_code == 201
    created = create_response.json()
    assert created["name"] == "vehicle-detector"
    assert created["version"] == "1.0.0"
    assert created["adapter_type"] == "http"
    assert created["parameters"]["confidence_threshold"] == 0.65

    get_response = await client.get(f"/api/v1/models/{created['id']}")
    assert get_response.status_code == 200
    assert get_response.json()["id"] == created["id"]


@pytest.mark.asyncio
async def test_list_models_returns_pagination_metadata(client: AsyncClient) -> None:
    await client.post("/api/v1/models", json=HTTP_MODEL)
    response = await client.get("/api/v1/models?limit=10&offset=0")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert len(response.json()["items"]) == 1
    assert response.json()["limit"] == 10
    assert response.json()["offset"] == 0


@pytest.mark.asyncio
async def test_duplicate_model_name_and_version_returns_conflict(
    client: AsyncClient,
) -> None:
    first = await client.post("/api/v1/models", json=HTTP_MODEL)
    second = await client.post("/api/v1/models", json=HTTP_MODEL)

    assert first.status_code == 201
    assert second.status_code == 409


@pytest.mark.asyncio
async def test_http_adapter_requires_endpoint(client: AsyncClient) -> None:
    payload = {
        "name": "invalid-model",
        "version": "1.0.0",
        "task_type": "object_detection",
        "adapter_type": "http",
    }
    response = await client.post("/api/v1/models", json=payload)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_demo_adapter_does_not_accept_http_endpoint(client: AsyncClient) -> None:
    payload = {
        "name": "demo-model",
        "version": "1.0.0",
        "task_type": "object_detection",
        "adapter_type": "demo_cv",
        "endpoint_url": "http://localhost:9001/predict",
    }
    response = await client.post("/api/v1/models", json=payload)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_unknown_model_returns_404(client: AsyncClient) -> None:
    response = await client.get(f"/api/v1/models/{uuid.uuid4()}")

    assert response.status_code == 404
