"""Agentic ETL loop for Aruba Turnover & Gap Pulse.

Run locally:
    python -m src.agent --iterations 1              # single cycle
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
    log_step(run_id, "generate", "ok", filename=f.name, detail="Messy Aruba turnover CSV created", started_at=t)

    t = now()
    files = extract.extract(run_id)
    log_step(run_id, "extract", "ok", filename=",".join(files), detail=f"Ingested {len(files)} file(s) to TinyDB", started_at=t)

    t = now()
    df = transform.transform(run_id)
    log_step(run_id, "clean", "ok", filename=",".join(files), detail=f"Cleaned {len(df)} rows (outliers scrubbed, Haiku tagged)", started_at=t)

    t = now()
    sql = load.load(df)
    log_step(run_id, "load", "ok", filename=",".join(files), sql=sql, detail=f"Loaded {len(df)} rows into SQLite", started_at=t)

    t = now()
    stats = analytics.analyze(run_id)
    log_step(run_id, "analyze", "ok", sql=analytics.BATCH_SQL, detail=str(stats), started_at=t)

    # System 1 (Jev Choice) routes the summary request to the right MoE expert
    t = now()
    route = jev_client.choose(
        run_id,
        "Which Claude MoE expert should summarize the latest Aruba turnover stats?",
        f"Need 3-sentence plain-English summary of batch stats & trend: {stats}",
        ["analyze", "clean", "decide"],
    )
    expert_task = route.get("choice", "analyze") if route.get("choice") in EXPERTS else "analyze"
    dry_summary = (
        f"Eagle Beach turnover batches average {stats['mean_turnover_min']:.1f} min "
        f"(SD {stats['std_dev_turnover_min']:.1f} min, slope {stats['trend_slope']:+.2f} min/batch). "
        f"Latest batch z-score is {stats['z_latest']:+.2f} against historical load-ordered batches. "
        f"Crew pace is {'outside normal 11am–3pm AST buffer — review action' if abs(stats['z_latest']) > 2 else 'within normal 11am–3pm AST turnover buffer'}."
    )
    summary = ask(
        expert_task,
        run_id,
        f"Summarize these Aruba Eagle Beach vacation rental turnover stats in 3 plain-English sentences: {stats}",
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
    ap = argparse.ArgumentParser(description="Aruba Turnover & Gap Pulse agentic ETL loop")
    ap.add_argument("--interval", type=int, default=60, help="Seconds between cycles (default 60)")
    ap.add_argument("--iterations", type=int, default=0, help="Number of cycles (0 = run forever)")
    ap.add_argument("--spike", action="store_true", help="Force a turnover spike on the run (for testing)")
    args = ap.parse_args()

    i = 0
    while True:
        run_once(spike=True if args.spike else None)
        i += 1
        if args.iterations and i >= args.iterations:
            break
        time.sleep(args.interval)
