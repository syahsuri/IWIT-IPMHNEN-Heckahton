"""Auto-discovery: background jobs that find candidates by themselves.

Two independent *source* modules feed one shared *pipeline*:

* **crt.sh batch** - looks a list of keywords up in public Certificate
  Transparency logs (no contact with suspect sites at all).
* **Snowball** - starts from sites the team already judged illegal and follows
  the domains they redirect to or link to, depth by depth.

Pipeline (shared): classify against the team's records -> pre-filter (per-base
cap, hosting-panel and mobile/admin variants) -> passive site check -> AI
assessment (if configured) -> **quality gate** -> record only what passed. Live
sites that look illegal become seeds for the next snowball depth, so the two
sources feed each other when they run side by side.

Quality gate (Handbook section 9: every dead, parked or non-gambling report
costs -2 points and three corrections disqualify the team): a host becomes a
candidate only when the site answered (live, redirected or behind a bot
challenge) **and** its page body shows at least two distinct indicator words of
the job's category (host names in the text do not count), or the AI says
"likely illegal". An AI verdict of "likely legal" vetoes the keywords. Every
rejected host is listed in the job log with its reason.

Limits keep it lawful and polite: front pages only (one GET per domain, through
the regular site check), a maximum depth and number of domains checked per run, pauses
between crt.sh queries and between snowball steps, and a stop button. Jobs run
in a background thread of the API process; their state is kept in memory (the
candidates they add are of course saved normally).
"""

from __future__ import annotations

import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from app.models.candidate import Candidate
from app.models.common import now
from app.models.enums import AIVerdict, InternalStatus, SiteStatus, SubmissionStatus
from app.services import ai_service, discovery_service, intel_service, site_check_service
from app.services.activity_service import log_activity
from app.services.ai_service import AIAssessment
from app.services.csv_storage import Storage
from app.services.errors import AppError, BusinessRuleError, ConflictError, RecordNotFoundError
from app.services.site_check_service import SiteSnapshot
from app.services.url_normalizer import base_domain, validate_url

TRIAGE_CHUNK = 10
CRT_PAUSE_SECONDS = 5.0  # between crt.sh queries (it is a free public service)
SNOWBALL_PAUSE_SECONDS = 1.0  # between snowball steps
MAX_LOG_LINES = 1000
MAX_REJECTED = 2000
KEEP_FINISHED_JOBS = 20
REACHABLE = frozenset({SiteStatus.LIVE, SiteStatus.REDIRECTED, SiteStatus.PROTECTED})

# Quality gate.
MIN_SIGNAL_WORDS = 2  # distinct indicator words of the job's category in the page body
MAX_HOSTS_PER_BASE = 2  # per registrable domain and run (anti subdomain-farming, wildcard clusters)
# Certificate names created by hosting control panels: never a separate site.
PANEL_PREFIXES = frozenset({"cpanel", "webdisk", "webmail", "autodiscover", "autoconfig", "cpcalendars", "cpcontacts", "whm", "mail", "smtp", "imap", "pop", "ftp", "ns1", "ns2"})
# Variants of a site that is already present (the base domain itself is the unit).
VARIANT_PREFIXES = frozenset({"m", "mobile", "wap", "admin", "backup", "dev", "staging", "test", "api", "cdn", "static", "img", "assets"})

# crt.sh keywords that match far too many unrelated certificates on their own.
GENERIC_KEYWORDS = frozenset(
    {"play", "bonus", "member", "deposit", "agen", "anti", "gates", "pragmatic", "referral", "daftar", "situs",
     "game", "games", "login", "link", "online", "promo", "win", "best", "free", "vip", "club", "king", "star"}
)
DEFAULT_KEYWORDS = (
    "maxwin", "gacor", "slot-gacor", "situs-slot", "rtp-live", "togel", "link-alternatif", "gates-of-olympus",
)

CRT_SOURCE = "Auto crt.sh"
SNOWBALL_SOURCE = "Auto snowball"

# Module-level so tests can make pauses instant.
sleep: Callable[[float], None] = time.sleep


@dataclass
class JobProgress:
    found: int = 0  # domains produced by the source
    added: int = 0  # new candidates recorded
    skipped: int = 0  # already recorded/submitted, ignored, invalid, repeated
    checked: int = 0  # site checks done
    reachable: int = 0  # live / redirected / protected
    assessed: int = 0  # AI assessments done
    likely_illegal: int = 0
    errors: int = 0
    rejected: int = 0  # checked but not recorded (quality gate) or filtered before the check


@dataclass
class Job:
    id: str
    kind: str  # crtsh | snowball
    params: dict[str, Any]
    actor: str
    status: str = "running"  # running | stopping | done | stopped | failed
    started_at: datetime = field(default_factory=now)
    finished_at: datetime | None = None
    message: str = "Starting…"
    progress: JobProgress = field(default_factory=JobProgress)
    log: list[str] = field(default_factory=list)
    created_ids: list[str] = field(default_factory=list)
    rejected: list[dict[str, str]] = field(default_factory=list)  # {host, reason, source}
    warnings: list[str] = field(default_factory=list)
    stop_requested: bool = False
    base_counts: Counter = field(default_factory=Counter)  # hosts checked or recorded per base domain
    bases_seeded: bool = False

    def reject(self, host: str, reason: str, source: str) -> None:
        self.progress.rejected += 1
        if len(self.rejected) < MAX_REJECTED:
            self.rejected.append({"host": host, "reason": reason, "source": source})
        self.note(f"rejected {host}: {reason}")

    def note(self, text: str) -> None:
        self.log.append(f"{now():%H:%M:%S} {text}")
        if len(self.log) > MAX_LOG_LINES:
            del self.log[: len(self.log) - MAX_LOG_LINES]

    @property
    def active(self) -> bool:
        return self.status in ("running", "stopping")


class JobManager:
    """Background jobs of one data directory (one per kind at a time)."""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()

    def start(self, storage: Storage, kind: str, params: dict[str, Any], actor: str) -> Job:
        runner = RUNNERS[kind]
        with self._lock:
            if any(j.kind == kind and j.active for j in self._jobs.values()):
                raise ConflictError(f"A {kind} job is already running; stop it or wait for it to finish.", code="job_running")
            job = Job(id=uuid.uuid4().hex[:10], kind=kind, params=params, actor=actor)
            self._jobs[job.id] = job
            self._prune()
            thread = threading.Thread(target=self._run, args=(runner, storage, job), name=f"iwit-{kind}-{job.id}", daemon=True)
            self._threads[job.id] = thread
        log_activity(storage, actor, f"auto.{kind}_started", "job", job.id, _describe(kind, params))
        thread.start()
        return job

    def _run(self, runner: Callable[[Storage, Job], None], storage: Storage, job: Job) -> None:
        try:
            runner(storage, job)
            job.status = "stopped" if job.stop_requested else "done"
            job.message = ("Stopped" if job.stop_requested else "Finished") + f": {job.progress.added} new candidate(s)"
        except AppError as exc:
            job.status, job.message = "failed", exc.message
            job.note(f"Failed: {exc.message}")
        except Exception as exc:  # never let a job thread die silently
            job.status, job.message = "failed", f"Unexpected error: {exc}"
            job.note(job.message)
        finally:
            job.finished_at = now()
            p = job.progress
            log_activity(
                storage, job.actor, f"auto.{job.kind}_{job.status}", "job", job.id,
                f"found {p.found}, added {p.added}, checked {p.checked}, reachable {p.reachable}, "
                f"likely illegal {p.likely_illegal}, errors {p.errors}",
            )

    def stop(self, job_id: str) -> Job:
        job = self.get(job_id)
        if job.active:
            job.stop_requested = True
            job.status = "stopping"
            job.message = "Stopping after the current step…"
        return job

    def get(self, job_id: str) -> Job:
        job = self._jobs.get(job_id)
        if job is None:
            raise RecordNotFoundError(f"No auto-discovery job with id '{job_id}'.")
        return job

    def list(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.started_at, reverse=True)

    def wait(self, job_id: str, timeout: float = 30.0) -> Job:
        thread = self._threads.get(job_id)
        if thread:
            thread.join(timeout)
        return self.get(job_id)

    def _prune(self) -> None:
        finished = [j for j in self.list() if not j.active]
        for job in finished[KEEP_FINISHED_JOBS:]:
            self._jobs.pop(job.id, None)
            self._threads.pop(job.id, None)


_managers: dict[Path, JobManager] = {}
_managers_lock = threading.Lock()


def manager_for(storage: Storage) -> JobManager:
    with _managers_lock:
        return _managers.setdefault(storage.settings.data_dir, JobManager())


def _describe(kind: str, params: dict[str, Any]) -> str:
    if kind == "crtsh":
        return f"keywords: {', '.join(params['keywords'])}; last {params['days']} days; max {params['max_per_keyword']} per keyword"
    seeds = params.get("seed_ids") or "automatic"
    return f"seeds: {seeds}; depth {params['depth']}; max {params['max_domains']} domains"


# ------------------------------------------------------------------- pipeline

def keyword_warnings(keywords: list[str]) -> list[str]:
    """Warnings for crt.sh keywords that are too generic to find gambling sites on their own."""
    return [
        f"'{k}' is a generic word: expect many unrelated domains (use e.g. 'slot-{k}' or a game name)"
        for k in keywords
        if k in GENERIC_KEYWORDS
    ]


def _prefilter(storage: Storage, job: Job, hosts: list[str], source: str) -> list[str]:
    """Drop hosting-panel names, mobile/admin variants of present sites and hosts past the per-base cap."""
    if not job.base_counts:
        # Seed with what the team already has, so a run cannot pile up subdomains of a recorded site.
        for candidate in storage.candidates.view().models:
            job.base_counts[base_domain(candidate.normalized_url.split("/", 1)[0])] += 1
        job.base_counts["\x00"] = 0  # marks the counter as seeded even for an empty table
    batch = {h.split("/", 1)[0] for h in hosts}
    kept: list[str] = []
    for url in hosts:
        host = url.split("/", 1)[0]
        base = base_domain(host)
        first = host.split(".", 1)[0] if host != base else ""
        if first in PANEL_PREFIXES:
            job.reject(host, "hosting control-panel name, not a separate site", source)
            continue
        if first in VARIANT_PREFIXES and (base in batch or job.base_counts[base] > 0):
            job.reject(host, f"'{first}.' variant of {base}, which is already present", source)
            continue
        if job.base_counts[base] >= MAX_HOSTS_PER_BASE:
            job.reject(host, f"already {MAX_HOSTS_PER_BASE} host(s) under {base} (subdomains earn no extra credit)", source)
            continue
        job.base_counts[base] += 1
        kept.append(url)
    return kept


def gate(snapshot: SiteSnapshot, assessment: AIAssessment | None, category: str) -> tuple[bool, str]:
    """Quality gate for one checked host: ``(accepted, reason)``."""
    if snapshot.status not in REACHABLE:
        detail = f" ({snapshot.note or snapshot.error})" if (snapshot.note or snapshot.error) else ""
        return False, f"{snapshot.status.value}{detail}"
    words = site_check_service.signal_words(snapshot, category)
    verdict = assessment.verdict if assessment is not None else None
    if verdict is AIVerdict.LIKELY_LEGAL:
        return False, f"AI: likely legal ({assessment.confidence}%)"  # type: ignore[union-attr]
    if len(words) >= MIN_SIGNAL_WORDS:
        return True, f"page signals: {', '.join(words[:6])}"
    if verdict is AIVerdict.LIKELY_ILLEGAL:
        return True, f"AI: likely illegal ({assessment.confidence}%)"  # type: ignore[union-attr]
    found = f" (only: {', '.join(words)})" if words else ""
    if snapshot.status is SiteStatus.PROTECTED:
        return False, f"bot challenge hides the page, no signals{found}: open it manually if the name looks suspicious"
    return False, f"no {category or 'gambling'} signals in the page body{found}"


def _ingest(
    storage: Storage,
    job: Job,
    hosts: list[str],
    *,
    source: str,
    category: str,
    researcher: str,
) -> list[intel_service.TriageItem]:
    """Classify -> pre-filter -> site check (+ AI) -> quality gate -> record what passed.

    Returns the triage results of the recorded candidates.
    """
    if not hosts:
        return []
    rows = discovery_service.classify(storage, hosts)
    fresh = [r.normalized for r in rows if r.status == "new" and r.normalized]
    job.progress.found += len(hosts)
    job.progress.skipped += len(hosts) - len(fresh)
    fresh = _prefilter(storage, job, list(dict.fromkeys(fresh)), source)
    if not fresh or job.stop_requested:
        return []

    settings = storage.settings
    with ThreadPoolExecutor(max_workers=settings.site_check_workers) as pool:
        snapshots = list(pool.map(lambda url: site_check_service.check_site(url, settings), fresh))
    job.progress.checked += len(snapshots)
    job.progress.reachable += sum(1 for snap in snapshots if snap.status in REACHABLE)

    assessments: list[AIAssessment | None] = [None] * len(fresh)
    if bool(job.params.get("assess")) and settings.ai_configured and not job.stop_requested:
        todo = [i for i, snap in enumerate(snapshots) if snap.status in REACHABLE]

        def run(index: int) -> AIAssessment | str:
            try:
                return ai_service.assess(settings, fresh[index], snapshots[index].to_json())
            except AppError as exc:
                return exc.message

        with ThreadPoolExecutor(max_workers=settings.ai_workers) as pool:
            outcomes = list(pool.map(run, todo))
        for index, outcome in zip(todo, outcomes, strict=True):
            if isinstance(outcome, str):
                job.progress.errors += 1
                job.note(f"AI failed for {fresh[index]}: {outcome}")
                continue
            assessments[index] = outcome
            job.progress.assessed += 1
            job.progress.likely_illegal += outcome.verdict is AIVerdict.LIKELY_ILLEGAL

    accepted: dict[str, tuple[SiteSnapshot, AIAssessment | None]] = {}
    for url, snap, assessment in zip(fresh, snapshots, assessments, strict=True):
        ok, reason = gate(snap, assessment, category)
        if ok:
            accepted[url] = (snap, assessment)
        else:
            job.reject(url, reason, source)
    if not accepted or job.stop_requested:
        return []

    created, _ = discovery_service.add_candidates(
        storage, list(accepted), job.actor, category=category or "Uncategorized", discovery_source=source[:500],
        researcher=researcher, backup_reason="",
    )
    job.created_ids.extend(c.id for c in created)
    job.progress.added += len(created)
    entries = [(c, *accepted[c.normalized_url]) for c in created if c.normalized_url in accepted]
    return intel_service.record_checks(storage, entries, job.actor)  # type: ignore[arg-type]


def linked_hosts(snapshot: SiteSnapshot | None) -> list[str]:
    """Redirect target (when the site moved to another domain) plus the domains its front page links to."""
    if snapshot is None:
        return []
    hosts: list[str] = []
    if snapshot.status is SiteStatus.REDIRECTED and snapshot.final_url:
        host = (urlsplit(snapshot.final_url).hostname or "").lower().removeprefix("www.")
        if host:
            hosts.append(host)
    if snapshot.js_redirect:
        host = (urlsplit(snapshot.js_redirect).hostname or "").lower().removeprefix("www.")
        if host:
            hosts.append(host)
    hosts.extend(snapshot.outbound_domains)
    return [h for h in dict.fromkeys(hosts) if validate_url(h).valid]


def looks_illegal(candidate: Candidate, snapshot: SiteSnapshot | None) -> bool:
    """Worth expanding from: the team, the organizers, the AI or strong page signals say so."""
    if candidate.submission_status is SubmissionStatus.VALID:
        return True
    if candidate.internal_status in (InternalStatus.APPROVED, InternalStatus.READY_TO_SUBMIT):
        return True
    if candidate.internal_status is InternalStatus.DISCARDED or candidate.ai_verdict is AIVerdict.LIKELY_LEGAL:
        return False
    if candidate.ai_verdict is AIVerdict.LIKELY_ILLEGAL:
        return True
    if snapshot is not None and (snapshot.likely_category or len(site_check_service.signal_words(snapshot, candidate.category)) >= 3):
        return True
    return False


def suggest_seeds(storage: Storage, limit: int = 30) -> list[tuple[Candidate, str]]:
    """Reachable candidates that look illegal, best first, with the reason."""
    picked: list[tuple[int, float, Candidate, str]] = []
    for candidate in storage.candidates.view().models:
        if candidate.site_status not in (SiteStatus.LIVE, SiteStatus.REDIRECTED):
            continue
        snapshot = intel_service.load_intel(storage, candidate.id)["site"]
        if not looks_illegal(candidate, snapshot):  # type: ignore[arg-type]
            continue
        if candidate.submission_status is SubmissionStatus.VALID:
            rank, reason = 0, "Valid submission"
        elif candidate.internal_status in (InternalStatus.APPROVED, InternalStatus.READY_TO_SUBMIT):
            rank, reason = 1, f"Team: {candidate.internal_status.value}"
        elif candidate.ai_verdict is AIVerdict.LIKELY_ILLEGAL:
            rank, reason = 2, f"AI: likely illegal ({candidate.ai_confidence}%)"
        else:
            rank, reason = 3, "Page keywords"
        picked.append((rank, -(candidate.ai_confidence or 0), candidate, reason))  # type: ignore[arg-type]
    picked.sort(key=lambda item: (item[0], item[1], item[2].id))
    return [(c, reason) for _, _, c, reason in picked[:limit]]


# -------------------------------------------------------------------- sources

def _run_crtsh(storage: Storage, job: Job) -> None:
    p = job.params
    keywords: list[str] = p["keywords"]
    job.warnings = keyword_warnings(keywords)
    for warning in job.warnings:
        job.note(f"Warning: {warning}")
    for index, keyword in enumerate(keywords):
        if job.stop_requested:
            break
        job.message = f"crt.sh: '{keyword}' ({index + 1}/{len(keywords)})"
        try:
            hosts, _ = discovery_service.ct_search(storage.settings, keyword, p["days"])
            if not hosts and not job.stop_requested:
                # A busy crt.sh sometimes answers an empty list instead of an error: ask once more.
                sleep(CRT_PAUSE_SECONDS)
                hosts, _ = discovery_service.ct_search(storage.settings, keyword, p["days"])
        except AppError as exc:
            job.progress.errors += 1
            job.note(f"'{keyword}': {exc.message}")
        else:
            hosts = hosts[: p["max_per_keyword"]]
            rejected_before = job.progress.rejected
            items = _ingest(storage, job, hosts, source=f"{CRT_SOURCE}: {keyword}", category=p["category"], researcher=p.get("researcher", ""))
            job.note(
                f"'{keyword}': {len(hosts)} domain(s) in the logs, {len(items)} recorded, "
                f"{job.progress.rejected - rejected_before} rejected by the quality gate"
            )
        if index < len(keywords) - 1 and not job.stop_requested:
            sleep(CRT_PAUSE_SECONDS)


def _run_snowball(storage: Storage, job: Job) -> None:
    p = job.params
    seed_ids: list[str] = list(p.get("seed_ids") or [])
    if not seed_ids:
        seed_ids = [c.id for c, _ in suggest_seeds(storage, p["max_seeds"])]
    if not seed_ids:
        raise BusinessRuleError(
            "No seeds: mark some reachable candidates Approved/Ready, run the AI on them, or choose seeds explicitly.",
            code="no_seeds",
        )
    for seed_id in seed_ids:
        if storage.candidates.get(seed_id) is None:
            raise RecordNotFoundError(f"No candidate with id '{seed_id}'.")
    job.note(f"Seeds: {', '.join(seed_ids)}")
    budget = int(p["max_domains"])
    frontier = seed_ids
    for depth in range(1, int(p["depth"]) + 1):
        next_frontier: list[str] = []
        for position, candidate_id in enumerate(frontier):
            if job.stop_requested or budget <= 0:
                break
            candidate: Candidate | None = storage.candidates.get(candidate_id)  # type: ignore[assignment]
            if candidate is None:
                continue
            job.message = f"Depth {depth}: {candidate.normalized_url} ({position + 1}/{len(frontier)}), {budget} domain(s) left"
            snapshot = intel_service.load_intel(storage, candidate_id)["site"]
            if snapshot is None:  # a seed that was never checked
                intel_service.triage(storage, [candidate_id], job.actor, check_site=True, assess=False)
                job.progress.checked += 1
                snapshot = intel_service.load_intel(storage, candidate_id)["site"]
            hosts = linked_hosts(snapshot)[:budget]
            if not hosts:
                continue
            checked_before = job.progress.checked
            items = _ingest(
                storage, job, hosts,
                source=f"{SNOWBALL_SOURCE}: from {candidate.normalized_url} (depth {depth})",
                category=candidate.category, researcher=candidate.researcher,
            )
            budget -= job.progress.checked - checked_before
            for item in items:
                if item.site_status not in (SiteStatus.LIVE, SiteStatus.REDIRECTED):
                    continue
                fresh: Candidate | None = storage.candidates.get(item.id)  # type: ignore[assignment]
                if fresh and looks_illegal(fresh, intel_service.load_intel(storage, item.id)["site"]):
                    next_frontier.append(item.id)
            if hosts:
                job.note(f"Depth {depth}: {candidate.normalized_url} -> {len(hosts)} linked, {len(items)} recorded")
            if not job.stop_requested:
                sleep(SNOWBALL_PAUSE_SECONDS)
        job.note(f"Depth {depth} done: {len(next_frontier)} new site(s) look illegal and will be expanded next")
        frontier = next_frontier
        if not frontier or budget <= 0 or job.stop_requested:
            if budget <= 0:
                job.note("Domain limit for this run reached.")
            break


RUNNERS: dict[str, Callable[[Storage, Job], None]] = {"crtsh": _run_crtsh, "snowball": _run_snowball}


# --------------------------------------------------------------------- report

SOURCE_FAMILIES: list[tuple[str, str]] = [
    (CRT_SOURCE, "Auto: crt.sh batch"),
    (SNOWBALL_SOURCE, "Auto: snowball"),
    ("Certificate Transparency (crt.sh)", "crt.sh (manual)"),
    ("Linked from", "Linked from a checked site"),
    ("Pasted text", "Pasted text"),
]


def source_family(discovery_source: str) -> str:
    for prefix, label in SOURCE_FAMILIES:
        if discovery_source.startswith(prefix):
            return label
    return "Other / manual" if discovery_source.strip() else "Not recorded"


def source_stats(storage: Storage) -> list[dict[str, Any]]:
    """Which sources produce candidates that turn out reachable, likely illegal, submitted and valid."""
    rows: dict[str, Counter] = {}
    for candidate in storage.candidates.view().models:
        counts = rows.setdefault(source_family(candidate.discovery_source), Counter())
        counts["candidates"] += 1
        counts["reachable"] += candidate.site_status in REACHABLE
        counts["likely_illegal"] += candidate.ai_verdict is AIVerdict.LIKELY_ILLEGAL
        counts["submitted"] += candidate.submission_status is not SubmissionStatus.NOT_SUBMITTED
        counts["valid"] += candidate.submission_status is SubmissionStatus.VALID
    order = [label for _, label in SOURCE_FAMILIES] + ["Other / manual", "Not recorded"]
    return [
        {"source": label, **{k: rows[label][k] for k in ("candidates", "reachable", "likely_illegal", "submitted", "valid")}}
        for label in order
        if label in rows
    ]
