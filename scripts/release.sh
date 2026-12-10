#!/usr/bin/env bash
# Standard release: check_all -> commit prompt via operator -> bundle push (local may be blocked).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
bash scripts/check_all.sh
VERSION=$(PYTHONPATH=src python3 -c 'from newhuman.version import __version__; print(__version__)')
echo "release candidate v$VERSION"
echo "commit and push are performed by the operator after reviewing scripts/check_all.sh output"
