# Progress

**Current milestone:** 4
**Status:** built, waiting for the owner's review

## Latest measured results
**Search alone**, 25 expected pages, `evals/results/2026-12-22T235901Z-8dd232b-retrieval.json`:

| Step | Recall@5 | Precision@5 | MRR | Expected page first | Median seconds |
|---|---|---|---|---|---|
| Baseline | 23/25 | 23/125 | 0.63 | 12/25 | 0.25 |
| + titles | 21/25 | 21/125 | 0.71 | 15/25 | 0.25 |
| + hybrid | 24/25 | 24/125 | 0.69 | 12/25 | 0.24 |
| + current versions only | 25/25 | 25/125 | 0.81 | 17/25 | 0.25 |
| + rerank | 25/25 | 25/125 | 0.97 | 24/25 | 1.10 |

Precision cannot go above 25/125 here, because each question has one expected page and search returns five results.

**Full system**, 50 dev questions, one run each:

| Version | Pass | Fail | Not graded yet | Right behaviour | Expected documents cited | Median / p95 seconds | Cost at list price |
|---|---|---|---|---|---|---|---|
| Baseline (`2026-12-22T233314Z-011863c-baseline-rescored.json`) | 20 | 22 | 8 | 35/50 | 15/22 | 5.7 / 12.9 | $0.069 |
| Better search, no rerank (`2026-12-23T000241Z-8dd232b-better-search.json`) | 20 | 19 | 11 | 37/50 | 20/22 | 6.6 / 9.2 | $0.069 |
| Better search with rerank (`2026-12-23T001108Z-8dd232b-better-search-rerank.json`) | 21 | 18 | 11 | 40/50 | 20/22 | 6.7 / 13.5 | $0.097 |

The expected documents were cited more often (15 to 20 of 22). The change in passes is within what chance could explain. Run-to-run variation is not measured yet (milestone 11).

## Known problems
- `no-answer-01` and `no-answer-03` fail although the answer says "the team has not identified a cause". The system labels this "answer" and not "abstain". Clearer rules for abstaining come in milestone 7.
- `no-answer-02` passes for a wrong reason: the system thinks Pernambuco is outside the north region. Code only checks the behaviour, so the judge should check the reason too.
- The version filter and the rerank prompt were made while looking at dev questions. Only the held-out set can show whether they work on new questions.

SQL result matching marks a correct query as wrong when it returns a fraction instead of a percentage, or a different table shape (`sql-document-09`, `sql-document-10`).

## Good to know
- `data/seed/planted_causes.yaml` is the answer key. Agents and the search index must never see it.
- The Bahia flood and the Pernambuco rise only affect the north region, so they suit the access-control demo.

## Session log
<!-- date, milestone, what changed, proof -->

### 2026-12-22, milestone 0
Built the FastAPI backend with `GET /health`, a bare Next.js status page, Docker Compose, the Makefile and CI.

Checked on a fresh `git clone` in a Linux cloud container (not yet on Windows or Mac):
- `make up`: all 5 services healthy; `/health` returned 200 with every database "up"
- `make test`: 6 passed
- `make lint`: ruff, mypy, eslint and tsc passed
- With Redis stopped, `/health` returned 503 and named Redis as down. It recovered when Redis restarted

### 2026-12-22, milestone 1
`make seed` loads the 9 Olist files, creates the synthetic refunds with 9 planted changes, and writes the synthetic PDFs. Proof: `data/DATA_REPORT.md`.

Checked on a fresh `git clone` in a Linux cloud container (not yet on Windows or Mac):
- `make seed`: every row loaded and all 9 planted changes visible. A second run gave identical refunds, PDFs and report
- `make test`: 17 passed
- `make lint`: passed

### 2026-12-22, milestone 2
Wrote the first 50 test questions (all dev) and the scoring tool behind `make eval` and `make eval-smoke`. The owner still has to review every question.

Checked on a fresh `git clone` in a Linux cloud container (not yet on Windows or Mac):
- `make eval`: ran all 50 questions against a dummy that always abstains, and saved a results file. The dummy passed only the 5 no-answer questions, as it should
- `make test`: 45 passed
- `make lint`: passed

### 2026-12-22, milestone 3
Built the model gateway, the read-only database user, document search and the baseline, then scored it on the 50 dev questions.

Checked on a fresh `git clone` in a Linux cloud container (not yet on Windows or Mac):
- `make eval`: all 50 questions answered with no errors. Result: `evals/results/2026-12-22T231937Z-05ab408-baseline.json`
- `make test`: 73 passed, with a fake model and no API key
- `make lint`: passed

### 2026-12-23, milestone 4
Improved document search with titles, hybrid search, a version filter and reranking, and measured each step. Returning whole pages did not help and was removed.

- `make eval-retrieval` and `make eval`: results files above. Run on the host of a Linux cloud container, with the databases in Docker, because the key there only works outside the containers
- `make test`: 80 passed on a fresh `git clone`
- `make lint`: passed on a fresh `git clone`
