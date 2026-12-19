# Search evaluation v2

This is an independent, synthetic relevance test for the local application.
All sites, dates, inventories and policies are fictional. The files contain
the source text, the language of each document, questions, expected filenames,
reference answers and a flag for the generation sample. No external corpus is
needed.

| Split | Documents | Answerable | Ambiguous | Unsupported |
| --- | ---: | ---: | ---: | ---: |
| [DEV](dev.json) | 6 | 4 | 1 | 1 |
| [TEST](test.json) | 16 | 12 | 3 | 3 |

DEV and TEST were authored separately before running the comparison. Their
questions, document bodies and filenames are disjoint. Use DEV for iteration.
The published TEST has been inspected and is now a regression set. Create a
new held-out split before making a new generalization claim. Never select a
model or threshold from these TEST results.

## Recompute scores without model weights

From `backend/` with Python 3.11, the scorer uses only the standard library.

```sh
python -m scripts.report_search ../evaluation/v2/dev-run.json
python -m scripts.report_search ../evaluation/v2/test-run.json --charts ../data/evaluation-charts
```

The script checks the dataset digest, case order and source IDs. It scores
the saved rankings and regenerates two charts. The historical chart uses
section 15 of the [v1 study](../../notebooks/research-v1.md). Regenerating
that chart does not rerun the original models or recover the private corpus.

## Run inference offline

Follow [local setup](../../docs/setup.md) for dependencies and model files.
Use the backend virtual environment and supply the model paths on your machine.
These commands create new run files. Existing outputs are protected.

```sh
python -m scripts.evaluate_search C:/models/Qwen3-Embedding-0.6B --output ../dev-local.json
python -m scripts.report_search ../dev-local.json
python -m scripts.evaluate_search C:/models/Qwen3-Embedding-0.6B --split test --gguf models/qwen3-4b-q4_k_m.gguf --output ../test-local.json
python -m scripts.report_search ../test-local.json
```

Omit `--gguf` for retrieval alone. Review the checked-in [DEV run](dev-run.json)
and [TEST run](test-run.json) for version and model fingerprints. The embedding
fingerprint includes local artifacts, encoder settings and library versions.
Replays may differ with CPU kernels, dependencies or model sampling.

## Protocol

1. Materialize the UTF-8 text, Word paragraphs, PowerPoint titles and Excel
   cells in memory. Ingest through the production parser in a temporary SQLite
   catalog. Reject documents that fail the one-passage assumption. Sort by
   filename before indexing. Each filename identifies one source location.
2. Run every full question unchanged. Keyword uses case-insensitive substring
   matching or all terms. BM25 uses the lexical index. Dense uses normalized
   Qwen vectors and FAISS. Hybrid combines up to 30 from each ranking with
   reciprocal rank fusion (constant 60), without a reranker. Keep five.
3. Compare each saved list against the labeled filenames. For answerable
   questions score rank 1, top five and reciprocal rank with zero for a miss.
   For ambiguous cases require every plausible source in the top five.
   For unsupported questions count nonempty lists separately.
4. The six TEST rows marked `review` were chosen before inference. Send only
   the hybrid passages to the local Qwen3-4B GGUF, with the application prompt,
   four threads, 4,096 context tokens, temperature 0.1 and seed 42 reset per
   question. Save the application's final answer and validated citation map.
   A label is positional, so S1 means the first hybrid result on that row.
   The application can add a missing label or remove invalid ones. The review
   evaluates the final response seen by a user.

The benchmark covers short digital text and a single relevant source per
answerable question. It does not test OCR, layout reconstruction, long
documents, multilingual generation at scale or multi-hop reasoning.
The [results report](../../docs/evaluation.md) includes errors and uncertainty.
