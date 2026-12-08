"""Live Streamlit Dashboard — Aruba Stays (Calendar · Cleaning · Gaps · Revenue · Feeds & AI).

Run locally:     streamlit run app/streamlit_app.py
Streamlit Cloud: point main file to app/streamlit_app.py and set secret DB_URL.
"""
import calendar
import csv
import datetime as dt
import html
import os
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
LISTINGS_CSV = ROOT / "airbnb_listings.csv"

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

# Exact Aruba Stays design system (sunlit alabaster sand, lagoon teal, sunshine gold, coral)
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
        --booked: #e3f5f3;
        --booked-line: #8ad6cf;
        --booked-text: #0c4d4f;
        --gap: #fef7e0;
        --gap-line: #e5a935;
        --gap-text: #8b5103;
        --coral: #e14d43;
        --coral-soft: #fff2f0;
        --coral-line: #f7b7b1;
        --coral-text: #9d2820;
        --c0: #0d9488;
        --c1: #d96236;
    }

    /* Hide Streamlit default chrome */
    #MainMenu, header[data-testid="stHeader"], footer,
    div[data-testid="stToolbar"], div[data-testid="stDecoration"],
    div[data-testid="stStatusWidget"] { display: none !important; }

    html, body, .stApp {
        font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
        color: var(--text) !important;
        background:
            radial-gradient(1200px 400px at 14% -8%, rgba(13, 148, 136, .06), transparent 60%),
            radial-gradient(900px 360px at 88% -8%, rgba(229, 169, 53, .07), transparent 55%),
            var(--bg) !important;
        -webkit-font-smoothing: antialiased;
    }
    .block-container, div[data-testid="stMainBlockContainer"] {
        padding: 0 20px 36px !important;
        max-width: 100% !important;
    }

    /* Full-bleed sticky Aruba Stays top header */
    .aruba-header {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 10px 16px;
        margin: 0 -20px 14px;
        padding: 10px 22px;
        background: rgba(255, 255, 255, .94);
        backdrop-filter: blur(14px);
        border-bottom: 1px solid var(--line);
        box-shadow: 0 1px 2px rgba(22, 48, 53, .04);
    }
    .brand-left { display: flex; align-items: center; gap: 10px; }
    .brand-mark {
        width: 32px; height: 32px; border-radius: 10px; flex: none;
        background: linear-gradient(135deg, #0d9488 0%, #14b8a6 60%, #f59e0b 140%);
        display: grid; place-items: center; color: #fff;
        box-shadow: 0 2px 6px rgba(13, 148, 136, .22);
    }
    .brand-title { font-size: 15px; font-weight: 700; letter-spacing: -.015em; color: var(--text); line-height: 1.15; }
    .brand-sub { font-size: 11px; color: var(--muted); display: flex; align-items: center; gap: 6px; margin-top: 1px; }
    .live-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--accent); display: inline-block; }
    .header-right { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
    .pill {
        display: inline-flex; align-items: center; gap: 5px;
        padding: 4px 10px; border-radius: 99px; font-size: 11.5px; font-weight: 600;
        border: 1px solid; white-space: nowrap;
    }
    .pill-teal { background: var(--accent-soft); border-color: var(--accent-line); color: #0c5d58; }
    .pill-gold { background: var(--gap); border-color: #f3d28e; color: var(--gap-text); }
    .pill-coral { background: var(--coral-soft); border-color: var(--coral-line); color: var(--coral-text); }
    .pill-soft { background: var(--panel-soft); border-color: var(--line); color: var(--muted); }
    .month-chip {
        display: inline-flex; align-items: center; gap: 8px;
        background: var(--panel-soft); border: 1px solid var(--line); border-radius: 9px;
        padding: 4px 12px; font-size: 12.5px; font-weight: 600; color: var(--text);
    }
    .month-chip span { color: var(--accent-hover); font-size: 11.5px; border-left: 1px solid var(--line); padding-left: 8px; }

    /* Circular J / M cleaner badges (matching Aruba Stays) */
    .dot {
        display: inline-flex; align-items: center; justify-content: center;
        width: 17px; height: 17px; border-radius: 50%; color: #fff;
        font-size: 9.5px; font-weight: 700; flex: none;
        box-shadow: 0 1px 2px rgba(0, 0, 0, .12);
    }
    .dot-j { background: var(--c0); }
    .dot-m { background: var(--c1); }

    /* Signature 6-card Aruba Pulse Strip */
    .pulse-grid {
        display: grid;
        grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 10px;
        margin-bottom: 12px;
    }
    @media (max-width: 1200px) { .pulse-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
    @media (max-width: 680px) { .pulse-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    .p-card {
        background: var(--panel);
        border: 1px solid var(--line);
        border-radius: 12px;
        padding: 10px 13px;
        box-shadow: 0 1px 2px rgba(22, 48, 53, .04);
        display: flex; flex-direction: column; gap: 3px;
    }
    .p-card.coral { background: linear-gradient(180deg, #fffbfa 0%, #fff4f2 100%); border-color: var(--coral-line); }
    .p-card.amber { background: linear-gradient(180deg, #fffdf7 0%, #fef8e7 100%); border-color: #efd192; }
    .p-top {
        display: flex; justify-content: space-between; align-items: center; gap: 6px;
        font-size: 10.5px; font-weight: 600; text-transform: uppercase; letter-spacing: .04em;
        color: var(--muted); white-space: nowrap;
    }
    .p-val {
        font-size: 17px; font-weight: 700; letter-spacing: -.015em; color: var(--text);
        font-variant-numeric: tabular-nums; display: flex; align-items: center; gap: 6px;
    }
    .p-val small { font-size: 12px; font-weight: 500; color: var(--muted); }
    .p-sub { font-size: 11.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .mini-bar { height: 4px; border-radius: 99px; background: var(--panel-tint); overflow: hidden; margin-top: 3px; }
    .mini-bar > i { display: block; height: 100%; border-radius: 99px; background: var(--accent); }

    /* Segmented pill tabs matching Aruba Stays nav (Streamlit 1.68 React Aria) */
    div[data-testid="stTabs"] [role="tablist"],
    div[data-testid="stTabs"] [data-baseweb="tab-list"] {
        display: inline-flex !important;
        flex-wrap: wrap !important;
        align-items: center !important;
        height: auto !important;
        min-height: 0 !important;
        background: #f1ede4 !important;
        border: 1px solid #e6e0d4 !important;
        border-radius: 11px !important;
        padding: 4px !important;
        gap: 5px !important;
        width: fit-content !important;
        margin-bottom: 12px !important;
    }
    div[data-testid="stTabs"] [data-testid="stTab"],
    div[data-testid="stTabs"] [role="tab"] {
        background: transparent !important;
        border: 1px solid transparent !important;
        border-radius: 8px !important;
        padding: 7px 15px !important;
        margin: 0 !important;
        color: var(--muted) !important;
        font-weight: 500 !important;
        font-size: 13px !important;
        line-height: 1.2 !important;
        height: auto !important;
        min-height: 0 !important;
        cursor: pointer !important;
    }
    div[data-testid="stTabs"] [data-testid="stTab"]:hover,
    div[data-testid="stTabs"] [role="tab"]:hover {
        background: rgba(255, 255, 255, .6) !important;
        color: var(--text) !important;
    }
    div[data-testid="stTabs"] [data-testid="stTab"] p,
    div[data-testid="stTabs"] [role="tab"] p {
        font-size: 13px !important;
        font-weight: inherit !important;
        color: inherit !important;
        margin: 0 !important;
        white-space: nowrap !important;
    }
    div[data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"],
    div[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
        background: var(--panel) !important;
        color: var(--text) !important;
        font-weight: 700 !important;
        border: 1px solid #e2ddd2 !important;
        box-shadow: 0 1px 2px rgba(22, 48, 53, .08) !important;
    }
    div[data-testid="stTabs"] .react-aria-SelectionIndicator,
    div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
    div[data-testid="stTabs"] [data-baseweb="tab-border"] {
        display: none !important; opacity: 0 !important; height: 0 !important;
    }

    /* Filter pills & search box matching Aruba Stays toolbar */
    div[data-testid="stTextInput"] input {
        background: var(--panel) !important;
        border: 1px solid var(--line) !important;
        border-radius: 9px !important;
        font-size: 13px !important;
        padding: 6px 12px !important;
        color: var(--text) !important;
    }
    div[data-testid="stButtonGroup"] button {
        border-radius: 99px !important;
        font-size: 12px !important;
        border: 1px solid var(--line) !important;
        background: var(--panel) !important;
        color: var(--muted) !important;
        padding: 4px 11px !important;
    }
    div[data-testid="stButtonGroup"] button[aria-checked="true"],
    div[data-testid="stButtonGroup"] button[kind="pillsActive"] {
        background: var(--accent-soft) !important;
        border-color: var(--accent-line) !important;
        color: #0b5d57 !important;
        font-weight: 600 !important;
    }

    /* Legend strip above calendar */
    .cal-legend {
        display: flex; gap: 14px; flex-wrap: wrap; align-items: center;
        margin: 4px 2px 10px; color: var(--muted); font-size: 12px;
    }
    .cal-legend > span { display: inline-flex; align-items: center; gap: 5px; }
    .sw { display: inline-block; width: 13px; height: 13px; border-radius: 4px; border: 1px solid; }

    /* Exact Aruba Stays 44-Unit Calendar Table */
    .cal-wrap {
        overflow-x: auto;
        background: var(--panel);
        border: 1px solid var(--line);
        border-radius: 12px;
        box-shadow: 0 2px 8px rgba(22, 48, 53, .05), 0 1px 2px rgba(22, 48, 53, .03);
        margin-bottom: 14px;
    }
    table.cal { border-collapse: collapse; table-layout: fixed; font-size: 12px; width: 100%; min-width: 1240px; }
    .cal th, .cal td { border-right: 1px solid var(--line-soft); border-bottom: 1px solid var(--line-soft); height: 37px; padding: 0; }
    .cal thead th { font-weight: 500; color: var(--muted); text-align: center; background: var(--panel); border-bottom-color: var(--line); }
    .cal thead th.we { background: var(--panel-soft); }
    .cal thead th.today { background: var(--coral-soft); color: var(--coral-text); }
    .cal thead th.mhead {
        text-align: left; padding: 10px 14px; height: auto; font-size: 14px; font-weight: 700; color: var(--text);
        background: linear-gradient(90deg, var(--panel) 0%, var(--panel-soft) 100%);
    }
    .cal thead th.mhead .mmeta { font-weight: 500; font-size: 12px; color: var(--muted); margin-left: 10px; }
    .cal thead th.corner {
        vertical-align: bottom; padding: 0 12px 8px; color: var(--muted); font-size: 10.5px; font-weight: 600;
        text-transform: uppercase; letter-spacing: .04em; background: var(--panel); text-align: left;
    }
    .cal thead th.day { height: 42px; line-height: 1.15; padding-top: 2px; }
    .cal thead .wd { display: block; font-size: 9.5px; font-weight: 600; text-transform: uppercase; color: var(--subtle); }
    .cal thead .dn {
        display: block; font-size: 12.5px; font-weight: 600; color: var(--text);
        margin: 2px auto 0; width: 22px; height: 20px; line-height: 20px; border-radius: 99px;
    }
    .cal thead th.today .dn { background: var(--coral); color: #fff; font-weight: 700; }
    .cal thead tr.pulse-row th {
        height: 22px; font-size: 10px; font-variant-numeric: tabular-nums;
        background: var(--panel-soft); color: var(--muted); position: relative; border-bottom: 1px solid var(--line);
    }
    .cal thead tr.pulse-row th.corner-sub {
        text-align: left; padding-left: 12px; font-size: 9.5px; text-transform: uppercase;
        letter-spacing: .04em; color: var(--subtle);
    }
    .cal thead tr.pulse-row .day-occ-bar {
        position: absolute; left: 3px; right: 3px; bottom: 2px; height: 2.5px;
        border-radius: 2px; background: var(--line); overflow: hidden;
    }
    .cal thead tr.pulse-row .day-occ-bar i { display: block; height: 100%; background: var(--accent); }
    .cal thead tr.pulse-row .turn-dot {
        display: inline-block; width: 4px; height: 4px; border-radius: 50%;
        background: var(--coral); vertical-align: top; margin-left: 1px;
    }
    .cal th.wk, .cal td.wk { border-left: 1px solid #d9d3c6; }
    .cal .unit {
        position: sticky; left: 0; background: var(--panel); width: 220px; min-width: 220px; max-width: 220px;
        text-align: left; padding: 4px 12px; z-index: 2; border-right: 1px solid var(--line);
    }
    .cal tbody tr:hover .unit { background: var(--panel-soft); }
    .u-line1 { display: flex; align-items: center; justify-content: space-between; gap: 6px; line-height: 1.2; }
    .u-name { font-weight: 600; font-size: 12.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .u-rate { font-size: 11px; font-weight: 600; color: var(--muted); font-variant-numeric: tabular-nums; flex: none; }
    .u-line2 { display: flex; align-items: center; gap: 5px; font-size: 10.5px; color: var(--subtle); margin-top: 1px; white-space: nowrap; }
    .u-star { color: #c48313; font-weight: 600; }
    .u-tag { background: var(--panel-tint); color: var(--muted); padding: 0 5px; border-radius: 4px; font-size: 9.5px; font-weight: 600; }
    .u-tag.pool { background: var(--accent-soft); color: #0c6b64; }
    .cal td.empty.we { background: rgba(248, 246, 241, .65); }
    .cal td.today { background: var(--coral-soft); }
    .cal td.bk, .cal td.gp { padding: 3px 2px; }
    .bar {
        height: 26px; display: flex; align-items: center; gap: 4px; padding: 0 5px;
        border-radius: 7px; overflow: hidden; white-space: nowrap;
    }
    .bk .bar { background: var(--booked); border: 1px solid var(--booked-line); color: var(--booked-text); font-weight: 500; }
    .bk .bar .g { flex: 1; overflow: hidden; text-overflow: ellipsis; font-size: 11.5px; }
    .gp .bar {
        background: var(--gap); border: 1px dashed var(--gap-line); color: var(--gap-text);
        justify-content: center; font-weight: 700; font-size: 10.5px;
    }

    /* Refined SQL blocks, buttons, action & insight cards */
    div[data-testid="stCode"] pre, div[data-testid="stCode"] {
        background: var(--panel-soft) !important;
        border: 1px solid var(--line) !important;
        border-radius: 9px !important;
        font-size: 12px !important;
    }
    div[data-testid="stCode"] pre { border: 0 !important; padding: 10px 12px !important; }
    .stButton > button {
        background: var(--panel) !important; color: var(--text) !important;
        border: 1px solid var(--line) !important; border-radius: 9px !important;
        font-weight: 600 !important; font-size: 12.5px !important; padding: 5px 12px !important;
    }
    .stButton > button:hover { background: var(--accent-soft) !important; border-color: var(--accent-line) !important; color: #0b5d57 !important; }

    .insight-box {
        background: linear-gradient(90deg, #effaf8 0%, #fbfaf6 100%);
        border: 1px solid var(--accent-line); border-radius: 11px;
        padding: 12px 16px; margin: 10px 0 14px; font-size: 13.5px; line-height: 1.5;
    }
    .action-card {
        background: linear-gradient(180deg, #fffbfa 0%, #fff4f2 100%);
        border: 1px solid var(--coral-line); border-left: 4px solid var(--coral);
        border-radius: 11px; padding: 13px 16px; margin-bottom: 10px;
    }
    .action-card-hd { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; }
    .action-msg {
        font-size: 13.5px; color: var(--text); line-height: 1.5;
        background: rgba(255, 255, 255, .75); border: 1px solid #f7d6d2;
        border-radius: 8px; padding: 9px 12px; margin-top: 6px;
    }
    .tier-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-bottom: 12px; }
    @media (max-width: 780px) { .tier-grid { grid-template-columns: 1fr; } }
    .tier-card { border-radius: 12px; padding: 14px 16px; border: 1px solid; }
    .tier-s1 { background: linear-gradient(135deg, #fffdf7 0%, #fef6dd 100%); border-color: #ecd08e; }
    .tier-s2 { background: linear-gradient(135deg, #ffffff 0%, #e7f6f4 100%); border-color: var(--accent-line); }
    .tier-title { font-size: 14px; font-weight: 700; margin-bottom: 4px; display: flex; justify-content: space-between; align-items: center; }
    .tier-body { font-size: 12.5px; color: var(--muted); line-height: 1.45; }
    .stat-row-label { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); }
    .stat-row-title { font-size: 14px; font-weight: 700; color: var(--text); }
    .stat-row-val { font-size: 22px; font-weight: 700; color: var(--accent-hover); font-variant-numeric: tabular-nums; margin-top: 2px; }

    div[data-testid="stGraphVizChart"] {
        background: var(--panel) !important; border: 1px solid var(--line) !important;
        border-radius: 12px !important; padding: 10px 14px !important;
        box-shadow: 0 1px 3px rgba(22, 48, 53, .04) !important; margin-bottom: 12px !important;
    }
    div[data-testid="stDataFrame"] { border: 1px solid var(--line) !important; border-radius: 10px !important; overflow: hidden !important; }
    </style>""",
    unsafe_allow_html=True,
)


def _render_html(markup):
    compact = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(compact, unsafe_allow_html=True)


def _get_db_url():
    try:
        return st.secrets.get("DB_URL", os.getenv("DB_URL", ""))
    except Exception:
        return os.getenv("DB_URL", "")


def db():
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
    _render_html(f"<div style='font-size:12px;font-weight:600;color:#5d7378;margin:4px 0 4px'>{html.escape(title)}</div>")
    st.code(sql, language="sql")
    return q(sql)


def _aruba_now():
    try:
        t = dt.datetime.now(ZoneInfo("America/Aruba"))
        season = "☀ High Season" if t.month in (12, 1, 2, 3, 4) else (
            "🌊 Trade Wind Summer" if t.month in (5, 6, 7, 8) else "🌴 Shoulder Season"
        )
        return t.strftime("%a %I:%M %p AST"), season, t.date()
    except Exception:
        return "AST (UTC−4)", "☀ High Season", dt.date.today()


def _load_catalog():
    units = []
    if LISTINGS_CSV.exists():
        with LISTINGS_CSV.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                name = (r.get("name") or "").strip()
                if not name:
                    continue
                title = (r.get("title") or name).strip()
                utype = (r.get("type") or "Studio").strip()
                short_type = (
                    "Villa" if "villa" in utype.lower()
                    else "1BR" if "1 bedroom" in utype.lower()
                    else "Apt" if "apartment" in utype.lower()
                    else "Studio"
                )
                low = f"{name} {title}".lower()
                tag, tag_cls = "", ""
                if "plunge" in low:
                    tag, tag_cls = "Plunge Pool", "pool"
                elif "pool" in low:
                    tag, tag_cls = "Pool", "pool"
                elif "bbq" in low or "grill" in low:
                    tag, tag_cls = "BBQ", ""
                elif "superfood" in low:
                    tag, tag_cls = "Superfood", ""
                rating = (r.get("rating") or "").strip()
                units.append({
                    "name": name,
                    "title": title,
                    "type": utype,
                    "short_type": short_type,
                    "base_rate": float(r.get("base_rate") or 140),
                    "rating": float(rating) if rating else None,
                    "tag": tag,
                    "tag_cls": tag_cls,
                    "plunge": "plunge" in low,
                    "superfood": "superfood" in low,
                })
    units.sort(key=lambda u: u["name"])
    return units


def _cleaner_dot(name):
    if (name or "").lower().startswith("m"):
        return '<span class="dot dot-m" title="Miguel">M</span>'
    return '<span class="dot dot-j" title="Jose">J</span>'


def _build_calendar_html(units, records_df, today_date, season_str):
    """Build the Aruba Stays-style monthly calendar grid directly from SQLite Airbnb records."""
    if not records_df.empty:
        first_ci = dt.date.fromisoformat(str(records_df["check_in"].min())[:10])
        year, month = first_ci.year, first_ci.month
    else:
        year, month = today_date.year, today_date.month

    n_days = calendar.monthrange(year, month)[1]
    days = [dt.date(year, month, d) for d in range(1, n_days + 1)]
    month_start, month_end = days[0], days[-1] + dt.timedelta(days=1)
    month_label = month_start.strftime("%B %Y")

    # Resolve non-overlapping stays per unit (latest sync rows take precedence)
    by_unit = {u["name"]: [None] * n_days for u in units}
    stays_per_unit = {u["name"]: [] for u in units}
    day_occ = [0] * n_days
    day_in = [set() for _ in range(n_days)]
    day_out = [set() for _ in range(n_days)]

    if not records_df.empty:
        # Sort newest first so latest sync wins any slot; allow multiple non-overlapping stays per unit
        for _, r in records_df.iloc[::-1].iterrows():
            uname = r["unit"]
            if uname not in by_unit:
                continue
            try:
                ci = dt.date.fromisoformat(str(r["check_in"])[:10])
                co = dt.date.fromisoformat(str(r["check_out"])[:10])
            except ValueError:
                continue
            s_idx = max(0, (ci - month_start).days)
            e_idx = min(n_days, (co - month_start).days)
            if e_idx <= s_idx:
                continue
            cells = by_unit[uname]
            if any(cells[i] is not None for i in range(s_idx, e_idx)):
                continue
            item = {
                "type": "bk",
                "code": str(r["reservation_code"] or "Airbnb"),
                "cleaner": str(r["cleaner"] or "Jose"),
                "ci": ci,
                "co": co,
                "payout": float(r["est_revenue"] or 0),
                "gap_nights": int(r["gap_nights"] or 0),
                "gap_rate": float(r["gap_suggested_rate"] or 0),
                "gap_disc": float(r["gap_discount"] or 0),
            }
            for i in range(s_idx, e_idx):
                cells[i] = item
                day_occ[i] += 1
            if 0 <= (ci - month_start).days < n_days:
                day_in[(ci - month_start).days].add(uname)
            if 0 <= (co - month_start).days < n_days:
                day_out[(co - month_start).days].add(uname)
            stays_per_unit[uname].append(item)

        # Place 1-3 night gap pills right after stays that have open gap_nights
        for uname, items in stays_per_unit.items():
            cells = by_unit[uname]
            for it in items:
                gn = it["gap_nights"]
                if 1 <= gn <= 3:
                    gs = (it["co"] - month_start).days
                    ge = gs + gn
                    if 0 <= gs and ge <= n_days and all(cells[i] is None for i in range(gs, ge)):
                        g_item = {"type": "gp", "nights": gn, "rate": it["gap_rate"], "disc": it["gap_disc"]}
                        for i in range(gs, ge):
                            cells[i] = g_item

    total_booked = sum(day_occ)
    occ_pct = int(round(100 * total_booked / max(1, len(units) * n_days)))
    est_rev = sum(it["payout"] for items in stays_per_unit.values() for it in items)

    day_turns = [len(day_in[i] & day_out[i]) for i in range(n_days)]
    cols = f'<colgroup><col style="width:220px">' + "".join('<col style="width:35px">' for _ in range(n_days)) + "</colgroup>"

    head_days = []
    pulse_cells = []
    for i, d in enumerate(days):
        wd = d.weekday()  # 0=Mon..6=Sun
        cls_parts = ["day"]
        if d == today_date:
            cls_parts.append("today")
        elif wd >= 5:
            cls_parts.append("we")
        if wd == 0 and i > 0:
            cls_parts.append("wk")
        head_days.append(
            f'<th class="{" ".join(cls_parts)}"><span class="wd">{d.strftime("%a").upper()}</span>'
            f'<span class="dn">{d.day}</span></th>'
        )
        ratio = int(round(100 * day_occ[i] / max(1, len(units))))
        wk = " wk" if wd == 0 and i > 0 else ""
        tdot = '<span class="turn-dot"></span>' if day_turns[i] else ""
        pulse_cells.append(
            f'<th class="{wk}"><span>{day_occ[i]}</span>{tdot}'
            f'<span class="day-occ-bar"><i style="width:{ratio}%"></i></span></th>'
        )

    rows_html = []
    for u in units:
        cells = by_unit[u["name"]]
        star = f'<span class="u-star">★{u["rating"]:.2f}</span>' if u["rating"] else ""
        tag = f'<span class="u-tag {u["tag_cls"]}">{html.escape(u["tag"])}</span>' if u["tag"] else ""
        row = [
            f'<tr><td class="unit">'
            f'<div class="u-line1"><span class="u-name">{html.escape(u["name"])}</span>'
            f'<span class="u-rate">${u["base_rate"]:.0f}</span></div>'
            f'<div class="u-line2"><span>{html.escape(u["short_type"])}</span>{star}{tag}</div></td>'
        ]
        i = 0
        while i < n_days:
            c = cells[i]
            if c is None:
                d = days[i]
                cls = ["empty"]
                if d == today_date:
                    cls.append("today")
                elif d.weekday() >= 5:
                    cls.append("we")
                if d.weekday() == 0 and i > 0:
                    cls.append("wk")
                row.append(f'<td class="{" ".join(cls)}"></td>')
                i += 1
                continue
            j = i
            while j < n_days and cells[j] is c:
                j += 1
            span = j - i
            if c["type"] == "bk":
                left = _cleaner_dot(c["cleaner"])
                right = _cleaner_dot(c["cleaner"]) if span >= 2 else ""
                lbl = html.escape(c["code"]) if span >= 2 else ""
                tip = f'{u["name"]} · {c["code"]} · {c["ci"]} → {c["co"]} · Cleaner: {c["cleaner"]} · Est ${c["payout"]:,.0f}'
                row.append(
                    f'<td class="bk" colspan="{span}" title="{html.escape(tip)}">'
                    f'<div class="bar">{left}<span class="g">{lbl}</span>{right}</div></td>'
                )
            else:
                disc_pct = int(round(c["disc"] * 100))
                lbl = f"${c['rate']:.0f} · −{disc_pct}%" if span >= 2 else f"−{disc_pct}%"
                tip = f'{c["nights"]}-night gap · suggested ${c["rate"]:.0f}/night (−{disc_pct}%)'
                row.append(f'<td class="gp" colspan="{span}" title="{html.escape(tip)}"><div class="bar">{lbl}</div></td>')
            i = j
        row.append("</tr>")
        rows_html.append("".join(row))

    if not rows_html:
        rows_html.append(f'<tr><td colspan="{n_days + 1}" style="padding:26px;text-align:center;color:#5d7378">No rooms match this filter.</td></tr>')

    season_clean = season_str.replace("☀ ", "").replace("🌊 ", "").replace("🌴 ", "")
    return (
        f'<div class="cal-wrap"><table class="cal">{cols}<thead>'
        f'<tr><th class="unit corner" rowspan="2">Aruba Units</th>'
        f'<th class="mhead" colspan="{n_days}">{html.escape(month_label)}'
        f'<span class="mmeta">{len(units)} rooms · <b>{occ_pct}%</b> booked · ${est_rev:,.0f} · {html.escape(season_clean)}</span></th></tr>'
        f'<tr>{"".join(head_days)}</tr>'
        f'<tr class="pulse-row"><th class="unit corner-sub">Daily Load · ⚡ Turns</th>{"".join(pulse_cells)}</tr>'
        f'</thead><tbody>{"".join(rows_html)}</tbody></table></div>'
    )


@st.fragment(run_every=60)
def live():
    clock_str, season_str, today_date = _aruba_now()
    if not LOCAL_DB.exists() and not _get_db_url():
        st.warning("No database found yet. Run `python -m src.agent --iterations 1` to sync the first Airbnb iCal batch.")
        return

    runs = q("SELECT * FROM pipeline_runs ORDER BY rowid DESC LIMIT 40")
    if runs.empty:
        st.info("Pipeline has not recorded any runs yet.")
        return

    latest_run_id = runs.iloc[0]["run_id"]
    latest_steps = runs[runs["run_id"] == latest_run_id]
    done_steps = set(latest_steps["step"])
    acted = bool((latest_steps["status"] == "triggered").any())
    gen_rows = latest_steps[latest_steps["step"] == "generate"]
    latest_file = gen_rows["filename"].iloc[0] if len(gen_rows) else "—"

    # Full-bleed Aruba Stays header bar
    month_disp = today_date.strftime("%B %Y")
    _render_html(
        f"""<div class="aruba-header">
          <div class="brand-left">
            <div class="brand-mark" aria-hidden="true">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="8" r="4"/>
                <path d="M2 16c2.2-1.6 4.4-1.6 6.6 0 2.2 1.6 4.4 1.6 6.6 0 2.2-1.6 4.4-1.6 6.8 0"/>
                <path d="M4 20c2-1.3 4-1.3 6 0s4 1.3 6 0 4-1.3 4 0"/>
              </svg>
            </div>
            <div>
              <div class="brand-title">Aruba Stays</div>
              <div class="brand-sub"><span class="live-dot"></span><span>Eagle Beach · Oranjestad</span><span>·</span><span>{html.escape(clock_str)}</span></div>
            </div>
          </div>
          <div class="header-right">
            <span class="pill pill-gold">{html.escape(season_str)}</span>
            <span class="month-chip">{html.escape(month_disp)}<span>Today</span></span>
            <span class="pill pill-teal">Live iCal · Run {html.escape(latest_run_id)}</span>
          </div>
        </div>"""
    )

    # Pull live SQLite summaries for the 6 Aruba Pulse Cards
    batch_sql = (
        "SELECT run_id, ROUND(SUM(gap_value_usd), 0) AS gap_value_usd, "
        "SUM(CASE WHEN gap_nights > 0 THEN 1 ELSE 0 END) AS gap_count, "
        "SUM(gap_nights) AS gap_nights, COUNT(*) AS bookings, "
        "ROUND(SUM(est_revenue), 0) AS est_revenue, MAX(ts) AS ts "
        "FROM records GROUP BY run_id ORDER BY MIN(rowid)"
    )
    batches_df = q(batch_sql)
    all_records = q("SELECT * FROM records ORDER BY rowid ASC")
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

    n_batches = len(batches_df)
    n_records = int(batches_df["bookings"].sum()) if not batches_df.empty else 0
    total_gaps = int(batches_df["gap_count"].sum()) if not batches_df.empty else 0
    total_gap_nights = int(batches_df["gap_nights"].sum()) if not batches_df.empty else 0
    total_gap_usd = float(batches_df["gap_value_usd"].sum()) if not batches_df.empty else 0.0
    total_rev = float(batches_df["est_revenue"].sum()) if not batches_df.empty else 0.0
    avg_adr = total_rev / max(1, int(all_records["nights"].sum()) if not all_records.empty else 1)
    z_val = float(stat_map.get("z_latest", 0.0))
    n_actions = len(latest_actions)
    last_act_name = latest_actions.iloc[0]["action"] if n_actions else "Within ±2σ baseline"
    last_p_yes = float(latest_actions.iloc[0]["jev_p_yes"]) if n_actions else 0.0
    s1_cnt = int((moe_all["system_tier"] == "System 1").sum()) if not moe_all.empty else 0
    s2_cnt = int((moe_all["system_tier"] == "System 2").sum()) if not moe_all.empty else 0

    # 6-Card Aruba Pulse Strip (with J / M circular avatar dots matching Aruba Stays)
    _render_html(
        f"""<div class="pulse-grid">
          <div class="p-card">
            <div class="p-top"><span>Est. Airbnb Revenue</span><span>{n_records} stays</span></div>
            <div class="p-val">${total_rev:,.0f}</div>
            <div class="p-sub">Avg ADR ${avg_adr:,.0f}/night · {n_batches} .ics syncs</div>
            <div class="mini-bar"><i style="width:{min(100, n_batches * 8)}%"></i></div>
          </div>
          <div class="p-card">
            <div class="p-top"><span>Cleaner Balance</span><span>2 crew</span></div>
            <div class="p-val"><span class="dot dot-j">J</span> {jose_jobs} <span class="dot dot-m" style="margin-left:4px">M</span> {miguel_jobs}</div>
            <div class="p-sub">Jose {int(jose_jobs/total_jobs*100)}% · Miguel {int(miguel_jobs/total_jobs*100)}% balanced</div>
            <div class="mini-bar"><i style="width:{int(jose_jobs/total_jobs*100)}%"></i></div>
          </div>
          <div class="p-card {'coral' if n_actions else ''}">
            <div class="p-top"><span>Stat Actions</span><span>{'p_yes ' + f'{last_p_yes:.2f}' if n_actions else '±2.0σ'}</span></div>
            <div class="p-val" style="{'color:#9d2820' if n_actions else ''}">{'⚡ ' if n_actions else ''}{n_actions} <small>triggered</small></div>
            <div class="p-sub">{html.escape(last_act_name)}</div>
          </div>
          <div class="p-card amber">
            <div class="p-top"><span>Fillable Gaps (1–3n)</span><span>{total_gaps} open</span></div>
            <div class="p-val" style="color:#8b5103">+${total_gap_usd:,.0f}</div>
            <div class="p-sub">{total_gap_nights} empty nights · −25%/−20%/−15%</div>
          </div>
          <div class="p-card {'coral' if abs(z_val) > 2 else ''}">
            <div class="p-top"><span>Gap Risk Z-Score</span><span>±2.0σ gate</span></div>
            <div class="p-val" style="{'color:#9d2820' if abs(z_val) > 2 else ''}">{z_val:+.2f} <small>σ</small></div>
            <div class="p-sub">Slope {float(stat_map.get('trend_slope', 0)):+,.0f} USD/sync</div>
          </div>
          <div class="p-card">
            <div class="p-top"><span>Airbnb Feeds &amp; AI</span><span>Live</span></div>
            <div class="p-val">44 <small>/ 44</small> <small style="margin-left:4px">· {s1_cnt}J/{s2_cnt}C</small></div>
            <div class="p-sub">{html.escape(latest_file)}</div>
          </div>
        </div>"""
    )

    # Matching Aruba Stays 5-Tab Navigation
    tab_cal, tab_clean, tab_gaps, tab_rev, tab_pipe = st.tabs([
        "Calendar",
        "Cleaning",
        f"Gaps ({total_gaps})",
        "Revenue",
        f"Feeds & AI ({s1_cnt + s2_cnt})",
    ])

    # ==================== TAB 1: ARUBA STAYS CALENDAR ====================
    with tab_cal:
        catalog = _load_catalog()
        units_with_gaps = set(all_records.loc[all_records["gap_nights"] > 0, "unit"]) if not all_records.empty else set()

        c_counts = {
            "All": len(catalog),
            "Studios": sum(1 for u in catalog if u["short_type"] == "Studio"),
            "1 Bedroom": sum(1 for u in catalog if u["short_type"] == "1BR"),
            "Apartments": sum(1 for u in catalog if u["short_type"] == "Apt"),
            "Villa": sum(1 for u in catalog if u["short_type"] == "Villa"),
            "Plunge Pool": sum(1 for u in catalog if u["plunge"]),
            "Superfood": sum(1 for u in catalog if u["superfood"]),
            "Has Gaps": sum(1 for u in catalog if u["name"] in units_with_gaps),
        }
        pill_opts = [f"{k} {v}" for k, v in c_counts.items() if k == "All" or v > 0]

        fc_search, fc_pills = st.columns([1.3, 4.2], vertical_alignment="center")
        with fc_search:
            q_search = st.text_input("Search", placeholder="🔍 Filter rooms, amenities, code…", label_visibility="collapsed")
        with fc_pills:
            sel_pill = st.pills("Filter", pill_opts, default=pill_opts[0], label_visibility="collapsed")
        sel_key = (sel_pill or "All 44").rsplit(" ", 1)[0]

        filtered_units = []
        s_low = (q_search or "").strip().lower()
        for u in catalog:
            if sel_key == "Studios" and u["short_type"] != "Studio":
                continue
            elif sel_key == "1 Bedroom" and u["short_type"] != "1BR":
                continue
            elif sel_key == "Apartments" and u["short_type"] != "Apt":
                continue
            elif sel_key == "Villa" and u["short_type"] != "Villa":
                continue
            elif sel_key == "Plunge Pool" and not u["plunge"]:
                continue
            elif sel_key == "Superfood" and not u["superfood"]:
                continue
            elif sel_key == "Has Gaps" and u["name"] not in units_with_gaps:
                continue
            if s_low and s_low not in f"{u['name']} {u['title']} {u['short_type']} {u['tag']}".lower():
                continue
            filtered_units.append(u)

        _render_html(
            """<div class="cal-legend">
              <span><span class="sw" style="background:var(--booked);border-color:var(--booked-line)"></span>Airbnb iCal Feed</span>
              <span><span class="sw" style="background:var(--gap);border-color:var(--gap-line);border-style:dashed"></span>1–3n gap (suggested price)</span>
              <span>Assigned cleaner (move-in / move-out): <span class="dot dot-j">J</span> Jose <span class="dot dot-m" style="margin-left:4px">M</span> Miguel</span>
              <span style="margin-left:auto;color:#8ca0a5">Live from db/clean.sqlite · Hover any stay or gap for details</span>
            </div>"""
        )

        _render_html(_build_calendar_html(filtered_units, all_records, today_date, season_str))

    # ==================== TAB 2: CLEANING (PROBLEM 1: JOSE VS MIGUEL) ====================
    with tab_clean:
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
            ).properties(height=250).configure_view(
                stroke="#e8e3d9", fill="#ffffff"
            ).configure_axis(gridColor="#f2eee6", labelColor="#163035", titleColor="#5d7378")
            st.altair_chart(z_chart, use_container_width=True)
            st.dataframe(z_df, use_container_width=True, hide_index=True)

        sched_sql = (
            "SELECT check_in, check_out, unit, zone, cleaner, reservation_code, nights "
            "FROM records ORDER BY check_in ASC LIMIT 60"
        )
        st.dataframe(show_query("Upcoming cleaner assignments from latest Airbnb iCal syncs", sched_sql), use_container_width=True, hide_index=True)

    # ==================== TAB 3: GAPS, STATS & JEV ACTIONS (PROBLEM 2) ====================
    with tab_gaps:
        c_g1, c_g2 = st.columns([1.4, 1.0])
        with c_g1:
            batches = show_query("Recoverable 1–3 night gap revenue per Airbnb iCal sync batch (load order MIN(rowid))", batch_sql)
            if not batches.empty:
                batches["batch"] = range(1, len(batches) + 1)
                action_runs = set(latest_actions["run_id"]) if not latest_actions.empty else set()
                batches["status"] = batches["run_id"].map(lambda r: "Action triggered" if r in action_runs else "Normal")

                base = alt.Chart(batches).encode(
                    x=alt.X("batch:O", title="Airbnb Feed Sync Batch #", axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("gap_value_usd:Q", title="1–3n Gap Value ($)", scale=alt.Scale(zero=True)),
                    tooltip=[
                        alt.Tooltip("batch:O", title="Batch"),
                        alt.Tooltip("gap_value_usd:Q", title="Gap Value ($)", format=",.0f"),
                        alt.Tooltip("gap_count:Q", title="Open Gaps"),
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
                line = base.mark_line(color="#0d9488", strokeWidth=2.5)
                pts = base.mark_circle(size=95, stroke="#ffffff", strokeWidth=1.6).encode(
                    color=alt.Color(
                        "status:N",
                        scale=alt.Scale(domain=["Normal", "Action triggered"], range=["#0d9488", "#e14d43"]),
                        legend=alt.Legend(title=None, orient="top", direction="horizontal"),
                    )
                )
                chart = (area + line + pts).properties(height=250).configure_view(
                    stroke="#e8e3d9", fill="#ffffff"
                ).configure_axis(gridColor="#f2eee6", labelColor="#5d7378", titleColor="#163035")
                st.altair_chart(chart, use_container_width=True)

        with c_g2:
            gap_sql = (
                "SELECT gap_nights || ' night (−' || CAST(ROUND(gap_discount * 100) AS INT) || '%)' AS gap_tier, "
                "COUNT(*) AS gaps, ROUND(AVG(base_rate), 0) AS avg_base, "
                "ROUND(AVG(gap_suggested_rate), 0) AS avg_suggested, ROUND(SUM(gap_value_usd), 0) AS recoverable_usd "
                "FROM records WHERE gap_nights > 0 GROUP BY gap_nights ORDER BY gap_nights"
            )
            g_df = show_query("Problem 2 — 1–3 night gap discount tiers", gap_sql)
            if not g_df.empty:
                g_chart = alt.Chart(g_df).mark_bar(cornerRadiusTopRight=5, cornerRadiusBottomRight=5, color="#e5a935").encode(
                    y=alt.Y("gap_tier:N", title=None, axis=alt.Axis(labelLimit=180, labelOverlap=False)),
                    x=alt.X("recoverable_usd:Q", title="Recoverable Gap Revenue ($)"),
                    tooltip=["gap_tier", "gaps", "avg_base", "avg_suggested", alt.Tooltip("recoverable_usd:Q", format=",.0f")],
                ).properties(height=250).configure_view(
                    stroke="#e8e3d9", fill="#ffffff"
                ).configure_axis(gridColor="#f2eee6", labelColor="#163035", titleColor="#5d7378")
                st.altair_chart(g_chart, use_container_width=True)

        # Sonnet plain-English summary
        summaries = q("SELECT ts, model, summary FROM summaries ORDER BY rowid DESC LIMIT 1")
        if not summaries.empty:
            s_row = summaries.iloc[0]
            _render_html(
                f"""<div class="insight-box">
                  <div style="margin-bottom:4px"><span class="pill pill-teal">System 2 · {html.escape(str(s_row['model']))}</span>
                    <span style="font-size:11.5px;color:#5d7378;margin-left:6px">AI Portfolio Summary</span></div>
                  <div>{html.escape(str(s_row['summary']))}</div>
                </div>"""
            )

        # Stat-triggered actions gated by Jev System 1
        act_sql = "SELECT ts, run_id, metric, z, jev_p_yes, action, message FROM actions ORDER BY rowid DESC LIMIT 20"
        a_df = show_query("Stat-triggered actions (|z| > 2.0 gated by Jev System 1 p_yes ≥ 0.90)", act_sql)
        if not a_df.empty:
            for _, row in a_df.iterrows():
                p_pct = min(100, max(0, int(float(row["jev_p_yes"]) * 100)))
                _render_html(
                    f"""<div class="action-card">
                      <div class="action-card-hd">
                        <div><span class="pill pill-coral">⚡ {html.escape(str(row['action']))}</span>
                          <span class="pill pill-soft">Run {html.escape(str(row['run_id']))}</span></div>
                        <div style="font-size:12px;font-weight:600;color:#9d2820">z = {float(row['z']):+.2f}σ · Jev p_yes = {float(row['jev_p_yes']):.2f} ({p_pct}%)</div>
                      </div>
                      <div class="mini-bar" style="margin:2px 0 8px"><i style="width:{p_pct}%;background:#e14d43"></i></div>
                      <div class="action-msg">{html.escape(str(row['message']))}</div>
                    </div>"""
                )

        # Statistical methods & LaTeX formulas
        stats_sql = (
            "SELECT method, value, formula FROM stats "
            "WHERE run_id = (SELECT run_id FROM stats ORDER BY rowid DESC LIMIT 1)"
        )
        s_df = show_query("Three statistical methods & LaTeX formulas (src/analytics.py)", stats_sql)
        for _, r in s_df.iterrows():
            tier, pretty, unit = METHOD_LABELS.get(r["method"], ("Method", r["method"], ""))
            with st.container(border=True):
                c1, c2 = st.columns([1.2, 2.2], vertical_alignment="center")
                with c1:
                    val_fmt = f"{r['value']:+.2f}" if r["method"] in ("trend_slope", "z_latest") else f"{r['value']:,.2f}"
                    _render_html(
                        f"<div class='stat-row-label'>{tier}</div>"
                        f"<div class='stat-row-title'>{pretty}</div>"
                        f"<div class='stat-row-val'>{val_fmt} <span style='font-size:12px;color:#5d7378;font-weight:500'>{unit}</span></div>"
                    )
                with c2:
                    st.latex(r["formula"])

    # ==================== TAB 4: REVENUE (PROBLEM 3) ====================
    with tab_rev:
        rev_sql = (
            "SELECT unit_type, amenity_focus, COUNT(*) AS stays, SUM(nights) AS booked_nights, "
            "ROUND(SUM(est_revenue), 0) AS est_revenue, ROUND(SUM(est_revenue) / SUM(nights), 0) AS adr "
            "FROM records GROUP BY unit_type, amenity_focus ORDER BY est_revenue DESC"
        )
        r_df = show_query("Problem 3 — Revenue & ADR figures estimated from Airbnb iCal + listing base rates", rev_sql)
        if not r_df.empty:
            r_chart = alt.Chart(r_df).mark_bar(cornerRadiusTopRight=5, cornerRadiusBottomRight=5).encode(
                y=alt.Y("amenity_focus:N", title=None, sort="-x", axis=alt.Axis(labelLimit=180, labelOverlap=False)),
                x=alt.X("est_revenue:Q", title="Estimated Revenue ($)"),
                color=alt.Color(
                    "unit_type:N",
                    scale=alt.Scale(domain=["Studio", "1 Bedroom", "Apartment", "Villa"], range=["#0d9488", "#0284c7", "#e5a935", "#d96236"]),
                    legend=alt.Legend(title="Unit Type", orient="top", direction="horizontal"),
                ),
                tooltip=["amenity_focus", "unit_type", "stays", "booked_nights", alt.Tooltip("est_revenue:Q", format=",.0f"), "adr"],
            ).properties(height=270).configure_view(
                stroke="#e8e3d9", fill="#ffffff"
            ).configure_axis(gridColor="#f2eee6", labelColor="#163035", titleColor="#5d7378")
            st.altair_chart(r_chart, use_container_width=True)
            st.dataframe(r_df, use_container_width=True, hide_index=True)

    # ==================== TAB 5: FEEDS, LIVE PIPELINE & AI (MoE) ====================
    with tab_pipe:
        fc1, fc2 = st.columns([6, 1])
        with fc1:
            _render_html(
                f"""<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;padding:2px 2px 6px">
                  <div style="font-size:14.5px;font-weight:700">Live Agentic ETL Flow <span class="pill pill-teal" style="margin-left:6px">Run {html.escape(latest_run_id)}</span></div>
                  <div style="font-size:12px;color:#5d7378">
                    <b style="color:#0d9488">●</b> Completed &nbsp;
                    <b style="color:#e5a935">●</b> System 1 (Jev) &nbsp;
                    <b style="color:#e14d43">●</b> Action Triggered &nbsp;·&nbsp;
                    Latest feed: <code>{html.escape(latest_file)}</code>
                  </div>
                </div>"""
            )
        with fc2:
            if st.button("⟳ Refresh", use_container_width=True):
                st.rerun()

        dot_lines = [
            "digraph {",
            '  rankdir=LR; bgcolor="#ffffff"; pad="0.12"; nodesep="0.28"; ranksep="0.34";',
            '  node [shape=box, style="filled,rounded", fontname="Helvetica", fontsize=10.5, penwidth=1.4, margin="0.16,0.11"];',
            '  edge [color="#b6c4c7", arrowsize=0.7, penwidth=1.3];',
        ]
        for s in STEPS:
            title, sub = STEP_META[s]
            if s == "act" and acted:
                fill, border, font, sub = "#fff2f0", "#e14d43", "#9d2820", "TRIGGERED"
            elif s == "jev_decide" and s in done_steps:
                fill, border, font = "#fef7e0", "#e5a935", "#8b5103"
            elif s in done_steps:
                fill, border, font = "#e3f5f3", "#0d9488", "#0c4d4f"
            else:
                fill, border, font = "#f6f3ec", "#d8d1c5", "#5d7378"
            dot_lines.append(f'  {s} [label="{title}\\n{sub}", fillcolor="{fill}", color="{border}", fontcolor="{font}"];')
        dot_lines.append("  " + " -> ".join(STEPS) + ";")
        dot_lines.append("}")
        st.graphviz_chart("\n".join(dot_lines), use_container_width=True)

        _render_html(
            f"""<div class="tier-grid">
              <div class="tier-card tier-s1">
                <div class="tier-title"><span>⚡ System 1 · Jev (TypeSafe AI)</span><span class="pill pill-gold">{s1_cnt} calls</span></div>
                <div class="tier-body">Fast, typed decisions: <b>Choice</b> routes each task to the right Claude expert; <b>Noul</b> outputs calibrated <code>p_yes</code> to decide autonomous action vs. host escalation.</div>
              </div>
              <div class="tier-card tier-s2">
                <div class="tier-title"><span>🧠 System 2 · Claude MoE Router</span><span class="pill pill-teal">{s2_cnt} calls</span></div>
                <div class="tier-body">App-level Mixture of Experts: <b>Haiku</b> classifies Airbnb listing amenities, <b>Sonnet</b> writes 3-sentence portfolio summaries, and <b>Opus</b> drafts host &amp; crew alerts.</div>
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
            max_calls = int(counts["calls"].max())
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
            ).configure_axis(gridColor="#f2eee6", labelColor="#163035", titleColor="#5d7378")
            st.altair_chart(moe_chart, use_container_width=True)
            st.dataframe(m_df, use_container_width=True, hide_index=True)

        log_sql = "SELECT run_id, step, status, filename, sql, detail, finished_at FROM pipeline_runs ORDER BY rowid DESC LIMIT 70"
        st.dataframe(show_query("Airbnb iCal pipeline run log", log_sql), use_container_width=True, hide_index=True)


live()
