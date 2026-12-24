#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_TEMPLATE="$ROOT_DIR/deploy/systemd/mlhub-port-forwards.service.in"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT_PATH="$UNIT_DIR/mlhub-port-forwards.service"

mkdir -p "$UNIT_DIR"
sed -e "s|@PROJECT_ROOT@|$ROOT_DIR|g" -e "s|@HOME@|$HOME|g" \
  "$UNIT_TEMPLATE" > "$UNIT_PATH"
chmod 0644 "$UNIT_PATH"
chmod +x "$ROOT_DIR/scripts/port-forward-k8s.sh"

systemctl --user daemon-reload
systemctl --user enable --now mlhub-port-forwards.service
systemctl --user --no-pager --full status mlhub-port-forwards.service
