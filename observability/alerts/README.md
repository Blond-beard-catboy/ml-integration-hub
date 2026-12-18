# Prometheus alerts

The active rules are maintained in `../prometheus/alerts.yml` and loaded by both Docker Compose and Kubernetes Prometheus configurations.

Current alerts:

- `ApiTargetDown` — API metrics endpoint unavailable for 2 minutes (critical).
- `ApiHighServerErrorRate` — API 5xx share above 5% for 5 minutes (warning).
- `ApiHighRequestLatency` — API p95 latency above 1 second for 10 minutes (warning).
- `RabbitMqTargetDown` — RabbitMQ metrics endpoint unavailable for 2 minutes (warning).

Validate changes with `promtool check rules observability/prometheus/alerts.yml`. Alert state is visible in Prometheus at `/alerts`. Alertmanager and outbound notifications (email, chat, paging) are intentionally not configured in this local demo environment.
