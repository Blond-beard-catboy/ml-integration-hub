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

## Register an HTTP-backed model

```bash
curl -X POST http://127.0.0.1:8000/api/v1/models \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "vehicle-detector",
    "version": "1.0.0",
    "task_type": "object_detection",
    "adapter_type": "http",
    "endpoint_url": "http://localhost:9001/predict",
    "parameters": {
      "confidence_threshold": 0.65
    }
  }'
```

For `adapter_type=http`, `endpoint_url` is required.

## Register the built-in demo adapter

```bash
curl -X POST http://127.0.0.1:8000/api/v1/models \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "demo-object-detector",
    "version": "1.0.0",
    "task_type": "object_detection",
    "adapter_type": "demo_cv",
    "parameters": {
      "confidence_threshold": 0.65
    }
  }'
```

The current phase stores the adapter configuration. Model invocation is planned for a later phase.

## List and retrieve models

```bash
curl 'http://127.0.0.1:8000/api/v1/models?limit=50&offset=0'
curl http://127.0.0.1:8000/api/v1/models/<MODEL_UUID>
```

The list response contains `items`, `total`, `limit` and `offset`.

## HTTP errors

| Status | Meaning |
|---|---|
| 201 | Model registered |
| 404 | Model ID not found |
| 409 | Duplicate model name and version |
| 422 | Request schema or adapter configuration is invalid |
| 503 | Readiness check cannot reach PostgreSQL |
