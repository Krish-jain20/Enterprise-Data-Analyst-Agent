# Progress

**Current milestone:** 3
**Status:** built, waiting for the owner's review

## Latest measured results
**Baseline**, 50 dev questions, `evals/results/2026-12-22T231937Z-05ab408-baseline.json`:
- Correct: 20/44 (45.5%, 95% interval 31.7% to 59.9%). 6 more passed the code checks but need the judge
- Right choice between answering, asking and abstaining: 35/50. It never asked back on the 5 ambiguous questions
- Expected documents cited: 14/22
- SQL results matching the reference: 13/28
- Time per question: 5.7 s median, 12.9 s p95. Cost at list price: $0.07 for the run. The free tier charged nothing

One run only. We do not know the run-to-run variation yet (milestone 11).

## Known problems
Questions whose scoring looks unfair to a correct answer. Not changed: the owner decides.
- `document-01`: the answer "they do not get the freight back" fails, because the check looks for the word "no".
- `sql-document-09`: the answer is right but cites the incident note, which also gives the ban date. The check only accepts the packaging standard.

SQL result matching also marks a correct query as wrong when it returns a fraction instead of a percentage, or a different table shape (`sql-document-09`, `sql-document-10`).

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
- `make test`: 71 passed, with a fake model and no API key
- `make lint`: passed
