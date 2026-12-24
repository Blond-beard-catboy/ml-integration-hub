# Kubernetes / Minikube

Запуск из корня проекта:

```bash
bash scripts/deploy-k8s.sh
kubectl -n ml-integration-hub get pods
```

Скрипт собирает API/publisher image `ml-integration-hub:local` и CV-worker image `ml-integration-hub-cv:local`, загружает оба в Minikube и применяет Kustomize resources. CV worker содержит PyTorch CPU, Torchvision и скачанные COCO_V1 weights модели SSDLite. Первый build требует доступа к PyTorch CPU package index и хранилищу pretrained weights.

API и worker монтируют общий PVC `image-uploads` в `/app/data/uploads`. Loki сохраняет логи в PVC `loki-data`; Alloy сохраняет позиции/состояние в `alloy-data`. Для single-node Minikube это работает с ReadWriteOnce storage.

## Доступ к сервисам

Один раз установите пользовательский systemd-сервис, который держит Swagger и Grafana доступными на localhost без открытых терминалов:

```bash
bash scripts/install-port-forward-service.sh
```

Сервис автоматически запускает профиль Minikube, если он остановлен, ждёт готовности API и Grafana и поднимает локальные туннели. systemd перезапускает туннели при их завершении.

- Swagger: http://127.0.0.1:8001/docs
- Grafana: http://127.0.0.1:3033

Управление:

```bash
systemctl --user status mlhub-port-forwards
systemctl --user restart mlhub-port-forwards
systemctl --user stop mlhub-port-forwards
```

Grafana использует Prometheus и Loki data sources и dashboard **ML Integration Hub — Logs**. Alloy читает логи Pod через Kubernetes API с RBAC только на чтение pods и pods/log. Loki retention — 7 дней.

Получить логин и пароль Grafana:

```bash
kubectl -n ml-integration-hub get secret mlhub-secrets \
  -o jsonpath='{.data.GRAFANA_ADMIN_USER}' | base64 -d; echo
kubectl -n ml-integration-hub get secret mlhub-secrets \
  -o jsonpath='{.data.GRAFANA_ADMIN_PASSWORD}' | base64 -d; echo
```

## Реальный SSDLite smoke test

После запуска стенда:

```bash
IMAGE_PATH=/path/to/image.jpg BASE_URL=http://127.0.0.1:8001 ./scripts/smoke-cv-test.sh
```

Проверка создаст SSDLite model, отправит изображение multipart-запросом, дождётся Celery worker и убедится, что результат создан настоящей Torchvision-моделью (`simulated=false`).

## Диагностика

```bash
kubectl -n ml-integration-hub get pods
kubectl -n ml-integration-hub logs deployment/api
kubectl -n ml-integration-hub logs deployment/worker
kubectl -n ml-integration-hub logs deployment/publisher
kubectl -n ml-integration-hub logs deployment/alloy
kubectl -n ml-integration-hub logs deployment/loki
```
