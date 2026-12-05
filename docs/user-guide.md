# IWIT user guide

For the team members who use IWIT during the competition. It follows the order you will
actually work in: set up the team, find candidates, document evidence, decide internally,
submit on the official form, record the organizers' decision, and watch the score.

## Before you start

- Open **http://localhost:5173** (the app must be running — see the README).
- In the top bar, choose your name under **“Who is working?”**. Every change you make is
  recorded under that name in the activity log. If your name is missing, add it first (next step).
- The **Check a URL** box in the top bar is available everywhere: paste any URL to see its
  normalized form and whether the team has already recorded or submitted it.

> IWIT only knows about **your team's** records. “Not in this team's records” does **not** mean
> another team hasn't claimed the URL — only the official platform knows that.

## Race-day loop (the fast path)

The competition is 24 hours and the first team to record a link gets the point, so the loop is:

1. **Discovery** → paste text / search certificate logs → **Add N as candidates** — and keep
   **Discovery → Auto-discovery** running in the background (crt.sh batch, then snowball).
2. Right there, **Check + AI** the new candidates (or select rows on **Candidates** → *Triage*).
3. On **Candidates**, filter *Site: Live, Redirected* and sort by **AI** (highest confidence first).
   Open each, read the snapshot, decide: **Ready to Submit** or **Discarded**. Redirect targets and
   linked domains can be added as new candidates from the detail page.
4. **Submissions → Ready to submit** → **Copy + mark submitted** → paste into the official form.
5. When the official dashboard shows decisions, **Update statuses** in bulk.

Before the competition starts: put the AI key in `backend/.env` (see the README), add the team,
and try the loop once with a harmless domain.

## 1. Set up the team (once)

**Team → Add member.** Up to four people. Give each a role and, optionally, an assigned research
category (e.g. *Gambling*). Renaming someone later also updates their name on all their
candidates, submissions and evidence.

## 2. Register your public sources

**Research → Add source.** Record where you look: search engines, government advisories,
official reports, news, public security research directories. Notes are a good place for usage
limits or search tips.

Lawful research only: respect each site's terms, robots.txt and rate limits; no bulk scraping,
no logging in to suspect sites, no probing. IWIT opens a candidate website only when you ask for a
site check, and then only its front page, once.

## 3. Record candidates

**Candidates → Add candidate.**

1. Paste the URL exactly as found. IWIT shows the **normalized** form as you type
   (scheme and `www.` removed, domain lowercased, `?query` and `#fragment` dropped, trailing
   slash removed — the path and its capitalization are kept).
2. If the URL is **already recorded internally**, you'll see the existing record. Usually open
   that one instead. Only use **Save anyway** if you really need a second record; it will be
   flagged as an *internal duplicate*.
3. Fill in category, discovery source and date, priority and researcher.

URLs that the competition rules don't accept are rejected with the reason: other schemes than
http/https, explicit ports, user names/passwords, IP addresses, localhost, or more than 300
characters.

**Many at once?** Candidates → **Import**. Upload a CSV or Excel file (use the template from
that page). The preview shows every row as *New*, *Already recorded*, *Repeated in file* or
*Invalid* with the reason. **Nothing is saved until you click Import.**

## 3b. Discover candidates faster

**Discovery** page, four tabs:

- **Paste text** — copy a whole search-results page (Ctrl+A, Ctrl+C), a spam SMS/WhatsApp message,
  a post or an article and paste it. Every domain is extracted, including obfuscated ones
  (`slot88[.]com`, `slot88 (dot) com`, `hxxps://…`). By default only the domain is kept; switch on
  *Keep URL paths* if you really need paths.
- **Certificate logs** — one keyword (`gacor`, `maxwin`, `slot88`, `pinjol`…) is looked up in the
  public Certificate Transparency logs via crt.sh. New certificates reveal brand-new mirror
  domains, often before search engines index them. crt.sh is sometimes slow: retry or use a more
  specific word.
- **Search queries** — ready-made (or AI-generated) queries with buttons that open Google, Bing or
  DuckDuckGo. Browse the results yourself, then paste the page into *Paste text*.
- **Auto-discovery** — background runs that find, record and check candidates by themselves (see
  below).

Each result is marked **New**, **Already recorded**, **Already submitted**, **Ignored** (big
platforms such as Facebook, news sites, `.go.id`), **Shortener** (open it manually to find the real
destination) or **Invalid**. A warning marks **variants** — another path on the same host or
another subdomain of a domain the team already has: the rules count them as different links, but
the organizers may reject a mere variant, so they are not pre-selected.

### Auto-discovery

Two independent sources feed one pipeline: *new domain → front page checked once → AI assessment
(if configured) → quality gate → recorded as a candidate (with its source)*. Each source has its own
card and **Start** button; both can run at the same time, one run per source.

**Quality gate.** Reporting a dead, parked or non-gambling site costs −2 points, and three such
corrections disqualify the team (handbook §9). So a domain is recorded **only** when:

- the site answers: *Live*, *Redirected* or *Protected* (bot challenge); and
- its page body shows **at least two different gambling words**, or the AI rates it *likely
  illegal*. Host names in the text and the page title do not count, so a crt.sh keyword cannot
  confirm itself. An AI verdict of *likely legal* (for example a news article) vetoes the words.

Expired and registrar parking pages ("domain has expired", "domain is managed by …", "Срок
регистрации домена … истёк") are *Parked*. A run also skips hosting-panel names (`cpanel.`,
`webmail.`, `mail.` …), `m.`/`admin.`/`backup.` variants of a domain that is already present, and
more than **2 hosts per domain** (counting what the team already has): extra subdomains earn no
extra credit. Every rejected host is listed in the run under *Rejected by the quality gate* with
its reason. Open one by hand if you think the gate is wrong.

- **crt.sh batch** — a list of keywords (one per line, saved in the browser) is looked up one by
  one in the certificate logs, with a 5-second pause between keywords. Source label:
  `Auto crt.sh: <keyword>`. crt.sh sometimes answers an empty list when busy; each empty keyword
  is asked once more. Use *Issued within* 30–90 days: 7 days is often empty. Prefer specific
  keywords (`maxwin`, `slot-gacor`, `rtp-live`, `link-alternatif`, hyphenated game names such as
  `gates-of-olympus`). Generic words (`play`, `bonus`, `member`, `agen`, `daftar`, `situs` …) bring
  mostly unrelated domains; the card and the run warn about them.
- **Snowball** — starts from **seeds**: live candidates the team marked *Approved / Ready to
  Submit*, ones the organizers accepted, or ones the AI rated *likely illegal*. It follows where
  each seed redirects and the domains its front page links to (big platforms, chat widgets such as
  lc.chat/tawk.to, freelance sites and link shorteners skipped), checks them, records the ones that
  pass the quality gate, and repeats from the new ones that look illegal — up to **depth** 1–3 and
  at most **Max domains checked** per run. Source label: `Auto snowball: from <site> (depth N)`. Untick
  seeds you do not want to start from.

The **Runs** panel shows each run's progress (found, new, skipped, checked, reachable,
AI-assessed, likely illegal, rejected, errors), the rejected hosts, a **Stop** button and the log. Runs live in the API process:
restarting the backend forgets the run list (the candidates stay). **Which sources pay off**
counts, per source, candidates, reachable, likely illegal, submitted and valid — put your time
where the valid points come from.

Typical rhythm: start a crt.sh batch at 00:00; review its live candidates (button *Review
reachable candidates*), approve the real ones; then start a snowball from them. Nothing is ever
submitted automatically — submitting stays on the official form.

## 3c. Check sites and ask the AI

- **Check site** opens the front page **once** (like a browser, no crawling, nothing submitted)
  and records the result: **Live**, **Redirected** (moves to another domain — that domain is a
  candidate too), **Protected** (bot challenge: open it yourself), **Blocked** (an ISP/Komdigi
  block page — the site is probably already blocked), **Parked**, **Down** or **Error**. The
  title, visible text, redirect chain, keyword hits and linked domains are saved, and a reachable
  site's capture is stored as an evidence record (it counts for the evidence gate).
- **AI assess** sends the snapshot (or only the domain name, if not checked) to the AI assistant,
  which suggests a category, a verdict (*Likely illegal / Uncertain / Likely legal*) with a
  confidence, indicators and draft evidence notes. It is **advice**: it never changes the review
  status. **Use AI suggestion** copies the category and notes into the candidate.
- Do many at once: tick candidates → **Check sites**, **AI assess** or **Check + AI** in the
  bulk bar (sent ten at a time, with progress).

## 4. Document evidence

Open a candidate (click its URL in the list) → **Add evidence**.

- **Description** — what you observed. **Source URL** — the public page where you saw it
  (a news article, an advisory). **Quality** — Weak, Moderate or Strong.
- Attach a **screenshot or PDF** to the evidence item (PNG/JPG/WEBP/GIF/PDF/TXT, up to 10 MB).
- The candidate's own URL is shown as plain text with a copy button so it can't be opened by
  accident.

## 5. Review internally

Set the candidate's **Review status**: New → Investigating → Needs Evidence → **Approved** →
**Ready to Submit** (or Discarded).

- *Approved* and *Ready to Submit* require documented evidence (an evidence URL, evidence notes,
  or at least one evidence record). IWIT refuses otherwise.
- This is the **team's** judgement against the organizer's criteria — not an official decision.
- Bulk changes: tick rows in the candidate list and use the bar that appears (researcher,
  category, priority, review status).

## 6. Submit on the official form, then record it

**Submissions → Ready to submit** lists candidates marked *Ready to Submit* that haven't been
submitted, highest priority first.

1. Click **Copy URL** and submit it **on the official competition form**. IWIT never submits
   for you.
2. Back in IWIT, click **Record submission**. The form is linked to the candidate. Set
   **Submitted at** to the exact time of your official submission (to the second — it decides
   tie-breaks) and choose who submitted. The status starts as *Pending*.
3. If the team already recorded a submission of that URL, IWIT warns you. Use **Record anyway**
   only if it really was submitted again on the official form.

**Faster:** **Copy + mark submitted** copies the URL and records the submission at that second
under your name — paste it into the official form immediately (there is an **Undo**). **Copy
all** / **Record all…** handle the whole queue, and **Record several** (top of the page) takes
any pasted list of URLs with one shared submission time. Pick your name under “Who is working?”
first.

## 7. Record the organizers' decisions

When the official platform shows a decision, set the submission's **Official status** directly
in the Submissions table:

| Official status | Meaning | Points |
|---|---|---|
| Pending | Not decided yet | 0 |
| Valid | Accepted | **+1** |
| Rejected | Not accepted (you'll be asked for the reason) | 0 |
| External duplicate | Already claimed on the official platform | 0 |

The candidate's official status updates automatically from its submissions; you never edit it
on the candidate itself.

**Many at once:** **Update statuses** → paste the URLs the official platform shows with the same
decision, pick the status (and a reason for Rejected). Each URL's latest submission is updated.

## 8. Follow the score

- **Dashboard** and **Submissions** show the **confirmed points** (Valid only) and the
  **final point**: the Valid entry with the latest *submission* time — the tie-break reference.
- **Submissions → Scoring chronology** lists every submission in time order with the points it
  earned and the running total.
- A URL scores at most once: if the same URL is recorded as Valid twice, the second is shown
  as “URL already scored”.

## 9. Reports

**Reports** downloads Excel or CSV files: the full candidate dataset (the Candidates page can
also export just the current filtered view), submissions by status, internal duplicates,
researcher performance, the scoring summary, or everything in one workbook. Times are in the
team's timezone, to the second.

**Write-up:** the three best teams must hand in a write-up. **Reports → Competition write-up**
downloads a Markdown draft (in Indonesian) with the results, team, methodology, sources,
statistics, daily timeline, rejection reasons and a compliance section, all from your data. Fill
in the parts marked *Lengkapi oleh tim*.

## 10. Keeping the data safe

- **Before risky work** (a big import, hand edits): **System → Back up all tables**.
- **Something went wrong?** System → Backups → **Restore all** on the snapshot you want. Your
  current state is backed up first, so you can undo the restore the same way.
- **Edited a CSV by hand?** System → **Data check**, then use the repair buttons it offers.
- **“Changed by someone else”** when saving: a teammate saved the same record after you opened
  it. Click **Load latest and close**, reopen it and redo your change.
- Close CSV files in Excel while IWIT is running — Excel locks open files.
