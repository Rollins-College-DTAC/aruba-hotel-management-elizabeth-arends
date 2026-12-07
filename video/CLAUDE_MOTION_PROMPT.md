# 30-Second Overview Video — Claude Motion Storyboard

Export with **Claude Motion** (`claude.ai` → **Output → Motion**, or **Artifacts → Motion template**), save as `video/overview.mp4`, commit, and add the share URL to `bingo_overrides.json` under `"VIDEO_30S"`.

Guide: https://support.claude.com/en/articles/17454997-get-started-with-claude-motion

## Files to Attach in claude.ai

1. `README.md`
2. `docs/dashboard-overview.png`
3. `BINGO.md`

## Prompt (copy & paste into Claude Motion)

```text
Create a 30-second animated explainer video (16:9, crisp sunlit Aruba palette: warm sand #f8f6f1 background, Eagle Beach lagoon teal #0d9488, sunshine gold #e5a935, coral #e14d43) for classmates and our Data Analytics with AI instructor.

Six 5-second scenes:
- Scene 1 (0–5s) Title: "Aruba Turnover & Gap Pulse" — 44 Eagle Beach Airbnb rentals, Elizabeth Arends case study.
- Scene 2 (5–10s) The Problem: Messy turnover & check-in CSV logs (mixed dates, typo durations like 510 min, free-text guest notes) threaten the tight 11:00 AM–3:00 PM AST turnaround window.
- Scene 3 (10–15s) Pipeline Flow Chart: Animate the 7 steps lighting up left-to-right: Generate → Extract (TinyDB) → Clean (Haiku) → Load (SQLite) → Analyze (3 Methods) → Jev (System 1) → Action (Opus).
- Scene 4 (15–20s) Live Streamlit Dashboard: Showcase the live auto-refreshing dashboard with visible SQL queries, batch turnover chart, and Aruba guest-note insights.
- Scene 5 (20–25s) Stat Triggers Action: Show Batch #9 spiking to 144 min with the z-score formula z = (x_latest - x̄_hist) / s_hist = +22.13, Jev System 1 p_yes = 0.95 >= 0.90, triggering DISPATCH_BACKUP_CREW and Opus drafting the WhatsApp crew alert.
- Scene 6 (25–30s) Models + Links: System 1 (Jev) vs System 2 (Claude Haiku · Sonnet · Opus) app-level MoE breakdown, Bingo Card PASS badge, GitHub repo + https://aruba-hotel-management.streamlit.app.
```
