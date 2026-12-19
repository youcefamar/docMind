# Changelog

## Unreleased

DocMind can now search and preview local documents before any model is installed.
[Follow the demo](docs/demo.md) or [start a local instance](docs/deployment.md).

### Added

- Search extracted text and filenames by keyword, search by meaning with local
  embeddings, or combine FAISS and BM25 with reciprocal rank fusion.
- Inspect a passage, jump to a PDF page, read extracted Office text or download
  the original. Ask a question about one passage with local Qwen3-4B.
- Sign in with local accounts. Readers can access assigned categories. Admins
  manage documents, indexing, folder sync and model selection.
- Run the [multilingual evaluation](docs/evaluation.md) and regenerate its
  comparison charts from the saved results. Inspect [CPU measurements](docs/cpu-updates.md)
  for search, generation and experimental embedding reuse.

### Changed

- Chat labels retrieved passages by source number. The shared-words badge
  indicates lexical overlap only. Search scores are no longer displayed as
  match percentages.

- **Breaking for API clients.** Protected endpoints require a bearer token
  from `POST /api/session`. The browser uses the same API through an HttpOnly
  cookie. Previous browser credentials do not create local accounts.
- SQLite stores the catalog and accounts. Compose publishes the web app on
  loopback and persists data and models in separate named volumes.
- Uploads accept up to 16 files with a combined default budget of 50 MiB.
  Oversized and incomplete requests fail before document processing.

### Upgrade and limitations

Back up existing data before upgrading. Follow the [account and storage guide](docs/deployment.md)
to create an admin and provision weights. Compose does not automatically import
legacy stores or a native data directory. Keep originals for reingestion.

The supported demo runs on a trusted workstation. It covers digitally readable
files. Office previews show extracted text. Image-only scans require separate
OCR. Search hits can be irrelevant and citations still need review.
Embedding reuse remains an isolated experiment.

## 1.0.0 — 2026-07-25

The initial prototype included PDF ingestion, retrieval with MiniLM and
ChromaDB, Groq-backed chat and a Next.js interface with NextAuth.
