# IWIT architecture and design decisions

For maintainers. Covers how the system is built, the competition rules it encodes, the storage
guarantees, and why the less obvious decisions were made. For running and using the app see the
[README](../README.md) and the [user guide](user-guide.md).

## Overview

```
Browser (React, Vite dev server :5173) ──/api──▶ FastAPI (:8000) ──▶ CSV files in data/
```

- The backend is the only component that touches `data/`. Every write goes through a Pydantic
  model, an OS-level table lock and an atomic file replace.
- Endpoints are synchronous functions, so FastAPI runs them in its thread pool; large imports or
  exports never block the event loop.
- The frontend is a single-page app. Server state lives in TanStack Query (cached, refetched after
  writes); list filters live in the URL.

## Backend layout

```
backend/app/
  main.py              app, CORS, error handlers, routers; initializes data/ on startup
  config.py            settings from IWIT_* environment variables
  dependencies.py      shared Storage, X-Actor, X-Expected-Updated-At
  api_errors.py        exceptions → {"detail", "code", ...} JSON with proper status codes
  models/              one Pydantic model per CSV row; tables.py = file/model/id-prefix registry
  schemas/             request and response models (inputs forbid unknown/derived fields)
  routers/             thin HTTP layer
  services/
    url_normalizer.py      competition URL rules and validation
    csv_storage.py         CSVStore (one table) and Storage (all tables, snapshots)
    backup_service.py      versioned backups and snapshot stamps
    consistency.py         cross-table data check
    repair_service.py      fixes for repairable check findings
    candidate_service.py   candidates, evidence gate, duplicate guard
    submission_service.py  submissions and the derived candidate status
    scoring_engine.py      points, chronology, final-point reference
    duplicate_detector.py  internal duplicate groups
    team_service.py, evidence_service.py, research_service.py, dashboard_service.py,
    activity_service.py
    excel_service.py       spreadsheet I/O (CSV/XLSX) with formula protection
    import_service.py      import preview/commit
    report_service.py      downloadable reports
  utils/atomic.py      temp file + fsync + rename
```

## Frontend layout

```
frontend/src/
  App.tsx               routes (every page lazy-loaded), providers
  layouts/AppLayout.tsx sidebar, top bar, page transition, error boundary, Suspense
  pages/                Dashboard, Candidates, CandidateDetail, CandidateImport, Submissions,
                        Research, Team, Reports, System, NotFound
  components/
    layout/             Sidebar, TopBar, ActorPicker, ThemeToggle, UrlQuickCheck, BackendStatus
    dashboard/          hero, official results, stat tiles, charts, team table
    candidates/         table (TanStack Table v9), toolbar, bulk bar, form dialog, URL preview
    evidence/           evidence list and dialog
    submissions/        score panel, record/edit dialog, decision dialog, list, queue, chronology
    ui/                 shadcn/ui primitives (Radix)
    shared: ConfirmDialog, FormField, OptionSelect, MultiSelectFilter, StatusBadges, ErrorBoundary
  hooks/                queries.ts (TanStack Query), useActor, useTheme, usePageTitle, useDebouncedValue
  lib/                  formatters, query-state ⇄ URL, status styles, datetime helpers
  services/api.ts       fetch client (X-Actor, ApiError with status/code/body)
  types/api.ts          types mirroring the backend schemas
```

Build output is split into stable vendor chunks (React, router/query, Radix, motion, charts) and
one small chunk per page; the chart library is only downloaded with the dashboard.

## Data files

| File | Id prefix | Model |
|---|---|---|
| candidates.csv | CAN- | `Candidate` (incl. system-written `site_*` / `ai_*` columns) |
| submissions.csv | SUB- | `Submission` |
| team_members.csv | MEM- | `TeamMember` |
| evidence.csv | EVD- | `Evidence` |
| research_sources.csv | SRC- | `ResearchSource` |
| activity_logs.csv | LOG- | `ActivityLog` |

Column order equals model field order. Every cell is text; blank means "not set". Files are
UTF-8 without BOM with `\n` line endings. Timestamps are ISO 8601 with offset; input without an
offset is interpreted in `IWIT_TIMEZONE`. The frontend always sends absolute instants.

## URL normalization

Implements exactly the organizer's eight rules (scheme ignored, leading `www.` removed, host
lowercased, query and fragment removed, trailing slash removed, path preserved and
case-sensitive). Where the rules are silent (all covered by `tests/test_url_normalizer.py`):

| Situation | Decision |
|---|---|
| Multiple trailing slashes `a.id/x//` | All removed → `a.id/x` |
| Inner path `a.id//a/./b/../c` | Left untouched (no dot-segment resolution) |
| Percent-encoding `%7E` | Left untouched (no decoding / re-encoding) |
| `www.` | Only a leading `www.` label; `www2.`, `wwwtoko.id`, `blog.www.` unchanged |
| Explicit port, even `:443` | Rejected (`port_not_allowed`) rather than stripped |
| Shorthand IPv4 `127.1` | Rejected as an IP address |
| `*.localhost` | Rejected as localhost |
| Non-ASCII host | Rejected; enter punycode (`xn--…`) |
| Single-label host `tokobudi` | Rejected; a full domain is required |
| Length | Max 300 characters of the input, after trimming surrounding whitespace |

The parser is hand-written (not `urllib.parse`) so the path is never re-encoded.

## Business rules

**Internal vs official.** `internal_status` is the team's review (New → Investigating → Needs
Evidence → Approved → Ready to Submit, or Discarded). `official_status` lives on submissions and
is entered by hand from the competition platform. A candidate's `submission_status`,
`submission_timestamp` and `official_rejection_reason` are **derived** from its submissions:
any Valid → Valid (earliest Valid time); otherwise the latest submission's status; none → Not
Submitted. They cannot be edited directly.

**Evidence gate.** Approved / Ready to Submit require an evidence URL, evidence notes or an
evidence record (`422 evidence_required`) — applied to manual edits, bulk changes and imports.

**Internal duplicates** (same normalized URL recorded twice by the team) are refused with
`409 internal_duplicate` unless `allow_duplicate=true`, then flagged. **External duplicate** is
the official "Duplicate" status. The two are never shown with the same word. Duplicate checks
never claim global availability (`scope: "internal"`).

**Submissions** are recorded after a human submits on the official form; nothing automates the
competition website. A submission links to an explicit candidate (whose normalized URL must
match) or auto-links to the earliest candidate with the same normalized URL. Recording an
already-submitted URL again returns `409 already_submitted` unless `allow_duplicate=true`.
Status changes stamp `status_updated_at`.

**Scoring.** Valid = 1; Pending, Rejected, Duplicate = 0. One point per normalized URL (repeated
Valid records are reported, not counted). Success rate = Valid ÷ (Valid + Rejected + Duplicate).
The final-point (tie-break) entry is the counted Valid submission with the latest **submission**
time, never the review time.

**Team.** At most four members; names unique case-insensitively. Renaming cascades to
`candidates.researcher`, `submissions.submitted_by`, `evidence.researcher`.

**Deletion.** A candidate with official submissions cannot be deleted (`409 has_submissions`);
its evidence records are deleted with it (backed up first; uploaded files stay on disk and are
reported as orphaned by the data check).

**Evidence files.** PNG/JPG/WEBP/GIF/PDF/TXT up to 10 MB in `data/evidence_files/<id>/`. Served
only from that folder, with `nosniff` and a sandboxing CSP; manual references are never resolved.

## Discovery, site checks and the AI assistant

**Site check** (`site_check_service.py`). One GET of `https://<normalized URL>` (falls back to
`http://`), following at most 5 HTTP redirects and one `<meta refresh>`; script redirects are only
recorded. Every hop must be http/https on a default port, without credentials, and its host must
resolve only to global IP addresses — so a redirect can never point the check at the team's own
network (SSRF). Responses are capped at 1.5 MB; TLS is not verified (read-only visit; many suspect
sites have broken certificates). Classification order: block page (ISP / TrustPositif markers) →
bot challenge → parked → 5xx → 4xx → redirected to another registrable domain → live. Keyword hits
per category are a triage hint only. HTML is parsed with the standard library.

**AI** (`ai_service.py`). Any OpenAI-compatible `/chat/completions` endpoint (DeepSeek by default)
through `httpx`; no SDK. The reply's JSON is extracted tolerantly (think-blocks, code fences, prose
around it) and normalized: unknown verdicts become *Uncertain*, confidence is clamped to 0–100 (a
0–1 answer is scaled) and capped at 40 when there was no page snapshot. Errors map to
`503 ai_not_configured`, `502 ai_auth / ai_rate_limited / ai_timeout / ai_bad_reply`.

**Intel storage** (`intel_service.py`). The latest snapshot and assessment per candidate live in
`data/intel/<id>.json` (regenerable, not backed up, deleted with the candidate). A summary is
written to the candidate's `site_*` / `ai_*` columns for filtering and sorting. These writes keep
`updated_at`, because they are not human edits: a teammate's open edit dialog is not invalidated.
Batch triage runs checks and AI calls in thread pools and writes candidates once (`update_rows`,
no backup — the data is regenerable). A reachable site's capture becomes an evidence record with
a `.txt` file. Advice never touches `internal_status`.

**Discovery** (`discovery_service.py`). Regex extraction after de-obfuscation (`[.]`, `(dot)`,
`hxxp`), file-name suffixes skipped, e-mail addresses excluded. Classification uses the
competition normalizer, a list of common platforms / shorteners, and `base_domain()` — an
approximate registrable domain (`co.id`-style suffixes, shared hosting such as `blogspot.com`
where each subdomain is a separate site) used only for **variant warnings**, never for the
competition's duplicate rule. crt.sh is queried once per search (`%keyword%`, non-expired,
deduplicated), filtered to certificates issued in the last N days.

**Auto-discovery** (`auto_discovery_service.py`, `/api/auto`). Source modules (`_run_crtsh`,
`_run_snowball`, registered in `RUNNERS`) produce host names; one shared `_ingest()` classifies
them, adds the new ones (`discovery_source` = `Auto crt.sh: …` / `Auto snowball: from … (depth N)`,
no backup per batch), then runs `intel_service.triage()` in chunks of 10. Jobs run in a daemon
thread per job, managed by a `JobManager` per data directory: one active job per kind (409
`job_running`), cooperative stop flag checked between steps, last 20 finished jobs kept in memory
only. Snowball is a breadth-first walk over redirect targets and front-page outbound domains of
seeds (`suggest_seeds`: reachable + team-approved / valid / AI likely illegal / strong keywords),
expanding only from new candidates that `looks_illegal()`, bounded by depth ≤ 3 and a new-domain
budget. Pauses (`sleep`, monkeypatched in tests): 5 s between crt.sh keywords (plus one retry when
crt.sh answers an empty list), 1 s between snowball steps. `source_stats()` groups all candidates
by source family for the performance table.

**Bulk submissions.** `POST /submissions/bulk` records many URLs with one shared time in one
write, skipping invalid / repeated / already-submitted URLs; `POST /submissions/bulk-status`
updates each URL's latest submission. Candidates are re-synced in one write.

**Write-up** (`writeup_service.py`). Markdown generated on request from the tables.

## Storage guarantees

- **Atomic writes:** temp file in the same folder → fsync → `os.replace`, retried with backoff
  when Windows reports the file busy (e.g. open in Excel), then a clear error. A file is never
  partially overwritten.
- **Locking:** per-table OS lock in `data/.locks/` (cross-process) plus a thread lock; timeout →
  `503 storage_busy`. Three separate processes writing one table lose or duplicate nothing (test).
- **Lock order:** operations hold one table lock at a time, except a submission edit, which
  re-syncs its candidate while holding the submissions lock (order submissions → candidates).
  Nothing takes them in the reverse order, so there is no deadlock.
- **Validation before write:** every record passes its model; bulk operations are all-or-nothing;
  derived fields (`normalized_url`, `domain`) are always recomputed.
- **Ids:** sequential `PREFIX-000001`, generated under the lock; explicit duplicates rejected.
- **Tolerant reads:** malformed rows are skipped and reported with line numbers, short rows
  padded, missing columns added, unknown columns preserved, BOM accepted, non-UTF-8 decoded as
  Windows-1252 and flagged. Before such a file is rewritten, the original is kept as a
  `pre-repair` backup.
- **Caching:** parsed tables are cached per file version (inode, mtime, size), so hand edits are
  picked up. After a write, rows whose cells are unchanged reuse their parsed model; only new or
  changed rows are re-validated.

## Integrity and recovery

**Optimistic concurrency.** Edit dialogs send the `updated_at` they loaded as
`X-Expected-Updated-At`. The service re-reads the record under the table lock and refuses a
stale write with `409 edit_conflict`. Without the header, last write wins (scripts, bulk tools).

**Backups.** Automatic before deletes, bulk creates, imports, repairs, restores and repair-rewrites;
retention `IWIT_BACKUP_RETENTION` per table. "Back up all tables" gives every table's backup one
shared timestamp (`snapshot`). `restore-snapshot` validates every file first, restores the data
tables, and backs up their current files under one new shared stamp — so a restore can be undone
in one step. `activity_logs` is excluded: the audit trail is append-only and never rewound by a
snapshot restore (it can still be restored on its own, deliberately).

**Data check** (`consistency.py`): read problems, invalid rows, duplicate/missing ids, stale
normalized URLs, internal duplicates, broken candidate references, candidate submission status
out of sync with submissions, missing evidence files, orphaned evidence folders, team size > 4.
**Repairs** (`repair_service.py`) fix stale normalized URLs and submission-status drift, touching
only affected rows in one write per table after a `repair` backup.

## Import, export and reports

**Spreadsheet safety.** XLSX text cells are always stored as text, so `=HYPERLINK(...)` is never a
formula. CSV cells starting with `= + - @ TAB CR` get a leading apostrophe, stripped again on
import. Uploaded XLSX files are parsed with `defusedxml` active (blocks XML-bomb/XXE), read-only
and values-only: a formula cell imports as its computed value, never as a formula (no saved
value → blank).

**Import.** `preview` reads CSV (BOM / Windows-1252, `,` `;` or tab) or XLSX (sheet "Candidates"
or the first), maps headers through aliases (*Website*/*URL*/*Original URL* → `original_url`, …),
ignores derived columns from IWIT exports, and validates each row like a manual entry, evidence
gate included. Precedence: invalid → repeated in file → already recorded → new. Valid rows are
staged in `data/.imports/<128-bit token>.json` (24 h). `commit` holds the candidates lock,
re-checks duplicates against current data, then writes all accepted rows in one step after an
`import` backup. Limits: 5 MB, 5,000 rows, 60 columns.

**Reports** are built from the CSV tables on request; datetime headers name the timezone
(`Submitted at (Asia/Jakarta)`), times keep seconds. Multi-sheet reports are XLSX, or their first
sheet as CSV.

## Frontend conventions

- Outcome colors (Valid green, Pending blue, Rejected red, External duplicate violet) were
  validated as an adjacent set for color-vision deficiency, lightness, chroma and contrast in both
  themes; statuses always carry a text label too. Every chart has a table view.
- All pages and the main dialogs are checked with axe-core in the test suite (color contrast is
  checked visually, as jsdom has no layout).
- A rendering error in one page shows a recoverable message (error boundary per route); other
  pages keep working.

## Measured performance

5,000 candidates and 300 submissions on one laptop:

| Operation | Time |
|---|---|
| Candidate list / search / filter / sort, dashboard, detail | ~30 ms |
| Create or update a record | ~210 ms |
| Import preview / commit of 5,000 rows | ~0.55 s each |
| CSV export of 5,000 candidates | ~0.18 s |
| XLSX export of 5,000 candidates | ~1.6 s |

The XLSX time is openpyxl's pure-Python XML writer. Installing `lxml` would speed it up but is
deliberately avoided: it would also change the XML parser used to read uploaded workbooks, which
is the one protected by `defusedxml`.
