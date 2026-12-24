#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
K8S_DIR="$ROOT_DIR/deploy/kubernetes"
NAMESPACE="ml-integration-hub"

command -v docker >/dev/null || { echo "docker is required" >&2; exit 1; }
command -v minikube >/dev/null || { echo "minikube is required" >&2; exit 1; }
command -v kubectl >/dev/null || { echo "kubectl is required" >&2; exit 1; }
command -v openssl >/dev/null || { echo "openssl is required to generate local secrets" >&2; exit 1; }

HOST_STATUS="$(minikube status -p minikube --format='{{.Host}}' 2>/dev/null || true)"
if [[ "$HOST_STATUS" != "Running" ]]; then
  minikube start --driver=docker --cpus="${MINIKUBE_CPUS:-4}" --memory="${MINIKUBE_MEMORY:-8192}"
fi

kubectl apply -f "$K8S_DIR/namespace.yaml"

if ! kubectl -n "$NAMESPACE" get secret mlhub-secrets >/dev/null 2>&1; then
  echo "Creating one-time random credentials in Kubernetes Secret..."
  kubectl -n "$NAMESPACE" create secret generic mlhub-secrets \
    --from-literal=POSTGRES_USER=mlhub \
    --from-literal=POSTGRES_PASSWORD="$(openssl rand -hex 32)" \
    --from-literal=RABBITMQ_USER=mlhub \
    --from-literal=RABBITMQ_PASSWORD="$(openssl rand -hex 32)" \
    --from-literal=GRAFANA_ADMIN_USER=admin \
    --from-literal=GRAFANA_ADMIN_PASSWORD="$(openssl rand -hex 20)"
fi

echo "Building application image..."
docker build --target base -t ml-integration-hub:local "$ROOT_DIR"
docker build --target cv-worker -t ml-integration-hub-cv:local "$ROOT_DIR"
echo "Loading application image into Minikube..."
minikube image load ml-integration-hub:local
minikube image load ml-integration-hub-cv:local

for image in rabbitmq:3.13-management-alpine prom/prometheus:v3.5.0 grafana/grafana:12.1.1 grafana/loki:3.7.11 grafana/alloy:v1.23.0; do
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    docker pull "$image"
  fi
  echo "Loading $image into Minikube..."
  minikube image load "$image"
done

echo "Applying Kubernetes resources..."
kubectl apply -k "$K8S_DIR"

for deployment in postgres rabbitmq api worker publisher prometheus grafana loki alloy; do
  echo "Waiting for deployment/$deployment..."
  kubectl -n "$NAMESPACE" rollout status "deployment/$deployment" --timeout=300s
done

# Refresh persistent localhost tunnels after a redeploy, when installed.
if command -v systemctl >/dev/null 2>&1 && systemctl --user is-enabled --quiet mlhub-port-forwards.service 2>/dev/null; then
  echo "Refreshing Swagger and Grafana localhost endpoints..."
  systemctl --user restart mlhub-port-forwards.service
fi

echo
echo "Deployment is ready in namespace $NAMESPACE."
echo "Swagger: http://127.0.0.1:8001/docs"
echo "Grafana: http://127.0.0.1:3033"
echo "Prometheus: use kubectl port-forward svc/prometheus 9093:9090 if needed."
echo "Grafana user: kubectl -n $NAMESPACE get secret mlhub-secrets -o jsonpath='{.data.GRAFANA_ADMIN_USER}' | base64 -d"
echo "Grafana password: kubectl -n $NAMESPACE get secret mlhub-secrets -o jsonpath='{.data.GRAFANA_ADMIN_PASSWORD}' | base64 -d"
