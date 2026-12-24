# Архитектура ML Integration Hub

## Слои

1. `api` — FastAPI-маршруты, multipart upload и HTTP-коды.
2. `schemas` — Pydantic-контракты.
3. `models` — SQLAlchemy ORM.
4. `repositories` — SQL-запросы реестра моделей.
5. `services` — прикладные сценарии, жизненный цикл задач и inference orchestration.
6. `integrations` — адаптеры `demo_cv` и SSDLite320 MobileNetV3-Large.
7. `workers` — Celery CV worker и outbox publisher.
8. `messaging` — контракты обмена.
9. `core` — конфигурация, JSON logging и context propagation.
10. `observability` — Prometheus, Grafana Alloy, Loki и Grafana dashboards.

## Поток обработки изображения

1. Клиент отправляет multipart POST /api/v1/tasks/image.
2. API проверяет модель, Content-Type, реальный формат файла, размер и количество пикселей.
3. Изображение атомарно сохраняется в shared persistent volume под UUID-ключом; SHA-256 и метаданные записываются в задачу.
4. Запись inference_tasks и outbox_events сохраняется одной транзакцией PostgreSQL.
5. Outbox Publisher выбирает события с блокировкой строк, устанавливает correlation/task context и публикует событие в RabbitMQ.
6. Celery CV Worker читает файл из общего volume, загружает/использует SSDLite320 MobileNetV3-Large pretrained COCO_V1 weights на CPU и нормализует detections.
7. Результат inference или ошибка сохраняется в inference_tasks.
8. Клиент получает состояние через GET /api/v1/tasks/{id}.

## Надёжность и повторная доставка

Outbox обеспечивает at-least-once delivery. Если процесс остановится после публикации в RabbitMQ, но до фиксации published_at, событие может быть отправлено повторно. Worker пропускает задачи со статусами succeeded/failed, поэтому повторная доставка уже завершённой задачи не повторяет обработку. При ошибке публикации outbox хранит последнюю ошибку и планирует повтор с экспоненциальной задержкой до 60 секунд.

Изображения хранятся отдельно от PostgreSQL. В БД записываются storage key, SHA-256 и metadata; path формируется только из сгенерированного UUID-ключа, пользовательский filename не используется как filesystem path.

## Сквозная трассировка и логи

FastAPI принимает или генерирует X-Correlation-ID, возвращает его в response header, сохраняет в inference_tasks и пишет в JSON logs. Task ID и Correlation ID включаются в логи Outbox Publisher и Celery Worker. Docker Compose Alloy читает Docker logs, Kubernetes Alloy получает Pod logs и cluster events через Kubernetes API, затем отправляет их в Loki. Grafana подключает Loki datasource и dashboard для поиска по cluster, namespace, service, level, correlation_id и task_id.

## Реальные границы

`demo_cv` остаётся симулятором mock detections. SSDLite выполняет настоящую inference на изображениях, но использует готовые COCO_V1 weights и не обучается на пользовательском датасете. HTTP-адаптер намеренно отключён до добавления egress allowlist, защиты от SSRF/DNS rebinding и сетевых таймаутов. Object storage и webhook delivery пока не входят в реализацию. Kubernetes baseline предназначен для single-node Minikube, не для production HA.
