#!/usr/bin/env bash
# Full local/CI gate: Python syntax, tests, frontend typecheck/build and bundle integrity.
# Missing pytest or node_modules fails by default; set ALLOW_SKIP=1 to downgrade
# those to warnings (e.g. on a machine that intentionally cannot run them).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-python3}"
ALLOW_SKIP="${ALLOW_SKIP:-0}"
skip_or_fail() {
  if [ "$ALLOW_SKIP" = "1" ]; then
    echo "WARNING: $1 (SKIPPED via ALLOW_SKIP=1)" >&2
  else
    echo "ERROR: $1 — set ALLOW_SKIP=1 only if you accept an unverified gate" >&2
    exit 1
  fi
}

"$PY" -m compileall -q src tests scripts

export PYTHONPATH="$ROOT/src"
"$PY" scripts/eval_modes.py >/dev/null
if "$PY" -m pytest --version >/dev/null 2>&1; then
  "$PY" -m pytest -q
else
  skip_or_fail "pytest unavailable"
fi

if command -v npm >/dev/null 2>&1 && [ -d web-src/node_modules ]; then
  (cd web-src && npm run check)
elif command -v npm >/dev/null 2>&1; then
  skip_or_fail "web-src/node_modules missing (run: cd web-src && npm install)"
else
  skip_or_fail "npm unavailable"
fi

for f in web-src/dist/index.html web-src/dist/app.js web-src/dist/styles.css; do
  test -f "$f" || { echo "missing $f" >&2; exit 1; }
done
if grep -qE '<script[^>]+src="https?://' web-src/dist/index.html; then
  echo "external script in output — refusing" >&2
  exit 1
fi
echo "ALL CHECKS PASSED"
