# Runbook

## Запуск локального стенда

```bash
cd /home/alex/ml_integration_hub
cp .env.example .env
docker compose up --build -d
docker compose ps
```

Сервисы Compose: API :8000, PostgreSQL :55432, RabbitMQ AMQP :5672 / UI :15672 / Prometheus metrics :15692, Celery worker, outbox publisher, Prometheus :9092 и Grafana :3032. В Kubernetes используйте port-forward из `deploy/kubernetes/README.md` (API :8001, Prometheus :9093, Grafana :3033). API-контейнер применяет Alembic-миграции при старте.

Метрики API доступны на `/metrics`. Prometheus собирает API и RabbitMQ каждые 15 секунд; Grafana автоматически подключает datasource и dashboard.

## Сквозная проверка

```bash
make smoke
```

Smoke-тест регистрирует модель, создаёт асинхронную задачу, ждёт завершения worker, проверяет сохранённый результат, повторную отправку idempotency key и конфликт запроса.

## Логи и состояние

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f worker
docker compose logs -f publisher
docker compose logs -f rabbitmq
```

RabbitMQ management UI: http://127.0.0.1:15672. Учётные данные берутся из локального `.env`. Prometheus: http://127.0.0.1:9092; Grafana: http://127.0.0.1:3032 (пароль из `.env`). В Prometheus → Status → Targets проверь `ml-integration-hub-api` и `rabbitmq`; оба должны быть UP.

## Миграции и тесты

```bash
alembic current
alembic check
alembic upgrade head
pytest -q
ruff check .
ruff format --check .
```

## Типовые ситуации

- Если /ready возвращает 503, проверь PostgreSQL и логи API.
- Если задачи остаются queued, проверь health RabbitMQ, publisher logs и outbox_events.last_error.
- Если задача failed, прочитай error_message из GET /api/v1/tasks/{id}.
- Если API стартует, но worker не регистрирует задачи, проверь импорт tasks в Celery app и логи worker.
- Если Prometheus target RabbitMQ DOWN, проверь включение plugin `rabbitmq_prometheus` и порт 15692.
- Если метрики API не появляются, проверь `GET /metrics` и Prometheus scrape target `api:8000`.

## Остановка

```bash
docker compose down
```

Команда сохраняет named volumes. `docker compose down -v` удаляет локальные данные PostgreSQL и RabbitMQ.
