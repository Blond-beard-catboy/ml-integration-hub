# Grafana

Grafana provisioned dashboard is stored in `ml-integration-hub.json` (UID `ml-integration-hub`). The same dashboard is mounted into Grafana by Docker Compose and Kubernetes.

## Access

- Docker Compose: http://127.0.0.1:3032
- Minikube: `kubectl -n ml-integration-hub port-forward svc/grafana 3033:3000`, then open http://127.0.0.1:3033

The local admin account is configured by `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` in `.env` (development defaults are `admin` / `change-me-local-only`). Kubernetes credentials are generated once by `scripts/deploy-k8s.sh` and stored in Secret `mlhub-secrets`; use the retrieval command in `deploy/kubernetes/README.md`.

## Dashboard panels

The dashboard shows API request rate, latency percentiles, HTTP 4xx/5xx rates, and RabbitMQ ready-message depth. Prometheus is provisioned as the default datasource and scrapes the API and RabbitMQ every 15 seconds.

## Provisioning

- `datasource.yml` — Prometheus datasource for Compose.
- `dashboard-provider.yml` — file-based dashboard provider for Compose.
- `ml-integration-hub.json` — canonical dashboard JSON.
- `deploy/kubernetes/resources.yaml` — Kubernetes provisioning ConfigMaps; keep its embedded dashboard JSON synchronized with the canonical file.

Worker execution duration, task lifecycle, and webhook delivery metrics are not exported yet. Prometheus alert rules are defined in `../prometheus/alerts.yml`; no Alertmanager notification receiver is configured in this demo setup.
