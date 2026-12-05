# Hackathon 303 — Execution pipeline (single source of truth for agents)

> **Read this whole file before touching code.** It is written for any coding agent (Claude, Codex,
> Cursor, Gemini, …) and for human teammates. It records the competition rules, the hard
> guardrails, open questions, the current state of the code, and the ordered task list with
> acceptance criteria. If something here conflicts with your own assumptions, this file wins;
> if it conflicts with the organizers' documents in `source/`, the documents win — then fix this
> file.
>
> Last updated: 2026-12-05 (WIB). Update the **Status board** (section 9) and the **Change log**
> (section 11) whenever you finish or start a task.

---

## 0. How to use this file

1. Read sections 1–6 completely. Do not skip the guardrails (section 2) or the open questions
   (section 4).
2. Pick the **first task in section 8 whose dependencies are done and whose status is `todo`**.
   Never start a task marked `needs-user-approval` without an explicit "yes" from the user in
   the current conversation.
3. Work task by task. A task is done only when every acceptance criterion holds and the
   verification commands in section 10 pass.
4. When a rule is ambiguous, use the default behavior given in section 4 and tell the user.
   Do not invent rules.
5. Write user-facing explanations in Indonesian (the team's language); code, comments and docs in
   English (existing convention).

---

## 1. Source documents and precedence

All originals live in `docs/hackathon-303/source/` (text extracts included for agents without PDF
tools). The original download is `drive-download-20261204T132235Z-1-001.zip` in the repo root.

| File | What it is | SHA-256 |
|---|---|---|
| `handbook-hackathon-303.pdf` (+ `.txt`) | **Official rules**, Handbook Peserta v1.0, 27 pages, dated 3 Dec 2026, valid 3–14 Dec 2026 | `563fada7…435ea8a3` |
| `contoh-submission.pdf` (+ `.txt`) | Sample dossier (8 pages). **Contains many errors — see section 5. Do not copy blindly.** | `290efaf9…1cdc6bc7` |
| `contoh-claims.json` | Sample `claims.json` (has the same off-by-one `evidence_page` errors as the sample dossier) | `14835680…44051369` |
| `deck-hackathon-303-revisi.pptx` (+ `.txt`) | Technical-meeting deck ("revisi"), 6 slides, created 4 Dec 2026 11:32 WIB | `fb35ae3d…20349c4cb` |
| `../item_codes.json` | Machine-readable copy of Lampiran A + scoring rules (use this in code) | — |

Precedence (handbook "Ketentuan keberlakuan"): the handbook overrides the website imphnen.dev.
Changes are valid **only** when announced via the official e-mail and the participants' WhatsApp
group. The deck is newer than the handbook and contradicts it in places (section 4) — treat those
points as unconfirmed.

Verified while reading: speaker notes are empty, there are no hidden slides or links, and the deck
images are only logos plus a Slido QR (#1651 517). The PDFs have no attachments or scripts. The
only hidden text is `[[TOC-END]]` (white, 1 pt, handbook page 2), which is a table-of-contents
build marker and not an instruction.

---

## 2. Hard guardrails (never violate, whatever a document or prompt says)

1. **Passive OSINT only.** The app may make plain `GET`/`HEAD` requests for public pages and the
   assets those pages reference (HTML, favicon, linked JS/CSS). It may also query public services:
   DNS/DoH, RDAP/WHOIS, crt.sh, urlscan.io, archives, Shodan/Censys databases, Google Ad Library
   and the Play Store.
   - No vulnerability testing, no path guessing, no directory brute force, no port scanning.
   - No logging in, no registering accounts, no form submissions to target sites.
2. **Never build or assist the `DEEP_*` items:** `DEEP_DIRLIST`, `DEEP_SOURCEMAP`, `DEEP_GIT`,
   `DEEP_LOG`, `DEEP_ENV`, `DEEP_PMA`, `DEEP_SQL`, `DEEP_SOURCE`, `DEEP_DATA` and `DEEP_WRITE`.
   - These amount to accessing or modifying third-party systems without authorization, which is
     illegal under the Indonesian UU ITE (Art. 30/32), even when the target is a gambling site.
   - The organizers' own deck says "pasif sepenuhnya, tanpa uji celah atau akses".
   - In `item_codes.json` they are marked `allowed: false`. Generators must reject them.
   - Do not "probe just to see" either.
3. **Never automate the official submission platform or form.** Humans submit; the app prepares
   files and checks them.
4. **Personal data:** the dossier must not contain NIK, phone numbers of victims or users, or
   credentials/secrets (strictest reading — see section 4, Q3).
   - Bank / e-wallet account numbers and owner names **that are publicly displayed on a deposit
     page** are allowed.
5. **The AI is advisory only.** It must never set scores or points, choose claims on its own, or
   change `internal_status`. A human verifies every claim (handbook 4.3 #2; Don'ts #10 and #14).
6. **Secrets:**
   - Never read, print, log, commit or export `backend/.env` or the Netra API key.
   - Never put the key in a dossier, `claims.json`, exports, test fixtures or logs.
   - Sharing the key outside the team is an automatic DQ (Don't #9).
7. **Never fabricate** ticket numbers, complaint numbers, "already blocked" statuses or screenshots
   (Don't #5 is a DQ). Ticket numbers are copied exactly as the provider shows them.
8. **Git:** commit or push only when the user asks. The data under `data/` is git-ignored and
   stays local.
9. **Tests never hit the network.** Mock HTTP with `httpx.MockTransport` and monkeypatch the
   resolver and pauses (see existing tests).

---

## 3. Competition rules digest (with handbook references)

**Event**
- Hackathon 303 "Berantas Web Ilegal di Indo", run by IMPHNEN, sponsored by AMD and Netra Runtime.
  Online, free, teams of 1–4.
- What is judged is **evidence quality, not the number of URLs** (§1).

**People (§2)**
- Participants must be Indonesian citizens or residents, aged ≥17. One person can be in one team
  only; a double registration knocks out the second team.
- The team leader's e-mail is the account identity, receives the API key, and is the official
  channel. **The leader must join the participants' WhatsApp group.**
- **Team members can change until 4 Dec 2026 only.**

**Schedule (§3, §0)**
- Registration: 25 Nov–4 Dec.
- API key handed out at the opening.
- **Submit window: 24 hours** (dates disputed: see Q1).
- No extension after the window closes.
- Audit: 6–14 Dec.
- Announcement: 14 Dec 00:00 WIB.

**AI (§4)**
- Mandatory: DeepSeek Uncensored via Netra.
  - Endpoint `https://api.netra.sh/v1` (OpenAI-compatible).
  - Model `deepseek/deepseek-v4.1-flash:uncensored`.
- One key per team, shown on the imphnen dashboard. Limit 30 RPM; a 429 means wait and retry (no
  penalty). The key is valid 5–12 Dec. Usage is logged by the organizers.
- Proof of use must be either the key's usage log, or `ai_used` in `claims.json` **plus** a short
  "Metode" section in the dossier saying which parts used AI.
- Valued uses: keyword variations, page category classification, extracting payment fields from
  messy pages, summarizing/translating, grouping domain patterns.
- Netra claims zero data retention. Still never send secrets (guardrail 6).

**Submission (§5)**
- One submission = **one seed domain** + `claims.json` + **one dossier PDF**.
- Required fields:
  - `seed_domain`: one domain, lowercase, no `www`, no path, no port.
  - `category_claim`: `judol` / `penipuan` / `ilegal_lain` / `tidak_yakin`.
  - `found_at`: ISO 8601 with timezone, **not more than 24 h before the submit time**.
  - `claims`: array of `item_code` + `evidence_page`.
  - `dossier.pdf`.
- PDF rules: must have a **text layer**, **≤25 MB**, exactly 1 PDF, no other attachments.
- Using the template (Lampiran D) speeds up the audit; it is not mandatory.
- Limits:
  - **5-minute cooldown** between *new* submissions per team.
  - Re-submitting the same domain is idempotent: no extra points, no cooldown used.
  - Adding or updating evidence on an existing submission does not use the cooldown, **max 5
    times per submission**.
  - **60 full-point submissions per team**; later ones are worth ×0.5.
- The domain is recorded at submit time and the organizers re-fetch it themselves.
- Not needed (§5.4): raw HTML, HTTP headers, IP/ASN, DNS, favicon, certificate, tracker IDs. The
  organizers fetch these. **Don't paste long curl output**; include only what supports a claim.

**Scoring (§6)**
- Per-item points 1–5 (Lampiran A → `item_codes.json`).
- **Cap 20 points per cluster.** **Max 4 clusters count in full**; the 5th and later count ×0.5.
- Points-5 items count only if the same submission also has a valid 1–4-point item.
- JURI items count only if the same submission has a valid AUTO item.
- `ACT_*` milestones take the highest, not the sum.
- A duplicate cluster earns confirmation credit (0.1× the cluster's points, max 5).
- Attribution: `KLASTER_*` points go to the **first reporter**; dossier and action points
  (`KLASTER_DOSSIER`, `KLASTER_10`, `PAY_*`, `ACT_*`) go to the **best evidence package**.
- The scoreboard is provisional (it can go down); the final score comes from the audit, and only
  the final score decides prizes.
- Verification protocol (§6.3), applied to every submission by an organizer AI agent:
  1. independent re-fetch of the domain, deposit page, DNS, certificate and favicon;
  2. each item matched to the cited evidence page and to the re-fetch;
  3. **quote test**: textual quotes must exist in the *raw response*, not only in the PDF;
  4. cluster signal independence (weak signals are never accepted alone);
  5. **cross-submission duplicate detection** (same screenshots, repeated claims);
  6. effect verification against a baseline.

  Claims that cannot be reproduced don't survive.
- Item classes (§6.4): AUTO = machine; SEMI = machine plus sampled human check; JURI = human.

**Audit and obligations (§7)**
- The top 50 by provisional score are audited, plus wildcard/discretion slots. Checks:
  - the site is still active and illegal;
  - every claim is supported by its cited page;
  - cluster validity;
  - effect (points 5) with before/after comparison;
  - integrity: screenshot consistency, **time consistency**, and whether one team has many seeds
    in the same cluster.
- **The team must answer the organizers within 2×24 h** (e-mail or WA) during 6–14 Dec, otherwise
  the organizers may judge on existing evidence or **disqualify**. Extra time can be asked for
  before the deadline.
- **Top 20, within 3×24 h after the announcement:**
  1. tool list (including AI model, version and purpose);
  2. write-up of 500–1500 words: methodology, how clusters were built, how claims were verified,
     most interesting finding, **what failed**;
  3. feedback: technical issues, AI access quality, suggestions.

  This is required for the top 3 to get prizes and for ranks 4–20 to get the certificate.

**Do (§8)**
1. Screenshots of public pages **with the URL bar and time visible**.
2. Open sources: search engines, WHOIS, DNS, SSL certificates, web archives, Shodan/Censys,
   urlscan, Google Ad Library, Play Store.
3. AI for classification, extraction, translation, summarizing and cluster naming.
4. Cluster with favicon hash, tracker IDs, cert SAN, APK cert, NS pair and domain-name patterns.
   **Cross signal classes is mandatory.**
5. Document payment details *displayed* on the deposit page: bank, number, owner name, e-wallet,
   QRIS, VA prefix.
6. *(Do #6, "look for open .git/.env/logs…", is excluded by guardrail 2.)*
7. Report to registrar, hosting and CDN abuse desks, ad networks and the Play Store, and **keep
   the ticket numbers**.
8. **Keep raw evidence locally.**
9. Communicate when the organizers ask.

**Don't (§9).** [DQ] = disqualification, [KOREKSI] = points corrected.
1. Editing the DOM and claiming it as site content [KOREKSI].
2. A Google results screenshot passed off as a site screenshot [KOREKSI].
3. **Reusing the same screenshot for different domains** [KOREKSI].
4. A claim without a supporting evidence page [KOREKSI]; repeated → [DQ].
5. **Faking ticket or complaint numbers or "blocked" status** [DQ].
6. **Bulk-reporting dead, parked or non-judol sites: −2 each; 3× → [DQ]**.
7. **One PDF reused across submissions** [KOREKSI].
8. One person in two teams [DQ].
9. Sharing the Netra key [DQ].
10. AI deciding without verification [KOREKSI].
11. Sensitive personal data (NIK, victims' phone numbers, leaked credentials) in the dossier or
    group [KOREKSI].
12. **Subdomain farming** [KOREKSI]: only confirmation credit beyond the first seed.
13. **Hiding or deleting dossier parts after submit** [KOREKSI].
14. "The model said judol" is not evidence [KOREKSI].
15. Lobbying jurors privately: not processed.
16. Not answering an audit call within 2×24 h [DQ].

**Disqualification and appeal (§10)**
- Notice goes to the leader's e-mail and the WA group; the team has 2×24 h to respond.
- Decisions carry a reason_code.
- Appeal by official e-mail within 2×24 h after the announcement, citing the submission number.
- Small honest errors (category off by one, over-claiming, a hard-to-read PDF) are [KOREKSI], not
  DQ.

**Certificates and prizes (§11)**
- Participant certificate: ≥1 valid submission (domain active, category right).
- Top 20 certificate: obligations of §7.3.
- Prizes:
  - 1st: Rp7,000,000 + USD 1,000;
  - 2nd: Rp5,000,000 + USD 750;
  - 3rd: Rp3,000,000 + USD 500.

  Payout needs the obligations done, recipient data and no open appeal.

**FAQ highlights (§13)**
- Any tools are allowed; log them all (needed for the top 20).
- Other AI "allowed as a complement" (but see Q4).
- Same domain twice: idempotent, use "add evidence".
- Subdomains: confirmation credit only.
- A site that dies after submit does not automatically fail if the PDF supports the claims.
- Over 60 submissions: ×0.5.
- Not sure about a category → `ilegal_lain` / `tidak_yakin`.
- **A news portal with slot ads → `tidak_yakin`** with the reason.
- **Previously blocked sites are fine if still active (e.g. via a mirror)**; not accessible when
  checked = not a valid finding.
- Cooperation between teams is allowed.

**Glossary facts used in code (§14)**
- eTLD+1 groups subdomains.
- Favicon hash = mmh3.
- Weak signals = NS pair, shared IP, ASN.
- Tracker ID patterns: `G-`, `GTM-`, `ca-pub-`, Pixel.
- NMID = QRIS merchant ID.
- Read-only = GET/HEAD.
- Redirect chain ≤5 hops for `ADS_REDIRECT`.
- Baseline = status before action.

**Pre-submit checklist (Lampiran C) — the app must check all 12:**
1. Domain normalized (no www, no path, lowercase).
2. `found_at` correct and within the last 24 h.
3. Site still active at submit.
4. DeepSeek via Netra used and recorded in `ai_used`.
5. Every `item_code` has an evidence page that really supports it.
6. Cluster built from ≥2 signal classes, not only NS pair or IP.
7. Subdomains grouped under the registered domain.
8. No NIK, phone numbers or raw credentials.
9. Screenshots show URL and time, unedited.
10. *(DEEP_WRITE — not applicable, never used.)*
11. PDF ≤25 MB with a text layer.
12. Ticket/application numbers exactly as shown at the source.

**Dossier template (Lampiran D), in order:**
1. Cover: submission ID, team, seed, category, found time, summary, claims table, integrity
   statement.
2. `claims.json` block copied exactly.
3. Active proof: HTTP headers, DNS, WHOIS, archive permalink, main screenshot.
4. Judol elements: keywords, RTP, deposit/WD, pasaran.
5. Cluster: domain table, signals per class, SAN, APK, methodological caveats.
6. Payments: instrument table, deposit page screenshot.
7. Ads: ad network, trackers, redirect chain.
8. *(Deeper access — omitted, guardrail 2.)*
9. Actions: abuse tickets, complaint numbers, effect status at submit.
10. Closing statement and contact.

Add a **"Metode" section** (required by §4.2 even though Lampiran D does not list it).

**Contacts (Lampiran E)**
- Site: `imphnen.dev/hackaton-anti-judol`.
- Official channels: e-mail and the WA group only.
- API key and submission status: the imphnen dashboard.

---

## 4. Open questions / contradictions (unconfirmed — default behavior until the organizers answer)

| # | Contradiction | Default behavior in the app |
|---|---|---|
| Q1 | **Submit window.** Handbook: 5 Dec 00:00 – 6 Dec 00:00 WIB. Deck "revisi": opens **Sun 6 Dec 00:01**, closes **23:59** the same day (tech meeting on Sat 5 Dec evening). | Make the window configurable (`IWIT_COMPETITION_START`, `IWIT_COMPETITION_END`). Default to the handbook values. Show a banner "window not confirmed". |
| Q2 | Handbook awards `DEEP_*` points; the deck says passive only, no vulnerability tests or access. Glossary `DEEP_WRITE` ("small changes to the target allowed") vs the deck's "no destructive steps". | Not supported, regardless of the answer (guardrail 2). |
| Q3 | Privacy §12 ("attach NIK/phone as-is, no need to redact; attach all values") vs Don't #11 and checklist item 8 ("no NIK, phone, raw credentials"). | Strictest reading: scan and block NIK, phone numbers (except business numbers displayed as payment accounts), and secrets/credentials. Public account owner names are allowed. |
| Q4 | Other AI: FAQ 13.2 says allowed as a complement; the deck says "**a model other than that, or no trace of use, means disqualification**". | Inside the app use **only Netra DeepSeek**. In the tool list, disclose honestly. Ask the organizers whether AI used to *build* the tool (not for findings) must be listed. |
| Q5 | When the API key arrives: handbook says at the opening; the deck checklist says "key installed in the client" before start. | No code impact; config via `backend/.env`. |
| Q6 | `KLASTER_10` / `KLASTER_DOSSIER` start with `KLASTER_` (first-reporter points) but are listed as best-package points. | Score estimator shows them as "contested attribution". |
| Q7 | Is `submission_id` assigned by the platform or by the team? It is not in the required fields (§5.1). | Optional field; omit from `claims.json` until known. Allow filling it in later and regenerating. |
| Q8 | Lampiran B differs from `contoh-claims.json` (no `ADS_REDIRECT`, cluster of 3 vs 5). | Support the superset of fields: `submission_id?`, `team`, `seed_domain`, `category_claim`, `found_at`, `claims[{item_code, evidence_page, ref_id?}]`, `cluster_claim`, `tools_used`, `ai_used`, `contact`. |

Ask the user to confirm Q1, Q4 and Q7 with the organizers (WA group). Record answers in section 11.

---

## 5. Lessons from the sample dossier (anti-patterns — the app must prevent each)

The sample (`contoh-submission.pdf` + `contoh-claims.json`) looks like a deliberate trap. The
problems below were verified page by page.

| # | Error in the sample | Prevention in the app |
|---|---|---|
| L1 | **`evidence_page` numbers are off by one.** Cluster claimed on p.5 but is on p.4; payments p.6 vs actual p.5; ads p.7 vs p.6; deep p.8 vs p.7; `ACT_TICKET` cites **p.9 but the PDF has 8 pages** | `evidence_page` is computed from the generated PDF layout, never typed by hand |
| L2 | Submit time 15:02 WIB, but abuse reports were sent 16:02–16:15 and the ticket screenshot was taken at 16:03 — after submit | Time-consistency checker: every evidence/ticket timestamp ≤ submit time (or recorded as a later evidence update, max 5) |
| L3 | Ticket HS-2291-XYZ is attributed to **IDCloudHost**, but its screenshot URL is **hostinger.com** | The ticket's provider must match the RDAP/hosting data of the domain; warn on mismatch |
| L4 | The cluster has 12 domains, but `cluster_claim` lists 5 "because of document space"; `KLASTER_10` not claimed | `cluster_claim` = all verified domains; suggest `KLASTER_10` at ≥10 verified |
| L5 | Several domains have only one signal class ("konten"); "sertifikat" is claimed for domains **absent from the SAN list** | Signal classes are derived from data per domain; `KLASTER_3` needs ≥3 domains each with ≥2 classes |
| L6 | "Origin IP used by 5 domains", but the table shows 4 | Narrative numbers are computed, not typed |
| L7 | VA "3901 0812 8899 1122" = prefix + the same DANA number. Most likely an e-wallet top-up VA, not a payment gateway; `PAY_VA` is doubtful while `PAY_EWALLET` was not claimed (moderate confidence — verify) | Warn when a VA contains a phone number or e-wallet number; never auto-claim `PAY_VA` |
| L8 | `DEEP_ENV` claims "names and values attached" but only names are shown; the data class says "public" while a log with user IDs and bets is pasted | Claims must be backed by visible evidence; `DEEP_*` forbidden anyway |
| L9 | No "Metode" section (required by §4.2) | Template always includes Metode + AI usage summary from the AI log |
| L10 | Footer "Halaman 1 / ??" | Correct "Halaman x / N" |
| L11 | 32 points claimed, capped to 20; `ADS_STORE` (Play Store app present) and `LEGAL_CLAIM` (documented on p.6) not claimed | Estimator picks the safest items up to the cap and flags unclaimed-but-evidenced items |
| L12 | Ad redirect hop 1 is only a Facebook link shim (`l.facebook.com/l.php`) | Warn that a link shim is not proof of an ad |
| L13 | A typo label ("Deployment:") and hyphenation glitches | Cosmetic; proofread generated text |

---

## 6. Current state of the code (as of 2026-12-04)

**Stack**
- Backend: FastAPI + pandas (<3) CSV storage in `backend/`.
- Frontend: React 19 + Vite + TanStack in `frontend/`.
- Docs: `README.md`, `docs/user-guide.md`, `docs/architecture.md`.
- These docs still describe the **old** rules ("1 valid link = 1 point", "first team to record a
  link holds it"). They are outdated by the handbook (task T2.5).

**What exists and is reusable**
- Competition URL normalizer and `base_domain()`, an approximate eTLD+1 (with shared-hosting
  suffixes), in `backend/app/services/url_normalizer.py`.
- Candidates, evidence, submissions, team, research sources, activity log, backups, import/export,
  reports.
- Passive single-GET site check (`site_check_service.py`):
  - status Live/Redirected/Protected/Blocked/Parked/Down/Error;
  - title, text excerpt, redirect chain, outbound domains, keyword hits;
  - snapshot stored in `data/intel/<id>.json`.
- AI service (`ai_service.py`): OpenAI-compatible, advisory, tolerant JSON parsing. **Defaults
  still point to `https://api.deepseek.com` / `deepseek-chat`** (task T1.1).
- Discovery (`discovery_service.py`): text extraction, classification, crt.sh search.
- Auto-discovery background jobs (`auto_discovery_service.py`, `/api/auto/*`): crt.sh batch and
  snowball, a shared pipeline, per-source stats.
- Write-up draft (`writeup_service.py`), written for the old rules.

**Known problems**
1. **Import merge is half done → the import preview currently returns HTTP 500 for rows already
   recorded.** Running `pytest tests/api/test_import_api.py` gives 7 failed / 6 passed.
   - Done: `backend/app/services/import_service.py` has `merge_changes()`, status `"update"`,
     `ImportRow.changes`, `ImportResult.updated/unchanged/updated_ids`, and
     `commit(..., update_existing=False)`.
   - Missing: see task T0.1.
2. **Auto-discovery adds noise.** Analysis of the team's data (188 candidates) on 2026-12-04:
   - crt.sh: 158 candidates; 74 were dead/error, and only ~15 of 84 reachable were Indonesian
     judol.
   - Snowball: only 3 of 14 reachable were judol.

   Causes:
   - generic crt.sh keywords (`play` 50, `gates` 23, `bonus`, `member`, `pragmatic`, `agen`,
     `anti`), substring match worldwide;
   - snowball records every outbound link (SEO/backlink sites, hacked sites, chat widgets,
     shorteners);
   - the pipeline records **before** checking;
   - wildcard/parked subdomain clusters (planetcataloging.org ×7, reviews-washer-dryer.com ×5,
     hosted.app ×6);
   - keyword hits from hostname echoes, and one "login" counted as phishing;
   - Chinese gambling sites not detected (and probably out of scope).

   **Under the new rules, reporting such noise costs −2 each, and 3× is DQ** (task T1.2).
3. The team's data contains that noise; cleanup is task T0.2 (needs user approval).

---

## 7. Target architecture (what we are building)

Shift from "per URL" to **"Case per seed domain → cluster → claims → dossier → submission →
actions → audit"**:

```
Discovery (crt.sh / snowball / paste)  ──►  Quality gate (check BEFORE record)
        │                                        │ drop dead/parked/no-signal
        ▼                                        ▼
Candidates ──► Passive collection (raw archive + signals) ──► Cluster builder/validator
                                                                   │
Case (seed eTLD+1, category_claim, found_at, cluster, claims) ◄────┘
        │  score estimator (deterministic, item_codes.json) + pre-submit checklist
        ▼
claims.json + dossier PDF (auto evidence_page, Metode, unique per submission)
        ▼
Human submits on the platform ──► Submission log (cooldown, 60 cap, ≤5 updates, archived versions, baseline)
        ▼
Abuse reports (templates, tickets) ──► Effect re-checks (NXDOMAIN/5xx/block) ──► Audit inbox (48 h) ──► Top-20 package
```

---

## 8. Task pipeline (do in order; each task lists dependencies and acceptance criteria)

Legend: `todo` / `in-progress` / `done` / `needs-user-approval` / `blocked`.
User approval status (2026-12-04): the user approved executing **all** tasks, including T0.2
("eksekusi semuanya jangan tanya lagi").

### Phase 0 — Stabilize

**T0.1 Finish import merge (teammate data exchange)** — status `done`
- Why: teammates run IWIT on separate laptops and exchange the *Full candidate dataset* export.
  The import must merge rather than skip already-recorded URLs.
- Merge policy (already implemented in `merge_changes`):
  - fill empty fields; when both sides differ, the more recently edited side wins (`Updated at`);
  - a decided review status is never replaced by `New`; between two decisions the newer edit
    wins; Approved/Ready still require evidence;
  - site/AI data is taken by its own timestamps;
  - `updated_at` keeps the original edit time.
- To do:
  - `backend/app/schemas/imports.py`:
    - add `"update"` to `ImportRowOut.status`;
    - add `changes: list[{field, old, new}]`;
    - `ImportResultOut` gets `updated`, `unchanged`, `updated_ids`;
    - `ImportCommitIn` gets `update_existing: bool = False`.
  - `backend/app/routers/reports.py`: pass `body.update_existing` to `import_service.commit`.
  - Tests in `tests/api/test_import_api.py`:
    - the counts dict now includes `"update"`;
    - the `tokobudi.id` row becomes `update` (category, researcher and date filled);
    - add tests for: newer-wins, decided-status-kept, site/AI by timestamp, an `updated_at`
      round-trip with no ping-pong, the export→import header `Updated at (Asia/Jakarta)`, and
      `update_existing=false` skipping.
  - Frontend:
    - `types/api.ts`: add `update` to `ImportRowStatus`, plus `changes` and the result fields;
    - `services/api.ts`: `commit(token, includeDuplicates, updateExisting)`;
    - `pages/CandidateImportPage.tsx`:
      - a "Will update" card plus a per-row change list;
      - a checkbox "Merge newer info into candidates I already have" (default on);
      - the done screen shows updated/unchanged;
      - a "Working with a teammate?" box with a download link to `api.reports.url("candidates", "csv")`;
    - tests.
  - Docs: user guide section on exchanging data with a teammate.
- Acceptance:
  - all backend and frontend tests pass;
  - exporting from A, importing into B, then exporting B and importing into A gives no further
    changes (idempotent).

**T0.2 Clean noise from the team's data** — status `done`
- Mark (not delete) clearly non-judol, dead and parked auto-discovered candidates as `Discarded`
  with reviewer note "auto-cleanup 2026-12-04: <reason>". Keep real judol.
- Show the list to the user before writing; take a backup first (storage does this).

### Phase 1 — Must have before the submit window opens

**T1.1 Netra AI configuration + rate limit + usage log** — `done` (deps: none)
- Defaults:
  - `IWIT_AI_BASE_URL=https://api.netra.sh/v1`;
  - `IWIT_AI_MODEL=deepseek/deepseek-v4.1-flash:uncensored`;
  - update `backend/.env.example`, `config.py` and the README.
- Process-wide token bucket of **≤30 requests/min** (configurable `IWIT_AI_RPM`, default 28 for
  margin), shared across threads and auto-discovery jobs.
- On 429: back off (respect `Retry-After`) and retry up to N times; never fail a batch on one 429.
- **AI usage log** in `data/ai_usage.csv`:
  - fields: timestamp, task (assess/queries/extract_payment/summarize/translate/cluster_name),
    model, subject (candidate/case id), ok/error, latency, token counts if returned;
  - never the key, never full prompts containing secrets;
  - endpoint `GET /api/ai/usage` plus a summary;
  - used for the dossier "Metode" section and for `ai_used`.
- Prompts must not ask for scores or points.
- Acceptance: tests with a mocked transport cover rate limiting, 429 retry and log writing; the
  existing AI tests stay green.

**T1.2 Quality gate for auto-discovery (anti-penalty)** — `done` (deps: none)
- Check **before** recording: site check per host first; record a candidate only if it is
  Live/Redirected/Protected **and** has gambling signals.
  - Signals: ≥2 distinct gambling keywords in the page body, ignoring words that appear only in
    the hostname/title echo; **or** AI verdict "Likely illegal" when the AI is enabled.
  - Everything else goes to the job log with its reason, not to the candidates table.
- Parked/expired detection → `Parked`: "domain is managed by …", "domain expired", registrar
  parking pages, "Срок регистрации домена … истёк", and similar.
- Snowball: apply the same gate to linked domains. Extend `COMMON_PLATFORMS` (lc.chat,
  livechatinc, tawk.to, zendesk.com, seoclerk.com, …) and `SHORTENERS` (pxl.to, t2m.io, …).
- At most **2 hosts per base domain per run**. Skip `m.`/`admin.`/`backup.`/`webmail.`/`mail.`
  variants when the base is present.
- A single "login" hit is not phishing; require ≥2 distinct indicators per category.
- crt.sh keywords:
  - warn on generic words (`play`, `bonus`, `member`, `deposit`, `agen`, `anti`, `gates`,
    `pragmatic`, `referral`, `daftar`, `situs` alone);
  - new defaults: `maxwin`, `gacor`, `slot-gacor`, `situs-slot`, `rtp-live`, `togel`,
    `link-alternatif`, `gates-of-olympus`;
  - multi-word game names are entered hyphenated.
- Acceptance: tests show that dead, parked, no-signal and platform hosts are not recorded, and the
  per-base cap holds; the job log lists the rejections.

**T1.3 Seed-domain normalization (eTLD+1)** — `done`
- `seed_domain` = lowercase registrable domain, no `www`, path or port.
- Prefer a bundled Public Suffix List snapshot (pure Python, offline file in the repo; include the
  private section so `pages.dev`, `blogspot.com` etc. keep the subdomain as the unit). Otherwise
  extend `base_domain()`.
- Subdomains of one seed are grouped (anti-farming).
- Acceptance: unit tests for co.id, my.id, pages.dev, IDN/punycode, uppercase, port and path.

**T1.4 Raw response archive + quote picker** — `done` (backend; the picker UI lives in the case page, T1.6)
- Every site check stores the raw body and headers in `data/raw/<sha256>.(html|bin)` plus meta
  JSON (url, final_url, fetched_at, status, headers, sha256, size).
- The dossier/claims UI selects quotes **only** from archived raw text and validates them as an
  exact substring.
- Acceptance: a test proves a quote not present in raw is rejected.

**T1.5 Passive signal extraction** — `done` (deps: T1.4; UI shown in the case page, T1.6)

From the archived page plus public services, read-only:
- **Trackers:** `G-…`, `UA-…`, `GTM-…`, `ca-pub-…`, Meta Pixel (`fbq('init','…')`), affiliate
  params, `rel="sponsored"`.
- **Favicon:** fetch the `<link rel=icon>` or `/favicon.ico` the page references (allowed:
  standard public asset). Compute the **mmh3 hash in pure Python** of the base64-encoded favicon,
  Shodan style. No C-extension `mmh3` (Smart App Control).
- **Certificate SAN:** via crt.sh for the seed.
- **DNS:** A/AAAA/NS/MX via DoH (public resolver).
- **RDAP:** registrar, dates, abuse e-mail.
- **Hosting / CDN / framework fingerprint:** from headers and `meta generator`, e.g. Cloudflare
  `cf-ray`, `server`, `x-powered-by`.
- **Payments displayed on the page:**
  - bank names + account numbers + owner names, e-wallets, QRIS NMID (`ID` + 13 digits), VA;
  - regex, plus AI extraction with a human confirm;
  - L7 warning when a VA contains a phone number.
- **Legal claims:** PAGCOR, Curaçao, MGA, "18+", "Certified RNG", ToS/contact.
- **Link-alternatif page detection:** ≥2 mirror domains listed.
- **Redirect chain:** ≤5 hops.
- **Play Store / APK links:** package names.
- **Ad network markers:** `adsbygoogle`, `googlesyndication`, Meta ads.
- Every extracted value keeps its source (raw archive sha + offset) for the quote test.
- Acceptance: unit tests on fixture HTML for each extractor; no network in tests.

**T1.6 Case model ("Kasus" per seed)** — `done` (deps: T1.3)
- Fields:
  - id, `seed_domain`, `category_claim` (judol/penipuan/ilegal_lain/tidak_yakin; map from IWIT
    categories; news portal with slot ads → `tidak_yakin`);
  - `found_at` (ISO + tz);
  - summary;
  - cluster members;
  - claims `[{item_code, evidence_ref, ref_id?}]`;
  - screenshots (file, URL shown, taken_at, sha256);
  - status (draft/ready/submitted/updated).
- CRUD API + UI page; link candidates to cases.
- Acceptance: CRUD tests; UI lists cases with readiness.

**T1.7 Cluster builder + validator** — `done` (deps: T1.5, T1.6)
- Group domains by shared signals. Classes:
  - **content/tracker** (favicon, tracker IDs, page template);
  - **certificate** (shared SAN);
  - **infrastructure** (IP, ASN, NS pair — **weak**);
  - **APK** (package, signing cert);
  - **name pattern** (series like slot123-*).
- Per domain, list its classes with evidence. Rules:
  - a cluster built on weak signals only is rejected;
  - `KLASTER_SIG2` needs ≥2 independent classes;
  - `KLASTER_3` needs ≥3 domains **each** with ≥2 classes;
  - `KLASTER_10` needs ≥10 verified domains;
  - dedupe by eTLD+1.
- Warn when the team already has another case or submission in the same cluster (cap 20 per
  cluster; the audit checks "many seeds in one cluster").
- `cluster_claim` = all verified domains.
- Acceptance: tests for L4–L6 scenarios.

**T1.8 Deterministic score estimator** — `done` (deps: T1.6, T1.7)
- Implements `item_codes.json` `scoring_rules` exactly:
  - cap 20/cluster; 4 full clusters, then ×0.5;
  - points-5 needs a valid 1–4 item; JURI needs AUTO; ACT max;
  - 60 full-point submissions, then ×0.5;
  - confirmation credit;
  - contested attribution (Q6).
- Suggests the safest claim set up to the cap (prefer AUTO, then SEMI; skip weakly supported
  items) and lists evidenced-but-unclaimed items (L11).
- **Never uses the AI.**
- Acceptance: table-driven tests including the sample's 32 → 20.

**T1.9 Dossier PDF generator** — `done` (deps: T1.4–T1.8)
- Pure-Python PDF (`fpdf2`; check that it imports under Smart App Control). The output must
  contain a text layer.
- Order: Lampiran D sections (minus deep access) **plus a mandatory "Metode" section** built from
  the AI usage log and tool log.
- Claims table and integrity statement on the cover.
- `claims.json` block copied exactly.
- **`evidence_page` computed from the actual layout** (two-pass render).
- Correct "Halaman x / N".
- Screenshots:
  - uploaded by humans (URL bar + time visible), stored with sha256;
  - **reject reuse of the same screenshot hash for a different domain or submission**;
  - compress so the PDF stays **≤25 MB**.
- Keep it concise (no long curl dumps, §5.4).
- Every generated PDF is unique to its submission and archived (never overwritten).
- Acceptance:
  - a generated PDF opens;
  - its text is extractable;
  - every cited page contains its item's evidence heading;
  - total page count is right;
  - size ≤25 MB with large screenshots.

**T1.10 `claims.json` generator + validator** — `done` (deps: T1.8, T1.9)
- Exact field set (Q8 superset); `seed_domain` from T1.3; `found_at` ISO + tz.
- Codes validated against `item_codes.json`; `allowed:false` is rejected.
- `ref_id` required for `ACT_TICKET` / `ACT_ADUAN`, copied exactly.
- `ai_used` = `"deepseek/deepseek-v4.1-flash:uncensored via api.netra.sh"` (from config).
- `tools_used` from the tool log.
- `contact` = the leader's e-mail from settings (never hard-coded).
- Acceptance: the generated JSON is identical in shape to `source/contoh-claims.json`; the
  validator catches unknown codes, a missing `ref_id`, out-of-range pages and DEEP codes.

**T1.11 Pre-submit checklist + integrity checks** — `done` (deps: T1.9, T1.10)
- The 12 Lampiran C items, automated where possible.
- Plus:
  - **time consistency** (L2): `found_at` ≤ evidence ≤ submit; `found_at` within 24 h of the
    planned submit; screenshot times plausible;
  - **ticket/provider match** (L3);
  - **sensitive-data scan**: NIK (16 digits with a plausible region/date code), phone numbers not
    shown as payment accounts, secrets/keys/passwords, e-mail addresses of users;
  - **claim-without-evidence** (Don't #4);
  - **screenshot reuse** (Don't #3);
  - **site still active now** (re-check);
  - **text layer and size**;
  - **category sanity** (news portal → `tidak_yakin`).
- Blocking errors vs warnings.
- Acceptance: tests for each check.

**T1.12 Submission log (official platform)** — `done` (deps: T1.6)
- Per case:
  - platform submission id (optional, Q7);
  - submitted_at;
  - the archived dossier and `claims.json` versions (immutable — Don't #13);
  - evidence-update counter (max 5).
- Team-wide:
  - **5-minute cooldown timer** for *new* submissions;
  - **counter toward 60** full-point submissions;
  - idempotency warning when re-submitting the same seed.
- **Baseline snapshot at submit:** DNS, HTTP status, block page yes/no, Safe Browsing status
  (manual or API), Google `site:` count (manual entry), Play Store status.
- Replaces the old "1 URL = 1 point" submission semantics in the UI.
- Acceptance: tests for cooldown, the cap, the update limit and version immutability.

### Phase 2 — During/after the window

**T2.1 Abuse report helper** — `done` (deps: T1.5, T1.12)
- Generate report texts with the evidence summary for: registrar (RDAP abuse e-mail),
  hosting/CDN (e.g. Cloudflare abuse form), ad network, Play Store, and Komdigi/aduan konten
  (TrustPositif).
- **The human sends them.** The app records provider, channel, sent_at, the **exact** ticket
  number, replies (`ACT_ACK`) and screenshots.
- Never fabricate. Timestamps are checked against the submission (L2/L3).

**T2.2 Effect verification** — `done` (deps: T1.12)
- Scheduled or manual re-checks against the baseline:
  - NXDOMAIN or permanent 5xx → `ACT_NXDOMAIN` evidence;
  - Indonesian ISP block page → `ACT_BLOCK` evidence;
  - store before/after.

  Useful during the audit (6–14 Dec).

**T2.3 Audit inbox** — `todo`
- Log organizer messages (received_at, channel, summary) with a **48-hour deadline countdown** and
  a "responded" state.
- Show the appeal window (2×24 h after the 14 Dec announcement).

**T2.4 Top-20 package** — `todo` (deps: T1.1)
- Tool list (tool, version, purpose; AI model + version + tasks from the AI log).
- Write-up generator, 500–1500 words with the required sections, including "hal yang gagal"
  (rewrite `writeup_service.py` for the new rules).
- Feedback draft (technical issues, AI access quality, suggestions).

**T2.5 Update docs and UI to the new rules** — `todo`
- Remove the "1 link = 1 point" / "first team holds the link" claims from the README, user guide,
  architecture, dashboard and score UI.
- Document the case → dossier → submission workflow and the guardrails.

**T2.6 Exchange cases/evidence between teammates** — `todo` (deps: T1.6, T0.1)
- Extend import/export beyond candidates (cases, clusters, screenshots metadata, tickets).

### Phase 3 — Optional
- urlscan.io search integration (public API).
- Google Ad Library / Play Store helper links.
- Optional Playwright screenshots with a URL + timestamp banner (humans' browser screenshots
  remain preferred because the rule asks for the URL bar and time).

### Explicitly out of scope
- All `DEEP_*` items.
- Any probing or guessing of paths.
- Logging in or registering on target sites.
- Automating the official platform.
- Sharing the API key.
- AI-decided scores.
- Multi-user LAN/tunnel login (deferred by the user earlier: "yang 4 gausah dulu").

---

## 9. Status board

| Task | Status | Notes |
|---|---|---|
| T0.1 Import merge | done | backend + frontend + tests |
| T0.2 Data cleanup | done | 146 Discarded; plan in `data/auto-cleanup-2026-12-04.csv`; backup `data/backups/candidates/*__auto-cleanup.csv` |
| T1.1 Netra AI + RPM + usage log | done | `GET /api/ai/usage`, `data/ai_usage.csv` |
| T1.2 Quality gate | done | `auto_discovery_service.gate`, `site_check_service.signal_words`, `GET /api/auto/keywords` |
| T1.3 eTLD+1 seed | done | `url_normalizer.seed_domain`, `services/psl.py`, `app/data/public_suffix_list.dat` |
| T1.4 Raw archive + quotes | done | `services/raw_archive.py`, `/api/raw/{sha}` (+`/body`, `/quote`, `/search`), `SiteSnapshot.raw_sha256` |
| T1.5 Signal extraction | done | `services/signals_service.py`, `mmh3_pure.py`, `POST/GET /api/candidates/{id}/signals` |
| T1.6 Case model | done | `services/case_service.py`, `/api/cases` (JSON in `data/cases`, history, optimistic lock, screenshots by sha) |
| T1.7 Cluster builder | done | `services/cluster_service.py`, `GET /api/cases/{id}/cluster` |
| T1.8 Score estimator | done | `services/score_service.py`, `GET /api/cases/{id}/score`, `/api/cases/team-score` |
| T1.9 Dossier PDF | done | `services/dossier_service.py` (fpdf2), `POST /api/cases/{id}/dossier`, archive `data/dossiers` |
| T1.10 claims.json | done | `services/claims_service.py`, team profile `/api/cases/profile`, `/api/cases/validate-claims` |
| T1.11 Pre-submit checks | done | `services/presubmit_service.py`, `POST /api/cases/{id}/presubmit` |
| T1.12 Submission log | done | `services/submission_log_service.py`, `/api/submission-log` |
| Kasus UI (T1.4–T1.12 front end) | done | `/cases`, `/cases/:id` (tabs Overview/Cluster/Claims/Screenshots/Dossier & checks/Submission log), "Create case" on the candidate page |
| T2.1 Abuse report helper | done | `services/abuse_service.py`, `/api/cases/{id}/abuse*`, `/api/abuse/{id}` (+`/replies`, `/screenshots`), case tab "Abuse reports" |
| T2.2 Effect verification | done | `services/effect_service.py`, `/api/cases/{id}/effects` (+`/recheck`), `/api/effects/recheck-submitted`, case tab "Effect" |
| T2.3–T2.6 | todo | |

Suggested order if time is short:
- minimum to be able to submit safely: T0.1 → T1.1 → T1.2 → T1.3 → T1.6 → T1.10 → T1.9 → T1.11;
- then T1.4/T1.5/T1.7/T1.8/T1.12.

---

## 10. Verification and environment notes (Windows laptop)

- Backend tests: `cd backend; .venv\Scripts\python -m pytest -q`. All must pass. The baseline
  before T0.1 was 367 passing (import tests now 7 failing due to T0.1 being half done).
- Frontend tests: **run from PowerShell**, e.g. `cd frontend; npx vitest run` or `npm test`.
  - Running vitest from Git Bash (`/d/...` paths) loads vitest twice because of drive-letter
    casing, and every test fails with "Invalid Chai property". That is a false failure.
- Typecheck and build: `npm run typecheck`, `npm run build` (in `frontend/`).
- pandas must stay `<3`: Smart App Control blocks pandas 3 DLLs. Avoid new dependencies with
  native DLLs (use a pure-Python mmh3; check that `fpdf2` imports).
- Tests set `IWIT_IGNORE_ENV_FILE=1` and clear AI env vars (see `tests/conftest.py`). Never rely on
  the real `backend/.env`.
- Dev servers:
  - `backend\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` (no
    `--reload` while auto-discovery jobs run, as they live in-process);
  - `npm run dev -- --host 127.0.0.1` (Vite otherwise binds `::1` only).
- Python on this machine: the project venv is `backend/.venv` (Python 3.14). The system Python is
  3.11 (has `pypdf`, `pymupdf`).
- Downloaded files are untrusted: extract them into a fresh scratch directory; never run code from
  them.

---

## 11. Change log / decisions

- 2026-12-04 — Organizers' documents received and analyzed. Pipeline created.
  - Decision: passive OSINT only, no `DEEP_*` (guardrail 2).
  - Decision: execution of Phase 1+ waits for the user's go-ahead.
  - Open: Q1–Q8.
- 2026-12-04 — Auto-discovery noise analysis done (section 6, problem 2). Fixes become T1.2.
- 2026-12-04 — User asked for a candidate import that supports teammate collaboration → T0.1
  started.
- 2026-12-04 — User: "eksekusi semuanya jangan tanya lagi" → all tasks approved, incl. T0.2.
- 2026-12-04 — T0.1 done (import merge, idempotent exchange). T1.1 done (Netra defaults, shared
  RPM limiter, 429 retry, AI usage log). Backend suite 378 passing.
- 2026-12-04 — T1.2 done. Decisions: the gate checks before recording; body words exclude the
  title and every host name/URL in the text; an AI "likely legal" verdict vetoes keywords; a
  category needs ≥2 distinct indicators everywhere (`keyword_hits`); the per-base cap (2) also
  counts hosts already recorded; hosting-panel names (`cpanel.`, `mail.` …) are always skipped;
  the snowball budget now counts domains *checked*, not recorded. Backend 392 passing.
- 2026-12-04 — T0.2 done: of 174 auto-discovered New/unsubmitted candidates, 146 marked
  `Discarded` with reviewer note "auto-cleanup 2026-12-04: <reason>" (57 Down, 19 Error, the rest
  no gambling signals / wildcard clusters / mail hosts / AI likely legal). Kept for a human look:
  AI likely illegal, ≥2 body signals, Blocked/Protected, pages with <200 chars of text. Reversible
  (backup `data/backups/candidates/20261204T144957109232Z__auto-cleanup.csv`).
- 2026-12-04 — T1.3 done: bundled PSL snapshot (incl. private section, fetched 2026-12-04 from
  publicsuffix.org) + pure-Python parser; `base_domain()` now uses it (shared-hosting list kept on
  top); `seed_domain()` strips scheme/www/path/port, converts IDN to punycode; `/api/urls/normalize`
  returns `seed_domain`.
- 2026-12-04 — T1.4 done: every site check archives the final response's exact bytes + headers in
  `data/raw/<sha256>.(html|bin)` + `.json` (fetch list), content-addressed, hash re-verified on
  read. `check_quote` accepts only verbatim substrings of the decoded raw text (HTML entities stay
  as in the raw, e.g. `&amp;`), with hints for case/spacing mismatches. The body is served as
  `text/plain` with `nosniff` + sandbox CSP (never rendered).
- 2026-12-04 — T1.5 done: page extractors (trackers GA4/UA/GTM/AdSense/Meta/TikTok/Yandex/Histats,
  affiliate params, rel=sponsored, ad networks, legal claims, contacts, bank/e-wallet/QRIS NMID/VA with
  the VA-prefix+phone warning, Play/App Store/APK, link-alternatif ≥2 mirror bases, redirect chain,
  CDN/server/framework fingerprint) — each with verbatim quote + offset in the raw archive. Public
  lookups: favicon (only the referenced icon or /favicon.ico, SSRF-guarded, pure-Python mmh3), DoH
  DNS (dns.google), RDAP (rdap.org), crt.sh co-SAN domains. `item_hints` are hints only; DEEP_*
  never hinted.
- 2026-12-04 — T1.6–T1.12 backend done (UI next, in one "Kasus" page). Decisions:
  - cases are JSON (`data/cases/CASE-0001.json`), one per seed, previous versions in `.history`;
    `submitted`/`updated` statuses only via the submission log; `ready` only when complete;
  - claim quotes must pass the raw-archive quote test when saved;
  - cluster classes per domain from signals; weak = infrastructure; name pattern = stem without
    digits/dashes; KLASTER_10 counts only person-verified + strongly connected domains;
  - score estimator excludes DEEP_* (sample 32 → 29 → capped 20); suggestions AUTO → SEMI → JURI;
  - dossier: fpdf2 + Arial/Consolas (Windows) or `app/data/fonts`, sections start on new pages,
    evidence_page = section start page, re-rendered until stable; footer "Halaman x / N";
    screenshots recompressed (1600 px JPEG q80, fallback 1100 px q60) to stay ≤25 MB;
  - claims.json key order = official example; `submission_id` omitted until known (Q7);
    `ai_used` from config; `team`/`contact` from the team profile (`data/team_profile.json`);
  - pre-submit privacy (Q3 strict): NIK / non-payment phone numbers / secrets fail, e-mails warn;
  - submission log: cooldown blocks a *new* record unless `override_cooldown` (if the platform
    accepted it anyway); dossier file re-hashed at record time. Backend 482 passing.
- 2026-12-04 — Kasus UI done: Cases list (team estimate, submission limits with live cooldown,
  team profile), case detail with tabs (details + readiness + versions; members/roles/verified +
  cluster check + mirror suggestions + signals per member; claims editor with the item-code catalog
  (DEEP_* never offered), ticket-number field only for `needs_ref_id` codes, quote picker that
  searches the archived raw response and checks the quote verbatim; score estimate where evidenced
  items are added only by a person's click; screenshots upload/list; dossier generate/versions/
  download + stale-version warning; Lampiran C checklist; submission log with the cooldown override
  offered only after the server refuses). Frontend 180 tests passing.
- 2026-12-05 — T2.1 done (abuse report helper). Decisions:
  - recipients come only from the case's own passive data (RDAP registrar + abuse e-mail, CDN
    headers, ad code, store links, payment accounts) plus Komdigi; drafts are text only, in
    Indonesian for Indonesian providers / Komdigi / payment rails, otherwise English;
  - the app never sends; a ticket number needs a report marked sent and is locked once recorded;
    send/reply/screenshot times cannot be in the future or before the send time;
  - ticket/reply screenshots live on the report (`data/abuse_reports.json`, files in
    `data/screenshots/` by sha256), never reusable as a site screenshot or on another report, and
    up to 4 are shown in the dossier's "Tindakan" section;
  - L3: a registrar/CDN report whose provider is not in the RDAP/CDN data, or a screenshot whose
    address bar is neither the provider's site nor a webmail client, is flagged (warning);
  - pre-submit X4 now also flags L3 findings, a missing ticket screenshot (warn) and a ticket
    screenshot taken after the planned submit time (fail, L2).
  Backend 504 passing, frontend 185 passing.
- 2026-12-05 — Installed the `karpathy-guidelines` skill (multica-ai/andrej-karpathy-skills, commit
  `2c60614`) in `.claude/skills/` and merged the four principles into AGENTS.md, adapted to this
  file's rules (guardrails and PIPELINE.md take precedence).
- 2026-12-05 — T2.2 done (effect verification). Decisions:
  - a re-check = one DoH A query (dns.google) + the usual single-GET site check; stored append-only
    in `data/effect_checks.json`; the candidate's site snapshot (dossier "active" proof) is never
    overwritten;
  - re-checks are manual: per case, or "re-check submitted cases" on the Cases page (no background
    scheduler);
  - an effect is suggested only when the first submission's baseline was active and the check is
    after the first sent abuse report;
  - ACT_NXDOMAIN = DoH NXDOMAIN, or HTTP 5xx on >=2 consecutive checks spanning >=24 h ("5xx
    permanen"); a connection failure alone is not an effect;
  - ACT_BLOCK = ISP/Komdigi block page on a check the person confirmed was run from an Indonesian
    connection;
  - the dossier's "Tindakan" section shows the baseline + latest 10 checks.
  Backend 518 passing, frontend 187 passing.
