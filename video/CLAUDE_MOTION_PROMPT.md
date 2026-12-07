# 30-Second Overview Video — Claude Motion Storyboard

Export with **Claude Motion** (`claude.ai` → **Output → Motion**, or **Artifacts → Motion template**), save as `video/overview.mp4`, commit, and add the share URL to `bingo_overrides.json` under `"VIDEO_30S"`.

Guide: https://support.claude.com/en/articles/17454997-get-started-with-claude-motion

## Files to Attach in claude.ai

1. `README.md`
2. `docs/dashboard-overview.png`
3. `BINGO.md`

## Prompt (copy & paste into Claude Motion)

```text
Create a 30-second animated explainer video (16:9, sunlit Aruba palette: warm sand #f8f6f1, Eagle Beach lagoon teal #0d9488, sunshine gold #e5a935, coral #e14d43) for classmates and our Data Analytics with AI instructor.

Six 5-second scenes:
- Scene 1 (0–5s) Title: "Aruba Stays · Cleaners, Gap Pricing & Revenue" — 44 Eagle Beach Airbnb rentals, Elizabeth Arends case study.
- Scene 2 (5–10s) The 3 Real Problems: Reservations come directly from Airbnb iCal (.ics) feeds — which omit prices, cleaner routing, and gap pricing. Host needs: (1) fair Jose vs. Miguel cleaner assignment, (2) −25%/−20%/−15% pricing for 1–3 night gaps, and (3) accurate revenue & ADR figures.
- Scene 3 (10–15s) Pipeline Flow Chart: Animate the 7 steps lighting up left-to-right: Airbnb iCal (.ics) → Extract (TinyDB) → Solve 3 Jobs (Crew · Gaps · Revenue + Haiku) → Load (SQLite) → Analyze (3 Methods) → Jev (System 1) → Action (Opus).
- Scene 4 (15–20s) Live Streamlit Dashboard: Show the Aruba Stays-styled Streamlit dashboard with 6 live Pulse cards, visible SQL queries, 1–3n gap value chart, Jose vs. Miguel split, and revenue breakdown.
- Scene 5 (20–25s) Stat Triggers Action: Show a 1–3n gap surge spiking past ±2σ with z = (x_latest - x̄_hist) / s_hist, Jev System 1 p_yes = 0.95 >= 0.90 triggering PUBLISH_GAP_DISCOUNTS, and Opus drafting the host alert.
- Scene 6 (25–30s) Models + Links: System 1 (Jev) vs System 2 (Claude Haiku · Sonnet · Opus) app-level MoE breakdown, Bingo Card PASS badge, GitHub repo + https://aruba-hotel-management.streamlit.app.
```
