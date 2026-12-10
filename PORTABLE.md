# Portable deployment

Target: another Linux host with the **same CPU architecture**, Python 3.10+.

## Copy

Copy the whole project folder, but you may omit `.venv/` and `node_modules/`.
Keep:

```
data/                       history, providers.json, bots.json, bot secret files
web-src/dist/               prebuilt UI (from CI)
pyproject.toml
src/
scripts/run_portable.sh
```

The web UI is prebuilt; the target does not need Node.

## Run

```bash
bash scripts/run_portable.sh all
# or: bash scripts/run_portable.sh web
# or: bash scripts/run_portable.sh qq
```

The script recreates `.venv` on the target, sets `PYTHONPATH=src`, and uses
`data/` relative to the project folder. No absolute path from the old host is
referenced.

## Explicit configuration

- Providers live in `data/providers.json` (0600). The old `OPENAI_*` values are
  migrated into this file once, then runtime reads only the file.
- Bot App IDs and secrets live in `data/bots.json` + the per-bot secret file
  under `data/bots/`. Environment variables are not consulted after migration.
- `NEWHUMAN_EDIT_PASSWORD` is still process configuration, not bot/provider
  configuration. Set it in the target service environment.

## Notes

- QQ official and OneBot v11 both enter through `runtime/gateway.py`.
- Media is normalized in `runtime/media.py`; QQ rich-media outbound (`msg_type=7`
  + file_info) is a reserved seam and is not enabled yet.
