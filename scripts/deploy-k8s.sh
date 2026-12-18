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
docker build -t ml-integration-hub:local "$ROOT_DIR"
echo "Loading application image into Minikube..."
minikube image load ml-integration-hub:local

for image in rabbitmq:3.13-management-alpine prom/prometheus:v3.5.0 grafana/grafana:12.1.1; do
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    docker pull "$image"
  fi
  echo "Loading $image into Minikube..."
  minikube image load "$image"
done

echo "Applying Kubernetes resources..."
kubectl apply -k "$K8S_DIR"

for deployment in postgres rabbitmq api worker publisher prometheus grafana; do
  echo "Waiting for deployment/$deployment..."
  kubectl -n "$NAMESPACE" rollout status "deployment/$deployment" --timeout=300s
done

echo
echo "Deployment is ready in namespace $NAMESPACE."
echo "Open API:       kubectl -n $NAMESPACE port-forward svc/api 8001:8000"
echo "Open Prometheus: kubectl -n $NAMESPACE port-forward svc/prometheus 9093:9090"
echo "Open Grafana:    kubectl -n $NAMESPACE port-forward svc/grafana 3033:3000"
echo "Retrieve Grafana password:"
echo "kubectl -n $NAMESPACE get secret mlhub-secrets -o jsonpath='{.data.GRAFANA_ADMIN_PASSWORD}' | base64 -d"
