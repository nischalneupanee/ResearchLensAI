# M5 Consolidated Evaluation Report

Evaluation results are strictly separated by category and never merged into a single score.

| Category | Execution Mode | Measured Result | Live LLM? |
| :--- | :--- | :--- | :--- |
| **Deterministic Unit Tests** | `pytest` (offline) | **15 passed** | No |
| **Mocked Integration Tests** | `pytest` + PostgreSQL + Redis | **11 passed, 1 skipped** | No |
| **M3 Offline Retrieval Diagnostic** | `run_m3_eval.py` (1536-d BoW + PG `pgvector`/`tsvector`) | Recall@5: **0.75**, Recall@10: **0.75**, MRR@10: **0.75** | No |
| **M3 Grounding & Abstention** | `run_m3_eval.py` (`qa_v2` + `citation_validator`) | Citation Validity: **1.00**, Claim Support: **1.00**, Pipeline Abstention: **1.00** (3/3) | No (simulated compliant output) |
| **M4 Deterministic Pipeline Checks** | `run_m4_eval.py` (`m4_v1.0`) | 13 dimensions, invalid ref rejected, audit caught missing citations/quant claims, export metadata preserved | No |
| **Frontend Unit & Build** | `tsc`, `vitest`, `vite build` | **5 passed**, build succeeded | No |
| **Live OpenAI Provider Evaluation** | `RUN_LIVE_LLM_EVAL=1` | **Pending** (`CHAT_API_KEY` & `EMBEDDING_API_KEY` not set) | Pending |

## Running Optional Live Provider Evaluation
Set `CHAT_API_KEY` and `EMBEDDING_API_KEY` in `.env`, then run:
```bash
docker compose exec -T -e RUN_LIVE_LLM_EVAL=1 backend pytest tests/integration/test_m3_live_smoke.py -v
```
