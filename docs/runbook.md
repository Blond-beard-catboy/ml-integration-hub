# Runbook

## Запуск локального стенда

```bash
cd /home/alex/ml_integration_hub
cp .env.example .env
docker compose up --build -d
docker compose ps
```

Compose поднимает API, PostgreSQL, RabbitMQ, отдельный SSDLite Celery worker, outbox publisher, Prometheus, Loki, Grafana и Alloy. API/publisher используют базовый образ; CV worker — образ с PyTorch CPU и pretrained weights. API и worker монтируют общий volume `uploads_data`.

- API: http://127.0.0.1:8000/docs
- Prometheus: http://127.0.0.1:9092
- Loki: http://127.0.0.1:3101
- Grafana: http://127.0.0.1:3032
- Alloy UI: http://127.0.0.1:12345
- RabbitMQ management: http://127.0.0.1:15672

## Проверка реальной модели

```bash
IMAGE_PATH=/path/to/image.jpg ./scripts/smoke-cv-test.sh
```

Проверка регистрирует SSDLite COCO model, отправляет изображение, ждёт Celery processing и проверяет `simulated=false`.

## Логи и трассировка

```bash
docker compose logs -f api worker publisher
docker compose logs -f rabbitmq postgres loki alloy
```

В ответе API присутствует `X-Correlation-ID`. Он же включается в JSON logs и сохраняется в `inference_tasks.correlation_id`. Worker пишет Task ID и Correlation ID. В Grafana откройте Explore → Loki или dashboard **ML Integration Hub — Logs**.

LogQL примеры:

```logql
{cluster="docker-compose"} | json | level="ERROR"
{cluster="docker-compose"} | json | correlation_id="YOUR_ID"
{cluster="minikube", namespace="ml-integration-hub"} | json | task_id="YOUR_TASK_ID"
```

Loki retention — 7 дней. Docker Alloy в Compose читает Docker Engine logs через socket; Kubernetes Alloy читает Pod logs и events через Kubernetes API.

## Сквозная demo-проверка

```bash
make smoke
```

Smoke-тест проверяет demo adapter, Transactional Outbox, RabbitMQ, Celery, идемпотентность и сохранение результата.

## Миграции и тесты

```bash
alembic current
alembic check
alembic upgrade head
pytest -q
ruff check .
ruff format --check .
python scripts/validate_configs.py
```

## Типовые ситуации

- Если /ready возвращает 503, проверь PostgreSQL и логи API.
- Если задачи остаются queued, проверь RabbitMQ, publisher logs и outbox_events.last_error.
- Если image task падает с "Файл изображения не найден", проверь, что API и worker монтируют один и тот же uploads volume/PVC.
- Если CV task падает при импорте Torch, проверь, что запущен образ `cv-worker`, а не базовый API image.
- Если модель долго загружается при первом запуске, проверь доступность PyTorch package index/model weights при сборке Docker image.
- Если Loki не получает логи, проверь Alloy config и права доступа к Docker socket либо Kubernetes pods/log.
- Если Prometheus target RabbitMQ DOWN, проверь plugin `rabbitmq_prometheus` и порт 15692.

## Остановка

```bash
docker compose down
```

Команда сохраняет named volumes. `docker compose down -v` удаляет локальные БД, uploads, Loki, Grafana и Alloy data.
