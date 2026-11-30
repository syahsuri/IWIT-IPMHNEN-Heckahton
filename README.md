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
| 3 | REST APIs and business logic (incl. scoring engine) | ✅ done |
| 4 | React dashboard and navigation | ✅ done |
| 5 | Candidate management and investigation workflows (UI) | ✅ done |
| 6 | Submission tracker UI and scoring views | next |
| 7–9 | Excel/CSV import/export + reports, testing, polish | planned |

## Frontend

* Sidebar navigation, light theme by default with a dark theme toggle (remembered per browser).
* **Acting as** picker in the top bar: the chosen team member is sent as `X-Actor`.
* **Check a URL** box in the top bar: competition normalization + internal duplicate lookup.
  It never claims a URL is globally available.
* Dashboard: confirmed points (Valid only) with the final-point submission time for
  tie-breaks, official outcome split, internal research pipeline, submission timeline,
  cumulative points, category and review-stage distribution, team performance. Every chart
  has a **Table** view; data refreshes every 30 s.
* **Candidates**: server-side paged table with search, filters (category, researcher,
  review status, official status, priority, evidence quality, internal duplicates) and
  sortable columns. The list state lives in the URL, so views can be bookmarked and shared.
  Add/edit with live URL normalization and an internal-duplicate warning ("Save anyway"
  records a flagged duplicate). Delete asks for confirmation. Select rows to bulk-assign a
  researcher, category, priority or review status.
* **Candidate detail**: investigation facts, internal assessment (quick review-status change,
  blocked until evidence exists for Approved / Ready to Submit), read-only official status
  with its submissions, evidence records with screenshot/PDF upload, internal duplicate
  records and an activity trail. The suspect URL is shown as text with a copy button and is
  never rendered as a clickable link.
* **Team**: up to four members, stats per member, add / edit (renames cascade) / remove.
* **Research**: lawful-research rules, public-source registry (search, filter by type,
  add / edit / delete) and research categories with candidate counts and assigned members.
* Sections not built yet say so plainly instead of showing sample data.

```bash
cd frontend
npm test            # Vitest + Testing Library
npm run typecheck
npm run build
```

## API overview

Interactive docs: http://127.0.0.1:8000/docs. All errors return `{"detail": "...", "code": "..."}`
(validation errors add `errors: [{field, message}]`). Send `X-Actor: <member name>` to attribute
changes in the activity log.

| Area | Endpoints |
|---|---|
| Dashboard | `GET /api/dashboard` |
| Candidates | `GET/POST /api/candidates`, `GET/PATCH/DELETE /api/candidates/{id}`, `PATCH /api/candidates/bulk`, `GET /api/candidates/facets`, `GET /api/candidates/duplicates` |
| Evidence | `GET/POST /api/candidates/{id}/evidence`, `PATCH/DELETE /api/evidence/{id}`, `POST/GET /api/evidence/{id}/file` |
| Submissions | `GET/POST /api/submissions`, `GET/PATCH/DELETE /api/submissions/{id}`, `PATCH /api/submissions/{id}/status`, `GET /api/submissions/score` |
| Team | `GET/POST /api/team`, `PATCH/DELETE /api/team/{id}` |
| Research sources | `GET/POST /api/research/sources`, `PATCH/DELETE /api/research/sources/{id}` |
| URL tools | `POST /api/urls/normalize`, `POST /api/urls/check`, `POST /api/urls/check-batch` |
| System | `GET /api/system/info`, `GET /api/system/consistency`, `GET/POST /api/system/backups`, `POST /api/system/restore`, `GET /api/activity` |

Candidate list supports `page`, `page_size` (≤200), `search`, repeatable filters (`category`,
`researcher`, `internal_status`, `submission_status`, `priority`, `evidence_quality`),
`duplicates_only`, `sort` and `order`.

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
