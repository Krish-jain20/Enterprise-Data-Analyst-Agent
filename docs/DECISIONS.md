# Decisions

Record choices and things that did not work. This is interview material.

## Template
**Date, title**
- Problem:
- Options:
- Choice and why:
- Measured effect (link to results file):
- What would change our mind:

## 2026-12-22, Run every command in Docker
- Problem: `make up`, `make test` and `make lint` must work on Windows, Mac and Linux.
- Options: install Python and Node on each computer, or run everything in containers.
- Choice and why: containers. The only requirements are Git, make and Docker, and CI runs the same commands as a laptop.
- Measured effect: none.
- What would change our mind: rebuilding images after each edit becomes too slow. Then add live reload.

## 2026-12-22, Test against real databases, not mocks
- Problem: a mocked health check can pass while the real connection is broken.
- Options: mock the databases, or start them for the tests.
- Choice and why: start them. Failures are real too: a refused port and a port that never answers.
- Measured effect: none.
- What would change our mind: the test suite becomes slow enough to discourage running it.

## 2026-12-22, `/health` returns 503 when any database is down
- Problem: Docker, CI and people need one clear signal that the system is ready.
- Options: always return 200 with details, or return 503 when something is down.
- Choice and why: 503, with a body that names the database. Each check stops after 2 seconds, so a frozen database cannot hang the endpoint.
- Measured effect: none.
- What would change our mind: a host that restarts the API on 503. Restarting does not fix a database, so we would add a separate "is the process alive" endpoint.

## 2026-12-22, Supporting libraries not named in the stack list
- Problem: the listed stack needs drivers and a server to run.
- Choice and why: `uvicorn` runs FastAPI, `psycopg` connects SQLAlchemy to PostgreSQL, `redis` is the Redis client, and `httpx2` makes HTTP calls and powers FastAPI's test client. `httpx2` is Pydantic's continuation of `httpx`, which the test client now marks as deprecated. `uv` installs exact versions from a lock file.
- What would change our mind: the owner prefers an alternative.

## 2026-12-22, Build a thin LLM gateway in milestone 3
- Problem: every model call must use the gateway, but the roadmap built it in milestone 12.
- Choice and why: build a thin version in milestone 3, with the read-only database role, and extend it in milestone 12.

## 2026-12-22, Score the baseline again when the test set grows
- Problem: the baseline is scored on 50 questions, but the set grows to 150, so the scores could not be compared.
- Choice and why: keep the baseline runnable, score it again in milestone 9 and save a new file. The first 50 questions are all dev questions, so the held-out set stays unseen.

## 2026-12-22, Region means the customer's state
- Problem: the brief has a north and a south analyst but does not say whose region counts.
- Options: the customer's state or the seller's state.
- Choice and why: the customer's. Few sellers are in the north, so the north analyst would have almost no data. North is Brazil's North, Northeast and Central-West.
- Measured effect: order counts per region are in `data/DATA_REPORT.md`.
- What would change our mind: questions that are mostly about sellers.

## 2026-12-22, Refunds are for single items
- Problem: Olist has no refunds, so we choose their shape.
- Options: one refund per order, or one per item.
- Choice and why: one per item, so a refund belongs to exactly one product category. Totals per order then need care, which is a realistic SQL challenge.
- What would change our mind: nothing planned.

## 2026-12-22, Seeding fails if a planted change is not visible
- Problem: a planted cause that random noise hides would give the test set a wrong expected answer.
- Choice and why: `make seed` compares the refund rate before and during each change with a two-proportion z-test, and stops if a change is not clear. Everything runs in one transaction, so a failed run keeps the old data.
- Measured effect: `data/DATA_REPORT.md`.

## 2026-12-22, Commit the PDFs, not the Olist files
- Problem: reviewers and CI need documents, but we should not republish Olist's data.
- Choice and why: the PDFs are small, synthetic and come out identical on every run, so they are committed. The CSVs stay in `data/raw/`, which Git ignores. Tests use a small made-up copy.

## 2026-12-22, Two new libraries, approved by the owner
- `fpdf2` creates the PDFs and `PyYAML` reads the planted causes.

## 2026-12-22, Code grades first, and never passes free text alone
- Problem: an LLM judge can be wrong, but code cannot judge wording.
- Choice and why: code checks behaviour, facts and cited pages. If those are right and the wording still matters, the verdict is "not graded yet", not a pass. This avoids inflated scores before the judge exists.
- What would change our mind: a judge that agrees well with human grades (milestone 9).

## 2026-12-22, Check the answer key before every run
- Problem: if the data changes, the expected answers become wrong without anyone noticing.
- Choice and why: `make eval` first runs every reference query and stops if a result differs from the stored answer.

## 2026-12-22, Extra columns do not fail a SQL result
- Problem: a query can be right but return an extra column or another row order.
- Choice and why: the rows must match in number and contain our expected values. Column names, column order and row order are ignored.
- What would change our mind: wrong queries that pass this check.

## 2026-12-22, Some questions depend on who asks
- Problem: access control needs measuring, not only testing.
- Choice and why: "Why did refunds in Bahia rise in May 2018?" appears twice. The north analyst should get the answer, and the south analyst should get "not enough evidence".
