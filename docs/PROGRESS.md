# Progress

**Current milestone:** 6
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

**Full system**, 50 dev questions, all graded with the same corrected checks:

| Version | Pass | Fail | Not graded yet | Right behaviour | Expected documents cited | Queries that match the reference | Median / p95 seconds | Cost at list price |
|---|---|---|---|---|---|---|---|---|
| Baseline (`2026-12-23T060429Z-2580f4e-baseline-rescored.json`) | 20 | 22 | 8 | 35/50 | 15/22 | 13/28 | 5.7 / 12.9 | $0.069 |
| Better search, no rerank (`2026-12-23T060438Z-2580f4e-better-search-rescored.json`) | 20 | 19 | 11 | 37/50 | 20/22 | 11/28 | 6.6 / 9.2 | $0.069 |
| Better search with rerank (`2026-12-23T060447Z-2580f4e-better-search-rerank-rescored.json`) | 21 | 17 | 12 | 40/50 | 20/22 | 13/28 | 6.7 / 13.5 | $0.097 |
| Planner (`2026-12-23T060457Z-2580f4e-planner-rescored.json`) | 23 | 17 | 10 | 40/50 | 20/22 | 16/28 | 3.9 / 7.6 | $0.136 |
| Agent, run 1 (`2026-12-23T080602Z-1098108-agent.json`) | 20 | 21 | 9 | 35/50 | 19/22 | 16/28 | 9.7 / 27.5 | $0.144 |
| Agent, run 2, same code (`2026-12-23T082424Z-f80f6f7-agent.json`) | 22 | 18 | 10 | 39/50 | 20/22 | 16/28 | 9.1 / 20.5 | $0.144 |

**How much a score moves by chance:** the two runs of the agent used the same code, and 9 of 50 questions got a different verdict. The planner and the agent differ on 10 and on 7 questions. So a change of a few passes means nothing, in either direction. No version has been shown to give more correct answers than the baseline yet. Two runs only give a first idea. Milestone 11 repeats each case 5 times.

Do not compare the seconds of different versions, because the provider's speed changes during the day.

**Follow-ups and multi-part questions**, 10 dev questions in `conversation_v1`:

| Version | Follow-ups: pass / fail | Multi-part: pass / fail / not graded yet |
|---|---|---|
| Before (`2026-12-23T060935Z-f97197b-planner-conversation_v1.json`) | 1 / 4 | 3 / 1 / 1 |
| With rewriting (`2026-12-23T061423Z-cbd8e29-agent-conversation_v1.json`) | 3 / 2 | 3 / 1 / 1 |
| Final code (`2026-12-23T084145Z-5e329a6-agent-conversation_v1.json`) | 3 / 2 | 2 / 2 / 1 |

All 5 follow-ups became correct full questions. The ones that still fail go wrong later, in the query or the search.

**Calculations**, 3 dev questions in `calculation_v1`: 2 passed without Python, and 3 in both runs of the final version. The runs are listed in `docs/DECISIONS.md`.

## Known problems
- The answer step sometimes says "not enough evidence" while the right number is in front of it (`easy-sql-06`, `hard-sql-06` and `hard-sql-08` in run 1, not in run 2). Milestone 7 works on this step.
- `follow-03` asks about the time before a rule. The version filter does not recognise "before", so it hides the old policy.
- In the 50 questions, Python ran only for `hard-sql-06`, where SQL alone is enough.
- `document-01` fails when the answer is right but uses neither "no" nor "not", for example "the freight is kept".
- The planner's "why" answers often leave out the number from the month before. Three of them fail only for that.
- Sums and rates are sometimes calculated from the wrong date column or the wrong items. Silent SQL error checks arrive in milestone 10.
- When a query returns no rows, the system says "not enough evidence" and does not try again (`sql-document-08`, `ambiguous-03`).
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

### 2026-12-23, milestone 5
Added a planner built with LangGraph, fixed formats with one retry, query repair and a limit of 8 steps.

- Full run: `evals/results/2026-12-23T053737Z-b60faf1-planner.json`, on the host of a Linux cloud container with the databases in Docker
- An earlier full run stopped at question 9 because Gemini's daily limit was used up. It was started again from the beginning, and nothing from it was saved
- `make test`: 96 passed on a fresh `git clone`
- `make lint`: passed on a fresh `git clone`

### 2026-12-23, milestone 6
Added a locked container for Python, a calculation step, and rewriting of follow-up questions. A separate step that splits questions was not built, because the planner already handles them.

- Full runs: `evals/results/2026-12-23T080602Z-1098108-agent.json` and `evals/results/2026-12-23T082424Z-f80f6f7-agent.json`, on the host of a Linux cloud container with the databases in Docker
- 20 break-out attempts blocked, each for the expected reason
- `make test`: 130 passed on a fresh `git clone`
- `make lint`: passed on a fresh `git clone`
- `make up`: all 6 services healthy, and the backend could run a program in the sandbox
