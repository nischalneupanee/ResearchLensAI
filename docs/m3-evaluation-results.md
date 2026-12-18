# M3 Evaluation Results (`evals/dataset_v1/qa_eval.json`)

## 1. Original Baseline Results (Pre-Hardening)
- **Dataset**: `v1.0` (8 cases: 7 answerable, 1 unanswerable `q7_absent`).
- **Measured Results (Offline BoW Diagnostic)**:
  - `recall_at_5`: **0.7143** (5/7)
  - `recall_at_10`: **0.7143** (5/7)
  - `mrr_at_10`: **0.7143**
  - `citation_validity_rate`: **1.0000** (7/7)
  - `abstention_accuracy` (retrieval-only): **0.0000** (0/1)

### Identified Weaknesses
1. **Conflation of topical retrieval with evidence sufficiency**: `q7_absent` (*"What was the total electricity cost in USD for training the Transformer model?"*) shared the keyword `"Transformer"` with `a1_arch`, so hybrid retrieval returned `a1_arch`. The original evaluator measured `abstention_accuracy` solely by `if not hits:`, scoring `0.0`.
2. **Missing quote-level claim support check**: `citation_validator.py` checked `chunk_id` existence and `[page_start, page_end]` bounds, but did not verify that proposed `quote` strings actually appeared in the cited chunk.
3. **Offline vs. production clarity**: Needed explicit separation between offline bag-of-words retrieval diagnostics and live `openai/text-embedding-3-small` evaluation.

---

## 2. Hardening Changes Applied
1. **Prompt & Schema (`qa_v2` in `backend/app/modules/qa/prompts.py`)**: Added explicit *Topical Relevance vs. Actual Evidence Sufficiency* rules and `evidence_gaps` field; instructed model to return `insufficient_evidence: true` and `source_supported_facts: []` when retrieved passages share keywords but lack the requested facts.
2. **Deterministic Quote & Claim Filtering (`backend/app/modules/qa/citation_validator.py`)**: Added `_quote_supported_in_chunk` (lexical substring / ≥80% token overlap check—explicitly documented as quote presence verification, **not** semantic entailment), excluded claims with fabricated quotes (`excluded_claim_count`), and enforced empty `facts`/`citations` when `insufficient_evidence` is `true`.
3. **Expanded Dataset & Separated Metrics (`evals/dataset_v1/qa_eval.json`, `run_m3_eval.py`)**: Added `q9_topical_unanswerable_rag`, `q10_completely_unanswerable`, and `q11_numerical_multi` (11 total cases: 8 answerable, 3 unanswerable), and separated retrieval diagnostics from citation validity, claim-to-evidence support, faithfulness, and full-pipeline abstention.

---

## 3. Updated Actual Results (Post-Hardening)
Executed via `python -m app.modules.evaluation.run_m3_eval` against live PostgreSQL 16 + `pgvector` + `tsvector`:

| Metric | Measured Value | Notes |
| :--- | :--- | :--- |
| `evaluation_mode` | `offline_bow_diagnostic_and_deterministic_pipeline` | Deterministic 1536-d BoW projection + simulated compliant QA output |
| `live_provider_evaluated` | `false` | `EMBEDDING_API_KEY` and `CHAT_API_KEY` not configured |
| `retrieval_recall_at_5_offline` | **0.7500** (6/8) | Offline BoW diagnostic; not production semantic retrieval |
| `retrieval_recall_at_10_offline` | **0.7500** (6/8) | Offline BoW diagnostic |
| `mrr_at_10_offline` | **0.7500** | Offline BoW diagnostic |
| `citation_reference_validity` | **1.0000** | All surviving citations verified against retrieved chunks & pages |
| `claim_to_evidence_support` | **1.0000** | Deterministic quote-in-chunk verification |
| `answer_faithfulness` | **0.7500** (6/8) | 2 answerable cases missed by BoW retrieval cleanly abstained |
| `retrieval_only_zero_hit_rate_on_unanswerable` | **0.3333** (1/3) | `q10` had 0 hits; `q7` & `q9` retrieved topically related chunks |
| `pipeline_abstention_accuracy` | **1.0000** (3/3) | All 3 unanswerable cases abstained at retrieval or grounding gate |

---

## 4. Limitations & Pending Live Evaluation
- **Live Provider Evaluation Pending**: Production evaluation with `openai/text-embedding-3-small` and `openai/gpt-4o-mini` has **not** been executed because API keys are absent in the local environment. An optional smoke test (`RUN_LIVE_LLM_EVAL=1 pytest tests/integration/test_m3_live_smoke.py`) is provided for when credentials are supplied.
- **Lexical Quote Check != Semantic Entailment**: Deterministic quote verification prevents fabricated chunk IDs, out-of-range pages, and invented quotes, but does not prove semantic entailment of paraphrased claims.
