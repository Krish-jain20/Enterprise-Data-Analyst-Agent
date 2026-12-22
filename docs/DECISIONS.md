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
