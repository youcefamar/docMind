# How DocMind answers a question

A FastAPI service builds a local document catalog and two search indexes.
The Next.js client displays the answer alongside the passages a reader can
check. Each passage retains its document, chunk and source location.

```mermaid
flowchart TB
    subgraph ingest[Document ingestion]
      U[Upload or folder sync] --> I[Validate and extract]
      I --> O[Local originals]
      I --> S[(SQLite catalog)]
      S --> W[Background worker]
      W --> E[Qwen3 embeddings] --> D[FAISS]
      W --> B[BM25]
    end
    subgraph answer[Question answering]
      Q[Next.js chat] --> P[FastAPI /api/ask]
      P --> F[Fast]
      P --> H[Quality]
      H --> R[Rank fusion and optional reranking]
      R --> C[Top five passages]
      F --> C
      C --> L[Local Qwen3-4B]
      C --> V[Validate citation labels]
      L --> V
      V --> A[Answer and source excerpts]
    end
    D --> F
    D --> H
    B --> H
    S -. location and text .-> C
```

## From a file to searchable passages

1. [Ingestion](../backend/services/ingestion.py) validates the upload and checks
   its SHA-256 digest. Repeating the same filename and content is idempotent.
   The upload route rejects changed content under an existing filename.
   Folder sync can replace that content while preserving the document ID.
2. [Extraction](../backend/services/embedder.py) handles PDF pages, Word
   documents, slides, spreadsheets and plain text. The default chunk size is
   600 characters with 100 characters of overlap. Each chunk points back to
   its source block. Extraction failures appear in the catalog.
3. The [metadata store](../backend/services/metadata_store.py) records documents,
   jobs, blocks and chunks in SQLite. Originals live under
   `data/documents/<document-id>/`. Reindexing reads the saved original.
4. The [worker](../backend/services/indexing_queue.py) queues embedding and
   indexing after extraction. A consistent FAISS mapping allows incremental
   additions. Replacements, deletions and stale mappings can require a full
   rebuild. Inspect document errors at `GET /api/docs` and worker state at
   `GET /api/runtime/status`.

The [SQLite schema](database-schema.md) shows how documents, jobs, blocks and
chunks relate. The worker can rebuild the search indexes from stored chunks.

## Choosing a retrieval profile

Send a question to `POST /api/ask` with a `retrieval_profile`. Both profiles
return ranked sources using the same response contract.

| Profile | How passages are ranked | Default result count |
| --- | --- | --- |
| `fast` | FAISS inner product on normalized Qwen3 vectors, equivalent to cosine similarity | 5 |
| `quality` | Up to 30 dense and 30 BM25 candidates, reciprocal rank fusion, then optional local reranking | 5 |

The [Quality retriever](../backend/services/quality_retriever.py) adds
`1 / (60 + rank)` for each list containing a chunk. This avoids treating
lexical and vector scores as interchangeable. Without a reranker, the fused
order determines the results. Quality returns HTTP 501 if its required
indexes are unavailable.

When Fast finds no matching passages, the [chat route](../backend/routes/chat.py)
returns the standard refusal with empty sources and citations. It never queries
PostgreSQL. See the [storage decision](decisions/0001-vector-database-selection.md)
for legacy installations.

## From evidence to citations

The [generation service](../backend/services/llm.py) labels retrieved passages
`[S1]`, `[S2]` and so on. Empty or insufficient evidence triggers
“I don't know based on the provided documents.” The API resolves valid labels
to chunk IDs, document IDs, excerpts and locations. Unknown labels cannot create
new sources. The runtime `supported` flag checks lexical overlap. The research
study evaluates semantic support separately.

The services keep extraction, ranking and generation separate so tests can
substitute deterministic models and experiments can hold retrieved context
fixed while comparing generators. See the [generation decision](decisions/0002-local-generation.md)
for fallback behavior.

## Configuration and verification

| Setting | Purpose |
| --- | --- |
| `DOCMIND_EMBEDDING_MODEL_PATH` | Cached Qwen3-Embedding-0.6B directory |
| `DOCMIND_RERANKER_MODEL_PATH` | Optional local BGE reranker directory |
| `DOCMIND_LLM_MODEL_PATH` | Local Qwen3-4B GGUF file |
| `DOCMIND_CHUNK_SIZE_CHARS`, `DOCMIND_CHUNK_OVERLAP_CHARS` | Chunk boundaries used during ingestion |

See the [API guide](api.md), [runtime settings](../backend/services/settings.py)
and [backend tests](../backend/tests/). The [research study](../notebooks/research-v1.md)
covers retrieval and answer quality. The [CPU profile](cpu-profiling.md)
measures runtime costs on a separate workload.

## Design decisions

- [Local storage and indexes](decisions/0001-vector-database-selection.md) explains how SQLite, FAISS and BM25 replaced the original PostgreSQL retrieval path.
- [Local generation](decisions/0002-local-generation.md) covers the privacy and CPU trade-offs of GGUF inference.
- [Retrieval profiles](decisions/0003-retrieval-profiles.md) compares the development results behind Fast and Quality.
