"""Stat-triggered operational actions gated by Jev (System 1) and worded by Opus (System 2)."""
from .config import JEV_ACT_CONFIDENCE, Z_THRESHOLD
from .jev_client import yes_no
from .moe_router import ask
from .runlog import conn, now


def act(run_id, stats):
    """If |z_latest| exceeds Z_THRESHOLD, ask Jev whether to act, then draft message with Opus."""
    z = float(stats.get("z_latest", 0.0))
    mean_min = float(stats.get("mean_turnover_min", 0.0))
    if abs(z) <= Z_THRESHOLD:
        return None

    candidate = "DISPATCH_BACKUP_CREW" if z > 0 else "OFFER_EARLY_CHECKIN_GAP_PROMO"
    decision = yes_no(
        run_id,
        f"Should Aruba Stays trigger {candidate}?",
        f"Eagle Beach turnover z-score = {z:.2f} (threshold ±{Z_THRESHOLD}); batch mean = {mean_min:.1f} min.",
        z_score=z,
    )
    p_yes = float(decision.get("p_yes", 0.0))
    action = candidate if p_yes >= JEV_ACT_CONFIDENCE else "ESCALATE_TO_HOST"

    dry_msg = (
        f"[Eagle Beach Ops] Turnover spike detected (z={z:+.2f}, avg {mean_min:.0f} min; Jev p_yes={p_yes:.2f}). "
        + (
            "Dispatching backup cleaner to assist Jose & Miguel before 3:00 PM AST check-ins."
            if action == "DISPATCH_BACKUP_CREW"
            else "Crew ahead of schedule — open early 1:00 PM check-ins and promote 1–3n Eagle Beach gaps."
            if action == "OFFER_EARLY_CHECKIN_GAP_PROMO"
            else "Confidence below 0.90 autonomous threshold — escalating to Elizabeth Arends for quick WhatsApp approval."
        )
    )
    msg = ask(
        "decide",
        run_id,
        f"Aruba Eagle Beach turnover duration hit z={z:+.2f} (mean {mean_min:.1f} min). "
        f"Action selected: {action} (Jev System 1 p_yes={p_yes:.2f}). "
        "Write a concise 2-line WhatsApp message to host Elizabeth Arends & cleaners Jose/Miguel.",
        dry_reply=dry_msg,
    )

    with conn() as c:
        c.execute(
            "INSERT INTO actions VALUES (?,?,?,?,?,?,?)",
            (now(), run_id, "mean_turnover_min", round(z, 3), round(p_yes, 3), action, msg),
        )
    return action
