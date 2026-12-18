# Архитектура ML Integration Hub

## Слои

1. `api` — HTTP-маршруты, валидация и HTTP-коды.
2. `schemas` — Pydantic-контракты.
3. `models` — SQLAlchemy ORM.
4. `repositories` — SQL-запросы реестра моделей.
5. `services` — прикладные сценарии и жизненный цикл задач.
6. `integrations` — адаптеры конкретных ML/CV-систем.
7. `workers` — Celery worker и outbox publisher.
8. `messaging` — контракты обмена.
9. `core` — конфигурация, логирование и безопасность.
10. `observability` — HTTP-метрики Prometheus с labels по шаблонам маршрутов.

## Поток обработки

1. Клиент отправляет POST /api/v1/tasks.
2. API проверяет модель, статус активности, размер входных данных и Idempotency-Key.
3. Запись inference_tasks и outbox_events сохраняется одной транзакцией PostgreSQL.
4. Outbox Publisher выбирает события с блокировкой строк и публикует их в RabbitMQ.
5. Celery Worker получает событие, помечает задачу processing и вызывает адаптер.
6. Результат или ошибка сохраняется в inference_tasks.
7. Клиент получает состояние через GET /api/v1/tasks/{id}.

## Надёжность и повторная доставка

Outbox обеспечивает at-least-once delivery. Если процесс остановится после публикации в RabbitMQ, но до фиксации published_at, событие может быть отправлено повторно. Worker пропускает задачи со статусами succeeded/failed, поэтому повторная доставка уже завершённой задачи не повторяет обработку. При ошибке публикации outbox хранит последнюю ошибку и планирует повтор с экспоненциальной задержкой до 60 секунд.

## Реальные границы

`demo_cv` симулирует постобработку mock detections; настоящая нейросеть не запускается. Выполнение HTTP-адаптера намеренно выключено до добавления egress allowlist, защиты от SSRF/DNS rebinding и сетевых таймаутов. Файловое хранилище и webhook gateway пока не входят в реализацию. HTTP request metrics экспортируются через Prometheus; scrape rules и Grafana dashboard находятся в `observability/`, Kubernetes baseline — в `deploy/kubernetes/`. Метрики ML/Celery execution пока не экспортируются.
