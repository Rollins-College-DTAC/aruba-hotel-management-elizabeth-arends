"""Stat-triggered gap-pricing & crew-assignment actions gated by Jev (System 1) and worded by Opus."""
from .config import JEV_ACT_CONFIDENCE, Z_THRESHOLD
from .jev_client import yes_no
from .moe_router import ask
from .runlog import conn, now


def act(run_id, stats):
    """If |z_latest| > Z_THRESHOLD on 1-3n gap revenue at risk, gate via Jev and draft with Opus."""
    z = float(stats.get("z_latest", 0.0))
    mean_gap = float(stats.get("mean_gap_value_usd", 0.0))
    if abs(z) <= Z_THRESHOLD:
        return None

    candidate = "PUBLISH_GAP_DISCOUNTS" if z > 0 else "REBALANCE_CREW_AND_AUDIT_RATES"
    decision = yes_no(
        run_id,
        f"Should Aruba Stays execute {candidate}?",
        f"Airbnb iCal sync detected 1-3 night gap value z-score = {z:+.2f} (threshold ±{Z_THRESHOLD}); baseline mean = ${mean_gap:,.0f}/batch.",
        z_score=z,
    )
    p_yes = float(decision.get("p_yes", 0.0))
    action = candidate if p_yes >= JEV_ACT_CONFIDENCE else "ESCALATE_TO_HOST"

    dry_msg = (
        f"[Aruba Stays · Gap & Revenue Alert] 1–3 night gap inventory jumped to z={z:+.2f} "
        f"(baseline ${mean_gap:,.0f}/sync; Jev p_yes={p_yes:.2f}). "
        + (
            "Publishing −25% (1n) / −20% (2n) / −15% (3n) Airbnb gap discounts across Eagle Beach and syncing updated Jose/Miguel cleaning assignments."
            if action == "PUBLISH_GAP_DISCOUNTS"
            else "Gaps dropped near zero — confirming balanced Jose/Miguel schedules and auditing estimated iCal revenue totals against Airbnb payouts."
            if action == "REBALANCE_CREW_AND_AUDIT_RATES"
            else "Jev confidence below 0.90 autonomous threshold — escalating gap pricing & crew plan to Elizabeth Arends for quick approval."
        )
    )
    msg = ask(
        "decide",
        run_id,
        f"Airbnb iCal sync for 44 Aruba Eagle Beach units hit 1-3n gap value z={z:+.2f} (mean ${mean_gap:,.0f}). "
        f"Action: {action} (Jev System 1 p_yes={p_yes:.2f}). "
        "Write a crisp 2-line operational message for host Elizabeth Arends covering gap pricing, Jose/Miguel assignments, and revenue recovery.",
        dry_reply=dry_msg,
    )

    with conn() as c:
        c.execute(
            "INSERT INTO actions VALUES (?,?,?,?,?,?,?)",
            (now(), run_id, "gap_value_usd", round(z, 3), round(p_yes, 3), action, msg),
        )
    return action
