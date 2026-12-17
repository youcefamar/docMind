# ADR 0003 — Keep dense and hybrid retrieval selectable

**Status** — Accepted for the local runtime.

## Evidence

The [v1 development study](../../notebooks/research-v1.md) compared retrieval
methods on 46 answerable questions. These rows use medium chunks and the same
Qwen3 embedding model. EvidenceRecall@1 measures how much annotated evidence
appears in the first result. CompleteEvidence@5 measures the fraction of
questions for which the top five contain every required piece of evidence.

| DEV configuration | EvidenceRecall@1 | CompleteEvidence@5 |
| --- | ---: | ---: |
| Dense | 0.7754 | 1.0000 |
| Dense with reranking | 0.9058 | 0.9783 |
| Hybrid | 0.8623 | 0.9565 |
| Hybrid with reranking | 0.8841 | 1.0000 |

Reranking dense candidates improved the first result but lost complete
coverage for one question. Reranking hybrid candidates improved both metrics.
The frozen study selected reranked hybrid retrieval before the held-out run.

## Decision and consequences

Fast runs one dense search and skips reranking. Quality combines
dense and BM25 ranks, then reranks when local BGE weights are available.
Reciprocal rank fusion uses positions because cosine and BM25 scores have
different scales. The API also applies profile-specific refusal thresholds.

The name Quality describes a pipeline choice. With no reranker installed,
the service returns the fused ranking. The held-out result for the frozen
stack cannot be attributed to that configuration. The [CPU report](../cpu-profiling.md)
measured Quality without reranking, so it cannot establish the cost of BGE.
