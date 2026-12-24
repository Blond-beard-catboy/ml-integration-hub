#!/usr/bin/env bash
set -Eeuo pipefail

export PATH="/snap/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/bin:$PATH"
PROFILE="${MINIKUBE_PROFILE:-minikube}"
NAMESPACE="${K8S_NAMESPACE:-ml-integration-hub}"

# Preserve the existing profile and its PVCs. Start it only when stopped.
if ! minikube status -p "$PROFILE" 2>/dev/null | grep -q '^host: Running$'; then
  until docker info >/dev/null 2>&1; do sleep 3; done
  minikube start -p "$PROFILE"
fi

# Wait for the Kubernetes API and both application endpoints.
until kubectl --request-timeout=5s get --raw=/readyz >/dev/null 2>&1; do
  sleep 2
done

for service in api grafana; do
  until [ -n "$(kubectl -n "$NAMESPACE" get endpoints "$service" \
      -o jsonpath='{.subsets[0].addresses[0].ip}' 2>/dev/null || true)" ]; do
    sleep 2
  done
done

kubectl -n "$NAMESPACE" port-forward --address 127.0.0.1 svc/api 8001:8000 &
API_PID=$!
kubectl -n "$NAMESPACE" port-forward --address 127.0.0.1 svc/grafana 3033:3000 &
GRAFANA_PID=$!

cleanup() {
  kill "$API_PID" "$GRAFANA_PID" 2>/dev/null || true
  wait "$API_PID" "$GRAFANA_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Exit if either tunnel exits; systemd will restart both together.
wait -n "$API_PID" "$GRAFANA_PID"
