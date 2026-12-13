#!/usr/bin/env bash
# Fetch the prebuilt WebUI bundle produced by CI. No Node.js, no compiler,
# nothing is built on the target machine.
#
#   web-src/fetch-dist.sh [ref]
#
# ref defaults to main. Output: web-src/dist/
set -euo pipefail

REF="${1:-main}"
REPO="${NEWHUMAN_REPO_SLUG:-yingo-server/NewHuman}"
HERE="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="$HERE/dist"

die() { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }
say() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }

command -v curl >/dev/null 2>&1 || die "curl is required"
PY_BIN="$(command -v python3 || true)"
[ -n "$PY_BIN" ] || die "python3 is required to unpack the bundle"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

say "downloading web bundle for $REPO@$REF"
if [ "$REF" != "main" ]; then
  printf '\033[1;33m!!\033[0m The prebuilt bundle is only published for main; a non-main ref will still install the main build.\n' >&2
fi
curl -fsSL --retry 3 \
  "https://github.com/$REPO/releases/download/web-latest/newhuman-web.zip" \
  -o "$WORK/web.zip" \
  || die "no prebuilt bundle found; push to main and let CI build it"

say "extracting to $OUT"
rm -rf "$OUT"
mkdir -p "$OUT"
"$PY_BIN" - "$WORK/web.zip" "$WORK/x" <<'PYEOF'
import sys, zipfile, pathlib
src, dst = sys.argv[1], sys.argv[2]
pathlib.Path(dst).mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(src) as z:
    for name in z.namelist():
        if name.endswith("/") or ".." in name or name.startswith("/"):
            continue
        z.extract(name, dst)
PYEOF
if [ -d "$WORK/x/dist" ]; then
  cp -a "$WORK/x/dist/." "$OUT/"
else
  cp -a "$WORK/x/." "$OUT/"
fi

for f in index.html app.js styles.css; do
  [ -s "$OUT/$f" ] || die "bundle incomplete: missing $f"
done

say "web bundle ready: $OUT"
ls -l "$OUT"
