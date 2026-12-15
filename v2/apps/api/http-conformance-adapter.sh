#!/usr/bin/env bash
# Black-box HTTP conformance adapter for the v2 reference implementation.
# Usage: v2/spec/conformance/runner.py --adapter "v2/apps/api/http-conformance-adapter.sh"
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=src
export NEWHUMAN_ADMIN_PASSWORD="${NEWHUMAN_ADMIN_PASSWORD:-conformance-pass}"
export NEWHUMAN_SECRET_KEY="${NEWHUMAN_SECRET_KEY:-conformance-secret}"
export NEWHUMAN_FERNET_KEY="${NEWHUMAN_FERNET_KEY:-MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=}"
exec "${PYTHON:-python3}" -m app.http_conformance_adapter "$@"
