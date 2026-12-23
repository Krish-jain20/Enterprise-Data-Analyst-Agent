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

## 2026-12-22, Models: Gemini 3.5 Flash-Lite and gemini-embedding-001
- Problem: a full run needs about 100 chat calls, and we want to pay nothing.
- Options: larger Gemini models have a much lower free daily limit; Groq's free limits are low too.
- Choice and why: `gemini-3.5-flash-lite` for answers and `gemini-embedding-001` for search, both on the free tier.
- What would change our mind: a stronger model that fits the budget. It must then be compared on the same questions.

## 2026-12-22, The baseline makes two model calls, not one
- Problem: the brief says one call, but the model must see the query result before it can answer.
- Choice and why: one call writes the SQL and one writes the answer. The owner approved this.

## 2026-12-22, Never improve the baseline
- Problem: later versions are compared with it.
- Choice and why: its prompts and settings stay as they are, even where we can see how to do better. Improvements go into new versions.

## 2026-12-22, AI-written SQL runs as a user that can only read
- Problem: a model can write harmful SQL, by mistake or because of a prompt injection.
- Choice and why: `analyst_readonly` has SELECT permission on the tables and nothing else, a 10-second limit and a row limit. Grading uses the same user. Tests try to delete, create, read server files and run programs, and all fail.
- What would change our mind: nothing. Milestone 14 adds region limits and an SQL allow-list on top.

## 2026-12-22, Simple retries in the gateway now, not in milestone 12
- Problem: in the first smoke run, 2 of 10 questions failed because the provider was overloaded, which would make the system look worse than it is.
- Choice and why: wait 2, 8 and 20 seconds and try again, only for temporary errors. Health tracking and a fallback model stay in milestone 12.
- Measured effect: `evals/results/2026-12-22T231628Z-10e7cdd-dirty-baseline-smoke.json` is the run before retries.

## 2026-12-22, Cached replies do not count as fast or free
- Problem: a cache would make speed and cost look better than they are.
- Choice and why: `make eval` ignores saved chat replies. If a run does use them, it reports the number of cached calls, the original cost and no timing.

## 2026-12-23, Search improvements: what stayed and what went
- Problem: the baseline found 23 of 25 expected pages, but the expected page was first for only 12.
- Options tested: document titles in each chunk, hybrid search (meaning plus exact words), current versions only, whole pages instead of chunks, and reranking.
- Choice and why: keep all except whole pages. Whole pages left the ranking the same (MRR 0.83 before, 0.82 after), so the code was removed. We did not test whether they help the wording of answers.
- Titles alone lowered recall from 23 to 21, because monthly reviews crowded out other documents. They stay because removing them from the combined search lowers recall from 25 to 22.
- Measured effect: `evals/results/2026-12-22T235901Z-8dd232b-retrieval.json`, with whole pages `2026-12-22T235202Z-b74e88c-retrieval.json`, and with one part removed `2026-12-22T235633Z-c93ef4e-retrieval-without-one.json`.
- What would change our mind: worse results on the held-out questions.

## 2026-12-23, Keep reranking, for now
- Problem: reranking adds a model call to every question.
- Choice and why: it puts the expected page first for 24 of 25 questions instead of 17. It adds about 0.9 seconds to search and raises the cost of a full run from $0.069 to $0.097.
- Measured effect: in the full test, failures went from 19 to 18, which could be chance. So ranking improved on the dev questions, but better answers are not shown.
- What would change our mind: repeated runs (milestone 11) that show no gain in answers.

## 2026-12-23, Rerank with Gemini, not with a local model
- Options: a small local reranking model, or the chat model we already use.
- Choice and why: the chat model needs no download and no new library.
- What would change our mind: a need for faster or cheaper reranking.

## 2026-12-23, Our own word vectors for hybrid search
- Problem: Qdrant's ready-made word search needs another library and a model download.
- Choice and why: BM25 is about 20 lines, needs no new library and is easy to explain. Qdrant adds the word rarity and merges the two rankings.

## 2026-12-23, Use a planner that chooses the tools
- Problem: one fixed path (search, query, answer) skipped the database for 6 of the 10 questions that need data and documents.
- Options: a better prompt for the fixed path, or a planner that lists the steps first.
- Choice and why: a planner in LangGraph. The steps can be shown to the user, and later agents (Python, verifier) are new nodes in the same graph.
- Measured effect: `evals/results/2026-12-23T053737Z-b60faf1-planner.json`. All 10 of those questions now query the database. Passes went from 21 to 23, which could be chance, and failures stayed at 18. The cost of a run rose from $0.097 to $0.136.
- What would change our mind: repeated runs (milestone 11) that show no gain in correct answers.

## 2026-12-23, Retries count as steps
- Problem: a repair loop could run for a long time and use up the free calls.
- Choice and why: every search, query and retry counts towards 8 steps, and one query gets at most two retries. After that the system answers with the evidence it has.
- What would change our mind: real questions that need more than 8 steps.

## 2026-12-23, Repair only queries that PostgreSQL refuses
- Problem: a query can be broken, or it can run and give a wrong number.
- Choice and why: only an error starts a repair, because the message says what to fix. Wrong numbers need other checks, which arrive in milestone 10. If the database cannot be reached, the system stops, because a new query cannot fix that.
- What would change our mind: milestone 10 results.

## 2026-12-23, A run stops when the daily limit is used up
- Problem: Gemini allows 500 free calls a day. Refused calls were counted as wrong answers.
- Choice and why: stop at once and save nothing, so a results file never mixes real answers with refused calls.
- What would change our mind: a paid plan.

## 2026-12-23, Run the AI's Python in a locked container
- Problem: code written by an AI can be wrong or harmful, so it must not run next to our keys and databases.
- Options: a filter that blocks dangerous words, a paid sandbox service, or a separate container.
- Choice and why: a separate container with no network, no keys, a read-only disk, and limits on time, memory, output and processes. Filters are easy to trick, and a service costs money. Each program runs as a user without rights, and the app talks to the container through a socket file.
- Measured effect: 20 break-out attempts in `backend/tests/test_sandbox.py`, each blocked for the expected reason.
- What would change our mind: a public site with untrusted users. The container shares the computer's kernel, so a kernel bug could still break out. gVisor or a small virtual machine is stronger.

## 2026-12-23, Programs get the data as variables, never through the prompt
- Problem: on `calc-02` the system gave a confident wrong answer (41 sellers, not 123). Results were cut at 200 rows, and the AI typed the numbers it could see into its program.
- Choice and why: a program gets up to 10,000 rows in variables called `rows_1`, `rows_2` and so on. The AI sees only 5 sample rows and the total number, so it cannot copy the data.
- Measured effect on the 3 calculation questions: 2 passed without Python (`2026-12-23T061902Z-f7fd66d`, the planner of milestone 5 with the new questions), 2 with the first version (`062000Z-4599606`), 1 with an unclear data format (`062148Z-3e3aa82`), and 3 in both runs of the final version (`062501Z` and `062604Z`, both `acbfb30`).
- What would change our mind: only 3 questions, so this is a first sign and not proof.

## 2026-12-23, No separate step to split questions
- Problem: the roadmap has a step that splits a question with several parts.
- Choice and why: the planner already does it, because it can plan steps for each part. In the "before" run it failed only 1 of 5 multi-part questions. A splitter would add a model call to every question. We added one rule to the planner's prompt instead. That did not help: 1 of 5 failed right after the change, and 2 of 5 with the final code, which could be chance.
- What would change our mind: multi-part questions that need separate answers or different behaviour for each part.

## 2026-12-23, Rewrite a question only when there is a chat
- Problem: "And for the south?" means nothing without the question before it.
- Choice and why: one extra model call turns it into a full question, and every later step uses that. A first question skips this call. The full question is saved with the answer, so a wrong rewrite is easy to see.
- What would change our mind: long chats, where the whole history no longer fits.

## 2026-12-23, Keep the Python step, although the main score does not show a gain
- Problem: we remove what does not help. In the 50 questions, Python ran for only one question, and that one did not need it.
- Choice and why: keep it for now. The 50 questions contain nothing that is hard in SQL, so they cannot show its value. On 3 questions made for it, passes went from 2 to 3. It costs nothing when it is not used.
- Measured effect: 20 and 22 passes in two runs of the same code, against 23 for the planner without Python. The two runs differ from each other on 9 questions, so this is not proof that it hurts.
- What would change our mind: repeated runs (milestone 11) where the planner without Python scores better.
