"""System 1 decision client: Jev by TypeSafe AI (with calibrated fallback to Haiku).

Jev handles fast, typed decisions (Choice: which MoE expert? Noul: yes/no on action?)
while Claude handles slow System 2 reasoning (cleaning free text, explaining stats,
wording operational messages). Every System 1 decision is logged in `model_calls`
with `system_tier = 'System 1'` so the dashboard color-codes System 1 vs System 2.
"""
import json
import os
import time
import requests

from .moe_router import ask
from .runlog import conn, now


def _log_system1(run_id, task, model, latency_s, dry):
    with conn() as c:
        c.execute(
            "INSERT INTO model_calls VALUES (?,?,?,?,?,?,?,?,?)",
            (now(), run_id, task, model, "System 1", 0, 0, round(latency_s, 3), int(dry)),
        )


def _jev_request(payload):
    url = os.environ.get("JEV_API_URL", "https://api.typesafe.ai/v1/jev/decide")
    r = requests.post(
        url,
        json=payload,
        timeout=10,
        headers={"Authorization": f"Bearer {os.environ['JEV_API_KEY']}"},
    )
    r.raise_for_status()
    return r.json()


def _parse_json(text):
    s = (text or "").strip()
    if s.startswith("```"):
        s = s.strip("`").lstrip("json").strip()
    return json.loads(s)


def choose(run_id, question, text, options):
    """Jev Choice → {"choice": str, "confidence": float}."""
    t0 = time.time()
    if os.getenv("JEV_API_KEY") and os.getenv("JEV_API_URL"):
        try:
            res = _jev_request({
                "state": {"text": text},
                "questions": [{"type": "choice", "question": question, "options": options}],
            })
            _log_system1(run_id, "jev_choose", "jev-system-1", time.time() - t0, dry=False)
            return res
        except requests.RequestException as e:
            print(f"[jev] endpoint unavailable ({e}); falling back to Claude Haiku")

    # Fallback: ask Haiku for the same JSON shape (note: confidence is NOT RLCD-calibrated)
    if os.getenv("ANTHROPIC_API_KEY"):
        reply = ask(
            "clean",
            run_id,
            f"{question}\nContext: {text}\nPick ONE of {options}. "
            'Reply ONLY valid JSON: {"choice": ..., "confidence": 0.0-1.0}',
        )
        try:
            out = _parse_json(reply)
            if out.get("choice") in options:
                _log_system1(run_id, "jev_choose", "jev-fallback-haiku", time.time() - t0, dry=False)
                return {"choice": out["choice"], "confidence": float(out.get("confidence", 0.5))}
        except (json.JSONDecodeError, ValueError, TypeError):
            pass

    # Deterministic dry-run fallback when neither JEV_API_KEY nor ANTHROPIC_API_KEY is set
    chosen = options[0]
    low = text.lower()
    if "decide" in options and ("z=" in low or "anomaly" in low or "spike" in low):
        chosen = "decide"
    elif "analyze" in options and ("summary" in low or "stats" in low or "trend" in low):
        chosen = "analyze"
    elif "clean" in options:
        chosen = "clean"
    _log_system1(run_id, "jev_choose", "jev-system-1 (dry-run)", time.time() - t0, dry=True)
    return {"choice": chosen, "confidence": 0.94}


def yes_no(run_id, question, text, z_score=None):
    """Jev Noul → {"p_yes": float}."""
    t0 = time.time()
    if os.getenv("JEV_API_KEY") and os.getenv("JEV_API_URL"):
        try:
            res = _jev_request({
                "state": {"text": text},
                "questions": [{"type": "yes_no", "question": question}],
            })
            _log_system1(run_id, "jev_yes_no", "jev-system-1", time.time() - t0, dry=False)
            return res
        except requests.RequestException as e:
            print(f"[jev] endpoint unavailable ({e}); falling back to Claude Haiku")

    if os.getenv("ANTHROPIC_API_KEY"):
        out = choose(run_id, question, text, ["yes", "no"])
        c = float(out.get("confidence", 0.5))
        return {"p_yes": c if out.get("choice") == "yes" else 1.0 - c}

    # Dry-run heuristic: clear extreme spikes (|z| >= 2.5) clear the 0.90 autonomous threshold;
    # borderline anomalies (2.0 < |z| < 2.5) return 0.78 so ESCALATE_TO_HOST is demonstrated too.
    az = abs(float(z_score)) if z_score is not None else 0.0
    p_yes = 0.95 if az >= 2.5 else (0.78 if az > 2.0 else 0.15)
    _log_system1(run_id, "jev_yes_no", "jev-system-1 (dry-run)", time.time() - t0, dry=True)
    return {"p_yes": p_yes}
