# Run DocMind locally

The Windows CPU setup uses Python 3.11 x64, Node.js 24 and npm 11.
Internet access is needed to install packages and fetch model files. Once
the files are local, the question-answering path runs offline.

## 1. Install the backend

Clone the project and create a new environment from the repository root.
These commands use PowerShell. If you extracted the source archive, open its top-level folder and start at `cd backend`.

```powershell
git clone https://github.com/youcefamar/docMind.git
cd docMind
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --only-binary=:all: --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu "llama-cpp-python==0.3.34"
python -m pip install ".[dev]"
python -m pip check
```

If the Windows launcher cannot find Python, use the full path to your
Python 3.11 executable in place of `py -3.11`. If activation is disabled, use
`.\.venv\Scripts\python.exe` in place of `python` for the backend commands.

On Linux or macOS, create the environment with `python3.11 -m venv .venv`
and activate it with `source .venv/bin/activate`. The CPU wheel command
requires a compatible wheel. If none is available, install a C++ toolchain
and CMake before installing the project from [pyproject.toml](../backend/pyproject.toml).

The project install includes python-docx, python-pptx and openpyxl. To verify
actual Office extraction, run this from the activated backend environment.

```sh
python -m pytest tests/test_embedder.py -k office -q
```

## 2. Provision the models

For keyword search and previews only, skip this section. Set
`DOCMIND_GENERATION_ENABLED=false`, leave the embedding and reranker paths
empty and continue with account setup and startup. After uploading documents
open [Search](http://localhost:3000/search). To add semantic and hybrid search
later, provision embeddings, restart and retry indexing in **Sources**.

Download the embedding model once. From `backend/`, the following command
places the selected revision in the ignored data directory.

```powershell
python -c "from huggingface_hub import snapshot_download; snapshot_download('Qwen/Qwen3-Embedding-0.6B', revision='97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3', local_dir='../data/models/Qwen3-Embedding-0.6B', allow_patterns=['*.json','*.txt','*.safetensors','*.jinja','*.model'], ignore_patterns=['onnx/*','openvino/*'])"
$env:DOCMIND_EMBEDDING_MODEL_PATH = (Resolve-Path ../data/models/Qwen3-Embedding-0.6B).Path
```

For an existing download, point `DOCMIND_EMBEDDING_MODEL_PATH` at its absolute
directory containing `modules.json`, `model.safetensors` and the tokenizer.
PowerShell environment variables last for the session. For future starts,
set the same path in the root `.env` using [the template](../.env.example).
Use absolute paths for `DOCMIND_DATA_DIR` and `DOCMIND_SOURCE_DIR` when
overriding storage. A BGE reranker is optional.

Set `DOCMIND_LLM_MODEL_PATH` to an existing Qwen3-4B GGUF file, or start
the API and use the model registry in the next step.

## 3. Start the API and check readiness

```sh
python -m scripts.account owner --admin
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Create the owner once. Repeating the command resets the password and revokes existing sessions. For API access see [authentication](api.md). If you need the GGUF, open [Swagger](http://127.0.0.1:8000/docs). Call
`POST /api/models/download` with `{"model_id":"qwen3-4b-q4"}`. Poll
`GET /api/models/qwen3-4b-q4` and submit the same body to
`POST /api/models/select` once the download completes.

Inspect `GET /api/runtime/status` in Swagger after authorizing.

| Field | Expected behavior |
| --- | --- |
| `embedding_ready` | True when the local embedding model loaded. If false, check the path and restart before indexing. |
| `llm_ready` | True for local Qwen generation. A missing GGUF can trigger extractive fallback. |
| `quality_ready` | True once both indexes are ready. An empty catalog can leave this false. |

Upload a sample in Swagger using `POST /api/upload`. Wait for `indexed`
in `GET /api/docs`. Reindex any partially indexed documents after fixing
model paths. Ask a question using `POST /api/ask` with a JSON body, then
check the returned passage and page. A Fast search with zero matches returns
the standard refusal. PostgreSQL is unnecessary for this workflow.

For folder ingestion, put documents under `DOCMIND_SOURCE_DIR`, call
`POST /api/sources/sync` and poll `GET /api/sources/status`. Sync tracks
content hashes and removes previously synchronized documents that disappear
from the folder. Keep experimental corpora in separate source and data directories.

## 4. Start the frontend

From the repository root in a second terminal, install the locked versions
and start Next.js.

```sh
cd frontend
npm ci
npm run dev
```

Open the [workspace](http://localhost:3000) or [chat](http://localhost:3000/chat).
Use `npm ls --depth=0` to check installed versions and `npm run build` to
verify a production build.

## Deployment

See [local accounts and Docker](deployment.md) and the [sample walkthrough](demo.md).
