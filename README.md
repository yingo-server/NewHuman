# NewHuman

Group-scoped episodic persona runtime with an independent publication gate for Chinese IM group chats.

- Theory: `start.md`
- Project plan: `PLAN.md`
- Dependency strategy: `DEPS.md`

## Development

This repository is managed by [uv](https://docs.astral.sh/uv/).

Local rules:

- Keep the repository text-only: code, docs, config, tests and small resources.
- Do not commit dependencies, virtual environments, build outputs, PDFs or caches.
- Tests and PDF generation run only in GitHub Actions.

Run tests locally only if you intentionally install dependencies:

```bash
uv sync --extra dev
PYTHONPATH=src uv run pytest -q
```

The normal path is to push and let CI run:

```bash
git push
```
