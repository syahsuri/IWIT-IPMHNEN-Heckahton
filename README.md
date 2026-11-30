# IWIT — Illegal Web Intelligence Tracker

Internal research management tool for a website-legality research competition team of up to
four people. It collects candidate websites, keeps their evidence traceable, normalizes URLs with
the organizer's rules, catches internal duplicates, tracks what was submitted on the official
form and what the organizers decided, and calculates confirmed points.

**Stack:** Python 3.12 · FastAPI · Pydantic · Pandas · OpenPyXL — React · TypeScript · Vite ·
Tailwind CSS · shadcn/ui · TanStack Query/Table · Recharts · Framer Motion.
**Storage:** CSV files only (no database); Excel for import, export and reports.

> **Ground rules built into the app**
> - The team's **internal** assessment and the organizers' **official** decision are kept
>   separate. A candidate can only be approved once evidence is documented.
> - IWIT never classifies a site as illegal by itself, never visits candidate websites, never
>   automates or contacts the official submission form, and never claims a URL is "available"
>   globally — duplicate checks cover the team's own records only.
> - Only officially **Valid** entries score. Tie-breaks use the **submission** time of the entry
>   that produced the final point, not the review time.

---

## Quick start

Requirements: **Python 3.12+** and **Node.js 20+** (tested with Node 22).

```bash
# one-time setup
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cd ../frontend
npm install
```

Run in two terminals:

```bash
# Terminal 1 — API on http://127.0.0.1:8000 (interactive docs at /docs)
cd backend
.venv\Scripts\activate
uvicorn app.main:app --reload

# Terminal 2 — app on http://localhost:5173
cd frontend
npm run dev
```

Open **http://localhost:5173**. The `data/` folder and its CSV files are created on first start.
Then follow the [user guide](docs/user-guide.md): add team members, pick yourself in
**“Who is working?”**, and start recording candidates.

> `requirements.txt` is enough to run the app; `requirements-dev.txt` adds `pytest`.

## What's in the app

| Page | What it does |
|---|---|
| **Dashboard** | Confirmed points (Valid only) and the final-point submission time; official outcome split; research pipeline (internal); submission timeline; points over time; categories; review stages; team performance. Every chart has a table view. Tiles open the matching filtered list. |
| **Candidates** | Server-side paged table with search, filters, sorting and bulk assignment; filter state lives in the URL. Add/edit with live URL normalization and internal-duplicate warnings. Import (CSV/Excel with preview) and export. |
| **Candidate detail** | Investigation facts, internal assessment (evidence gate), read-only official status, evidence records with screenshot/PDF upload, duplicate records, activity. The suspect URL is shown as text, never as a clickable link. |
| **Submissions** | Score panel with the tie-break reference; submissions table with inline official status; **Ready to submit** queue (copy URL → submit on the official form → record); scoring chronology. |
| **Research** | Lawful-research rules, registry of public sources, research categories with counts and assigned members. |
| **Team** | Up to four members with roles, assigned categories and per-person results. |
| **Reports** | CSV/Excel reports: full dataset, internal duplicates, submissions by status, researcher performance, scoring summary, complete workbook. |
| **System** | Data check with one-click repairs, backups and snapshot restore (with undo), activity log, storage info. |

Top bar on every page: **Check a URL** (normalize + internal duplicate lookup), **Who is
working?** (attributes changes in the activity log), light/dark theme.

## Data, backups and recovery

```
data/
  candidates.csv  submissions.csv  team_members.csv
  evidence.csv    research_sources.csv  activity_logs.csv
  backups/<table>/<timestamp>__<reason>.csv     automatic + manual backups
  evidence_files/<EVD-id>/…                      uploaded screenshots / PDFs
  .imports/                                      import previews awaiting confirmation (24 h)
  .locks/                                        lock files for safe concurrent writes
```

- The **CSV files are the source of truth**. They are plain UTF-8 and can be read by any tool.
- Writes are atomic and locked, so a crash or two people saving at once cannot corrupt a file.
  If a teammate saved a record after you opened it, your save is refused instead of silently
  overwriting theirs.
- Backups are taken automatically before deletes, imports, repairs and restores (50 kept per
  table). Use **System → Back up all tables** before risky work; **Restore all** rolls every
  data table back to that point and can itself be undone in one step. The activity log is
  never rolled back.
- If you edit a CSV by hand, run **System → Data check** afterwards. Unreadable rows are kept
  in a `pre-repair` backup before the file is rewritten.
- Close a CSV in Excel before working in IWIT — Excel locks open files (see troubleshooting).
- To move or back up everything, copy the whole `data/` folder while the API is stopped.

## Configuration

Environment variables (all optional):

| Variable | Default | Purpose |
|---|---|---|
| `IWIT_DATA_DIR` | `<repo>/data` | Where CSV files, backups and evidence files live |
| `IWIT_TIMEZONE` | `Asia/Jakarta` | Timezone for display, reports and times entered without an offset |
| `IWIT_BACKUP_RETENTION` | `50` | Backups kept per table |
| `IWIT_LOCK_TIMEOUT` | `10` | Seconds to wait for a busy table before answering "busy" |
| `IWIT_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Browser origins allowed to call the API directly |
| `IWIT_BACKEND_URL` (frontend) | `http://127.0.0.1:8000` | Where the Vite dev server forwards `/api` |

Example (PowerShell): `$env:IWIT_DATA_DIR = "D:\competition-data"; uvicorn app.main:app --reload`

## Troubleshooting

| Symptom | Fix |
|---|---|
| Sidebar shows **API offline** | Start the backend (Terminal 1). If it runs on another port, start the frontend with `IWIT_BACKEND_URL` set to it. |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | Run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or skip activation and run `.venv\Scripts\uvicorn.exe app.main:app --reload`. |
| Port 8000 or 5173 already in use | `uvicorn app.main:app --reload --port 8001` and start the frontend with `IWIT_BACKEND_URL=http://127.0.0.1:8001`; Vite picks the next free port automatically. |
| “Could not save 'candidates.csv': the file is open in another program” | Close the file in Excel (it locks open CSVs), then retry. Nothing was written. |
| “… is locked by another operation; try again shortly” (503) | Another save or import is running; retry in a moment. |
| Data check shows errors after a hand edit | Fix the reported line in the CSV, use the repair buttons, or restore a backup on the System page. |
| Times look shifted | Set `IWIT_TIMEZONE` to the team's timezone and restart the API. |
| `python -m venv` makes a 3.10/3.11 venv | Install Python 3.12+ and create the venv with it (`py -3.12 -m venv .venv` on Windows). |

## Tests

```bash
# backend — 312 tests: URL rules, storage, API, import/export, recovery
cd backend
.venv\Scripts\activate
pytest

# frontend — 141 tests: pages, dialogs, accessibility (axe); then type-check and build
cd frontend
npm test
npm run typecheck
npm run build
```

## Project structure

```
backend/
  app/
    main.py, config.py, dependencies.py, api_errors.py
    models/      CSV record schemas (one row each) and the table registry
    schemas/     request/response models
    routers/     candidates, evidence, submissions, team, research, urls, dashboard, reports, system
    services/    url_normalizer, csv_storage, backup_service, consistency, repair_service,
                 candidate/submission/team/evidence/research/dashboard services,
                 scoring_engine, duplicate_detector, excel_service, import_service, report_service
    utils/       atomic file writes
  tests/
frontend/
  src/
    pages/       one file per screen
    components/  layout, dashboard, candidates, evidence, submissions, ui (shadcn)
    hooks/ lib/ services/ types/
data/            created at runtime (see above)
docs/
  user-guide.md      how the team uses IWIT during the competition
  architecture.md    design decisions, rules, storage guarantees, performance
```

## API

Interactive documentation: **http://127.0.0.1:8000/docs**. Errors always return
`{"detail": "...", "code": "..."}` (validation errors add `errors: [{field, message}]`).
Send `X-Actor: <member name>` to attribute changes in the activity log.

| Area | Endpoints |
|---|---|
| Dashboard | `GET /api/dashboard` |
| Candidates | `GET/POST /api/candidates`, `GET/PATCH/DELETE /api/candidates/{id}`, `PATCH /api/candidates/bulk`, `GET /api/candidates/facets`, `GET /api/candidates/duplicates` |
| Evidence | `GET/POST /api/candidates/{id}/evidence`, `PATCH/DELETE /api/evidence/{id}`, `POST/GET /api/evidence/{id}/file` |
| Submissions | `GET/POST /api/submissions`, `GET/PATCH/DELETE /api/submissions/{id}`, `PATCH /api/submissions/{id}/status`, `GET /api/submissions/score` |
| Team | `GET/POST /api/team`, `PATCH/DELETE /api/team/{id}` |
| Research sources | `GET/POST /api/research/sources`, `PATCH/DELETE /api/research/sources/{id}` |
| URL tools | `POST /api/urls/normalize`, `POST /api/urls/check`, `POST /api/urls/check-batch` |
| Import | `POST /api/import/candidates/preview` (multipart), `POST /api/import/candidates/commit`, `GET /api/import/candidates/template?format=csv\|xlsx` |
| Reports | `GET /api/reports`, `GET /api/reports/{key}?format=csv\|xlsx` |
| System | `GET /api/system/info`, `GET /api/system/consistency`, `POST /api/system/repair`, `GET/POST /api/system/backups`, `GET /api/system/backups/{table}/{file}`, `POST /api/system/restore`, `POST /api/system/restore-snapshot`, `GET /api/activity` |

`PATCH /api/candidates/{id}` and `PATCH /api/submissions/{id}` accept `X-Expected-Updated-At`;
a stale version is refused with `409 edit_conflict`.
