# Claude Routine — Aruba Turnover & Gap Pulse

A scheduled **Claude Routine** reviews the last 24 hours of cleaned Eagle Beach turnover batches, triggered actions, and System 1 / System 2 model calls every morning before the 11:00 AM AST check-out window.

## Routine Configuration

- **Name:** `aruba-turnover-pulse-daily-report`
- **Schedule:** Daily at `07:00` AST (`11:00` UTC) — 4 hours before Eagle Beach check-outs begin
- **Repository:** `https://github.com/Rollins-College-DTAC/aruba-hotel-management-elizabeth-arends`
- **Routine URL:** _(create via `/schedule` in Claude Code or at `https://claude.ai/code` → **Routines**, then paste the URL here and in `bingo_overrides.json` under `"ROUTINE"`)_

## Prompt

```text
In repo https://github.com/Rollins-College-DTAC/aruba-hotel-management-elizabeth-arends:
1. Read `db/clean.sqlite` (tables: `records`, `stats`, `actions`, `model_calls`, `pipeline_runs`).
2. Summarize the last 24 hours of Aruba Eagle Beach turnover operations:
   - Total batches processed and total units cleaned (Jose vs. Miguel, Eagle Beach vs. Superfood vs. Plunge Garden).
   - Descriptive mean/SD, trend slope, and any anomalous batches (|z| > 2.0).
   - Every stat-triggered action (`DISPATCH_BACKUP_CREW`, `OFFER_EARLY_CHECKIN_GAP_PROMO`, or `ESCALATE_TO_HOST`) along with Jev System 1 `p_yes` confidence.
   - Model usage breakdown: System 1 (Jev) vs. System 2 (Claude Haiku, Sonnet, Opus) — call counts, tokens, latency, and dry-run ratio.
   - Any recurring negative guest note topics (`checkin_delay`, `cleanliness`, `ac_maintenance`) or data-quality anomalies scrubbed during transform.
3. Write the report to `docs/reports/YYYY-MM-DD.md` (using today's Aruba AST date) and open a pull request titled "Daily Aruba Turnover Brief — YYYY-MM-DD".
```

## How to Activate

1. In Claude Code, run `/schedule`, or open `https://claude.ai/code` → **Routines** → **New Routine**.
2. Paste the **Name**, **Schedule**, and **Prompt** above and connect the GitHub repository.
3. Copy the created routine URL into this file and into `bingo_overrides.json`:
   ```json
   {
     "ROUTINE": "https://claude.ai/code/routines/<your-routine-id>"
   }
   ```
4. Re-run `python scripts/bingo_check.py .` to lock in the live routine link.
