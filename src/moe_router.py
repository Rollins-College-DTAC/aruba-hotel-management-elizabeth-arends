"""App-level Mixture of Experts (MoE) router for System 2 Claude models.

Each task is routed to the best-fit Claude model and logged to SQLite `model_calls`
so the Streamlit dashboard can display who ran what, when, token usage, and latency.
"""
import os
import time

from .runlog import conn, now

EXPERTS = {
    "clean": os.getenv("CLAUDE_HAIKU_MODEL") or "claude-haiku-5-5",      # fast + cheap: tag free-text guest notes
    "analyze": os.getenv("CLAUDE_SONNET_MODEL") or "claude-sonnet-5-5",  # mid-tier: explain stats in plain English
    "decide": os.getenv("CLAUDE_OPUS_MODEL") or "claude-opus-5-5",       # high-stakes: draft operational action
}


def ask(task, run_id, prompt, max_tokens=1024, dry_reply=None):
    """Send a prompt to the expert model for `task` and log the call in `model_calls`."""
    model = EXPERTS[task]
    t0 = time.time()
    dry = not bool(os.getenv("ANTHROPIC_API_KEY"))

    if dry:
        text = dry_reply or f"[dry-run: {model} would handle '{task}' here]"
        tin, tout = 0, 0
    else:
        import anthropic

        ws = os.getenv("ANTHROPIC_WORKSPACE_ID")
        headers = {"anthropic-workspace-id": ws} if ws else None
        client = anthropic.Anthropic(default_headers=headers) if headers else anthropic.Anthropic()
        msg = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in msg.content if b.type == "text")
        tin = getattr(msg.usage, "input_tokens", 0)
        tout = getattr(msg.usage, "output_tokens", 0)

    latency = round(time.time() - t0, 3)
    with conn() as c:
        c.execute(
            "INSERT INTO model_calls VALUES (?,?,?,?,?,?,?,?,?)",
            (now(), run_id, task, model, "System 2", tin, tout, latency, int(dry)),
        )
    return text
