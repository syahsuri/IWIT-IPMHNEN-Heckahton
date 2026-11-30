# IWIT Architecture & Design Decisions

## Layout

```
backend/app/
  config.py              Settings (env: IWIT_DATA_DIR, IWIT_TIMEZONE, IWIT_BACKUP_RETENTION, IWIT_LOCK_TIMEOUT, IWIT_CORS_ORIGINS)
  dependencies.py        Shared Storage instance for FastAPI
  main.py                App, CORS, lifespan (initializes data/), /api/health
  models/                Pydantic record schemas (one CSV row each) + table registry (tables.py)
  services/
    url_normalizer.py    Competition URL rules + validation
    csv_storage.py       CSVStore (one table) and Storage (all tables)
    backup_service.py    Versioned backups in data/backups/<table>/
    consistency.py       Cross-table data consistency checker
    errors.py            Storage exceptions (mapped to HTTP codes in Phase 3)
  utils/atomic.py        Temp-file + fsync + rename writes
backend/tests/           pytest suite
frontend/                Vite + React + TypeScript + Tailwind v4 (shadcn/ui-ready)
data/                    CSV source of truth (created automatically)
```

## Frontend structure

```
frontend/src/
  App.tsx                 Routes (dashboard lazy-loaded), providers (TanStack Query, tooltips, motion)
  layouts/AppLayout.tsx   Sidebar + top bar + animated page container; mobile drawer
  components/layout/      Sidebar, TopBar, ActorPicker, ThemeToggle, UrlQuickCheck, BackendStatus
  components/dashboard/   Hero, official results, stat tiles, charts (Recharts), team table
  components/ui/          shadcn/ui primitives (Radix)
  hooks/                  queries.ts (TanStack Query), useTheme, useActor
  services/api.ts         Fetch client: X-Actor header, ApiError {status, code, body}
  lib/                    format.ts, dashboard.ts (pure transforms), navigation.ts
  types/api.ts            Response types mirroring backend schemas
```

Phase 5 additions: `pages/CandidatesPage`, `CandidateDetailPage`, `TeamPage`, `ResearchPage`;
`components/candidates/*` (TanStack Table v9 with server-side paging/sorting, toolbar, bulk
bar, form dialog with live URL check), `components/evidence/*`, shared `ConfirmDialog`,
`FormField`, `OptionSelect`, `MultiSelectFilter`, `StatusBadges`; `lib/candidates.ts`
(URL ⇄ query state), `lib/errors.ts`, `lib/status.ts`.

Naming convention: **Internal duplicate** = the same normalized URL recorded more than once by
the team; **External duplicate** = the official "Duplicate" status from the competition
platform. The two are never shown with the same word.

**Chart colors** are CSS variables in `index.css`. The outcome palette (Valid green,
Pending blue, Rejected red, External-duplicate violet) was validated in this adjacent order
for lightness band, chroma, color-vision-deficiency separation and contrast in both themes.
Single-series charts use one hue. Every chart has a table-view twin and a hover tooltip;
legends accompany every multi-series chart.

## Data files

| File | Id prefix | Model |
|---|---|---|
| candidates.csv | CAN- | `Candidate` |
| submissions.csv | SUB- | `Submission` |
| team_members.csv | MEM- | `TeamMember` |
| evidence.csv | EVD- | `Evidence` |
| research_sources.csv | SRC- | `ResearchSource` |
| activity_logs.csv | LOG- | `ActivityLog` |

Column order equals model field order. Every cell is text; blanks mean "not set".
Timestamps are ISO 8601 with offset; naive input is interpreted in `IWIT_TIMEZONE`
(default `Asia/Jakarta`).

## URL normalization

Implements exactly the organizer's eight rules. Interpretation choices where the rules
are silent (all covered by tests in `tests/test_url_normalizer.py`):

| Situation | Decision |
|---|---|
| Multiple trailing slashes `a.id/x//` | All removed → `a.id/x` |
| Inner path `a.id//a/./b/../c` | Left untouched (no dot-segment resolution) |
| Percent-encoding `%7E` | Left untouched (no decoding / re-encoding) |
| `www.` | Only a leading `www.` label; `www2.`, `wwwtoko.id`, `blog.www.` unchanged |
| Explicit port, even `:443` | Rejected (`port_not_allowed`) rather than stripped |
| Shorthand IPv4 `127.1` | Rejected as IP address |
| `*.localhost` | Rejected as localhost |
| Non-ASCII host | Rejected; enter punycode (`xn--…`) |
| Single-label host `tokobudi` | Rejected; a full domain is required |
| Length limit | 300 characters of the input, after trimming surrounding whitespace |

`normalize_url()` raises `InvalidURLError(code, message)`; `validate_url()` returns a
non-raising `URLCheck` (for APIs and import previews).

Internal duplicate detection compares normalized URLs only. The app has no access to the
competition's global registry, so it never claims a URL is globally available.

## Business rules (Phase 3)

**Internal vs official.** `internal_status` is the team's own review (New → Investigating →
Needs Evidence → Approved → Ready to Submit, or Discarded). `official_status` lives on
submissions and is entered by hand from the competition platform. A candidate's
`submission_status`, `submission_timestamp` and `official_rejection_reason` are *derived* from
its submissions and cannot be edited directly.

**Evidence gate.** A candidate can only be set to Approved or Ready to Submit when it has an
evidence URL, evidence notes, or at least one evidence record (`422 evidence_required`).

**Internal duplicates.** Creating or re-pointing a candidate to a normalized URL that already
exists returns `409 internal_duplicate` with the existing records (earliest first). Pass
`?allow_duplicate=true` to keep it anyway; it is then flagged in lists and on the dashboard.
Checks never claim global availability (`scope: "internal"`).

**Submissions.** Recorded after a human submits through the official form; nothing automates
the competition website. A submission auto-links to the earliest candidate with the same
normalized URL (or an explicit `candidate_id`, which must match). Re-recording an already
submitted normalized URL returns `409 already_submitted` unless `allow_duplicate=true`.
`submitted_at` defaults to now; status changes stamp `status_updated_at`.

Derived candidate status: any Valid submission → Valid (earliest Valid timestamp); otherwise the
latest submission's status; none → Not Submitted.

**Scoring.** Valid = 1 point; Pending/Rejected/Duplicate = 0. One point per normalized URL (a
repeated Valid record is reported as `duplicate_valid_records`, not counted). Success rate =
Valid ÷ (Valid + Rejected + Duplicate); Pending excluded. The final-point entry for tie-breaks is
the counted Valid submission with the latest **submission** time, never the review time.

**Dashboard definitions.** *Internally approved* = Approved + Ready to Submit. *Ready to submit*
= Ready to Submit and not yet submitted. *Submitted* = candidate has any submission.

**Team.** Maximum four members; names unique (case-insensitive). Renaming a member renames them
in `candidates.researcher`, `submissions.submitted_by` and `evidence.researcher`. Performance
also lists names found in the data that are not registered members.

**Deletion.** A candidate with official submissions cannot be deleted (`409 has_submissions`);
its evidence records are deleted with it (backed up first).

**Evidence files.** PNG/JPG/WEBP/GIF/PDF/TXT up to 10 MB, stored in
`data/evidence_files/<evidence id>/`. Downloads are served only from that folder, with
`nosniff` and a sandboxing CSP.

**Concurrency.** List endpoints run in FastAPI's thread pool; parsed tables are cached per file
version. Operations never hold two table locks at once (no lock-ordering deadlocks).

## Storage guarantees

* **Atomic writes:** temp file in the same folder → fsync → `os.replace`. Rename is retried
  with backoff when Windows reports the file busy (e.g. open in Excel), then fails with a
  clear message. The original file is never partially overwritten.
* **Locking:** per-table OS lock file in `data/.locks/` (cross-process) + thread lock.
  Timeout → `StorageBusyError` (HTTP 503 in Phase 3).
* **Validation before write:** all writes go through the Pydantic model; bulk operations
  are all-or-nothing. `normalized_url`/`domain` are always recomputed server-side.
* **Ids:** sequential `PREFIX-000001`, generated under the lock; explicit duplicates rejected.
* **Backups:** before delete, bulk create, replace-all, restore (`pre-restore`) and before
  re-saving a file that had unreadable content (`pre-repair`). Retention per table:
  `IWIT_BACKUP_RETENTION` (default 50). Routine single-record updates are not backed up
  (they will be recorded in the activity log in Phase 3).
* **Tolerant reads:** malformed rows (too many fields) are skipped and reported with line
  numbers; short rows are padded; missing columns added; unknown columns preserved;
  UTF-8 BOM accepted; non-UTF-8 files decoded as Windows-1252 and flagged.
* **Encoding:** files are written as UTF-8 without BOM, `\n` line endings. Use the XLSX
  export (Phase 7) to open data in Excel.
* **Caching:** parsed tables are cached by (inode, mtime, size), so hand edits are picked up.
* **Consistency checker:** read problems, invalid rows, duplicate/missing ids, stale
  normalized URLs, internal duplicates, orphan candidate references, candidate submission
  status out of sync with submissions, team size > 4.
