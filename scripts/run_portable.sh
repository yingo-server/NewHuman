#!/usr/bin/env bash
# Copy the project folder (including data/) to a host with the same CPU arch,
# then run this script. It recreates the venv locally; no absolute paths.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for candidate in python3.12 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then PY="$candidate"; break; fi
  done
fi
if ! command -v "$PY" >/dev/null 2>&1; then echo "python3 not found" >&2; exit 1; fi
if [ -e .venv/bin/python ] && ! .venv/bin/python -c 'import sys' >/dev/null 2>&1; then
  echo "stale .venv (wrong arch or paths); recreating" >&2
  rm -rf .venv
fi
USE_UV=0
UV_BIN="${UV_BIN:-$(command -v uv 2>/dev/null || true)}"
[ -n "$UV_BIN" ] || { [ -x "$HOME/.local/bin/uv" ] && UV_BIN="$HOME/.local/bin/uv"; }
if [ -n "$UV_BIN" ]; then
  USE_UV=1
  [ -x .venv/bin/python ] || "$UV_BIN" venv --python "$PY" .venv
else
  [ -x .venv/bin/python ] || "$PY" -m venv .venv
fi
pip_install() {
  if [ "$USE_UV" = "1" ]; then
    "$UV_BIN" pip install --python .venv/bin/python -q "$@"
  else
    .venv/bin/python -m pip install -q "$@"
  fi
}
pip_install "openai>=1.0" "pydantic>=2.0" "fastapi>=0.110" "uvicorn[standard]>=0.27" \
  "httpx>=0.27" "typer>=0.12"
MODE_PRE="${1:-all}"
if [ "$MODE_PRE" = "all" ] || [ "$MODE_PRE" = "qq" ]; then
  pip_install "qq-botpy>=1.0" "nonebot2>=2.3" "nonebot-adapter-onebot>=2.4"
fi

export PYTHONPATH="$ROOT/src"
if [ -n "${NEWHUMAN_DATA_ROOT:-}" ] && [ "$NEWHUMAN_DATA_ROOT" != "$ROOT/data" ]; then
  echo "ignoring inherited NEWHUMAN_DATA_ROOT=$NEWHUMAN_DATA_ROOT" >&2
fi
export NEWHUMAN_DATA_ROOT="$ROOT/data"
mkdir -p "$NEWHUMAN_DATA_ROOT"
chmod 700 "$NEWHUMAN_DATA_ROOT" 2>/dev/null || true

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
