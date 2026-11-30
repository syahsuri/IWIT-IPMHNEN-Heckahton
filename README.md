# IWIT — Illegal Web Intelligence Tracker

Internal research management tool for a website-legality research competition team
(up to four members). Python (FastAPI) backend, React frontend, CSV files as the only
persistent storage — no database.

> IWIT records the team's **internal** assessments and the organizers' **official**
> decisions separately. It never classifies a site as illegal on its own, never automates
> the official submission form, and never claims a URL is globally unclaimed.

## Status

| Phase | Scope | State |
|---|---|---|
| 1 | Architecture, environment, app skeleton | ✅ done |
| 2 | CSV storage engine, URL normalization, backups, consistency checker | ✅ done |
| 3 | REST APIs and business logic | next |
| 4–9 | UI, workflows, scoring, import/export, polish | planned |

## Requirements

* Python 3.12+
* Node.js 20+ (tested with 22)

## Setup (once)

```bash
# Backend
cd backend
python -m venv .venv             # must be Python 3.12+
.venv\Scripts\activate           # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt

# Frontend
cd ../frontend
npm install
```

> On this machine the system Python is 3.10, so a project-local Python 3.12 was installed
> into `.tools/python/` and `backend/.venv` was created from it. Keep `.tools/` — the venv
> depends on it. Deleting both folders and recreating the venv with any Python 3.12+ also works.

## Run (two terminals)

```bash
# Terminal 1 - API on http://127.0.0.1:8000  (docs: /docs)
cd backend
.venv\Scripts\activate
uvicorn app.main:app --reload

# Terminal 2 - UI on http://localhost:5173  (proxies /api to the backend)
cd frontend
npm run dev
```

CSV files are created in `data/` on first start.

## Tests

```bash
cd backend
.venv\Scripts\activate
pytest
```

## Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `IWIT_DATA_DIR` | `<repo>/data` | Location of CSV files and backups |
| `IWIT_TIMEZONE` | `Asia/Jakarta` | Zone applied to timestamps entered without an offset |
| `IWIT_BACKUP_RETENTION` | `50` | Backups kept per table |
| `IWIT_LOCK_TIMEOUT` | `10` | Seconds to wait for a table lock |
| `IWIT_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins |
| `IWIT_BACKEND_URL` (frontend) | `http://127.0.0.1:8000` | Vite dev proxy target |

See [docs/architecture.md](docs/architecture.md) for storage guarantees and URL-rule decisions.
