"""Live Streamlit Dashboard — Aruba Turnover & Gap Pulse.

Run locally:     streamlit run app/streamlit_app.py
Streamlit Cloud: point main file to app/streamlit_app.py and set secret DB_URL.
"""
import datetime as dt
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
STEPS = ["generate", "extract", "clean", "load", "analyze", "jev_decide", "act"]
STEP_LABELS = {
    "generate": "1. Generate\nMessy CSV",
    "extract": "2. Extract\nTinyDB + Log",
    "clean": "3. Clean\nHaiku Tag",
    "load": "4. Load\nSQLite",
    "analyze": "5. Analyze\n3 Methods",
    "jev_decide": "6. Jev (Sys 1)\nRoute / Gate",
    "act": "7. Action\nOpus Draft",
}

st.set_page_config(
    page_title="Aruba Turnover & Gap Pulse",
    page_icon="🌴",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Sunlit Aruba light polish
st.markdown(
    """<style>
    .stApp { background: #f8f6f1; }
    .aruba-hero {
        background: linear-gradient(135deg, #ffffff 0%, #eef9f7 65%, #fef7e0 120%);
        border: 1px solid #e8e3d9;
        border-radius: 14px;
        padding: 18px 22px;
        margin-bottom: 14px;
    }
    .aruba-hero h1 { margin: 0 0 4px; font-size: 24px; color: #163035; }
    .aruba-hero p { margin: 0; color: #5d7378; font-size: 14px; }
    .pill {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 99px;
        font-size: 12px;
        font-weight: 600;
        margin-right: 6px;
    }
    .pill-teal { background: #e6f6f4; color: #0c5d58; border: 1px solid #94dcd5; }
    .pill-gold { background: #fef7e0; color: #8b5103; border: 1px solid #e5a935; }
    .pill-coral { background: #fff2f0; color: #9d2820; border: 1px solid #f7b7b1; }
    </style>""",
    unsafe_allow_html=True,
)


def _get_db_url():
    try:
        return st.secrets.get("DB_URL", os.getenv("DB_URL", ""))
    except Exception:
        return os.getenv("DB_URL", "")


def db():
    """Open read-only SQLite connection (downloads fresh copy from DB_URL on Streamlit Cloud)."""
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
    st.caption(title)
    st.code(sql, language="sql")
    return q(sql)


def _aruba_now():
    try:
        t = dt.datetime.now(ZoneInfo("America/Aruba"))
        season = "☀ High Season (Dec–Apr)" if t.month in (12, 1, 2, 3, 4) else (
            "🌊 Trade Wind Summer (May–Aug)" if t.month in (5, 6, 7, 8) else "🌴 Shoulder Season (Sep–Nov)"
        )
        return t.strftime("%a %b %d · %I:%M %p AST"), season
    except Exception:
        return "AST (UTC−4)", "Aruba Season"


clock_str, season_str = _aruba_now()
st.markdown(
    f"""<div class="aruba-hero">
        <h1>🌴 Aruba Turnover &amp; Gap Pulse — Agentic ETL Dashboard</h1>
        <p>44 Eagle Beach &amp; Superfood Airbnb Rentals · Cleaners: Jose &amp; Miguel · 11:00 AM Out → 3:00 PM In AST</p>
        <div style="margin-top:8px">
            <span class="pill pill-teal">🕒 {clock_str}</span>
            <span class="pill pill-gold">{season_str}</span>
            <span class="pill pill-teal">System 1: Jev</span>
            <span class="pill pill-gold">System 2: Claude MoE (Haiku · Sonnet · Opus)</span>
        </div>
    </div>""",
    unsafe_allow_html=True,
)


@st.fragment(run_every=60)
def live():
    if not LOCAL_DB.exists() and not _get_db_url():
        st.warning("No database found yet. Run `python -m src.agent --iterations 1` to generate the first batch.")
        return

    runs = q("SELECT * FROM pipeline_runs ORDER BY rowid DESC LIMIT 20")
    if runs.empty:
        st.info("Pipeline has not recorded any runs yet.")
        return

    latest_run_id = runs.iloc[0]["run_id"]
    latest_steps = runs[runs["run_id"] == latest_run_id]
    done = set(latest_steps["step"])
    acted = bool((latest_steps["status"] == "triggered").any())

    gen_rows = latest_steps[latest_steps["step"] == "generate"]
    latest_file = gen_rows["filename"].iloc[0] if len(gen_rows) else "—"
    latest_time = latest_steps["finished_at"].iloc[0]

    c_head1, c_head2, c_head3 = st.columns([2, 2, 1])
    c_head1.subheader(f"Live Pipeline — Run `{latest_run_id}`")
    c_head2.markdown(f"**Latest file ingested:** `{latest_file}`  \n*Updated {latest_time} UTC*")
    if c_head3.button("🔄 Refresh now", use_container_width=True):
        st.rerun()

    # Live Graphviz pipeline flow chart
    dot_lines = [
        'digraph {',
        '  rankdir=LR;',
        '  bgcolor="#f8f6f1";',
        '  node [shape=box, style="filled,rounded", fontname="Helvetica", fontsize=11, penwidth=1.4, margin="0.16,0.1"];',
        '  edge [color="#8ca0a5", arrowsize=0.75];',
    ]
    for s in STEPS:
        if s == "act" and acted:
            fill, border, font = "#fff2f0", "#e14d43", "#9d2820"
        elif s == "jev_decide" and s in done:
            fill, border, font = "#fef7e0", "#e5a935", "#8b5103"
        elif s in done:
            fill, border, font = "#e3f5f3", "#0d9488", "#0c4d4f"
        else:
            fill, border, font = "#f2eee6", "#d6cfc2", "#5d7378"
        label = STEP_LABELS[s]
        dot_lines.append(f'  {s} [label="{label}", fillcolor="{fill}", color="{border}", fontcolor="{font}"];')
    dot_lines.append("  " + " -> ".join(STEPS) + ";")
    dot_lines.append("}")
    st.graphviz_chart("\n".join(dot_lines), use_container_width=True)

    # Latest action alert banner if triggered on most recent run
    latest_actions = q("SELECT ts, run_id, metric, z, jev_p_yes, action, message FROM actions ORDER BY rowid DESC LIMIT 20")
    if not latest_actions.empty and latest_actions.iloc[0]["run_id"] == latest_run_id:
        row = latest_actions.iloc[0]
        st.error(
            f"⚡ **STAT-TRIGGERED ACTION ({row['action']})** — z = {row['z']:+.2f} | "
            f"Jev System 1 confidence `p_yes = {row['jev_p_yes']:.2f}`\n\n{row['message']}"
        )

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Metric & Stats",
        "⚡ Actions & Jev",
        "🧠 Models (MoE)",
        "🏖️ Aruba Notes & Cleaning",
        "📁 Files, SQL & Bingo",
    ])

    # ---------- TAB 1: Metric + 3 Statistical Methods + Formulas + SQL ----------
    with tab1:
        batch_sql = (
            "SELECT run_id, AVG(turnover_min) AS mean_turnover_min, "
            "COUNT(*) AS n_units, AVG(nightly_rate) AS avg_rate, MAX(ts) AS ts "
            "FROM records GROUP BY run_id ORDER BY MIN(rowid)"
        )
        batches = show_query("Batch mean turnover duration (ordered by load order MIN(rowid))", batch_sql)
        if not batches.empty:
            batches["batch"] = range(1, len(batches) + 1)
            action_runs = set(latest_actions["run_id"]) if not latest_actions.empty else set()
            batches["status"] = batches["run_id"].map(lambda r: "Action triggered" if r in action_runs else "Normal")

            base = alt.Chart(batches).encode(
                x=alt.X("batch:O", title="Batch # (Load Order)"),
                y=alt.Y("mean_turnover_min:Q", title="Mean Turnover (min)", scale=alt.Scale(zero=False)),
                tooltip=["batch", "run_id", alt.Tooltip("mean_turnover_min:Q", format=".1f"), "n_units", "status"],
            )
            line = base.mark_line(color="#0d9488", strokeWidth=2.5)
            pts = base.mark_circle(size=90).encode(
                color=alt.Color(
                    "status:N",
                    scale=alt.Scale(domain=["Normal", "Action triggered"], range=["#0d9488", "#e14d43"]),
                    legend=alt.Legend(title="Batch status"),
                )
            )
            st.altair_chart((line + pts).properties(height=280), use_container_width=True)

        # Latest Sonnet plain-English summary
        summaries = q("SELECT ts, model, summary FROM summaries ORDER BY rowid DESC LIMIT 1")
        if not summaries.empty:
            st.info(f"**Latest AI Summary ({summaries.iloc[0]['model']}):** {summaries.iloc[0]['summary']}")

        stats_sql = (
            "SELECT method, value, formula FROM stats "
            "WHERE run_id = (SELECT run_id FROM stats ORDER BY rowid DESC LIMIT 1)"
        )
        st.markdown("#### Statistical Methods & Formulas")
        s_df = show_query("Latest statistical methods computed by src/analytics.py", stats_sql)
        for _, r in s_df.iterrows():
            col_m, col_f = st.columns([1, 2])
            col_m.metric(r["method"], f"{r['value']:.2f}")
            col_f.latex(r["formula"])

    # ---------- TAB 2: Actions & Jev System 1 Decisions ----------
    with tab2:
        act_sql = "SELECT ts, run_id, metric, z, jev_p_yes, action, message FROM actions ORDER BY rowid DESC LIMIT 20"
        a_df = show_query("Stat-triggered actions (|z| > 2.0 gated by Jev System 1 p_yes ≥ 0.90)", act_sql)
        if a_df.empty:
            st.success("No abnormal turnover spikes yet — all batches within normal ±2σ Eagle Beach window.")
        else:
            st.dataframe(a_df, use_container_width=True, hide_index=True)

    # ---------- TAB 3: MoE Panel (System 1 vs System 2) ----------
    with tab3:
        st.markdown(
            "**App-level Mixture of Experts (MoE):** Fast, typed decisions run on **System 1 (Jev)** "
            "(highlighted in gold), while heavier reasoning runs on **System 2 (Claude Haiku / Sonnet / Opus)** "
            "(highlighted in lagoon teal)."
        )
        moe_sql = (
            "SELECT ts, run_id, system_tier, task, model, input_tokens, output_tokens, latency_s, dry_run "
            "FROM model_calls ORDER BY rowid DESC LIMIT 200"
        )
        m_df = show_query("All System 1 (Jev) and System 2 (Claude) model calls", moe_sql)
        if not m_df.empty:
            counts = m_df.groupby(["model", "system_tier"]).size().reset_index(name="calls")
            bar = alt.Chart(counts).mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6).encode(
                x=alt.X("model:N", title="Model"),
                y=alt.Y("calls:Q", title="Calls"),
                color=alt.Color(
                    "system_tier:N",
                    scale=alt.Scale(domain=["System 1", "System 2"], range=["#e5a935", "#0d9488"]),
                    legend=alt.Legend(title="Reasoning Tier"),
                ),
                tooltip=["system_tier", "model", "calls"],
            ).properties(height=240)
            st.altair_chart(bar, use_container_width=True)
            st.dataframe(m_df, use_container_width=True, hide_index=True)

    # ---------- TAB 4: Aruba Guest Notes & Cleaning ----------
    with tab4:
        zone_sql = (
            "SELECT zone, cleaner, COUNT(*) AS turnovers, "
            "ROUND(AVG(turnover_min), 1) AS avg_min, ROUND(AVG(nightly_rate), 0) AS avg_rate "
            "FROM records GROUP BY zone, cleaner ORDER BY zone, cleaner"
        )
        z_df = show_query("Cleaned turnover performance by Aruba zone & cleaner", zone_sql)
        st.dataframe(z_df, use_container_width=True, hide_index=True)

        sent_sql = (
            "SELECT sentiment, topic, COUNT(*) AS notes "
            "FROM records WHERE guest_note != '' GROUP BY sentiment, topic ORDER BY notes DESC"
        )
        sent_df = show_query("Free-text Aruba guest notes tagged by Haiku expert", sent_sql)
        st.dataframe(sent_df, use_container_width=True, hide_index=True)

    # ---------- TAB 5: Files, Pipeline Run Log & Bingo Card ----------
    with tab5:
        log_sql = "SELECT run_id, step, status, filename, sql, detail, finished_at FROM pipeline_runs ORDER BY rowid DESC LIMIT 70"
        st.dataframe(show_query("Pipeline run log (powers the live Graphviz flow chart)", log_sql), use_container_width=True, hide_index=True)

        bingo_md = ROOT / "BINGO.md"
        if bingo_md.exists():
            st.markdown("---")
            st.markdown(bingo_md.read_text(encoding="utf-8"))


live()
