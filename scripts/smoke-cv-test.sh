#!/usr/bin/env bash
set -Eeuo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"
IMAGE_PATH="${IMAGE_PATH:-}"

if [[ -z "$IMAGE_PATH" || ! -f "$IMAGE_PATH" ]]; then
  echo "Usage: IMAGE_PATH=/path/to/image.jpg $0" >&2
  exit 2
fi

suffix="$(date +%s%N)"
model_key="ssdlite-smoke-$suffix"
model_payload="$(cat <<JSON
{
  "model_key": "$model_key",
  "name": "ssdlite-smoke-$suffix",
  "version": "1.0.0",
  "task_type": "object_detection",
  "adapter_type": "ssdlite",
  "parameters": {"confidence_threshold": 0.5, "max_detections": 100}
}
JSON
)"

curl -fsS -X POST "$BASE_URL/api/v1/models" \
  -H 'Content-Type: application/json' --data "$model_payload" >/dev/null

task_response="$(curl -fsS -X POST "$BASE_URL/api/v1/tasks/image" \
  -H "Idempotency-Key: ssdlite-smoke-$suffix" \
  -F "model_key=$model_key" \
  -F "image=@$IMAGE_PATH")"
task_id="$(printf '%s' "$task_response" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"

echo "Accepted task: $task_id"
deadline=$((SECONDS + 180))
while (( SECONDS < deadline )); do
  task="$(curl -fsS "$BASE_URL/api/v1/tasks/$task_id")"
  state="$(printf '%s' "$task" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')"
  if [[ "$state" == "succeeded" ]]; then
    printf '%s\n' "$task" | python3 -m json.tool
    printf '%s' "$task" | python3 -c '
import json,sys
item=json.load(sys.stdin)
result=item.get("result") or {}
assert result.get("simulated") is False, result
assert result.get("engine") == "torchvision", result
assert isinstance(result.get("detections"), list), result
print("PASS real SSDLite inference")
'
    exit 0
  fi
  if [[ "$state" == "failed" ]]; then
    printf '%s\n' "$task" | python3 -m json.tool
    exit 1
  fi
  sleep 2
done

echo "Inference task timed out: $task_id" >&2
exit 1
