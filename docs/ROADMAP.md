# Roadmap

One milestone at a time. A milestone is done only when its proof exists.

## Version 1: working core
| # | Build | Proof |
|---|---|---|
| 0 | Repo, Docker Compose, Makefile, CI running lint and tests | `make up` and `make test` pass on a clean clone |
| 1 | Olist load, synthetic refunds and documents, planted causes | Row counts and a data report |
| 2 | First 50 questions and the eval runner | Runner works and saves a results file |
| 3 | Index the documents in `make seed`. Thin LLM gateway (one provider, timeout, cost log, response cache) and the read-only database role. Then the **baseline:** one LLM call with simple vector search and basic SQL | Baseline scores saved. Never overwrite this file. The baseline stays runnable |
| 4 | Hybrid search, reranking, metadata filters, parent-child chunks | Recall@5, precision@5, MRR for each step, with added latency |
| 5 | LangGraph planner, structured outputs, step limits, SQL self-correction | Invalid outputs caught; failed queries recovered |
| 6 | Python sandbox, query rewriting, multi-part questions in the planner | Multi-part score; sandbox escape tests blocked |
| 7 | Verifier, citations, abstention, clarifying questions | Faithfulness, abstention and clarification rates |
| 8 | First UI: Ask page with streaming, evidence panel and proof page | A full question answered in the browser |

## Version 2: trustworthy and production-ready
| # | Build | Proof |
|---|---|---|
| 9 | 150-question set; second person labels 30; judge checked on 100 human grades; baseline scored again on the new set, in a new results file | Disagreement rate and Cohen's kappa |
| 10 | Semantic layer and silent SQL error checks | Accuracy with and without; errors caught |
| 11 | CI quality gate; each case run 5 times to find flaky ones | A real pull request that was blocked |
| 12 | Extend the LLM gateway from milestone 3: retries, health, fallback | Recorded demo with the main model off |
| 13 | Tracing, latency, cost and error dashboard | One full trace; p50/p95; cost per question |
| 14 | Login, row-level access, masking, rate limits, red-team suite | Attack success before and after each fix |
| 15 | Full website, design pass, deployment | Live link; time to first token |

**Stop here, put it on the resume and apply.**

## Version 3: choose two or three
- BIRD benchmark subset (report the exact subset and setup) *recommended*
- Load test at 10, 50, 100 users with a mock LLM, then caching and small-model routing *recommended*
- Resume a run after a crash (LangGraph checkpoints)
- Background ingestion; re-embed only changed files
- Prompt and index versions with rollback
- User feedback that adds cases to the test set after review
- Knowledge graph module
