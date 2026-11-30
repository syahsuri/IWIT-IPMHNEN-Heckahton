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
  normalized URLs, internal duplicates, orphan candidate references, team size > 4.
