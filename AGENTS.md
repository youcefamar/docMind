# DocMind contributor guide for coding agents

DocMind is an offline document search and question-answering application.
Keep inference local and preserve the provenance of every cited passage.

## Before making changes

1. Check `git status` and inspect the repository root. Preserve unrelated work.
2. Read the relevant sections of the [README](README.md) and
   [architecture guide](docs/architecture.md). Consult `AGENTS.local.md` if
   present for local working preferences.
3. Locate the implementation and its tests with targeted searches. Resolve
   discrepancies between documentation, configuration and observed behavior.
   Avoid dumping notebooks, datasets, generated indexes or sensitive content.
4. For larger changes, outline the affected components, risks, migration
   requirements and verification steps before editing.

## Runtime boundaries

- Keep extraction, indexing, retrieval, generation, storage and HTTP contracts
  separate. Reuse services in `backend/services/` and Pydantic contracts in
  `backend/models/contracts.py`. Keep deployment options in `services/settings.py`
  and document new variables in `.env.example`. Never edit real secrets or `.env`.
- Preserve document and chunk identities, page, slide and sheet locations,
  explicit extraction errors and atomic file replacement. SQLite owns metadata.
  Keep FAISS, its mapping and BM25 consistent after updates and recovery.
- Preserve the evaluated defaults unless a change is explicitly scoped.
  Chunks use 600 characters with 100 overlap. Qwen3-Embedding-0.6B supplies
  1,024-dimensional vectors. Fast uses dense top five. Quality combines 30
  candidates per retriever with reciprocal rank fusion and optional BGE
  reranking, then returns five passages.
- Qwen3-4B GGUF receives retrieved evidence only. Validate citation labels
  against real sources. Preserve same-language answers and the refusal
  “I don't know based on the provided documents.” when evidence is insufficient.
- Keep service functions focused. Use postponed annotations, structured
  `docmind.*` logging and timezone-aware UTC timestamps. Avoid logging document
  contents and query text. Justify new dependencies against existing tools.

## Evaluation and data

Use DEV for tuning. Keep held-out TEST cases separate. Version new experiments
when changing models, prompts, chunking or ranking. Preserve manifests, seeds,
metrics, configurations and original results. Production code must not import
notebooks or generated research output.

Use synthetic documents and isolated data and source directories for smoke
tests. Protect active indexes during [CPU profiling](docs/cpu-profiling.md).
Only rebuild when explicitly requested and prefer isolated indexes. Never
track local documents, credentials, weights, embeddings, SQLite files or caches.

## Verification and delivery

Reproduce bugs first and add a regression test. Match tests to the affected
layer, including malformed input, metadata round trips, retrieval fixtures,
citation and refusal behavior, API contracts or environment overrides.
Run targeted tests first, then the full backend checks from `backend/` with
the project virtual environment activated.

```sh
python -m ruff check .
python -m pytest tests/ -q
```

For frontend changes, run `npm run build` from `frontend/`. Update public
documentation for changed contracts. Review staged and unstaged diffs for
unintended files. Report failed or skipped checks and any remaining risks.
Do not commit, merge, push or rewrite history without explicit authorization.
