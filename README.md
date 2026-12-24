# ML Integration Hub

**Backend-платформа на Python для регистрации ML/CV-моделей, загрузки изображений и асинхронного запуска inference через единый REST API.**

## Реализовано

- FastAPI REST API, OpenAPI/Swagger, Pydantic v2 и валидация входных данных.
- Реестр моделей в PostgreSQL через async SQLAlchemy 2 и Alembic.
- Загрузка JPEG/PNG/WebP через multipart API, проверка фактического формата изображения, размера файла и числа пикселей.
- Постоянное файловое хранилище для исходных изображений, общее для API и Celery worker.
- Реальная object detection-модель **SSDLite320 MobileNetV3-Large** из Torchvision с предобученными COCO_V1 weights и CPU inference.
- Демонстрационный `demo_cv` адаптер для тестирования без загрузки модели.
- RabbitMQ + Celery для асинхронной обработки; отдельный CPU worker image с PyTorch/Torchvision.
- Transactional Outbox, идемпотентная постановка задач и статусы `queued`, `processing`, `succeeded`, `failed`.
- Correlation ID и Task ID для сквозной трассировки запросов и фоновых задач.
- JSON-логирование API и worker; Grafana Alloy собирает логи Docker и Kubernetes, Loki хранит их, Grafana предоставляет поиск и dashboard.
- Prometheus HTTP-метрики, RabbitMQ metrics и Grafana dashboard/alerts.
- Docker Compose и Kubernetes Kustomize-манифесты с PVC для БД, брокера, изображений, логов и Grafana.
- GitHub Actions: Pytest, Ruff, проверки конфигураций и сборка двух Docker-образов.

## Архитектура

```text
Client
  |
  v
FastAPI -- upload image --> Shared image volume
  |
  v
PostgreSQL (task + transactional outbox)
  |
  v
Outbox Publisher -> RabbitMQ -> Celery CV Worker
                                  |
                                  v
                         SSDLite320 MobileNetV3
                                  |
                                  v
                         PostgreSQL (result)

API / Worker / PostgreSQL / RabbitMQ / Loki
                    |
                    v
              Grafana Alloy
                    |
                    v
                   Loki
                    |
                    v
                 Grafana
```

API не ждёт выполнения inference. Изображение сохраняется в постоянном volume, а в RabbitMQ передаётся идентификатор задачи. Worker читает тот же файл, выполняет inference и сохраняет нормализованные detections в PostgreSQL.

## Запуск через Docker Compose

Требования: Docker Engine и Docker Compose.

```bash
cp .env.example .env
docker compose up --build -d
docker compose ps
```

Compose собирает базовый образ API/publisher и отдельный `cv-worker` образ с CPU-версиями PyTorch/Torchvision и предварительно загруженными весами модели. Первый build CV-образа требует доступа к PyTorch package index и хранилищу весов.

- Swagger: http://127.0.0.1:8000/docs
- Liveness: http://127.0.0.1:8000/health
- Readiness: http://127.0.0.1:8000/ready
- Метрики API: http://127.0.0.1:8000/metrics
- Prometheus: http://127.0.0.1:9092
- Grafana: http://127.0.0.1:3032
- Loki API: http://127.0.0.1:3101
- RabbitMQ management: http://127.0.0.1:15672

В Grafana доступны Prometheus и Loki data sources, dashboards **ML Integration Hub** и **ML Integration Hub — Logs**. Логи хранятся 7 дней. Alloy читает логи контейнеров через Docker Engine socket; это локальная конфигурация для разработки, не production security boundary.

## Регистрация модели и запуск inference

### 1. Зарегистрировать SSDLite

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

Для последующих запросов используйте читаемый `model_key` — в этом примере `ssdlite`. Это идентификатор выбора модели, а не секретный ключ авторизации. Внутри базы данных по-прежнему используется UUID.

### 2. Загрузить изображение

```bash
curl -X POST http://127.0.0.1:8000/api/v1/tasks/image \
  -H 'Idempotency-Key: image-demo-001' \
  -F 'model_key=ssdlite' \
  -F 'image=@/path/to/image.jpg'
```

Эндпоинт принимает JPEG, PNG и WebP. Максимальный размер — 10 MiB, максимальное разрешение — 25 MP. Формат проверяется по содержимому, а не только по имени файла или Content-Type. Ответ содержит `task_id`, `correlation_id` и статус `queued`.

### 3. Получить результат

```bash
curl http://127.0.0.1:8000/api/v1/tasks/TASK_UUID
```

После завершения задача содержит `result.engine=\"torchvision\"`, имя модели, длительность inference, количество детекций и массив объектов: COCO label, class_id, confidence и bounding box `[x1, y1, x2, y2]`.

Параметр `confidence_threshold` регулирует фильтрацию результата. Установленный worker работает на CPU; GPU не требуется.

### Demo-адаптер

Для проверки очереди без ML-модели можно зарегистрировать `adapter_type=demo_cv` и передать mock detections в `POST /api/v1/tasks`. Этот адаптер остаётся симулятором.

## API

| Метод | URL | Назначение |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/ready` | Доступность PostgreSQL |
| GET | `/metrics` | Prometheus metrics |
| POST | `/api/v1/models` | Регистрация модели |
| GET | `/api/v1/models` | Список моделей |
| GET | `/api/v1/models/{id}` | Получить модель |
| POST | `/api/v1/tasks` | Поставить JSON-задачу в очередь |
| POST | `/api/v1/tasks/image` | Загрузить изображение и запустить inference |
| GET | `/api/v1/tasks/{id}` | Статус и результат задачи |
| GET | `/api/v1/tasks` | Список задач с фильтром по статусу |

## Логирование и поиск

Каждый HTTP-запрос получает `X-Correlation-ID` (входящий ID сохраняется, если он валиден; иначе генерируется UUID). ID записывается в ответ, JSON-логи и запись задачи PostgreSQL. Celery worker восстанавливает этот контекст вместе с Task ID, поэтому путь одного запроса можно найти через API, publisher и worker.

Примеры LogQL в Grafana Explore:

```logql
{cluster=\"docker-compose\"} | json
{cluster=\"minikube\", namespace=\"ml-integration-hub\"} | json
{cluster=~\"docker-compose|minikube\"} | json | correlation_id=\"YOUR_CORRELATION_ID\"
{cluster=~\"docker-compose|minikube\"} | json | level=\"ERROR\"
```

Docker Compose Alloy использует Docker discovery и Docker logs API. Kubernetes Alloy использует Kubernetes Pod discovery, Pod logs API и cluster events; права ограничены чтением Pod/logs/events. Loki хранит логи на отдельном persistent volume с локальной политикой retention 7 дней.

## Kubernetes / Minikube

```bash
bash scripts/deploy-k8s.sh
kubectl -n ml-integration-hub get pods
```

Скрипт собирает два образа (`ml-integration-hub:local` и `ml-integration-hub-cv:local`), загружает их в Minikube, генерирует локальные Kubernetes Secrets и применяет Kustomize-манифесты. API и worker подключают общий PVC `image-uploads`; Loki и Alloy используют собственные PVC.

Локальные адреса Swagger и Grafana настраиваются один раз как пользовательский systemd-сервис:

```bash
bash scripts/install-port-forward-service.sh
```

После этого сервис автоматически поднимает Minikube, если профиль остановлен, и держит туннели на loopback-интерфейсе:

- Swagger: http://127.0.0.1:8001/docs
- Grafana: http://127.0.0.1:3033

Статус и управление:

```bash
systemctl --user status mlhub-port-forwards
systemctl --user restart mlhub-port-forwards
systemctl --user stop mlhub-port-forwards
```

Для поиска логов откройте Grafana и выберите Loki datasource или dashboard **ML Integration Hub — Logs**. Prometheus и Loki остаются доступны внутри кластера; при необходимости их можно отдельно пробросить через `kubectl port-forward`.

## Проверки и разработка

```bash
python -m pip install -e ".[dev]"
pytest -q
ruff check .
ruff format --check .
python scripts/validate_configs.py
```

Для запуска реального CV worker вне Docker установите CPU PyTorch/Torchvision:

```bash
make install-cv
```

GitHub Actions запускает unit/API tests, Ruff, валидацию YAML/JSON и собирает оба Docker target без публикации образов.

## Границы реализации

SSDLite выполняет настоящую детекцию объектов на загруженных изображениях; это не обученная на собственном датасете модель. Используются предобученные COCO_V1 weights. Хранилище изображений и Loki retention рассчитаны на локальный demo стенд и требуют отдельной политики очистки/резервного копирования при реальной эксплуатации. HTTP-адаптер внешних ML-сервисов и webhook delivery пока отключены. Kubernetes-манифесты — single-node Minikube baseline, не production HA. Для production нужны секрет-хранилище, TLS/Ingress, аутентификация API, rate limiting, backup/restore, объектное хранилище, autoscaling и нагрузочное тестирование.
