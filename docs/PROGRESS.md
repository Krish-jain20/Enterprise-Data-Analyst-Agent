# Progress

**Current milestone:** 2
**Status:** built, waiting for the owner's review

## Latest measured results
None yet. The results files so far are dummy runs that prove the scoring tool works. The one marked "dirty" ran before the code was committed.

## Known problems
None yet.

## Good to know
- `data/seed/planted_causes.yaml` is the answer key. Agents and the search index must never see it.
- The Bahia flood and the Pernambuco rise only affect the north region, so they suit the access-control demo.

## Decide before milestone 3
- Which LLM, embedding and reranking models to use
- A budget for model calls. A full run is 100 questions, 5 times each, with several calls per question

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
