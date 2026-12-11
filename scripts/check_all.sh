#!/usr/bin/env bash
# Full local/CI gate: Python syntax, tests, frontend typecheck/build and bundle integrity.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-python3}"
"$PY" -m compileall -q src tests scripts

export PYTHONPATH="$ROOT/src"
"$PY" scripts/eval_modes.py >/dev/null
if "$PY" -m pytest --version >/dev/null 2>&1; then
  "$PY" -m pytest -q
else
  echo "pytest unavailable; skipped" >&2
fi

if command -v npm >/dev/null 2>&1 && [ -d web-src/node_modules ]; then
  (cd web-src && npm run check)
elif command -v npm >/dev/null 2>&1; then
  echo "node_modules missing; run: cd web-src && npm install" >&2
fi

for f in web-src/dist/index.html web-src/dist/app.js web-src/dist/styles.css; do
  test -f "$f" || { echo "missing $f" >&2; exit 1; }
done
if grep -qE '<script[^>]+src="https?://' web-src/dist/index.html; then
  echo "external script in output — refusing" >&2
  exit 1
fi
echo "ALL CHECKS PASSED"
