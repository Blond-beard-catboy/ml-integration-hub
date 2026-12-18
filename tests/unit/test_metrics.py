from httpx import ASGITransport, AsyncClient

from ml_integration_hub.main import create_app


async def test_metrics_endpoint_exposes_request_counters(session_factory):
    app = create_app(session_factory=session_factory)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health")
        metrics = await client.get("/metrics")

    assert response.status_code == 200
    assert metrics.status_code == 200
    assert "http_requests_total" in metrics.text
    assert 'path="/health"' in metrics.text
    assert "http_request_duration_seconds_bucket" in metrics.text
