# FinanceBench original-PDF retrieval check — 2026-12-15

## What was fixed before scoring

The [FinanceBench public sample](https://huggingface.co/datasets/PatronusAI/financebench)
contains questions, reference answers and evidence pages prepared outside this
repository. The [paper](https://arxiv.org/abs/2311.11944) describes human
annotators and review. The benchmark is CC BY-NC 4.0. Its 150 open questions
are not a newly commissioned blind panel for this project.

Before running the Agent retriever, we selected all 26 public-sample questions
for four 2022 10-K filings: AMD, American Express, Boeing and PepsiCo. The
source is the four [original PDF filings in the FinanceBench repository](https://github.com/patronus-ai/financebench/tree/main/pdfs),
not author-written summaries. The [manifest](../evals/financebench_original_pdf_manifest_v1.json)
pins the upstream commit, dataset JSONL hash, PDF hashes, question IDs, question
hashes, evidence page indices and evidence hashes. Source PDFs are cached
privately and never committed.

## Result

| Measure | Result |
|---|---:|
| Source filings / PDF pages | 4 / 1,074 |
| Pages with extractable text | 1,073 |
| Questions | 26 |
| At least one gold page at rank 1 | 2 / 26 |
| At least one gold page within top 5 | 2 / 26 |
| At least one gold page within top 10 | 3 / 26 |
| Every gold page within top 10 | 3 / 26 |
| Multi-page evidence questions | 4; none had a gold page in top 10 |

The 23 top-10 misses and every retrieved page ID are in the
[per-case report](../evals/financebench_original_pdf_results_v1.json).
The original PDF's designated pages had at least **94% unique-token overlap**
with FinanceBench's corresponding full-page text, so these misses are not
explained by an obvious page-index mismatch. One Boeing page contained no
extractable text; it was not a selected gold page. The retriever was designed
around short Korean public-rule passages; this English, 1,073-page corpus is
an out-of-domain stress test, not a fair estimate of Korean procurement recall.

The benchmark evidence identifies pages, not whether the Agent produced a
complete or correct answer. This test did **not** run an LLM, question-part
coverage reviewer, conflict check, approval gate or execution workflow. A
retrieved gold page can still be insufficient, and a missed page can lead to
unsupported answers. Do not quote this result as end-to-end Agent accuracy.

## Reproduce

```powershell
python -m pip install -e '.[dev]'
python scripts/evaluate_financebench_original_pdf.py --cache C:/private/financebench
```

The script downloads only the four pinned PDFs and the pinned open JSONL if
absent, verifies all hashes, checks that benchmark evidence pages align with
original PDF text, then searches every extractable page with the existing
score equation. The query-local cache added to `Retriever.search` removes
repeated match/IDF work; four pre-existing Korean query outputs, including
scores and order, matched the prior implementation exactly. The full test
suite covers the production gate separately.

## A/B/C review

- **A — hiring evidence:** show 3/26 top-10 and the 4-filing denominator,
  including failures; do not market the 20/20 KLUE check as business search.
- **B — engineering:** PDF, question and evidence hashes fail closed on drift;
  page alignment and extraction are reported separately from ranking.
- **C — source and claims:** attribute FinanceBench, keep CC BY-NC data and
  source PDFs out of Git, and limit the conclusion to page retrieval.

The next independent evaluation needs Korean business documents, separately
fixed question-part and abstention labels, and a blind review of answer
completeness. This FinanceBench result is useful evidence of a limitation,
not a substitute for that evaluation.
