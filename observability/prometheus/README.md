# Prometheus

The service scrapes targets every 15 seconds and retains 15 days of local TSDB data.

| Target | Endpoint | Metrics |
|---|---|---|
| `ml-integration-hub-api` | `api:8000/metrics` | HTTP request counters and latency histogram |
| `rabbitmq` | `rabbitmq:15692/metrics` | Broker, queue and message metrics via `rabbitmq_prometheus` |
| `prometheus` | `localhost:9090/metrics` | Prometheus self-monitoring |

Alert rules are defined in `alerts.yml`: API/RabbitMQ availability, API 5xx share, and p95 request latency. The same rules are embedded in `deploy/kubernetes/resources.yaml` for the Minikube deployment.

Validate locally:

```bash
docker compose exec prometheus promtool check config /etc/prometheus/prometheus.yml
docker compose exec prometheus promtool check rules /etc/prometheus/alerts.yml
```

Prometheus UI: Compose `http://127.0.0.1:9092`; Minikube `kubectl -n ml-integration-hub port-forward svc/prometheus 9093:9090` then `http://127.0.0.1:9093`. Worker execution metrics, inference duration, and webhook delivery metrics are not instrumented yet.
