# Enterprise Data Analyst Agent

An employee asks a business question in plain English. The system answers from the company's SQL database and documents, and shows proof for every claim. If the evidence is weak, it asks a clarifying question or says "not enough evidence".

**Status: in development.** A planner chooses between database queries and document search, and repairs broken queries (milestone 5). Safe calculations and the answer checker come next. Progress is in [docs/PROGRESS.md](docs/PROGRESS.md).

**Results** on the 50 dev questions, one run each:

| Version | Pass | Fail | Not graded yet | Expected documents cited |
|---|---|---|---|---|
| [Baseline](evals/results/2026-12-22T233314Z-011863c-baseline-rescored.json) | 20 | 22 | 8 | 15/22 |
| [Better search](evals/results/2026-12-23T001108Z-8dd232b-better-search-rerank.json) | 21 | 18 | 11 | 20/22 |
| [Planner](evals/results/2026-12-23T053737Z-b60faf1-planner.json) | 23 | 18 | 9 | 20/22 |

"Not graded yet" means the code checks passed but the wording still needs a judge. The differences in passes are too small to call an improvement from one run.

## Run it

You need Git, `make` and [Docker Desktop](https://www.docker.com/products/docker-desktop/). `make up` and `make test` do not need an API key.

- **Windows:** install WSL2 by running `wsl --install` in PowerShell, then turn on WSL integration in Docker Desktop (Settings > Resources > WSL integration). Run every command below in the Ubuntu terminal, and clone into your Ubuntu home folder, not `C:\`. If `make` is missing, run `sudo apt install make`.
- **Mac:** if `make` is missing, run `xcode-select --install`.
- **Linux:** Docker Engine with the Compose plugin also works.

```bash
git clone https://github.com/krish-jain20/enterprise-data-analyst-agent.git
cd enterprise-data-analyst-agent
make up
```

The first run takes a few minutes because it downloads the images. Then open http://localhost:3000. The page lists each service and whether it is up.

| Command | What it does |
|---|---|
| `make up` | Start everything and wait until it is healthy |
| `make seed` | Load the Olist data and create the synthetic refunds and documents |
| `make eval` | Run every dev question and save the scores in `evals/results/`. Takes about 20 minutes and 200 of Gemini's 500 free calls a day, because the free tier limits calls per minute |
| `make eval-smoke` | Run a small, fast subset of the questions |
| `make eval-retrieval` | Measure document search alone, one improvement at a time |
| `make rescore FILE=...` | Grade the answers in a results file again, with no AI calls |
| `make down` | Stop everything and keep the data |
| `make logs` | Follow the logs |
| `make test` | Run the tests against real databases |
| `make lint` | Check style and types with ruff, mypy, eslint and tsc |

`make redteam` stops with an error, because it is built in milestone 14.

**If a port is already in use**, change `BACKEND_PORT` or `FRONTEND_PORT` in `.env` and run `make up` again.

## Data

1. Download the [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) from Kaggle (free account).
2. Unzip the 9 CSV files into `data/raw/`. Git ignores this folder.
3. To search documents and run evaluations, create a free key in [Google AI Studio](https://aistudio.google.com/apikey) and set `GEMINI_API_KEY` in `.env`. Google may use free-tier data to improve its products, which is fine here because the data is public or synthetic.
4. Run `make seed`. You can run it again at any time: it rebuilds the same data.

- **Real:** Olist's anonymised orders from 2016 to 2018. The dataset is by Olist, and its licence is on the Kaggle page.
- **Synthetic:** the `refunds` table and every PDF in `data/documents/`. They describe a fictional company, Verde Market, and are not about Olist.

[data/DATA_REPORT.md](data/DATA_REPORT.md) lists the row counts, known quirks and proof that each planted change shows in the data.

**After pulling new code**, compare your `.env` with `.env.example` and copy any new lines.

## What runs

| Service | Job |
|---|---|
| Frontend (Next.js) | The web page |
| Backend (FastAPI) | The API. `GET /health` reports whether each database is reachable |
| PostgreSQL | Orders and refunds |
| Qdrant | Document search, by meaning and by exact words |
| Redis | Saves model replies so repeated calls are free |
| Sandbox | Runs small Python programs that the AI writes, with no internet, no keys and no database |

The project brief is in [docs/SPEC.md](docs/SPEC.md) and [docs/ROADMAP.md](docs/ROADMAP.md).
