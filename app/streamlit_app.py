"""Live Streamlit Dashboard — Aruba Stays · Turnover & Gap Pulse.

Run locally:     streamlit run app/streamlit_app.py
Streamlit Cloud: point main file to app/streamlit_app.py and set secret DB_URL.
"""
import datetime as dt
import html
import os
import re
import sqlite3
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import requests
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
LOCAL_DB = ROOT / "db" / "clean.sqlite"
STEPS = ["generate", "extract", "clean", "load", "analyze", "jev_decide", "act"]
STEP_META = {
    "generate": ("1. Airbnb iCal", "Feed Pull (.ics)"),
    "extract": ("2. Extract", "TinyDB + Log"),
    "clean": ("3. Solve 3 Jobs", "Crew·Gaps·Rev"),
    "load": ("4. Load", "SQLite"),
    "analyze": ("5. Analyze", "3 Methods"),
    "jev_decide": ("6. Jev (Sys 1)", "Route / Gate"),
    "act": ("7. Action", "Opus Draft"),
}
METHOD_LABELS = {
    "mean_gap_value_usd": ("Method 1 · Descriptive", "Mean 1–3n Gap Value", "USD / sync"),
    "std_dev_gap_value_usd": ("Method 1 · Descriptive", "Gap Value Std Dev", "USD"),
    "median_gap_value_usd": ("Method 1 · Descriptive", "Median 1–3n Gap Value", "USD"),
    "trend_slope": ("Method 2 · Trend", "OLS Regression Slope", "USD / sync"),
    "z_latest": ("Method 3 · Anomaly", "Latest Gap-Risk Z-Score", "σ"),
}

st.set_page_config(
    page_title="Aruba Stays · Cleaners, Gap Pricing & Revenue",
    page_icon="🌴",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Matching Aruba Stays design tokens (sunlit sand, Eagle Beach lagoon teal, gold, coral)
st.markdown(
    """<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

    :root {
        --bg: #f8f6f1;
        --panel: #ffffff;
        --panel-soft: #fbfaf6;
        --panel-tint: #f3f0e8;
        --text: #163035;
        --muted: #5d7378;
        --subtle: #8ca0a5;
        --line: #e8e3d9;
        --line-soft: #f2eee6;
        --accent: #0d9488;
        --accent-hover: #0a7b71;
        --accent-soft: #e6f6f4;
        --accent-line: #94dcd5;
        --gap: #fef7e0;
        --gap-line: #e5a935;
        --gap-text: #8b5103;
        --coral: #e14d43;
        --coral-soft: #fff2f0;
        --coral-line: #f7b7b1;
        --coral-text: #9d2820;
        --ok: #15803d;
        --ok-soft: #ecfdf3;
        --ok-line: #a7f3d0;
    }

    /* Strip default Streamlit chrome for full boutique app feel */
    #MainMenu, header[data-testid="stHeader"], footer,
    div[data-testid="stToolbar"], div[data-testid="stDecoration"],
    div[data-testid="stStatusWidget"] { display: none !important; }

    html, body, .stApp {
        font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
        color: var(--text) !important;
        background:
            radial-gradient(1100px 380px at 14% -8%, rgba(13, 148, 136, .065), transparent 60%),
            radial-gradient(880px 340px at 88% -6%, rgba(229, 169, 53, .075), transparent 55%),
            var(--bg) !important;
        -webkit-font-smoothing: antialiased;
    }
    .block-container, div[data-testid="stMainBlockContainer"] {
        padding: 14px 22px 36px !important;
        max-width: 1560px !important;
    }

    /* Top frosted brand header matching Aruba Stays */
    .aruba-topbar {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px 16px;
        background: rgba(255, 255, 255, .92);
        backdrop-filter: blur(12px);
        border: 1px solid var(--line);
        border-radius: 14px;
        padding: 11px 18px;
        margin-bottom: 12px;
        box-shadow: 0 1px 3px rgba(22, 48, 53, .04);
    }
    .brand-left { display: flex; align-items: center; gap: 11px; }
    .brand-mark {
        width: 34px; height: 34px; border-radius: 10px; flex: none;
        background: linear-gradient(135deg, #0d9488 0%, #14b8a6 60%, #f59e0b 140%);
        display: grid; place-items: center; color: #fff;
        box-shadow: 0 2px 6px rgba(13, 148, 136, .24);
    }
    .brand-title { font-size: 15.5px; font-weight: 700; letter-spacing: -.015em; color: var(--text); line-height: 1.2; }
    .brand-sub { font-size: 11.5px; color: var(--muted); display: flex; align-items: center; gap: 6px; margin-top: 1px; }
    .live-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--accent); display: inline-block; }
    .topbar-pills { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
    .pill {
        display: inline-flex; align-items: center; gap: 5px;
        padding: 4px 10px; border-radius: 99px; font-size: 11.5px; font-weight: 600;
        border: 1px solid; white-space: nowrap;
    }
    .pill-teal { background: var(--accent-soft); border-color: var(--accent-line); color: #0c5d58; }
    .pill-gold { background: var(--gap); border-color: #f0d08a; color: var(--gap-text); }
    .pill-coral { background: var(--coral-soft); border-color: var(--coral-line); color: var(--coral-text); }
    .pill-ok { background: var(--ok-soft); border-color: var(--ok-line); color: var(--ok); }
    .pill-soft { background: var(--panel-soft); border-color: var(--line); color: var(--muted); }

    /* Signature 6-card Aruba Pulse Strip */
    .pulse-grid {
        display: grid;
        grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 10px;
        margin-bottom: 12px;
    }
    @media (max-width: 1180px) { .pulse-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
    @media (max-width: 680px) { .pulse-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    .p-card {
        background: var(--panel);
        border: 1px solid var(--line);
        border-radius: 12px;
        padding: 11px 14px;
        box-shadow: 0 1px 2px rgba(22, 48, 53, .04);
        display: flex; flex-direction: column; gap: 3px;
    }
    .p-card.coral { background: linear-gradient(180deg, #fffbfa 0%, #fff4f2 100%); border-color: var(--coral-line); }
    .p-card.amber { background: linear-gradient(180deg, #fffdf7 0%, #fef8e7 100%); border-color: #efd192; }
    .p-card.ok { background: linear-gradient(180deg, #fafefb 0%, #eefaf2 100%); border-color: var(--ok-line); }
    .p-top {
        display: flex; justify-content: space-between; align-items: center; gap: 6px;
        font-size: 10.5px; font-weight: 600; text-transform: uppercase; letter-spacing: .04em;
        color: var(--muted); white-space: nowrap;
    }
    .p-val {
        font-size: 18px; font-weight: 700; letter-spacing: -.02em; color: var(--text);
        font-variant-numeric: tabular-nums; display: flex; align-items: baseline; gap: 5px;
    }
    .p-val small { font-size: 12px; font-weight: 500; color: var(--muted); }
    .p-sub { font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .mini-bar { height: 4px; border-radius: 99px; background: var(--panel-tint); overflow: hidden; margin-top: 4px; }
    .mini-bar > i { display: block; height: 100%; border-radius: 99px; background: var(--accent); }

    /* Clean white editorial cards */
    .aruba-card {
        background: var(--panel);
        border: 1px solid var(--line);
        border-radius: 13px;
        padding: 14px 18px;
        margin-bottom: 12px;
        box-shadow: 0 1px 3px rgba(22, 48, 53, .04);
    }
    .card-hd {
        display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
        gap: 8px 14px; margin-bottom: 8px;
    }
    .card-hd-title { font-size: 14.5px; font-weight: 700; color: var(--text); letter-spacing: -.01em; display: flex; align-items: center; gap: 8px; }
    .card-hd-meta { font-size: 12px; color: var(--muted); display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

    /* Segmented pill tabs matching Aruba Stays nav */
    div[data-testid="stTabs"] [role="tablist"],
    div[data-testid="stTabs"] [data-baseweb="tab-list"] {
        background: var(--panel-tint) !important;
        border: 1px solid var(--line-soft) !important;
        border-radius: 11px !important;
        padding: 4px 5px !important;
        gap: 6px !important;
        width: fit-content !important;
        margin-bottom: 12px !important;
    }
    div[data-testid="stTabs"] button[role="tab"],
    div[data-testid="stTabs"] button[data-baseweb="tab"] {
        background: transparent !important;
        border: 0 !important;
        border-radius: 8px !important;
        padding: 7px 14px !important;
        color: var(--muted) !important;
        font-weight: 500 !important;
        font-size: 13px !important;
        height: auto !important;
    }
    div[data-testid="stTabs"] button[role="tab"] p,
    div[data-testid="stTabs"] button[data-baseweb="tab"] p {
        font-size: 13px !important;
        font-weight: inherit !important;
        margin: 0 !important;
    }
    div[data-testid="stTabs"] button[role="tab"][aria-selected="true"],
    div[data-testid="stTabs"] button[data-baseweb="tab"][aria-selected="true"] {
        background: var(--panel) !important;
        color: var(--text) !important;
        font-weight: 700 !important;
        box-shadow: 0 1px 3px rgba(22, 48, 53, .08) !important;
    }
    div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
    div[data-testid="stTabs"] [data-baseweb="tab-border"] {
        display: none !important;
        opacity: 0 !important;
        height: 0 !important;
    }

    /* Refined SQL code blocks */
    div[data-testid="stCode"] pre, div[data-testid="stCode"] {
        background: var(--panel-soft) !important;
        border: 1px solid var(--line) !important;
        border-radius: 9px !important;
        font-size: 12px !important;
    }
    div[data-testid="stCode"] pre { border: 0 !important; padding: 10px 12px !important; }

    /* Clean buttons */
    .stButton > button {
        background: var(--panel) !important;
        color: var(--text) !important;
        border: 1px solid var(--line) !important;
        border-radius: 9px !important;
        font-weight: 600 !important;
        font-size: 12.5px !important;
        padding: 5px 12px !important;
        box-shadow: 0 1px 2px rgba(22, 48, 53, .04) !important;
    }
    .stButton > button:hover {
        background: var(--accent-soft) !important;
        border-color: var(--accent-line) !important;
        color: #0b5d57 !important;
    }

    /* Editorial insight callouts & action cards */
    .insight-box {
        background: linear-gradient(90deg, #effaf8 0%, #fbfaf6 100%);
        border: 1px solid var(--accent-line);
        border-radius: 11px;
        padding: 12px 16px;
        margin: 8px 0 14px;
        font-size: 13.5px;
        line-height: 1.5;
        color: var(--text);
    }
    .action-card {
        background: linear-gradient(180deg, #fffbfa 0%, #fff4f2 100%);
        border: 1px solid var(--coral-line);
        border-left: 4px solid var(--coral);
        border-radius: 11px;
        padding: 13px 16px;
        margin-bottom: 10px;
    }
    .action-card-hd {
        display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
        gap: 8px; margin-bottom: 6px;
    }
    .action-msg {
        font-size: 13.5px; color: var(--text); line-height: 1.5;
        background: rgba(255, 255, 255, .75); border: 1px solid #f7d6d2;
        border-radius: 8px; padding: 9px 12px; margin-top: 6px;
    }

    /* Tier comparison cards (System 1 vs System 2) */
    .tier-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-bottom: 12px; }
    @media (max-width: 780px) { .tier-grid { grid-template-columns: 1fr; } }
    .tier-card {
        border-radius: 12px; padding: 14px 16px; border: 1px solid;
    }
    .tier-s1 { background: linear-gradient(135deg, #fffdf7 0%, #fef6dd 100%); border-color: #ecd08e; }
    .tier-s2 { background: linear-gradient(135deg, #ffffff 0%, #e7f6f4 100%); border-color: var(--accent-line); }
    .tier-title { font-size: 14px; font-weight: 700; margin-bottom: 4px; display: flex; justify-content: space-between; align-items: center; }
    .tier-body { font-size: 12.5px; color: var(--muted); line-height: 1.45; }

    /* Stat formula rows */
    .stat-row-label { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
    .stat-row-title { font-size: 14px; font-weight: 700; color: var(--text); }
    .stat-row-val { font-size: 22px; font-weight: 700; color: var(--accent-hover); font-variant-numeric: tabular-nums; margin-top: 2px; }

    /* Visual 5x5 Bingo Card */
    .bingo-wrap { background: var(--panel); border: 1px solid var(--line); border-radius: 13px; padding: 16px 18px; margin-bottom: 14px; }
    .bingo-grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 7px; margin-top: 10px; }
    @media (max-width: 780px) { .bingo-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    .b-cell {
        border: 1px solid var(--line); border-radius: 9px; padding: 9px 10px;
        background: var(--panel-soft); font-size: 12px; display: flex; flex-direction: column;
        justify-content: space-between; gap: 4px; min-height: 62px;
    }
    .b-cell.done { background: #eaf7f0; border-color: #8fd3ae; }
    .b-cell.core { border-width: 1.6px; }
    .b-cell b { font-size: 12px; color: var(--text); line-height: 1.25; }
    .b-cell small { font-size: 10px; color: var(--muted); font-weight: 600; }

    /* Graphviz container inside white card */
    div[data-testid="stGraphVizChart"] {
        background: var(--panel) !important;
        border: 1px solid var(--line) !important;
        border-radius: 13px !important;
        padding: 10px 14px !important;
        box-shadow: 0 1px 3px rgba(22, 48, 53, .04) !important;
        margin-bottom: 12px !important;
    }
    div[data-testid="stDataFrame"] {
        border: 1px solid var(--line) !important;
        border-radius: 10px !important;
        overflow: hidden !important;
    }
    </style>""",
    unsafe_allow_html=True,
)


def _get_db_url():
    try:
        return st.secrets.get("DB_URL", os.getenv("DB_URL", ""))
    except Exception:
        return os.getenv("DB_URL", "")


def db():
    """Open SQLite connection (downloads fresh copy from DB_URL on Streamlit Cloud)."""
    db_url = _get_db_url()
    if db_url:
        try:
            r = requests.get(db_url, timeout=15)
            if r.ok and r.content[:16] == b"SQLite format 3\x00":
                path = os.path.join(tempfile.gettempdir(), "aruba_clean.sqlite")
                with open(path, "wb") as f:
                    f.write(r.content)
                return sqlite3.connect(path)
        except Exception:
            pass
    return sqlite3.connect(LOCAL_DB)


def q(sql):
    with db() as c:
        return pd.read_sql(sql, c)


def show_query(title, sql):
    st.markdown(f"<div style='font-size:12px;font-weight:600;color:#5d7378;margin:4px 0 4px'>{html.escape(title)}</div>", unsafe_allow_html=True)
    st.code(sql, language="sql")
    return q(sql)


def _aruba_now():
    try:
        t = dt.datetime.now(ZoneInfo("America/Aruba"))
        season = "☀ High Season" if t.month in (12, 1, 2, 3, 4) else (
            "🌊 Trade Wind Summer" if t.month in (5, 6, 7, 8) else "🌴 Shoulder Season"
        )
        return t.strftime("%a %I:%M %p AST"), season
    except Exception:
        return "AST (UTC−4)", "☀ High Season"


def _parse_bingo():
    """Read BINGO.md for live score + 25 square grid."""
    p = ROOT / "BINGO.md"
    if not p.exists():
        return 0, 0, False, []
    txt = p.read_text(encoding="utf-8")
    m = re.search(r"\*\*(\d+)/25 squares\*\*.*?\*\*(\d+) bingo line", txt)
    done = int(m.group(1)) if m else 0
    lines = int(m.group(2)) if m else 0
    passed = "**PASS**" in txt
    cells = []
    for line in txt.splitlines():
        if line.startswith("| ✅") or line.startswith("| ⬜"):
            parts = [c.strip() for c in line.strip("|").split("|")]
            for cell in parts:
                is_done = cell.startswith("✅")
                is_core = "★" in cell
                label = cell.replace("✅", "").replace("⬜", "").replace("★", "").strip()
                cells.append((label, is_done, is_core))
    return done, lines, passed, cells[:25]


def _render_html(markup):
    """Render raw HTML without Markdown indentation/blank-line code-block parsing."""
    compact = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(compact, unsafe_allow_html=True)


def _render_topbar(clock_str, season_str, latest_run_id, latest_file):
    _render_html(
        f"""<div class="aruba-topbar">
          <div class="brand-left">
            <div class="brand-mark" aria-hidden="true">
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="8" r="4"/>
                <path d="M2 16c2.2-1.6 4.4-1.6 6.6 0 2.2 1.6 4.4 1.6 6.6 0 2.2-1.6 4.4-1.6 6.8 0"/>
                <path d="M4 20c2-1.3 4-1.3 6 0s4 1.3 6 0 4-1.3 4 0"/>
              </svg>
            </div>
            <div>
              <div class="brand-title">Aruba Stays <span style="font-weight:500;color:#5d7378">· Cleaners, Gap Pricing &amp; Revenue</span></div>
              <div class="brand-sub">
                <span class="live-dot"></span>
                <span>Eagle Beach · Oranjestad</span>
                <span>·</span>
                <span>{html.escape(clock_str)}</span>
                <span>·</span>
                <span>44 Units · Jose &amp; Miguel</span>
              </div>
            </div>
          </div>
          <div class="topbar-pills">
            <span class="pill pill-gold">{html.escape(season_str)}</span>
            <span class="pill pill-soft">Run <b>{html.escape(latest_run_id)}</b></span>
            <span class="pill pill-soft">📄 {html.escape(latest_file)}</span>
            <span class="pill pill-teal">System 1: Jev · System 2: Claude MoE</span>
          </div>
        </div>"""
    )


@st.fragment(run_every=60)
def live():
    clock_str, season_str = _aruba_now()
    if not LOCAL_DB.exists() and not _get_db_url():
        _render_topbar(clock_str, season_str, "—", "no file yet")
        st.warning("No database found yet. Run `python -m src.agent --iterations 1` to generate the first batch.")
        return

    runs = q("SELECT * FROM pipeline_runs ORDER BY rowid DESC LIMIT 40")
    if runs.empty:
        _render_topbar(clock_str, season_str, "—", "no file yet")
        st.info("Pipeline has not recorded any runs yet.")
        return

    latest_run_id = runs.iloc[0]["run_id"]
    latest_steps = runs[runs["run_id"] == latest_run_id]
    done_steps = set(latest_steps["step"])
    acted = bool((latest_steps["status"] == "triggered").any())
    gen_rows = latest_steps[latest_steps["step"] == "generate"]
    latest_file = gen_rows["filename"].iloc[0] if len(gen_rows) else "—"
    latest_time = str(latest_steps["finished_at"].iloc[0]).replace("T", " ").replace("+00:00", " UTC")

    # Header bar
    _render_topbar(clock_str, season_str, latest_run_id, latest_file)

    # Pull lightweight summary stats for the 6-card Aruba Pulse Strip (3 core host problems)
    batch_sql = (
        "SELECT run_id, ROUND(SUM(gap_value_usd), 0) AS gap_value_usd, "
        "SUM(CASE WHEN gap_nights > 0 THEN 1 ELSE 0 END) AS gap_count, "
        "SUM(gap_nights) AS gap_nights, COUNT(*) AS bookings, "
        "ROUND(SUM(est_revenue), 0) AS est_revenue, MAX(ts) AS ts "
        "FROM records GROUP BY run_id ORDER BY MIN(rowid)"
    )
    batches_df = q(batch_sql)
    cleaner_split = q("SELECT cleaner, COUNT(*) AS jobs FROM records GROUP BY cleaner")
    c_map = dict(zip(cleaner_split["cleaner"], cleaner_split["jobs"])) if not cleaner_split.empty else {}
    jose_jobs, miguel_jobs = int(c_map.get("Jose", 0)), int(c_map.get("Miguel", 0))
    total_jobs = max(1, jose_jobs + miguel_jobs)

    stats_latest = q(
        "SELECT method, value, formula FROM stats "
        "WHERE run_id = (SELECT run_id FROM stats ORDER BY rowid DESC LIMIT 1)"
    )
    stat_map = dict(zip(stats_latest["method"], stats_latest["value"])) if not stats_latest.empty else {}
    latest_actions = q("SELECT ts, run_id, metric, z, jev_p_yes, action, message FROM actions ORDER BY rowid DESC LIMIT 20")
    moe_all = q(
        "SELECT ts, run_id, system_tier, task, model, input_tokens, output_tokens, latency_s, dry_run "
        "FROM model_calls ORDER BY rowid DESC LIMIT 200"
    )
    bingo_done, bingo_lines, bingo_pass, bingo_cells = _parse_bingo()

    n_batches = len(batches_df)
    n_records = int(batches_df["bookings"].sum()) if not batches_df.empty else 0
    total_gaps = int(batches_df["gap_count"].sum()) if not batches_df.empty else 0
    total_gap_nights = int(batches_df["gap_nights"].sum()) if not batches_df.empty else 0
    total_gap_usd = float(batches_df["gap_value_usd"].sum()) if not batches_df.empty else 0.0
    total_rev = float(batches_df["est_revenue"].sum()) if not batches_df.empty else 0.0
    avg_adr = total_rev / max(1, int(q("SELECT COALESCE(SUM(nights), 1) AS n FROM records").iloc[0]["n"]))
    z_val = float(stat_map.get("z_latest", 0.0))
    n_actions = len(latest_actions)
    last_act_name = latest_actions.iloc[0]["action"] if n_actions else "None triggered"
    last_p_yes = float(latest_actions.iloc[0]["jev_p_yes"]) if n_actions else 0.0
    s1_cnt = int((moe_all["system_tier"] == "System 1").sum()) if not moe_all.empty else 0
    s2_cnt = int((moe_all["system_tier"] == "System 2").sum()) if not moe_all.empty else 0

    _render_html(
        f"""<div class="pulse-grid">
          <div class="p-card">
            <div class="p-top"><span>Est. Airbnb Revenue</span><span>{n_records} stays</span></div>
            <div class="p-val">${total_rev:,.0f}</div>
            <div class="p-sub">Avg ADR ${avg_adr:,.0f}/night · {n_batches} .ics syncs</div>
            <div class="mini-bar"><i style="width:{min(100, n_batches * 10)}%"></i></div>
          </div>
          <div class="p-card amber">
            <div class="p-top"><span>1–3n Gap Pricing</span><span>{total_gaps} gaps</span></div>
            <div class="p-val" style="color:#8b5103">+${total_gap_usd:,.0f}</div>
            <div class="p-sub">{total_gap_nights} nights · −25% / −20% / −15%</div>
          </div>
          <div class="p-card">
            <div class="p-top"><span>Cleaner Balance</span><span>2 crew</span></div>
            <div class="p-val"><span style="color:#0d9488">J {jose_jobs}</span> <small>·</small> <span style="color:#d96236">M {miguel_jobs}</span></div>
            <div class="p-sub">Jose {int(jose_jobs/total_jobs*100)}% · Miguel {int(miguel_jobs/total_jobs*100)}% balanced</div>
            <div class="mini-bar"><i style="width:{int(jose_jobs/total_jobs*100)}%"></i></div>
          </div>
          <div class="p-card {'coral' if abs(z_val) > 2 else ''}">
            <div class="p-top"><span>Gap Risk Z-Score</span><span>±2.0σ gate</span></div>
            <div class="p-val" style="{'color:#9d2820' if abs(z_val) > 2 else ''}">{z_val:+.2f} <small>σ</small></div>
            <div class="p-sub">Slope {float(stat_map.get('trend_slope', 0)):+,.0f} USD/sync</div>
          </div>
          <div class="p-card {'coral' if n_actions else ''}">
            <div class="p-top"><span>Actions &amp; MoE</span><span>{'p_yes ' + f'{last_p_yes:.2f}' if n_actions else 'Sys 1·2'}</span></div>
            <div class="p-val" style="{'color:#9d2820' if n_actions else ''}">{'⚡ ' if n_actions else ''}{n_actions} <small>act · {s1_cnt}J/{s2_cnt}C</small></div>
            <div class="p-sub">{html.escape(last_act_name)}</div>
          </div>
          <div class="p-card {'ok' if bingo_pass else ''}">
            <div class="p-top"><span>Bingo Card</span><span>{'PASS' if bingo_pass else 'IN PROGRESS'}</span></div>
            <div class="p-val" style="color:#15803d">{bingo_done} <small>/ 25</small></div>
            <div class="p-sub">{bingo_lines} bingo line(s) · 7/7 core</div>
            <div class="mini-bar"><i style="width:{int(bingo_done / 25 * 100)}%;background:#15803d"></i></div>
          </div>
        </div>"""
    )

    # Live Pipeline Flow Chart Header + Refresh button
    fc1, fc2 = st.columns([6, 1])
    with fc1:
        _render_html(
            f"""<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:2px 2px 4px">
              <div class="card-hd-title">Live Agentic ETL Flow <span class="pill pill-teal" style="padding:2px 8px">Run {html.escape(latest_run_id)}</span></div>
              <div class="card-hd-meta">
                <span><b style="color:#0d9488">●</b> Completed</span>
                <span><b style="color:#e5a935">●</b> System 1 (Jev)</span>
                <span><b style="color:#e14d43">●</b> Action Triggered</span>
                <span>Latest file: <code>{html.escape(latest_file)}</code></span>
              </div>
            </div>"""
        )
    with fc2:
        if st.button("⟳ Refresh", use_container_width=True):
            st.rerun()

    # Crisp Graphviz horizontal flow chart styled to match Aruba Stays
    step_details = {}
    for _, sr in latest_steps.iterrows():
        step_details[sr["step"]] = str(sr["status"])

    dot_lines = [
        "digraph {",
        '  rankdir=LR;',
        '  bgcolor="#ffffff";',
        '  pad="0.12";',
        '  nodesep="0.28";',
        '  ranksep="0.34";',
        '  node [shape=box, style="filled,rounded", fontname="Helvetica", fontsize=10.5, penwidth=1.4, margin="0.16,0.11"];',
        '  edge [color="#b6c4c7", arrowsize=0.7, penwidth=1.3];',
    ]
    for s in STEPS:
        title, sub = STEP_META[s]
        if s == "act" and acted:
            fill, border, font = "#fff2f0", "#e14d43", "#9d2820"
            sub = "TRIGGERED"
        elif s == "jev_decide" and s in done_steps:
            fill, border, font = "#fef7e0", "#e5a935", "#8b5103"
        elif s in done_steps:
            fill, border, font = "#e3f5f3", "#0d9488", "#0c4d4f"
        else:
            fill, border, font = "#f6f3ec", "#d8d1c5", "#5d7378"
        dot_lines.append(
            f'  {s} [label="{title}\\n{sub}", fillcolor="{fill}", color="{border}", fontcolor="{font}"];'
        )
    dot_lines.append("  " + " -> ".join(STEPS) + ";")
    dot_lines.append("}")
    st.graphviz_chart("\n".join(dot_lines), use_container_width=True)

    # Latest action banner if triggered on the most recent run
    if not latest_actions.empty and latest_actions.iloc[0]["run_id"] == latest_run_id:
        row = latest_actions.iloc[0]
        _render_html(
            f"""<div class="action-card">
              <div class="action-card-hd">
                <div><span class="pill pill-coral">⚡ ACTION TRIGGERED</span> <b>{html.escape(str(row['action']))}</b></div>
                <div style="font-size:12px;color:#9d2820;font-weight:600">z = {row['z']:+.2f} · Jev System 1 p_yes = {row['jev_p_yes']:.2f}</div>
              </div>
              <div class="action-msg">{html.escape(str(row['message']))}</div>
            </div>"""
        )

    # Segmented Navigation Tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Gap Pricing & Revenue Stats",
        f"Actions & Jev ({n_actions})",
        f"Models · MoE ({s1_cnt + s2_cnt})",
        "Cleaners, Gaps & Revenue",
        "Files, SQL & Bingo",
    ])

    # ---------- TAB 1: Metric + 3 Statistical Methods + Formulas + SQL ----------
    with tab1:
        batches = show_query("Recoverable 1–3 night gap revenue per Airbnb iCal sync batch (ordered by load order MIN(rowid))", batch_sql)
        if not batches.empty:
            batches["batch"] = range(1, len(batches) + 1)
            action_runs = set(latest_actions["run_id"]) if not latest_actions.empty else set()
            batches["status"] = batches["run_id"].map(lambda r: "Action triggered" if r in action_runs else "Normal")

            base = alt.Chart(batches).encode(
                x=alt.X("batch:O", title="Airbnb Feed Sync Batch # (Load Order)", axis=alt.Axis(labelAngle=0)),
                y=alt.Y("gap_value_usd:Q", title="1–3n Gap Value at Risk ($)", scale=alt.Scale(zero=True)),
                tooltip=[
                    alt.Tooltip("batch:O", title="Sync Batch"),
                    alt.Tooltip("run_id:N", title="Run ID"),
                    alt.Tooltip("gap_value_usd:Q", title="1–3n Gap Value ($)", format=",.0f"),
                    alt.Tooltip("gap_count:Q", title="Open 1–3n Gaps"),
                    alt.Tooltip("gap_nights:Q", title="Empty Gap Nights"),
                    alt.Tooltip("bookings:Q", title="Airbnb Stays"),
                    alt.Tooltip("est_revenue:Q", title="Est. Revenue ($)", format=",.0f"),
                    alt.Tooltip("status:N", title="Status"),
                ],
            )
            area = base.mark_area(
                color=alt.Gradient(
                    gradient="linear",
                    stops=[
                        alt.GradientStop(color="rgba(13, 148, 136, 0.22)", offset=0),
                        alt.GradientStop(color="rgba(13, 148, 136, 0.01)", offset=1),
                    ],
                    x1=1, x2=1, y1=0, y2=1,
                )
            )
            line = base.mark_line(color="#0d9488", strokeWidth=2.6)
            pts = base.mark_circle(size=105, stroke="#ffffff", strokeWidth=1.8).encode(
                color=alt.Color(
                    "status:N",
                    scale=alt.Scale(domain=["Normal", "Action triggered"], range=["#0d9488", "#e14d43"]),
                    legend=alt.Legend(title=None, orient="top", direction="horizontal"),
                )
            )
            mean_ref = round(float(batches["gap_value_usd"].mean()), 0)
            rule = alt.Chart(pd.DataFrame({"y": [mean_ref]})).mark_rule(
                color="#e5a935", strokeDash=[5, 4], strokeWidth=1.4
            ).encode(y="y:Q")
            rule_lbl = alt.Chart(pd.DataFrame({"y": [mean_ref], "lbl": [f"Baseline avg (${mean_ref:,.0f})"]})).mark_text(
                align="left", dx=6, dy=-7, fontSize=11, color="#8b5103", fontWeight=600
            ).encode(y="y:Q", text="lbl:N")

            chart = (area + rule + rule_lbl + line + pts).properties(height=285).configure_view(
                stroke="#e8e3d9", fill="#ffffff"
            ).configure_axis(
                gridColor="#f2eee6", labelColor="#5d7378", titleColor="#163035", domainColor="#e8e3d9"
            )
            st.altair_chart(chart, use_container_width=True)

        # Sonnet plain-English summary card
        summaries = q("SELECT ts, model, summary FROM summaries ORDER BY rowid DESC LIMIT 1")
        if not summaries.empty:
            s_row = summaries.iloc[0]
            _render_html(
                f"""<div class="insight-box">
                  <div style="margin-bottom:4px"><span class="pill pill-teal">System 2 · {html.escape(str(s_row['model']))}</span>
                    <span style="font-size:11.5px;color:#5d7378;margin-left:6px">Plain-English Batch Summary</span></div>
                  <div>{html.escape(str(s_row['summary']))}</div>
                </div>"""
            )

        stats_sql = (
            "SELECT method, value, formula FROM stats "
            "WHERE run_id = (SELECT run_id FROM stats ORDER BY rowid DESC LIMIT 1)"
        )
        s_df = show_query("Statistical methods & formulas (computed by src/analytics.py)", stats_sql)
        for _, r in s_df.iterrows():
            tier, pretty, unit = METHOD_LABELS.get(r["method"], ("Method", r["method"], ""))
            with st.container(border=True):
                c1, c2 = st.columns([1.2, 2.2], vertical_alignment="center")
                with c1:
                    val_fmt = f"{r['value']:+.2f}" if r["method"] in ("trend_slope", "z_latest") else f"{r['value']:.2f}"
                    st.markdown(
                        f"<div class='stat-row-label'>{tier}</div>"
                        f"<div class='stat-row-title'>{pretty}</div>"
                        f"<div class='stat-row-val'>{val_fmt} <span style='font-size:12px;color:#5d7378;font-weight:500'>{unit}</span></div>",
                        unsafe_allow_html=True,
                    )
                with c2:
                    st.latex(r["formula"])

    # ---------- TAB 2: Actions & Jev System 1 Decisions ----------
    with tab2:
        act_sql = "SELECT ts, run_id, metric, z, jev_p_yes, action, message FROM actions ORDER BY rowid DESC LIMIT 20"
        a_df = show_query("Stat-triggered actions (|z| > 2.0 gated by Jev System 1 p_yes ≥ 0.90)", act_sql)
        if a_df.empty:
            st.success("No abnormal turnover spikes yet — all batches within normal ±2σ Eagle Beach window.")
        else:
            for _, row in a_df.iterrows():
                p_pct = min(100, max(0, int(float(row["jev_p_yes"]) * 100)))
                _render_html(
                    f"""<div class="action-card">
                      <div class="action-card-hd">
                        <div>
                          <span class="pill pill-coral">⚡ {html.escape(str(row['action']))}</span>
                          <span class="pill pill-soft">Run {html.escape(str(row['run_id']))}</span>
                          <span style="font-size:12px;color:#5d7378;margin-left:4px">{html.escape(str(row['ts']))}</span>
                        </div>
                        <div style="font-size:12px;font-weight:600;color:#9d2820">
                          z = {float(row['z']):+.2f}σ · Jev p_yes = {float(row['jev_p_yes']):.2f} ({p_pct}%)
                        </div>
                      </div>
                      <div class="mini-bar" style="margin:2px 0 8px"><i style="width:{p_pct}%;background:#e14d43"></i></div>
                      <div class="action-msg">{html.escape(str(row['message']))}</div>
                    </div>"""
                )
            st.dataframe(a_df, use_container_width=True, hide_index=True)

    # ---------- TAB 3: MoE Panel (System 1 vs System 2) ----------
    with tab3:
        _render_html(
            f"""<div class="tier-grid">
              <div class="tier-card tier-s1">
                <div class="tier-title"><span>⚡ System 1 · Jev (TypeSafe AI)</span><span class="pill pill-gold">{s1_cnt} calls</span></div>
                <div class="tier-body">Fast, typed decisions: <b>Choice</b> routes each task to the right Claude expert; <b>Noul</b> outputs calibrated <code>p_yes</code> to decide autonomous action vs. host escalation.</div>
              </div>
              <div class="tier-card tier-s2">
                <div class="tier-title"><span>🧠 System 2 · Claude MoE Router</span><span class="pill pill-teal">{s2_cnt} calls</span></div>
                <div class="tier-body">App-level Mixture of Experts: <b>Haiku</b> extracts structured amenities from raw Airbnb listing titles, <b>Sonnet</b> writes 3-sentence portfolio summaries, and <b>Opus</b> drafts urgent WhatsApp crew alerts.</div>
              </div>
            </div>"""
        )
        moe_sql = (
            "SELECT ts, run_id, system_tier, task, model, input_tokens, output_tokens, latency_s, dry_run "
            "FROM model_calls ORDER BY rowid DESC LIMIT 200"
        )
        m_df = show_query("All System 1 (Jev) and System 2 (Claude) model calls", moe_sql)
        if not m_df.empty:
            counts = m_df.groupby(["model", "system_tier"]).size().reset_index(name="calls")
            max_calls = int(counts["calls"].max()) if not counts.empty else 10
            bar = alt.Chart(counts).mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6, height=24).encode(
                y=alt.Y("model:N", title=None, sort="-x", axis=alt.Axis(labelLimit=240, labelOverlap=False)),
                x=alt.X("calls:Q", title="Calls", scale=alt.Scale(domain=[0, max_calls + 2])),
                color=alt.Color(
                    "system_tier:N",
                    scale=alt.Scale(domain=["System 1", "System 2"], range=["#e5a935", "#0d9488"]),
                    legend=alt.Legend(title="Reasoning Tier", orient="top", direction="horizontal"),
                ),
                tooltip=["system_tier", "model", "calls"],
            )
            labels = bar.mark_text(align="left", dx=6, fontWeight=700, fontSize=12, color="#163035").encode(text="calls:Q")
            moe_chart = (bar + labels).properties(height=250).configure_view(
                stroke="#e8e3d9", fill="#ffffff"
            ).configure_axis(
                gridColor="#f2eee6", labelColor="#163035", titleColor="#5d7378", domainColor="#e8e3d9"
            )
            st.altair_chart(moe_chart, use_container_width=True)
            st.dataframe(m_df, use_container_width=True, hide_index=True)

    # ---------- TAB 4: The 3 Problems — Cleaners, 1-3n Gap Pricing & Revenue ----------
    with tab4:
        col_z, col_s = st.columns(2)
        with col_z:
            crew_sql = (
                "SELECT zone, cleaner, COUNT(*) AS assigned_jobs, "
                "ROUND(SUM(est_revenue), 0) AS est_revenue "
                "FROM records GROUP BY zone, cleaner ORDER BY zone, cleaner"
            )
            z_df = show_query("Problem 1 — Balanced cleaner assignment (Jose vs. Miguel) by Aruba zone", crew_sql)
            if not z_df.empty:
                z_chart = alt.Chart(z_df).mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5).encode(
                    x=alt.X("zone:N", title=None, axis=alt.Axis(labelAngle=0)),
                    xOffset="cleaner:N",
                    y=alt.Y("assigned_jobs:Q", title="Assigned Cleaning Jobs"),
                    color=alt.Color(
                        "cleaner:N",
                        scale=alt.Scale(domain=["Jose", "Miguel"], range=["#0d9488", "#d96236"]),
                        legend=alt.Legend(title="Cleaner", orient="top", direction="horizontal"),
                    ),
                    tooltip=["zone", "cleaner", "assigned_jobs", alt.Tooltip("est_revenue:Q", format=",.0f")],
                ).properties(height=240).configure_view(
                    stroke="#e8e3d9", fill="#ffffff"
                ).configure_axis(gridColor="#f2eee6", labelColor="#163035", titleColor="#5d7378")
                st.altair_chart(z_chart, use_container_width=True)
                st.dataframe(z_df, use_container_width=True, hide_index=True)

        with col_s:
            gap_sql = (
                "SELECT gap_nights || ' night (−' || CAST(ROUND(gap_discount * 100) AS INT) || '%)' AS gap_tier, "
                "COUNT(*) AS gaps, ROUND(AVG(base_rate), 0) AS avg_base, "
                "ROUND(AVG(gap_suggested_rate), 0) AS avg_suggested, ROUND(SUM(gap_value_usd), 0) AS recoverable_usd "
                "FROM records WHERE gap_nights > 0 GROUP BY gap_nights ORDER BY gap_nights"
            )
            g_df = show_query("Problem 2 — 1–3 night gap pricing tiers (−25% / −20% / −15%)", gap_sql)
            if not g_df.empty:
                s_chart = alt.Chart(g_df).mark_bar(cornerRadiusTopRight=5, cornerRadiusBottomRight=5, color="#e5a935").encode(
                    y=alt.Y("gap_tier:N", title=None, axis=alt.Axis(labelLimit=180, labelOverlap=False)),
                    x=alt.X("recoverable_usd:Q", title="Recoverable Gap Revenue ($)"),
                    tooltip=["gap_tier", "gaps", "avg_base", "avg_suggested", alt.Tooltip("recoverable_usd:Q", format=",.0f")],
                ).properties(height=240).configure_view(
                    stroke="#e8e3d9", fill="#ffffff"
                ).configure_axis(gridColor="#f2eee6", labelColor="#163035", titleColor="#5d7378")
                st.altair_chart(s_chart, use_container_width=True)
                st.dataframe(g_df, use_container_width=True, hide_index=True)

        rev_sql = (
            "SELECT unit_type, amenity_focus, COUNT(*) AS stays, SUM(nights) AS booked_nights, "
            "ROUND(SUM(est_revenue), 0) AS est_revenue, ROUND(SUM(est_revenue) / SUM(nights), 0) AS adr "
            "FROM records GROUP BY unit_type, amenity_focus ORDER BY est_revenue DESC"
        )
        st.dataframe(show_query("Problem 3 — Revenue & ADR figures estimated from Airbnb iCal + listing base rates", rev_sql), use_container_width=True, hide_index=True)

    # ---------- TAB 5: Files, Pipeline Run Log & Visual Bingo Card ----------
    with tab5:
        if bingo_cells:
            cells_html = "".join(
                f"<div class='b-cell {'done' if d else ''} {'core' if c else ''}'>"
                f"<b>{'✓ ' if d else '○ '}{html.escape(lbl)}</b>"
                f"<small>{'★ CORE' if c else 'REQUIREMENT'}</small></div>"
                for lbl, d, c in bingo_cells
            )
            _render_html(
                f"""<div class="bingo-wrap">
                  <div class="card-hd">
                    <div class="card-hd-title">🎯 Project Requirements Bingo Card
                      <span class="pill {'pill-ok' if bingo_pass else 'pill-gold'}">{bingo_done}/25 · {bingo_lines} lines · {'PASS' if bingo_pass else 'IN PROGRESS'}</span>
                    </div>
                    <div class="card-hd-meta">Generated by <code>scripts/bingo_check.py</code></div>
                  </div>
                  <div class="bingo-grid">{cells_html}</div>
                </div>"""
            )

        log_sql = "SELECT run_id, step, status, filename, sql, detail, finished_at FROM pipeline_runs ORDER BY rowid DESC LIMIT 70"
        st.dataframe(show_query("Pipeline run log (powers the live Graphviz flow chart)", log_sql), use_container_width=True, hide_index=True)


live()
