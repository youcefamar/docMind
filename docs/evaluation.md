# When does hybrid search help?

**Dense search found the right source first for 11 of 12 questions. Hybrid
search corrected the one dense miss, but moved four other correct sources
down the list.** All four losses were cross-language questions. That trade-off
is why DocMind keeps both retrieval modes available.

[Run the comparison](../evaluation/v2/README.md) · [Read the questions and documents](../evaluation/v2/test.json) · [Inspect each ranking](../evaluation/v2/test-run.json)

## Two searches that explain the trade-off

| Question | Dense | Hybrid without reranking |
| --- | --- | --- |
| T01 · When is the CX-410 conveyor inspection scheduled? | First returned the CX-401 record for 17 May. The requested record was second. | First returned CX-410, scheduled for 14 April. Both records are in French. |
| T06 · À quelle heure ferme l’entrepôt de Sétif le jeudi ? | Found the Arabic record first. It says the Sétif warehouse closes at 17:00. | A French delivery-truck timetable ranked first. The correct source dropped out of the top five. |

On T06, BM25 returned French documents and missed the Arabic source.
Reciprocal rank fusion rewarded documents appearing in both lists. The
warehouse record had only its dense rank. For T01, lexical matching
instead helped disambiguate two similar codes. These examples suggest
testing language-aware fusion on new development data before changing defaults.

## Results on the new synthetic test

![First-place hits, later hits and misses across 12 answerable questions](assets/retrieval-v2.svg)

| Method | First | Top 5 | MRR@5 | First · 95% interval | All alternatives | Unsupported with hits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Keyword | 0/12 | 0/12 | 0.000 | 0%–24% | 0/3 | 0/3 |
| BM25 | 5/12 | 8/12 | 0.542 | 19%–68% | 3/3 | 3/3 |
| Dense | 11/12 | 12/12 | 0.958 | 65%–99% | 3/3 | 3/3 |
| Hybrid | 8/12 | 11/12 | 0.771 | 39%–86% | 3/3 | 3/3 |

- **First** and **Top 5** count questions where the single labeled source appeared at rank one or anywhere in the first five. **MRR@5** averages the reciprocal of its rank, assigning zero to a miss.
- **All alternatives** counts ambiguous questions where every plausible record appeared in the top five. A useful answer still needs to distinguish alternatives or ask for clarification.
- **Unsupported with hits** counts questions with no answer in the corpus that returned any result. A retrieval hit alone is insufficient evidence for answering.
- The intervals are approximate 95% Wilson intervals for first-place hits. One question changes the overall rate by 8.3 percentage points. These authored cases share topics and distractors. The intervals illustrate sample size and cannot establish a production ranking or statistical superiority.

The comparison uses 16 short documents, one extracted passage each. Dense
search uses Qwen3-Embedding-0.6B and FAISS. Hybrid combines dense and BM25
ranks with reciprocal rank fusion. The 30-candidate limit exceeds this corpus,
so there is no dense candidate truncation before fusion. No reranker was used.

**Why did keyword search score zero?** Every method received the full
question. The application’s literal matcher requires a substring or every
whitespace-separated term. Question words, punctuation and translation make
that a poor fit. A separate [identifier lookup experiment](cpu-updates.md#keyword-search-without-models)
covers short literal searches. BM25 tokenizes and ranks partial matches.

## Where retrieval failed

| First result by slice | Keyword | BM25 | Dense | Hybrid |
| --- | ---: | ---: | ---: | ---: |
| .docx | 0/3 | 1/3 | 3/3 | 2/3 |
| .pptx | 0/3 | 1/3 | 3/3 | 1/3 |
| .txt | 0/3 | 1/3 | 2/3 | 2/3 |
| .xlsx | 0/3 | 2/3 | 3/3 | 3/3 |
| ar | 0/4 | 1/4 | 4/4 | 3/4 |
| cross-language | 0/5 | 1/5 | 4/5 | 1/5 |
| en | 0/4 | 2/4 | 3/4 | 3/4 |
| fr | 0/4 | 2/4 | 4/4 | 2/4 |
| same-language | 0/7 | 4/7 | 7/7 | 7/7 |

The language rows refer to the question. The format rows refer to the correct
source. Cross-language means the query and its source use different languages.
The same 12 cases appear in each grouping.

Hybrid tied dense on all seven same-language questions. It dropped the
Oran receipts slide to second (T03), the laboratory key slide to second
(T07), and the visitor card text to fourth (T09), in addition to missing T06.
Both slide errors involve translation. Three slides cannot distinguish a
format problem from a language problem. T01 accounts for the only dense miss
at rank one. A score of 4/4 for Arabic questions covers short digital text,
including one question with an English source. It says little about dialects,
scans or complex right-to-left layouts.

## Citation review

Six questions were marked for review before inference. The local Qwen3-4B
GGUF received the hybrid top five. I checked each final claim against the
specific passage named by its label, including the entity, number and unit.
This is a single AI-assisted qualitative review without independent human
annotation. The four answerable cases, one ambiguous case and one unsupported
case were deliberately selected. They cannot estimate overall answer accuracy.

| Case | Evidence checked | Assessment |
| --- | --- | --- |
| T01 · English | [S1] t01.txt | Supported. The date and CX-410 code both match the French text. |
| T03 · Arabic | [S2] t03.pptx | Supported. The blue binder and shelf H6 match the English slide. The answer switches to English for “Binder”. |
| T05 · Arabic | [S1] t05.txt | The 15:00 closing time is supported. The answer changes the city spelling from قسنطينة to قسنطينية. Entity fidelity needs review. |
| T09 · French | [S4] t09.txt | Supported. The visitor returns the card at reception before leaving. The answer retains “reception desk” in English. |
| T13 · Ambiguous | [S1] t02.docx and [S2] t01.txt | Supported. It lists both conveyor IDs with the correct dates instead of guessing which was intended. |
| T16 · Unsupported | No label | Correct refusal. The documents describe card returns but contain no replacement fee. |

The two other unsupported questions ask for a unit price and a driver's
identity. They were scored for retrieval only. The application validates final
labels and can add a label if the generator omitted it. This review therefore
cannot establish how often the raw model produced valid citations.

## Historical model and chunking study

The [original study](../notebooks/research-v1.md) used a separate collection
of 44 documents, primarily French and English. Its 46 answerable development
questions informed model selection. The chart reconstructs counts from the
corrected CompleteEvidence@5 table, which requires **every annotated evidence
unit** to appear within the first five results.

![Complete evidence across three token budgets, three embedding models and seven retrieval configurations](assets/retrieval-v1.svg)

The three token budgets used overlaps of 32, 48 and 64 tokens respectively.
Qwen dense covered all evidence at every size. That tie cannot identify a
unique best chunk size. The application currently uses 600 characters with
100 characters of overlap. Token and character budgets are different units.

For medium chunks, reranking Qwen hybrid candidates raised complete coverage
from 44/46 to 46/46. Reranking dense candidates raised average evidence
coverage at rank one from 0.7754 to 0.9058 while dropping complete coverage
from 46/46 to 45/46. See the [profile decision](decisions/0003-retrieval-profiles.md).

On the [historical held-out split](../notebooks/research-v1.md#locked-test-validation),
the frozen hybrid stack with BGE reranking achieved 12/12 complete retrieval,
1.0000 citation validity and 0.7428 automated citation support. Validity checks
whether labels resolve. Support estimates whether the cited text backs the
answer. The support score is not a percentage of factually correct answers.
All four unsupported cases received refusals, two in the wrong language.
These figures belong to the historical pipeline and cannot be transferred to
the new benchmark or the default application.
