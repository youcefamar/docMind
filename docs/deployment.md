# Local accounts and Docker

DocMind runs on a trusted workstation. The web app talks to FastAPI through a
same-origin proxy. A new installation has no users or default password.

## Start with Docker Compose

Run from the repository root with Docker Compose v2. The initial build needs
network access for packages. It excludes local data, secrets and model weights.

```sh
docker compose up --build --wait
docker compose exec backend python -m scripts.account owner --admin
docker compose exec backend python -m scripts.account staff --categories General HR
```

Choose separate passwords of 12–256 characters at the prompts. Sign in at
[the local web app](http://127.0.0.1:3000/login). Only the web port is published,
on loopback. Set `DOCMIND_PORT` before starting Compose to change the port.
For a [native installation](setup.md), run the same Python commands from
`backend/` in the activated environment without the Compose prefix.

Admins manage documents, sources and models. Readers can chat and list documents
through the API within their assigned categories. Selecting all categories searches
only those grants. Everyone with a category grant can access all documents in that
category. Check existing category assignments before adding readers.

Repeat the account command with the desired grants to reset a password or change
permissions. To remove a user, run
`docker compose exec backend python -m scripts.account staff --remove`.
Both operations revoke that user's sessions. [API sessions](api.md) expire after
eight hours. The browser receives an HttpOnly cookie.

## Provision offline inference

The stack starts without weights. Uploads can remain partially indexed until
embeddings are available. Copy a complete local embedding model directory and a
compatible GGUF from the host. Adjust the source paths to your machine.

```sh
docker compose cp ./Qwen3-Embedding-0.6B backend:/weights/Qwen3-Embedding-0.6B
docker compose cp ./qwen3-4b-q4_k_m.gguf backend:/weights/qwen3-4b-q4_k_m.gguf
```

Set `HF_HUB_OFFLINE=1` in the shell environment and run
`docker compose up --force-recreate --wait`. Check model readiness in the
admin dashboard and reindex any incomplete documents. Offline mode disables
Hub access. For network isolation, also restrict outbound traffic on the host.

## Persistence and upgrades

Compose stores documents, source files, SQLite databases and indexes in the
`catalog` volume at `/storage`, and model files in `models` at `/weights`.
Keep the same Compose project name. Normal container recreation retains both
volumes. Removing volumes destroys the stored data.

Stop the stack before backing up both volumes. Verify restoration in a separate
project before upgrading. Existing native data directories and legacy database
volumes are never imported automatically. Native installations create a separate
`accounts.sqlite` in the configured data directory. Create accounts locally
even if you used the old browser login. Protect backups as confidential data.
See [security boundaries](../SECURITY.md) before considering shared access.
