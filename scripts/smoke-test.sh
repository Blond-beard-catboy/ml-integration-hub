#!/usr/bin/env bash
set -Eeuo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"
export BASE_URL

python3 - <<'PY'
import json
import os
import time
import urllib.error
import urllib.request

base_url = os.environ["BASE_URL"].rstrip("/")


def request(path: str, method: str = "GET", payload: dict | None = None, headers=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request_headers = dict(headers or {})
    if data is not None:
        request_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        f"{base_url}{path}", data=data, headers=request_headers, method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


status, body = request("/health")
assert status == 200 and json.loads(body)["status"] == "ok"
print("PASS API liveness")

status, body = request("/ready")
assert status == 200 and json.loads(body)["status"] == "ready"
print("PASS API and PostgreSQL readiness")

suffix = str(time.time_ns())
model_payload = {
    "name": f"smoke-model-{suffix}",
    "version": "1.0.0",
    "task_type": "object_detection",
    "adapter_type": "demo_cv",
    "parameters": {"confidence_threshold": 0.5},
}
status, body = request("/api/v1/models", "POST", model_payload)
assert status == 201, body.decode()
model_id = json.loads(body)["id"]
print("PASS model registration")

status, body = request(f"/api/v1/models/{model_id}")
assert status == 200 and json.loads(body)["id"] == model_id
print("PASS model retrieval")

status, body = request("/api/v1/models")
listing = json.loads(body)
assert status == 200 and any(item["id"] == model_id for item in listing["items"])
print("PASS model listing")

status, _ = request("/api/v1/models", "POST", model_payload)
assert status == 409
print("PASS duplicate model protection")

task_payload = {
    "model_id": model_id,
    "input_data": {
        "detections": [
            {"label": "car", "confidence": 0.94, "bbox": [10, 20, 200, 180]},
            {"label": "person", "confidence": 0.25, "bbox": [5, 5, 40, 100]},
        ]
    },
}
idempotency_headers = {"Idempotency-Key": f"smoke-{suffix}"}
status, body = request("/api/v1/tasks", "POST", task_payload, idempotency_headers)
assert status == 202, body.decode()
task = json.loads(body)
task_id = task["id"]
assert task["status"] == "queued"
print("PASS task accepted and persisted")

deadline = time.monotonic() + 30
while time.monotonic() < deadline:
    status, body = request(f"/api/v1/tasks/{task_id}")
    assert status == 200, body.decode()
    task = json.loads(body)
    if task["status"] in ("succeeded", "failed"):
        break
    time.sleep(0.5)
assert task["status"] == "succeeded", task
assert task["result"]["simulated"] is True
assert task["result"]["count"] == 1
print("PASS RabbitMQ -> Celery worker -> persisted demo CV result")

status, body = request("/api/v1/tasks", "POST", task_payload, idempotency_headers)
assert status == 200 and json.loads(body)["id"] == task_id
print("PASS idempotent task submission")

conflicting_payload = {"model_id": model_id, "input_data": {"different": True}}
status, _ = request("/api/v1/tasks", "POST", conflicting_payload, idempotency_headers)
assert status == 409
print("PASS idempotency conflict protection")

print("All ML Integration Hub end-to-end smoke checks passed.")
PY
