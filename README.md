# Enterprise Data Analyst Agent

An employee asks a business question in plain English. The system answers from the company's SQL database and documents, and shows proof for every claim. If the evidence is weak, it asks a clarifying question or says "not enough evidence".

**Status: in development.** The project skeleton runs (milestone 0). There is no AI in it yet. Progress is in [docs/PROGRESS.md](docs/PROGRESS.md).

**Results:** Not measured yet.

## Run it

You need Git, `make` and [Docker Desktop](https://www.docker.com/products/docker-desktop/). You do not need an API key.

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
| `make down` | Stop everything and keep the data |
| `make logs` | Follow the logs |
| `make test` | Run the backend tests against real databases |
| `make lint` | Check style and types with ruff, mypy, eslint and tsc |

`make seed`, `make eval`, `make eval-smoke` and `make redteam` stop with an error that names the milestone that will build them.

**If a port is already in use**, change `BACKEND_PORT` or `FRONTEND_PORT` in `.env` and run `make up` again.

## What runs

| Service | Job |
|---|---|
| Frontend (Next.js) | The web page |
| Backend (FastAPI) | The API. `GET /health` reports whether each database is reachable |
| PostgreSQL | Orders and refunds, from milestone 1 |
| Qdrant | Document search, from milestone 3 |
| Redis | Not used yet. Planned for caching and rate limits |

The project brief is in [docs/SPEC.md](docs/SPEC.md) and [docs/ROADMAP.md](docs/ROADMAP.md).
