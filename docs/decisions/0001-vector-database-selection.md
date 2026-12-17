# ADR 0001 — Local document storage and search indexes

**Status** — SQLite, FAISS and BM25 supersede the PostgreSQL and pgvector
design recorded on 2026-07-25 for new document ingestion.

## Decision

SQLite owns document state, jobs, extracted blocks and chunks. The worker
builds two derived indexes under the configured data directory.

| Artifact | Role |
| --- | --- |
| `indexes/fast/dense.faiss` | Exact inner-product search over normalized vectors |
| `indexes/fast/dense_mapping.json` | Ordered chunk IDs, vector dimension and model revision |
| `indexes/quality/bm25.json` | Lexical postings for hybrid retrieval |

## Trade-offs

An embedded catalog keeps routine ingestion local. A flat index gives exact
dense rankings and a straightforward evaluation baseline. Search cost grows
with the vector count. Separate files also require explicit consistency checks
after replacements, deletions and interrupted writes. Rebuilding can dominate
CPU time, as the [profiling report](../cpu-profiling.md) illustrates.

## Legacy compatibility

The original pgvector approach put relational data and vector lookup in one
database service. Compose still provisions PostgreSQL. The
[Fast route](../../backend/routes/chat.py) can call the
[legacy adapter](../../backend/services/retriever.py) when dense search returns
no passages. Verify that case and account for any legacy data before retiring
the service. The current indexing path does not migrate old pgvector rows.
