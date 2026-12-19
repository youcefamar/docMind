# DocMind

**Offline document search and question answering with page-level citations.**

How much annual leave does a full-time employee get? DocMind searches the
handbook, answers locally and shows the page behind the answer. After model
setup, documents and queries stay on the machine. No cloud inference key is required.

**Python · FastAPI · FAISS · BM25 · SQLite · Qwen3 · Next.js · TypeScript**

[Screenshot walkthrough](docs/demo.md) · [Try the demo](#try-the-demo) · [Evaluation](#what-the-evaluation-showed) · [Architecture](docs/architecture.md) · [Setup](docs/setup.md) · [API](docs/api.md)

**Retrieval result.** On a [small multilingual test](docs/evaluation.md), dense
search ranked the correct source first for 11 of 12 answerable questions.
Hybrid search fixed a product-code mix-up but missed a cross-language match.

![DocMind answering a leave question with the source passage from page 2 of the sample handbook](docs/assets/answer.png)

## Try the demo

[Follow the screenshots](docs/demo.md) to see how DocMind handles a question
the handbook answers and a second one it cannot answer. The walkthrough also
includes a [Docker quick start](docs/demo.md#run-it-locally) for model-free search.

### Find a passage without a model

Follow the [setup guide](docs/setup.md), skipping model provisioning. Sign in
as an administrator and upload the [handbook](demo/Staff-Handbook.pdf) and
the two [fictional maintenance logs](demo/search) in **Sources**.
Open [Search](http://localhost:3000/search) and choose **Keyword**.
Even documents marked partially indexed are searchable after text extraction.

| Search for | Verify in the preview |
| --- | --- |
| `annual leave` | The handbook grants 24 days on page 2. Open the PDF to compare. |
| `MN-047` | The French log schedules the next inspection for 12 June 2026. |
| `MN-074` | The English log schedules it for 18 June 2026. |
| `MN-099` | No such record appears in the samples. |

![Search results and preview of the passage on page 2](docs/assets/search.png)

With local embeddings and indexed documents, switch to **Semantic** or
**Hybrid** to search by meaning. With a local LLM, **Ask about this passage**
uses only the selected excerpt. See [search behavior and limits](docs/api.md#passage-search-and-previews).

### Ask across documents

The [fictional staff handbook](demo/Staff-Handbook.pdf) is two pages long.
Open page 2 to check the answer shown above. The [document library screenshot](docs/assets/library.png)
shows the same PDF alongside the two maintenance logs.

1. Follow the [local setup guide](docs/setup.md) to install the backend, download the two Qwen models and start the frontend.
2. Open [Sources](http://localhost:3000/admin), select **HR**, upload `demo/Staff-Handbook.pdf` and wait for **indexed**.
3. In [Chat](http://localhost:3000/chat), select **HR** and **Fast**. Ask **How many days of annual leave do full-time employees receive?**
4. Read the first source card. The answer should cite **24 days** on **page 2**. Switch to **Quality** to compare the ranking.

For a second check, clear the chat, confirm the **HR** scope and ask about the dental insurance reimbursement limit.
The sample contains no such policy. The expected response is
“I don't know based on the provided documents.”

## What the evaluation showed

**When does keyword matching help semantic search?** I compared four retrieval
methods on the same English, French and Arabic questions. The synthetic test
contained 12 answerable questions, three ambiguous questions and three whose
answers were absent from the documents.

![Correct source at rank one and in the top five for four retrieval methods](docs/assets/retrieval-v2.svg)

- **Similar identifiers.** Dense search ranked CX-401 above CX-410. Hybrid
  search put the requested CX-410 inspection record first.
- **Cross-language questions.** Dense search found the correct source first
  in 4 of 5 cases. Hybrid did so in 1 of 5 without a reranker.
- **Missing information.** Dense and hybrid search returned passages for
  all three unsupported questions. In the one sampled for generation, the
  local model correctly declined to invent a replacement fee.

Keyword search received full sentences, including question words and
punctuation. Its zero hits here do not measure short code lookups. The small
sample also leaves wide uncertainty around the ranking differences.

[Read the error analysis](docs/evaluation.md) · [Reproduce the scores](evaluation/v2/README.md) · [Inspect the answers and sources](evaluation/v2/test-run.json)

The separate [historical study](notebooks/research-v1.md) compared 21
configurations on 46 development questions. The frozen, reranked pipeline
retrieved all required evidence for 12 of 12 held-out answerable questions.
Its automated citation support score was **0.7428**. Finding the right
passage does not guarantee the final answer is supported.

## How it works

| Stage | Implementation |
| --- | --- |
| Document intake | FastAPI accepts uploads and syncs a managed folder. SHA-256 hashes identify unchanged content. |
| Indexing | A background worker embeds passages with Qwen3-Embedding-0.6B. SQLite stores document, job and location metadata. |
| Fast retrieval | FAISS searches normalized vectors for the five closest passages. |
| Quality retrieval | Reciprocal rank fusion combines dense and BM25 results. An optional local BGE model reranks candidates. |
| Answering | Qwen3-4B runs on CPU through llama.cpp. The API checks labels against retrieved chunks and returns excerpts to the Next.js client. |

On the development set, reranking improved first-result evidence recall for
dense search but dropped complete top-five coverage from 46 to 45 questions.
For hybrid search it raised coverage from 44 to 46. That trade-off informed
the decision to [keep both profiles](docs/decisions/0003-retrieval-profiles.md).

The [architecture diagram](docs/architecture.md) follows a document from upload
to citation. The [SQLite schema](docs/database-schema.md) includes a query
for tracing a cited chunk back to its file and location.

## Running on a CPU

The local demo was tested on Windows with Python 3.11, Node.js 24, an Intel
Core i7-1165G7 and about 20 GiB of RAM. The embedding and quantized generation
weights together occupy about 3.5 GiB, before dependencies and indexes.

In a [controlled CPU experiment](docs/cpu-updates.md), reusing unchanged
embeddings cut median edit time from **6.61 s to 0.49 s** on a synthetic
catalog with 17 passages at edit time. Appends were slightly slower.
The candidate remains experimental. The report includes raw measurements,
source checks, recovery tests and a model-free search probe at 10,000 passages.

A [historical CPU profile](docs/cpu-profiling.md) on **19 chunks** recorded
**282 ms** median warm Fast retrieval over three runs. A separate **135-token
answer took 25.4 seconds** end to end. Generation dominated that sample.
Larger collections and different hardware need separate measurements.

**Deployment scope.** [Local accounts and Docker](docs/deployment.md)
cover setup, admin and reader access, persistent volumes and offline startup.
Use a trusted workstation. Chat history is tab-local and cleared on sign-out.

## Verify the implementation

From `backend/` with the [development environment](docs/setup.md) activated,
run the backend checks. The [test suite](backend/tests/) covers document
extraction, index persistence, retrieval, refusals and citation validation.

```sh
python -m ruff check .
python -m pytest tests/ -q
```

From `frontend/`, run `npm ci` and `npm run build` to verify the client.

[Storage decision](docs/decisions/0001-vector-database-selection.md) · [Generation decision](docs/decisions/0002-local-generation.md) · [Release notes](CHANGELOG.md) · [License](LICENSE)
