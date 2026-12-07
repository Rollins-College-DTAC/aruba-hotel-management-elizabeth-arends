# Claude Routine — Aruba Stays Daily Brief

A scheduled **Claude Routine** reviews the last 24 hours of Airbnb iCal feed syncs across the 44 Eagle Beach units every morning at 07:00 AST — focusing on the three core host problems: cleaner balance (**Jose** vs. **Miguel**), **1–3 night gap pricing**, and **revenue figures**.

## Routine Configuration

- **Name:** `aruba-stays-daily-brief`
- **Schedule:** Daily at `07:00` AST (`11:00` UTC)
- **Repository:** `https://github.com/Rollins-College-DTAC/aruba-hotel-management-elizabeth-arends`
- **Routine URL:** _(create via `/schedule` in Claude Code or at `https://claude.ai/code` → **Routines**, then paste the URL here and in `bingo_overrides.json` under `"ROUTINE"`)_

## Prompt

```text
In repo https://github.com/Rollins-College-DTAC/aruba-hotel-management-elizabeth-arends:
1. Read `db/clean.sqlite` (tables: `records`, `stats`, `actions`, `model_calls`, `pipeline_runs`).
2. Summarize the last 24 hours across Elizabeth Arends' 44 Eagle Beach Airbnb listings:
   - Cleaner Assignment: job split between Jose and Miguel across Eagle Beach, Superfood, and Plunge Garden.
   - 1–3 Night Gap Pricing: count of 1n (−25%), 2n (−20%), and 3n (−15%) gaps, suggested rates, and total recoverable USD.
   - Revenue Figures: estimated stay revenue (base_rate × nights), average daily rate (ADR), and top-earning unit types.
   - Statistical Anomaly & Actions: mean, trend slope, latest z-score, and any Jev-gated actions (`PUBLISH_GAP_DISCOUNTS`, `REBALANCE_CREW_AND_AUDIT_RATES`, `ESCALATE_TO_HOST`).
   - Model Usage: System 1 (Jev) vs. System 2 (Claude Haiku, Sonnet, Opus) call counts, tokens, and latency.
3. Write the report to `docs/reports/YYYY-MM-DD.md` and open a pull request titled "Daily Aruba Stays Brief — YYYY-MM-DD".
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
4. Re-run `python scripts/bingo_check.py .`.
