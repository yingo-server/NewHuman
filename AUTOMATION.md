# Automation

## Local gate

```bash
cd /var/minis/workspace/NewHuman
bash scripts/check_all.sh
```

Runs Python compile, pytest, frontend typecheck/build, and bundle integrity checks.

## CI

`.github/workflows/ci.yml` runs:

- `python`: compileall, pytest, CLI version/config/providers smoke tests
- `web`: npm install, typecheck, build, self-contained bundle check
- `portable`: bash syntax checks and Python version gate

Existing specialized workflows remain:

- `web.yml`: rolling `web-latest` release bundle
- `tests.yml`: pytest on every push/PR
- `build-pdf.yml`: builds `start.pdf` and attaches it to the `preprint` release

## Deploy

```bash
SSH_PASS='...' bash scripts/deploy.sh
```

The deploy script:

1. backs up `data/` on the server,
2. fetches and resets to `origin/main`,
3. refreshes `web-src/dist` from the `web-latest` release,
4. restarts `newhuman-web` and `newhuman-qq`,
5. verifies active units, `/api/version`, `/help` version, and pytest.

## Release helper

```bash
bash scripts/release.sh
```

Runs the full local gate and prints the release candidate version. Actual commit
and push remain explicit operator actions so automation never hides a failed gate.
