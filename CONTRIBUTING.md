# Contributing to DocMind

Use the [local setup guide](docs/setup.md) and read the
[architecture overview](docs/architecture.md) before changing the retrieval
pipeline. Use synthetic samples in an isolated catalog. Keep private
documents, model weights, credentials and local databases out of Git.

## Verify a change

From `backend/` with the development environment active, run the affected
tests first, then the complete checks.

```sh
python -m ruff check .
python -m pytest tests/ -q
```

From `frontend/` run `npm ci` and `npm run build` for client changes.
The [CI workflow](.github/workflows/ci.yml) also checks a disposable
Docker Compose stack without downloading models. It verifies sample uploads,
search, page previews, persistence across recreation and reader access.

For ranking changes, use the [development split](evaluation/v2/README.md)
for iteration. Record model versions, chunking and metrics. Preserve published
runs and use new held-out cases for new generalization claims.

## Share the result

Describe the behavior change, tests and any migration risk in the
[pull request template](.github/pull_request_template.md). Include a small
reproduction for bugs and update the public API or setup guide when needed.
For sensitive issues, follow the [security policy](SECURITY.md).
