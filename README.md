# ML Integration Hub

**Backend-платформа для регистрации ML/CV-моделей и асинхронного запуска задач через единый API.**

## Что реализовано

- FastAPI REST API с OpenAPI/Swagger и Pydantic v2 валидацией.
- Реестр моделей в PostgreSQL через async SQLAlchemy 2 и Alembic.
- Создание задач и получение статуса/результата.
- RabbitMQ + Celery для асинхронной обработки.
- Transactional outbox: задача и событие очереди сохраняются одной транзакцией; publisher повторяет отправку при временной недоступности брокера.
- Идемпотентное создание задач через заголовок `Idempotency-Key`.
- Статусы `queued`, `processing`, `succeeded`, `failed`.
- Демонстрационный CV-адаптер с фильтрацией входных mock-detections по confidence threshold.
- JSON-логирование, health/readiness endpoints, Prometheus HTTP-метрики (`/metrics`) и тесты.
- Prometheus: scrape API и RabbitMQ, alert rules для недоступности, 5xx и высокой latency.
- Grafana: автоматически provisioned dashboard для RPS, p95/p99, ошибок и глубины RabbitMQ-очереди.
- Kubernetes Kustomize-манифесты для API, worker, publisher, PostgreSQL, RabbitMQ и мониторинга.

## Архитектура

```text
Client
  |
  v
FastAPI ---> PostgreSQL (inference_tasks + outbox_events)
                         |
                         v
                  Outbox Publisher
                         |
                         v
                      RabbitMQ
                         |
                         v
                    Celery Worker
                         |
                         v
                  Model Adapter
                         |
                         v
                PostgreSQL (result)
```

API не ждёт выполнения обработки. Outbox обеспечивает at-least-once публикацию: в редком сценарии сбоя между подтверждением RabbitMQ и фиксацией outbox-события возможна повторная доставка; обработчик задач идемпотентно пропускает уже завершённые задачи.

## Границы реализации

`demo_cv` — это демонстрационная симуляция постобработки: API принимает список уже подготовленных mock detections и фильтрует их по порогу confidence. Это **не запуск настоящей нейросети и не обработка изображения**. HTTP-адаптер можно зарегистрировать, но выполнение HTTP-вызовов к внешним моделям пока отключено и завершится явной ошибкой задачи. Загрузка файлов, реальная CV-модель и webhook delivery остаются следующими этапами. Kubernetes развернут в локальном Minikube; скрипт `scripts/deploy-k8s.sh` поднимает кластер, генерирует случайные пароли в Kubernetes Secret, собирает/загружает образы и применяет Kustomize-манифесты. Инструкции для доступа и port-forward находятся в `deploy/kubernetes/README.md`. Интеграции с закрытыми API «Интерсвязи» нет.

## Запуск

Требования: Docker Engine и Docker Compose.

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
```

Compose поднимает PostgreSQL, RabbitMQ 3.13, FastAPI, Celery worker, outbox publisher, Prometheus и Grafana. RabbitMQ Prometheus plugin включён. API-контейнер применяет Alembic-миграции перед стартом.

- Swagger: http://127.0.0.1:8000/docs
- Liveness: http://127.0.0.1:8000/health
- Readiness: http://127.0.0.1:8000/ready
- Метрики API: http://127.0.0.1:8000/metrics
- Prometheus: http://127.0.0.1:9092
- Grafana: http://127.0.0.1:3032 (admin / пароль из `.env`)
- RabbitMQ management: http://127.0.0.1:15672 (учётные данные из локального `.env`)

## API

| Метод | URL | Назначение |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/ready` | Доступность PostgreSQL |
| GET | `/metrics` | Prometheus HTTP request metrics (не включён в OpenAPI) |
| POST | `/api/v1/models` | Регистрация модели |
| GET | `/api/v1/models` | Список моделей |
| GET | `/api/v1/models/{id}` | Получить модель |
| POST | `/api/v1/tasks` | Поставить задачу в очередь, HTTP 202 |
| GET | `/api/v1/tasks/{id}` | Статус и результат задачи |
| GET | `/api/v1/tasks` | Список задач с фильтром по статусу |

### 1. Зарегистрировать demo CV-модель

```bash
curl -X POST http://127.0.0.1:8000/api/v1/models \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "vehicle-detector",
    "version": "1.0.0",
    "task_type": "object_detection",
    "adapter_type": "demo_cv",
    "parameters": {"confidence_threshold": 0.5}
  }'
```

Скопируйте `id` из ответа.

### 2. Поставить задачу в очередь

```bash
curl -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-request-001' \
  -d '{
    "model_id": "MODEL_UUID",
    "input_data": {
      "detections": [
        {"label": "car", "confidence": 0.94, "bbox": [10, 20, 200, 180]},
        {"label": "person", "confidence": 0.25, "bbox": [5, 5, 40, 100]}
      ]
    }
  }'
```

Повтор того же запроса с таким же ключом и телом возвращает существующую задачу. Повтор ключа с другим телом возвращает HTTP 409. Размер `input_data` ограничен 1 MiB; большие медиафайлы требуют отдельного object-storage этапа.

### 3. Получить результат

```bash
curl http://127.0.0.1:8000/api/v1/tasks/TASK_UUID
```

Для demo payload выше результат содержит одну detection с confidence не ниже настроенного порога и поле `simulated: true`.

## Проверки

```bash
docker compose ps
docker compose logs -f api worker publisher
make smoke
```

Локальные unit/API-тесты и статические проверки:

```bash
python -m pip install -e ".[dev]"
pytest -q
ruff check .
ruff format --check .
```

## Структура

```text
src/ml_integration_hub/
├── api/             # FastAPI endpoints
├── core/            # конфигурация и логирование
├── db/              # async SQLAlchemy session
├── integrations/    # адаптеры ML/CV
├── messaging/       # контракты обмена
├── models/          # ORM: модели, задачи, outbox
├── repositories/    # доступ к данным реестра моделей
├── schemas/         # Pydantic-контракты
├── services/        # task lifecycle и бизнес-логика
└── workers/         # Celery worker и outbox publisher
migrations/          # Alembic
tests/               # unit/API и интеграционные проверки
docs/                # архитектура, API, runbook, решения
demo/                # будущие demo-сервисы
deploy/kubernetes/  # Kubernetes Kustomize resources
observability/       # Prometheus scrape/alerts и Grafana provisioning/dashboard
```

## Ограничения эксплуатации

Compose и значения в `.env.example` предназначены только для локальной разработки. Kubernetes-манифесты — single-node/demo baseline: `scripts/deploy-k8s.sh` генерирует случайные пароли и хранит их в Kubernetes Secret; для production нужны secret manager, TLS/Ingress, NetworkPolicy, аутентификация/авторизация API, rate limiting, ограничение egress/SSRF для HTTP-адаптеров, HA-хранилища и брокер, backup/restore, autoscaling, нагрузочные тесты и политика retention. Prometheus собирает HTTP-метрики API и RabbitMQ; метрики конкретных ML-моделей/Celery execution пока не экспортируются.
