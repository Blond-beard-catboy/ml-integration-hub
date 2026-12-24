# API Guide

Base URL: `http://127.0.0.1:8000`

Interactive OpenAPI documentation: `/docs`.

## Health

```http
GET /health
GET /ready
```

- `/health` checks that the API process responds.
- `/ready` runs `SELECT 1` against PostgreSQL and returns HTTP 503 when the database is unavailable.
- Every response includes `X-Correlation-ID`.

## Register SSDLite

```bash
curl -X POST http://127.0.0.1:8000/api/v1/models \
  -H 'Content-Type: application/json' \
  -d '{
    "model_key": "ssdlite",
    "name": "ssdlite-coco",
    "version": "1.0.0",
    "task_type": "object_detection",
    "adapter_type": "ssdlite",
    "parameters": {
      "confidence_threshold": 0.5,
      "max_detections": 100
    }
  }'
```

SSDLite uses Torchvision `SSDLite320_MobileNet_V3_Large_Weights.DEFAULT` (COCO_V1). Inference is performed by the separate CPU Celery worker.

## Upload image and enqueue inference

Use the model's public `model_key` to select it in requests. This is a readable model identifier, not a secret or an authentication credential. Internal task records continue to store the model UUID.

```bash
curl -X POST http://127.0.0.1:8000/api/v1/tasks/image \
  -H 'Idempotency-Key: image-request-001' \
  -F 'model_key=ssdlite' \
  -F 'image=@/path/to/image.jpg'
```

Supported formats: JPEG, PNG, WebP. Maximum file size: 10 MiB. Maximum resolution: 25 megapixels. The API validates the actual image format, verifies the image payload, and writes the file to shared persistent storage. The database stores a UUID-based storage key, SHA-256 digest and image metadata, not the binary image.

Response: HTTP 202 with task ID, correlation ID and queued status. Reusing the same idempotency key and same image bytes returns the existing task (HTTP 200); a different model or file body returns HTTP 409.

## Get inference result

```bash
curl http://127.0.0.1:8000/api/v1/tasks/TASK_UUID
```

Successful SSDLite result:

- `engine`: `torchvision`
- `model`: `SSDLite320_MobileNet_V3_Large`
- `simulated`: `false`
- `image`: source width/height and SHA-256
- `inference_ms`: worker-side inference duration
- `detections`: COCO label, numeric class ID, confidence and bounding box `[x1, y1, x2, y2]`

## Demo adapter

The `demo_cv` adapter remains available for queue smoke tests without downloading or running an ML model. It filters caller-supplied mock detections and returns `simulated=true`.

## List and retrieve models

```bash
curl 'http://127.0.0.1:8000/api/v1/models?limit=50&offset=0'
curl http://127.0.0.1:8000/api/v1/models/MODEL_UUID
```

## HTTP errors

| Status | Meaning |
|---|---|
| 201 | Model registered |
| 202 | Inference task accepted |
| 400 | Invalid upload |
| 404 | Model/task not found |
| 409 | Idempotency conflict or inactive model |
| 413 | Image exceeds maximum size |
| 415 | Unsupported/corrupted image or mismatched content type |
| 422 | Request schema or adapter configuration is invalid |
| 503 | Readiness check cannot reach PostgreSQL |
