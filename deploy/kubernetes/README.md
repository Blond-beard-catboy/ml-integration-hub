# Kubernetes deployment

Подготовлен Kustomize-набор для Minikube (Docker driver) и локальной self-managed среды.

## Состав

- PostgreSQL 17 и RabbitMQ 3.13 с PVC.
- FastAPI, Celery worker, outbox publisher.
- Startup/liveness/readiness probes, requests/limits, Secret и ConfigMap.
- Prometheus с alert rules, scrape API и метрик RabbitMQ.
- Grafana с provisioned Prometheus datasource и dashboard.

## Развёртывание в Minikube

Из корня репозитория запусти:

```bash
bash scripts/deploy-k8s.sh
```

Скрипт при необходимости запускает Minikube, создаёт namespace, генерирует случайные пароли в Kubernetes Secret (не записывает их в Git), собирает и загружает application image и образы инфраструктуры, применяет Kustomize и ждёт все Deployment.

Для уже запущенного кластера с доступным образом можно вручную применить `kubectl apply -k deploy/kubernetes`; перед этим необходимо создать Secret `mlhub-secrets` в namespace `ml-integration-hub` с ключами `POSTGRES_USER`, `POSTGRES_PASSWORD`, `RABBITMQ_USER`, `RABBITMQ_PASSWORD`, `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`.

## Доступ

Выполни команды в отдельных терминалах:

```bash
kubectl -n ml-integration-hub port-forward svc/api 8001:8000
kubectl -n ml-integration-hub port-forward svc/prometheus 9093:9090
kubectl -n ml-integration-hub port-forward svc/grafana 3033:3000
```

- API / Swagger: http://127.0.0.1:8001/docs
- Метрики: http://127.0.0.1:8001/metrics
- Prometheus: http://127.0.0.1:9093
- Grafana: http://127.0.0.1:3033 (admin; пароль выдаёт deploy-скрипт через kubectl-команду)

Получить пароль Grafana:

```bash
kubectl -n ml-integration-hub get secret mlhub-secrets -o jsonpath='{.data.GRAFANA_ADMIN_PASSWORD}' | base64 -d
```

## Ограничения

Это single-node/demo baseline, а не production-кластер: нет Ingress/TLS, NetworkPolicy, внешнего secret manager, HA PostgreSQL/RabbitMQ, backup/restore и autoscaling. API оставлен в одной реплике, поскольку текущая схема применяет Alembic при запуске API; для горизонтального масштабирования сначала вынеси миграции в отдельный контролируемый Job. Для production вынеси БД и брокер в управляемые HA-сервисы.
