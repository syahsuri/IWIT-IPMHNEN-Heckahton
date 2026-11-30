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

## 1. Set up the team (once)

**Team → Add member.** Up to four people. Give each a role and, optionally, an assigned research
category (e.g. *Gambling*). Renaming someone later also updates their name on all their
candidates, submissions and evidence.

## 2. Register your public sources

**Research → Add source.** Record where you look: search engines, government advisories,
official reports, news, public security research directories. Notes are a good place for usage
limits or search tips.

Lawful research only: respect each site's terms, robots.txt and rate limits; no bulk scraping,
no logging in to suspect sites, no probing. IWIT never visits candidate websites for you.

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

## 10. Keeping the data safe

- **Before risky work** (a big import, hand edits): **System → Back up all tables**.
- **Something went wrong?** System → Backups → **Restore all** on the snapshot you want. Your
  current state is backed up first, so you can undo the restore the same way.
- **Edited a CSV by hand?** System → **Data check**, then use the repair buttons it offers.
- **“Changed by someone else”** when saving: a teammate saved the same record after you opened
  it. Click **Load latest and close**, reopen it and redo your change.
- Close CSV files in Excel while IWIT is running — Excel locks open files.
