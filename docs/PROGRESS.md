# Progress

**Current milestone:** 0
**Status:** built, waiting for the owner's review

## Latest measured results
None yet.

## Known problems
None yet.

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
