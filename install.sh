#!/usr/bin/env bash
# NewHuman one-click installer.
# Clones from GitHub, installs uv + deps into an isolated venv, writes .env,
# and optionally registers systemd units. Never touches other services.
#
#   curl -fsSL https://raw.githubusercontent.com/yingo-server/NewHuman/main/install.sh | bash
#
set -euo pipefail

REPO_URL="${NEWHUMAN_REPO:-https://github.com/yingo-server/NewHuman.git}"
INSTALL_DIR="${NEWHUMAN_DIR:-/root/NewHuman}"
PORT="${NEWHUMAN_PORT:-3005}"
WITH_SYSTEMD="${NEWHUMAN_SYSTEMD:-1}"
WITH_WEB="${NEWHUMAN_WEB:-1}"
WITH_QQ="${NEWHUMAN_QQ:-1}"
BRANCH="${NEWHUMAN_BRANCH:-main}"

say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run as root"
command -v git >/dev/null 2>&1 || die "git is required"
if [ "$WITH_WEB" = "1" ] && [ "${NEWHUMAN_BUILD_WEB:-0}" != "1" ]; then
  command -v curl   >/dev/null 2>&1 || die "curl is required to fetch the web bundle"
  command -v python3 >/dev/null 2>&1 || die "python3 is required to unpack the web bundle"
fi

say "NewHuman installer"
say "dir=$INSTALL_DIR  port=$PORT  branch=$BRANCH"

# ---- 1. source -------------------------------------------------------------
if [ -d "$INSTALL_DIR/.git" ]; then
  say "existing checkout found, updating"
  git -C "$INSTALL_DIR" fetch --depth 1 origin "$BRANCH"
  git -C "$INSTALL_DIR" reset --hard "origin/$BRANCH"
else
  if [ -e "$INSTALL_DIR" ] && [ -n "$(ls -A "$INSTALL_DIR" 2>/dev/null || true)" ]; then
    die "$INSTALL_DIR exists and is not a git checkout; move it away first"
  fi
  say "cloning $REPO_URL"
  git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$INSTALL_DIR"
fi
cd "$INSTALL_DIR"

# ---- 2. uv -----------------------------------------------------------------
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  say "installing uv"
  curl -fsSL https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
command -v uv >/dev/null 2>&1 || die "uv install failed"
say "uv $(uv --version)"

# ---- 3. venv + deps --------------------------------------------------------
PY_BIN="$(command -v python3 || true)"
[ -n "$PY_BIN" ] || die "python3 not found"
say "using $("$PY_BIN" --version)"

rm -rf .venv
uv venv --python "$PY_BIN" .venv

EXTRAS=""
[ "$WITH_QQ" = "1" ] && EXTRAS="${EXTRAS}qq,"
EXTRAS="${EXTRAS%,}"

if [ -n "$EXTRAS" ]; then
  say "installing deps with extras: $EXTRAS"
  uv pip install --python .venv/bin/python -e ".[$EXTRAS]"
else
  say "installing core deps"
  uv pip install --python .venv/bin/python -e .
fi

# ---- 4. env ----------------------------------------------------------------
if [ ! -f .env ]; then
  say "creating .env"
  cp .env.example .env
  chmod 600 .env
  warn "edit .env, or use the WebUI at http://127.0.0.1:$PORT"
else
  say "keeping existing .env"
  chmod 600 .env || true
fi

# ---- 4b. web bundle (prebuilt by CI; nothing is compiled here) ------------
if [ "$WITH_WEB" = "1" ]; then
  if [ "${NEWHUMAN_BUILD_WEB:-0}" = "1" ]; then
    say "building web bundle locally (NEWHUMAN_BUILD_WEB=1)"
    command -v npm >/dev/null 2>&1 || die "npm not found; unset NEWHUMAN_BUILD_WEB to fetch the prebuilt bundle"
    (cd web-src && npm ci && npm run check)
  else
    say "fetching prebuilt web bundle"
    bash web-src/fetch-dist.sh "$BRANCH" \
      || die "could not fetch the prebuilt bundle; retry, or set NEWHUMAN_BUILD_WEB=1 with Node 22+"
  fi
fi

# ---- 5. NewHuman command ---------------------------------------------------
say "installing NewHuman command"
chmod +x "$INSTALL_DIR/bin/NewHuman"
if [ -w /usr/local/bin ]; then
  ln -sf "$INSTALL_DIR/bin/NewHuman" /usr/local/bin/NewHuman
  say "/usr/local/bin/NewHuman -> $INSTALL_DIR/bin/NewHuman"
else
  warn "cannot write /usr/local/bin; use $INSTALL_DIR/bin/NewHuman"
fi

# ---- 6. systemd ------------------------------------------------------------
if [ "$WITH_SYSTEMD" = "1" ] && command -v systemctl >/dev/null 2>&1; then
  say "writing systemd units (port $PORT)"

  cat >/etc/systemd/system/newhuman-web.service <<EOF
[Unit]
Description=NewHuman Admin Console
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$INSTALL_DIR/.env
ExecStart=$INSTALL_DIR/.venv/bin/python -m uvicorn newhuman.web_server:app --host 0.0.0.0 --port $PORT
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

  if [ "$WITH_QQ" = "1" ]; then
    cat >/etc/systemd/system/newhuman-qq.service <<EOF
[Unit]
Description=NewHuman QQ Official Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$INSTALL_DIR/.env
ExecStart=$INSTALL_DIR/.venv/bin/python -m newhuman.runner_official
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF
  fi

  systemctl daemon-reload
  systemctl enable --now newhuman-web.service >/dev/null 2>&1 || true
  [ "$WITH_QQ" = "1" ] && systemctl enable --now newhuman-qq.service >/dev/null 2>&1 || true
  say "systemd units installed"
else
  warn "systemd skipped"
fi

# ---- 7. done ---------------------------------------------------------------
say "install complete"
echo
echo "  console : NewHuman"
echo "  logs    : $INSTALL_DIR/.venv/bin/python -m newhuman.cli logs"
echo "  web     : http://0.0.0.0:$PORT"
echo
echo "  config is done inside the console; no file editing needed."
