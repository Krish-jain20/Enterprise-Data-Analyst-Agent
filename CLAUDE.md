# Enterprise Data Analyst Agent

An employee asks a business question. The system answers from the company's SQL database and documents, and shows proof for every claim. If the evidence is weak it asks a clarifying question or says "not enough evidence".

This is a portfolio project for AI engineer roles. The owner must be able to explain every part in an interview, so clear code and honest measurements matter more than the number of features.

## Read before working
- `docs/SPEC.md`: what we are building, architecture, data, security
- `docs/ROADMAP.md`: milestones and what "done" means for each
- `docs/EVALS.md`: test set, metrics, CI gate. Read before touching `evals/`
- `docs/FRONTEND.md`: pages, design rules, UI libraries. Read before touching `frontend/`
- `docs/PROGRESS.md`: current milestone, last results, known problems. Read at the start of every session

## Rules with no exceptions
1. **Never invent a result.** Every number in the README, UI or docs comes from a file in `evals/results/` written by a real run. If it has not been measured, show "Not measured yet".
2. **Never edit a test question, expected answer or threshold to make a score pass.** Fix the system, or tell me the question is wrong and wait.
3. **Work on one milestone at a time**, the one named in `docs/PROGRESS.md`. Do not start the next without my OK.
4. **Measure before and after** each retrieval, agent or prompt change. If it does not help, remove it and record that in `docs/DECISIONS.md`.
5. The SQL agent only uses the read-only database role. Agents never get write access.
6. No secrets in the repo, logs, traces or frontend. Use `.env`, and keep `.env.example` current.
7. Synthetic data is always labelled synthetic, in the data, the docs and the UI.

## Stack
- Backend: Python 3.12, FastAPI, LangGraph, Pydantic, SQLAlchemy, LiteLLM
- Data: PostgreSQL, Qdrant, Redis
- Quality: pytest, ruff, mypy, Langfuse, GitHub Actions
- Frontend: Next.js (App Router), TypeScript, Tailwind, shadcn/ui, Motion
- Local run: Docker Compose

Ask before adding a dependency that is not listed here or in `docs/FRONTEND.md`.

## Layout
```
backend/app/{api,agents,retrieval,sql,gateway,security,observability}/
backend/tests/
data/{seed,documents,semantic_layer}/
evals/{datasets,runners,judges,redteam,results}/
frontend/
docs/
```

## Commands
Create these in milestone 0 and keep them working:
- `make up`: start everything
- `make seed`: load the database and index the documents
- `make test`: unit and integration tests
- `make lint`: ruff, mypy, eslint, tsc
- `make eval`: full evaluation, writes to `evals/results/`
- `make eval-smoke`: small fast subset
- `make redteam`: attack suite

## How to work
- For each milestone, give me a short plan first and wait for my OK.
- Write the check first (test or eval case), then the code.
- "Done" means the milestone's acceptance checks ran in this session and you show me the real output.
- Prefer simple code. No abstraction until the second use.
- When a milestone ends: update `docs/PROGRESS.md`, add decisions to `docs/DECISIONS.md`, and commit with a clear message.
- Then explain in 5 to 8 plain sentences what was built, why, and one question an interviewer might ask about it.
- If something fails twice, stop and tell me what you tried instead of adding workarounds.
