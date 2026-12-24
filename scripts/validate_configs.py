from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
YAML_FILES = (
    "compose.yaml",
    "deploy/kubernetes/kustomization.yaml",
    "deploy/kubernetes/namespace.yaml",
    "deploy/kubernetes/resources.yaml",
    "observability/prometheus/prometheus.yml",
    "observability/prometheus/alerts.yml",
    "observability/loki/loki-config.yaml",
    ".github/workflows/ci.yml",
)


def main() -> None:
    for relative_path in YAML_FILES:
        path = ROOT / relative_path
        with path.open(encoding="utf-8") as stream:
            documents = list(yaml.safe_load_all(stream))
        if not documents or any(document is None for document in documents):
            raise SystemExit(f"Empty YAML document: {relative_path}")
        print(f"PASS YAML: {relative_path}")

    for relative_path in (
        "observability/grafana/ml-integration-hub.json",
        "observability/grafana/mlhub-logs.json",
    ):
        with (ROOT / relative_path).open(encoding="utf-8") as stream:
            json.load(stream)
        print(f"PASS JSON: {relative_path}")

    print("All infrastructure configuration files are valid.")


if __name__ == "__main__":
    main()
