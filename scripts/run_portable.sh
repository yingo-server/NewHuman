#!/usr/bin/env bash
# Copy the project folder (including data/) to a host with the same CPU arch,
# then run this script. It recreates the venv locally; no absolute paths.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then echo "python3 not found" >&2; exit 1; fi
if [ ! -x .venv/bin/python ]; then
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q \
  "openai>=1.0" "pydantic>=2.0" "fastapi>=0.110" "uvicorn[standard]>=0.27" \
  "httpx>=0.27" "typer>=0.12" "qq-botpy>=1.0" "nonebot2>=2.3" "nonebot-adapter-onebot>=2.4"
export PYTHONPATH="$ROOT/src"
export NEWHUMAN_DATA_ROOT="${NEWHUMAN_DATA_ROOT:-$ROOT/data}"
mkdir -p "$NEWHUMAN_DATA_ROOT"
MODE="${1:-all}"
case "$MODE" in
  web) exec .venv/bin/python -m newhuman.cli serve --host "${NEWHUMAN_WEB_HOST:-0.0.0.0}" --port "${NEWHUMAN_WEB_PORT:-3005}" ;;
  qq)  exec .venv/bin/python -m newhuman.runner_official ;;
  all)
    .venv/bin/python -m newhuman.cli serve --host "${NEWHUMAN_WEB_HOST:-0.0.0.0}" --port "${NEWHUMAN_WEB_PORT:-3005}" &
    web=$!
    .venv/bin/python -m newhuman.runner_official &
    qq=$!
    trap 'kill $web $qq 2>/dev/null || true' INT TERM EXIT
    wait
    ;;
  *) echo "usage: $0 [all|web|qq]" >&2; exit 2 ;;
esac
