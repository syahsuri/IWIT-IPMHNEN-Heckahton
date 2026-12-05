# Instructions for coding agents

This repository is **IWIT**, the team's tool for IMPHNEN **Hackathon 303 "Berantas Web Ilegal di
Indo"**.

**Before doing anything, read [docs/hackathon-303/PIPELINE.md](docs/hackathon-303/PIPELINE.md)
completely.** It is the single source of truth for:
- the competition rules (Handbook v1.0 digest);
- the hard guardrails;
- the open questions with their default behavior;
- the current state of the code;
- the ordered task list with acceptance criteria.

The organizers' original documents are in `docs/hackathon-303/source/`, and the item_code catalog
is in `docs/hackathon-303/item_codes.json`.

Non-negotiable summary (details in PIPELINE.md §2):

1. **Passive OSINT only.** Plain GET/HEAD of public pages and the assets they reference, plus
   public services (DNS/DoH, RDAP, crt.sh, urlscan, archives). No probing, path guessing,
   scanning, logins or form posts to target sites.
2. **Never implement or assist the `DEEP_*` items** (.git/.env/logs/phpMyAdmin/SQL/data/write).
   They are unauthorized access under UU ITE.
3. **Never automate the official submission platform.** Humans submit; the app prepares and
   checks.
4. **The AI is advisory.** It never sets scores, picks claims alone, or changes review status.
   Scores are computed deterministically from `item_codes.json`.
5. **Never read, print, log, commit or export `backend/.env` or the Netra API key.** Never
   fabricate ticket numbers or statuses.
6. Commit or push only when the user asks. Tests never touch the network.
7. Pick the first `todo` task in PIPELINE.md §8 whose dependencies are done. Do not start tasks
   marked `needs-user-approval` without the user's explicit yes. Update the status board and
   change log in PIPELINE.md when you start or finish a task.
8. Talk to the user in Indonesian; write code, comments and docs in English.

Windows notes: run frontend tests from PowerShell (not Git Bash); keep pandas `<3`; avoid packages
with native DLLs. See PIPELINE.md §10.

## How to work: Karpathy guidelines, adapted to this project

These four principles come from
[multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) (MIT,
commit `2c60614`). Claude Code also loads the original text as the project skill
`.claude/skills/karpathy-guidelines/SKILL.md`. **The guardrails above and PIPELINE.md take
precedence** where they disagree.

1. **Think before coding.** State your assumptions and surface tradeoffs.
   - Competition rule unclear: use the default in PIPELINE.md §4 and tell the user.
   - Choice that is really the user's (scope, data cleanup, anything outward-facing): ask first.
   - Purely technical detail: pick the simplest option and say which one you picked.
2. **Simplicity first.** Write the minimum code that meets the task's acceptance criteria.
   - No speculative features, configuration or abstractions.
   - Integrity checks the handbook requires (L1–L13, Lampiran C, Don'ts) are not speculative:
     they are the requirement.
3. **Surgical changes.** Every changed line should trace to the current task.
   - Match the existing style: FastAPI services, routers and `BusinessRuleError` codes in the
     backend; TanStack Query hooks and `components/cases/*` patterns in the frontend.
   - Mention unrelated dead code instead of deleting it.
   - Remove only the orphans your own change created.
4. **Goal-driven execution.** Turn each task into verifiable checks.
   - Use the acceptance criteria in PIPELINE.md §8; write or extend tests first where practical.
   - Loop until the commands in §10 pass: backend pytest, frontend vitest from PowerShell, and
     `npm run typecheck`.
   - For multi-step work, state a short plan as `step → verify: check`.
