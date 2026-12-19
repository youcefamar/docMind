# CPU experiment • reusing passage embeddings

On a synthetic catalog starting with 16 chunks, a one-passage edit took **6.61 s**
with the current worker and **0.49 s** with vector reuse (median, three trials).
Deleting a passage took **6.21 s** and **26 ms**, respectively. Appending a new
passage was slightly slower with reuse, **576 ms** versus **552 ms**.

**Decision.** Keep reuse experimental. The largest workload needed 17 embeddings
for an edit and 16 for a deletion. Reuse reduced those counts to one and zero.
Both paths already embed just one new passage on append. Rewriting and verifying
the whole snapshot therefore adds work on the common upload path. Broader
retrieval evaluation and safe publication to concurrent readers are prerequisites
for enabling this in the application.

## Update measurements

Each timing cell gives **p50 / p95 in milliseconds**. N is the starting chunk
count. The edit occurs after one addition, so that stage has N + 1 rows.
The last column counts texts sent to Qwen, including duplicates.

| N | Operation | Current worker | Reuse | Texts encoded |
| ---: | --- | ---: | ---: | ---: |
| 4 | initial | 1410.77 / 1442.60 | 1118.78 / 1202.71 | 4 → 3 |
| 4 | add | 481.46 / 492.17 | 502.95 / 552.74 | 1 → 1 |
| 4 | edit | 1743.28 / 1874.12 | 448.09 / 487.85 | 5 → 1 |
| 4 | unchanged | 0.84 / 0.95 | 0.93 / 1.39 | 0 → 0 |
| 4 | delete | 1416.84 / 1565.53 | 15.35 / 20.23 | 4 → 0 |
| 4 | restart | 10.03 / 10.06 | 4.56 / 12.03 | 0 → 0 |
| 8 | initial | 2977.59 / 2996.34 | 2663.86 / 2735.10 | 8 → 7 |
| 8 | add | 538.81 / 610.87 | 547.33 / 549.43 | 1 → 1 |
| 8 | edit | 3352.22 / 3448.04 | 483.56 / 485.02 | 9 → 1 |
| 8 | unchanged | 1.00 / 1.03 | 1.01 / 2.92 | 0 → 0 |
| 8 | delete | 2964.56 / 3091.80 | 17.51 / 18.02 | 8 → 0 |
| 8 | restart | 10.35 / 20.85 | 5.07 / 11.57 | 0 → 0 |
| 16 | initial | 6094.33 / 6303.36 | 5798.07 / 5868.02 | 16 → 15 |
| 16 | add | 552.06 / 624.78 | 576.41 / 672.11 | 1 → 1 |
| 16 | edit | 6605.63 / 6607.10 | 488.21 / 540.65 | 17 → 1 |
| 16 | unchanged | 1.07 / 1.15 | 0.88 / 1.13 | 0 → 0 |
| 16 | delete | 6209.02 / 6251.44 | 25.88 / 26.82 | 16 → 0 |
| 16 | restart | 17.70 / 23.92 | 5.59 / 10.85 | 0 → 0 |

The combined update process peaked at **1,412 MiB**. This shared high-water
mark cannot establish a memory saving for either variant. Hashing the local
embedding artifacts took 887 ms once. Loading Qwen3-Embedding-0.6B took
680 ms after that read, with the OS file cache potentially warm. Index
restart timings exclude both costs.

## Retrieval and provenance

One fixed synthetic question asks where the CV-81 inspection records are
stored. Across 54 paired stage checks (three sizes × three trials × six stages),
both variants put the expected source first and returned identical sets of
up to five dense IDs. The check compares membership, not ordering below rank
one. BM25 also returned the expected source first for C2 before the edit
and D9 afterward. This narrow smoke test cannot establish unchanged recall
on the research dataset.

After deletion, the worker's clean rebuild and the candidate had the same
ordered IDs. Maximum absolute differences between corresponding vector
components were 0.003663, 0.002241, 0.002253
at 4, 8 and 16 rows. Batch composition differs when the candidate skips
duplicates or reuses an old vector. The measurements do not isolate the cause
of the numerical drift. Deterministic fixture tests separately check exact
vector equality and deletion of one of two identical passages.

## Keyword search without models

The [SQLite probe](../backend/scripts/profile_keyword.py) searches for a unique
identifier at the end of the final 600-character passage in one authorized
document. It runs one warm-up and 20 measured lookups per size. Timings
cover the catalog lookup only. Peak process memory includes fixture creation
and accumulates across sizes.

| Passages | p50 / p95 (ms) | Peak MiB |
| ---: | ---: | ---: |
| 100 | 0.85 / 1.00 | 31.14 |
| 1000 | 3.03 / 3.59 | 34.04 |
| 10000 | 26.64 / 37.62 | 52.71 |

The scan grows with corpus size. This single identifier query excludes HTTP,
result rendering and concurrent traffic.

## Generation in isolation

The [decode probe](../backend/scripts/profile_decode.py) uses Qwen3-4B
Q4_K_M, llama-cpp-python 0.3.34, four CPU threads, a 4,096-token context and
greedy sampling. One import took 1.19 s and one model construction took 3.81 s.
Each of five trials resets the model context, evaluates a fixed 78-token
synthetic prompt, samples the first token, then decodes 15 more tokens.

| Stage | p50 | p95 |
| --- | ---: | ---: |
| Prompt evaluation | 1,859 ms | 2,389 ms |
| Time to first sampled token | 1,861 ms | 2,391 ms |

Median subsequent throughput was **8.01 tokens/s**. Peak process memory
was **4,860 MiB**. First-token time includes tokenization and prompt evaluation,
so these two rows overlap. This probe excludes chat startup, retrieval,
transport and display. The prompt and decoding policy are specific to this
experiment. The [historical profile](cpu-profiling.md) used different inputs.

## Environment and samples

Windows build 26300, Intel Core i7-1165G7, approximately 20 GiB RAM, Python
3.11.9, four Torch threads, Torch 2.13.0, sentence-transformers 5.6.1,
transformers 5.14.1 and faiss-cpu 1.14.3. Raw timings and fingerprints are
available for [updates](benchmarks/updates-v1.json),
[keyword scans](benchmarks/keyword-v1.json) and [decoding](benchmarks/decode-v1.json).

## What the comparison measures

The [update benchmark](../backend/scripts/profile_updates.py) creates temporary
SQLite catalogs and calls the same FAISS and BM25 operations as the background
worker. Each size starts with one target record, two identical passages under
distinct source IDs and short distractors. It appends a distractor, changes the
target cabinet from C2 to D9 without changing the chunk ID, looks up an
unchanged file by its content hash, deletes one duplicate, then reopens the
index files. The unchanged check times the digest and lookup only. Restart
means reopening indexes with an already loaded embedder. The reuse arm also
checks file integrity and compares its snapshot to SQLite.

Times exclude extraction, queue delays, catalog writes, model startup and
validation queries. Each pair runs in a fresh directory. Order alternates
across three repetitions, starting with the worker. p95 uses nearest rank,
so it is the slowest observation with only three measurements. This is a
small controlled comparison. It cannot predict large-corpus latency.

The worker appends new vectors and fully rebuilds after edits and deletions.
The [candidate](../backend/services/vector_reuse.py) looks up exact UTF-8 text
hashes in the prior FAISS mapping. It embeds each previously unseen text once,
reconstructs surviving vectors and writes a complete new matrix in SQLite
order. Duplicate passages still have distinct rows, IDs and citations.
Both variants rebuild BM25. The candidate still has linear serialization
costs and holds the old and new matrices during updates.

A versioned key covers local model files, tokenizer, pooling settings, encoder
policy and library versions. A manifest published last binds text keys to the
FAISS file, mapping and BM25 JSON. The [recovery tests](../backend/tests/test_vector_reuse.py)
interrupt replacement at three write boundaries with the same row count.
The experiment rejects a mismatched snapshot and rebuilds from SQLite before
querying it. This is a single-writer experiment. It does not implement a
transaction across live readers and both indexes.

## Reproduce

From `backend/` with the virtual environment active and weights already local,
run each command separately on an idle CPU. Use your own model paths.

```powershell
$env:HF_HUB_OFFLINE = "1"
python -m scripts.profile_updates C:/models/Qwen3-Embedding-0.6B --sizes 4 8 16 --repetitions 3
python -m scripts.profile_keyword
python -m scripts.profile_decode models/qwen3-4b-q4_k_m.gguf --repetitions 5
python -m pytest tests/test_vector_reuse.py -q
```

Each profiler prints JSON with samples and input fingerprints. The index and
keyword tools generate their own catalogs. No production index, user documents
or held-out evaluation split are required.
