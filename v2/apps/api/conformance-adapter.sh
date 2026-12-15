#!/usr/bin/env bash
# PRS conformance adapter for the v2 reference implementation.
# Usage: v2/spec/conformance/runner.py --adapter "v2/apps/api/conformance-adapter.sh"
set -euo pipefail
cd "$(dirname "$0")"
exec env PYTHONPATH=src "${PYTHON:-python3}" -m app.conformance_adapter "$@"
