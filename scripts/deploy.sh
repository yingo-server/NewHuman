#!/usr/bin/env bash
# Idempotent production deploy for the NewHuman host.
# Pulls main, refreshes the web bundle, restarts both services, verifies.
set -euo pipefail
REMOTE="${REMOTE:-server.344977.xyz:222}"
USER="${SSH_USER:-root}"
PASS="${SSH_PASS:-}"
if [ -z "$PASS" ]; then
  echo "SSH_PASS is required" >&2
  exit 2
fi
export SSHPASS="$PASS"
sshpass -e ssh -p "${REMOTE##*:}" "$USER@${REMOTE%:*}" '
set -euo pipefail
cd /root/NewHuman
TS=$(date +%Y%m%d-%H%M%S)
mkdir -p /root/backups
tar czf "/root/backups/newhuman-data-$TS.tar.gz" -C /root/NewHuman data
git fetch origin main
git reset --hard origin/main
bash web-src/fetch-dist.sh main
systemctl restart newhuman-web newhuman-qq
sleep 8
systemctl is-active newhuman-web newhuman-qq
curl -fsS http://127.0.0.1:3005/api/version
echo
.venv/bin/python -c "from newhuman.version import HELP_HEADER; print(HELP_HEADER[0])"
if .venv/bin/python -m pytest --version >/dev/null 2>&1; then
  .venv/bin/python -m pytest -q
else
  echo "NOTE: pytest not installed in the remote venv; skipping post-deploy pytest (CI gates tests)" >&2
fi
'
