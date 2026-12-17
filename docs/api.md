# Local API reference

Start with the [setup guide](setup.md). Paths below are relative to `http://127.0.0.1:8000`. The running API exposes [interactive documentation](http://127.0.0.1:8000/docs). Use a trusted local machine. Create a [local account](deployment.md). Send a JSON object with username and password to
`POST /api/session`. Pass the returned access_token as `Authorization: Bearer <token>`
on subsequent requests. Swagger accepts the token via Authorize. Inspect the account
with `GET /api/session` and revoke it with `DELETE /api/session`. Only health and
API documentation are public alongside login and the service root. Readers may
query, list authorized documents and read filtered configuration and runtime status.
All document writes, model operations and folder sync require an administrator.
Uploads accept at most 16 files per request and a combined file budget of
`DOCMIND_MAX_FILE_SIZE_MB` plus 64 KiB of multipart overhead. Split larger batches.
A failed file does not roll back earlier files in the same batch.

## Passage search and previews

Send a bearer token with each request. `POST /api/search` accepts the following body.

```json
{"query":"MN-047","mode":"keyword","category":"Operations","limit":5}
```

Only `query` is required (1–512 characters). Omit `category` to search every
category granted to the account. The default limit is 5, with a maximum of 20.
Results contain the document and chunk IDs, filename, category, location,
zero-based chunk index, excerpt and document counts. The response includes
`mode` and server-side `elapsed_ms`. Empty results return an empty array.

- **keyword** (default) scans extracted SQLite chunks. Matching ignores case
  and retains punctuation in identifiers. Exact substrings in text rank first,
  then matches in filenames, then passages containing all whitespace-separated
  terms across text and filename. This scan is linear in the authorized corpus.
- **semantic** uses the local query embedder and FAISS.
- **hybrid** uses the Quality pipeline with FAISS, BM25, reciprocal rank fusion
  and the configured optional reranker. Both vector modes can return approximate
  matches. They return 503 when a required index or model is unavailable.

No search mode calls generation. To keep a provisioned GGUF out of memory,
set `DOCMIND_GENERATION_ENABLED=false` and restart the backend or recreate
the Compose services. For keyword-only startup leave the embedding and
reranker paths unset and omit their weights.

Use `GET /api/doc/{id}/preview?index=0` to read one extracted passage.
`?page=2` jumps to the first extracted passage on page, slide or worksheet
two and takes precedence over index. A location without extracted text returns
404. Word documents are presented as continuous extracted text. The preview
does not reproduce Office formatting. `GET /api/doc/{id}/download` returns
the original as an attachment. Unauthorized IDs return 404 for both endpoints.
The web PDF viewer downloads the original into browser memory on demand.

For an optional question, send `question` and a search result's `chunk_id` as
`evidence_chunk_id` to `POST /api/ask`. The server rechecks access, loads the
current passage from SQLite and ignores conversation history. The only source
is `[S1]`. Its similarity is null and there is no retrieval confidence estimate.
This path returns 503 without a local generation model.

## 1. Ask Question
`POST /api/ask`
```json
{
  "question": "How many days of annual leave do full-time employees receive?",
  "category": "All",
  "chat_history": [
    { "sender": "user", "content": "Hi DocMind" },
    { "sender": "bot", "content": "Hello! How can I assist you today?" }
  ]
}
```

`retrieval_profile` can be `fast` (dense FAISS) or `quality` (dense + BM25 +
RRF and optional local BGE reranking). The response includes `sources` and
validated `citations` such as `[S1]`. If evidence is missing, the local runtime
returns `I don't know based on the provided documents.`

Fast cosine scores and Quality RRF scores use different numeric scales. Keep
their refusal and confidence gates separate through `DOCMIND_MIN_SOURCE_SCORE`,
`DOCMIND_FAST_MEDIUM_SCORE`, `DOCMIND_FAST_HIGH_SCORE`,
`DOCMIND_QUALITY_MIN_SOURCE_SCORE`, `DOCMIND_QUALITY_MEDIUM_SCORE`, and
`DOCMIND_QUALITY_HIGH_SCORE`. The defaults in `.env.example` are calibrated for
the current local profiles; adjust the Quality values if you install a reranker
whose score scale differs. Grouped model citations such as `[S1, S2]` are
normalized into separate validated citations before the response is returned.

Set `DOCMIND_LLM_MODEL_PATH` to a cached Qwen3-4B instruct GGUF file. No hosted
LLM or API key is required. Without weights, development uses a deterministic
extractive fallback; do not use that fallback for measured quality claims.

The backend logs each question's retrieval profile, source count, citation
count, model backend, and stage latency in the terminal. Set
`DOCMIND_LOG_QUERIES=true` only when you also want the question text printed.
Qwen `<think>...</think>` blocks are removed by the backend before a response
is returned to the API or rendered in the frontend.

## 2. Upload Document
`POST /api/upload` (Form Data)
- `files`: File list (`.pdf`, `.docx`, `.pptx`, `.xlsx`, `.xls`, `.txt`, `.md`)
- `category`: A category returned by `GET /api/config/`

An admin can submit up to 16 files per request. The combined file data must fit
within `DOCMIND_MAX_FILE_SIZE_MB` (default 50 MiB). Oversized requests return
413. Multipart framing has a separate 64 KiB allowance. Valid files are processed
individually, so an extraction error can leave earlier files in the catalog.

The response includes `status`. When the local embedding model is ready, upload
returns after extraction with `processing` while a background worker embeds and
updates FAISS/BM25; the Knowledge Base status changes to `indexed` when complete.
Replacements and deletions use a safe full-corpus rebuild in the same worker.

Check each document in the catalog for failures before querying it.

## 3. List Catalog
`GET /api/docs`

Document statuses may be `processing` while the local background index worker
embeds a new upload. `GET /api/runtime/status` includes `indexing_queue` for admins with
the active document, pending count, and last worker error.

## 4. Delete Document
`DELETE /api/doc/{doc_id}`

## 5. Re-index Document
`POST /api/doc/{doc_id}/reindex`

## 6. Public runtime configuration

`GET /api/config/` returns the configured categories, supported extensions,
upload limit, and retrieval defaults used by the frontend. Change these values
through `.env`; do not edit frontend arrays or route code.

## 7. Local model management

`GET /api/models/` lists the registered Hugging Face GGUF models and their
download status. Start a download with `POST /api/models/download`:

```json
{"model_id": "qwen3-4b-q4"}
```

Poll `GET /api/models/qwen3-4b-q4` until `download_status` is `completed`, then
select it with `POST /api/models/select`:

```json
{"model_id": "qwen3-4b-q4"}
```

Downloads are stored locally and use a temporary file until complete. The
server must have internet access only during this setup step; inference remains
local and offline afterwards.

## 8. Managed knowledge folder

`POST /api/sources/sync` queues a scan and returns `202`; poll
`GET /api/sources/status` for counts (`discovered`, `indexed`, `unchanged`,
`removed`, `failed`, and `queued`) plus per-file failure diagnostics. The scan
finishes after local extraction; documents can remain `processing` while the
single index worker embeds them. New files are queued for incremental indexing.
If a scan contains a replacement or removal, it queues one safe full-catalog
rebuild for the entire scan, never one rebuild per file. Files are copied into
the local data store and tracked by a source-root-bound hash manifest; a legacy
or different-root manifest is ignored rather than deleting documents. A
first-level folder matching a configured category (for example
`knowledge/HR/handbook.pdf`) is assigned that category; other files use
`DOCMIND_DEFAULT_CATEGORY`.

### Make the managed folder the source of truth

For a one-time migration from an old mixed catalog, stop the backend first and
run a dry run:

```powershell
cd backend
.venv\Scripts\python.exe scripts\retain_knowledge_folder.py
```

The script requires a version-2 `sync_manifest.json`, reports the documents it
would remove, and makes no changes without `--confirm`. Review the list before proceeding. The next command deletes documents outside the manifest.

```powershell
.venv\Scripts\python.exe scripts\retain_knowledge_folder.py --confirm
```

It copies the SQLite catalog, originals, manifest, and index files to a
timestamped `data/backups/knowledge-catalog-migration-*` directory before
removing untracked records. Restart the backend and run one folder sync to
create the clean index from the retained documents.

## Browser session and proxy

The Chat screen saves the current conversation, selected category, and retrieval
profile in versioned browser session storage on that same machine. Moving between
Chat and Knowledge Base—or refreshing the page—restores the conversation
without sending it anywhere. **Clear Chat** removes the previous stored
conversation. Before a question is sent, the frontend limits saved history to
the newest messages and a character budget; the backend applies its own
`DOCMIND_CHAT_HISTORY_MAX_TURNS` and `DOCMIND_CHAT_HISTORY_MAX_CHARACTERS`
limits too. This protects the local GGUF context window even when a long chat
is restored from the browser.

Chat requests use a frontend proxy at `/api/backend/ask`. It returns structured
JSON if FastAPI is unavailable, and the UI retries one temporary `503` response
to tolerate a short backend reload window without showing a raw `Internal
Server Error` page.

For isolated benchmark commands, see [CPU profiling](cpu-profiling.md).
