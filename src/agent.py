"""Agentic ETL loop for Aruba Stays — Cleaner Assignment, 1-3n Gap Pricing & Revenue.

Run locally:
    python -m src.agent --iterations 1              # single Airbnb iCal sync cycle
    python -m src.agent --iterations 5 --interval 60  # 5 cycles, 1 per minute
    python -m src.agent                             # forever (60s interval)
"""
import argparse
import time
import uuid

from . import actions, analytics, extract, generate_fake_data, jev_client, load, transform
from .moe_router import EXPERTS, ask
from .runlog import conn, log_step, now


def run_once(spike=None):
    run_id = uuid.uuid4().hex[:8]

    t = now()
    f = generate_fake_data.generate(spike=spike)
    log_step(run_id, "generate", "ok", filename=f.name, detail="Airbnb iCal (.ics) feed snapshot pulled", started_at=t)

    t = now()
    files = extract.extract(run_id)
    log_step(run_id, "extract", "ok", filename=",".join(files), detail=f"Extracted {len(files)} Airbnb .ics feed(s) to TinyDB", started_at=t)

    t = now()
    df = transform.transform(run_id)
    log_step(
        run_id,
        "clean",
        "ok",
        filename=",".join(files),
        detail=f"Assigned Jose/Miguel, priced 1-3n gaps, estimated revenue for {len(df)} stays",
        started_at=t,
    )

    t = now()
    sql = load.load(df)
    log_step(run_id, "load", "ok", filename=",".join(files), sql=sql, detail=f"Loaded {len(df)} Airbnb stays into SQLite", started_at=t)

    t = now()
    stats = analytics.analyze(run_id)
    log_step(run_id, "analyze", "ok", sql=analytics.BATCH_SQL, detail=str(stats), started_at=t)

    t = now()
    route = jev_client.choose(
        run_id,
        "Which Claude MoE expert should summarize Aruba Stays gap pricing, cleaner balance, and revenue?",
        f"Need 3-sentence plain-English summary of 1-3n gap revenue at risk & portfolio stats: {stats}",
        ["analyze", "clean", "decide"],
    )
    expert_task = route.get("choice", "analyze") if route.get("choice") in EXPERTS else "analyze"
    dry_summary = (
        f"Across load-ordered Airbnb iCal syncs, recoverable 1–3 night gap revenue averages "
        f"${stats['mean_gap_value_usd']:,.0f}/batch (SD ${stats['std_dev_gap_value_usd']:,.0f}, "
        f"trend {stats['trend_slope']:+,.0f} USD/batch). "
        f"The latest sync batch sits at z={stats['z_latest']:+.2f} against history while Jose and Miguel remain load-balanced across all 44 Eagle Beach units. "
        f"{'Gap inventory spiked past ±2σ — discounted gap pricing triggered to protect monthly revenue.' if abs(stats['z_latest']) > 2 else 'Gap pricing and monthly revenue estimates are tracking normally within ±2σ.'}"
    )
    batch_rev = float(df["est_revenue"].sum()) if not df.empty else 0.0
    jose_n = int((df["cleaner"] == "Jose").sum()) if not df.empty else 0
    miguel_n = int((df["cleaner"] == "Miguel").sum()) if not df.empty else 0
    summary_ctx = {**stats, "latest_batch_est_revenue_usd": round(batch_rev, 2), "latest_batch_jose_jobs": jose_n, "latest_batch_miguel_jobs": miguel_n}

    summary = ask(
        expert_task,
        run_id,
        f"Summarize these Aruba Eagle Beach Airbnb gap-pricing, Jose/Miguel cleaner assignment, and estimated revenue stats in 3 concise sentences: {summary_ctx}",
        dry_reply=dry_summary,
    )
    with conn() as c:
        c.execute("INSERT INTO summaries VALUES (?,?,?,?)", (now(), run_id, EXPERTS[expert_task], summary))
    log_step(
        run_id,
        "jev_decide",
        "ok",
        detail=f"Jev routed summary → {expert_task} ({EXPERTS[expert_task]}, conf={route.get('confidence', 0):.2f})",
        started_at=t,
    )

    t = now()
    triggered = actions.act(run_id, stats)
    log_step(run_id, "act", "triggered" if triggered else "none", detail=triggered or "within threshold", started_at=t)

    print(f"[agent] run {run_id} done | file={f.name} | z={stats['z_latest']:+.2f} | action={triggered or 'none'}")
    return run_id, stats, triggered


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Aruba Stays Airbnb iCal agentic ETL loop")
    ap.add_argument("--interval", type=int, default=60, help="Seconds between cycles (default 60)")
    ap.add_argument("--iterations", type=int, default=0, help="Number of cycles (0 = run forever)")
    ap.add_argument("--spike", action="store_true", help="Force a 1-3n gap surge batch (for testing)")
    args = ap.parse_args()

    i = 0
    while True:
        run_once(spike=True if args.spike else None)
        i += 1
        if args.iterations and i >= args.iterations:
            break
        time.sleep(args.interval)
