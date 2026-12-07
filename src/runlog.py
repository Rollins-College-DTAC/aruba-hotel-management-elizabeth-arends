"""SQLite schema and step-level run logging for Aruba Turnover & Gap Pulse."""
import datetime as dt
import sqlite3

from .config import SQLITE_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT,
    step TEXT,
    status TEXT,
    filename TEXT,
    sql TEXT,
    detail TEXT,
    started_at TEXT,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS model_calls (
    ts TEXT,
    run_id TEXT,
    task TEXT,
    model TEXT,
    system_tier TEXT,
    input_tokens INT,
    output_tokens INT,
    latency_s REAL,
    dry_run INT
);

CREATE TABLE IF NOT EXISTS actions (
    ts TEXT,
    run_id TEXT,
    metric TEXT,
    z REAL,
    jev_p_yes REAL,
    action TEXT,
    message TEXT
);

CREATE TABLE IF NOT EXISTS stats (
    ts TEXT,
    run_id TEXT,
    method TEXT,
    value REAL,
    formula TEXT
);

CREATE TABLE IF NOT EXISTS records (
    ts TEXT,
    unit TEXT,
    zone TEXT,
    cleaner TEXT,
    turnover_min REAL,
    nightly_rate REAL,
    guest_note TEXT,
    sentiment TEXT,
    topic TEXT,
    source_file TEXT,
    run_id TEXT
);

CREATE TABLE IF NOT EXISTS summaries (
    ts TEXT,
    run_id TEXT,
    model TEXT,
    summary TEXT
);
"""


def conn():
    c = sqlite3.connect(SQLITE_PATH)
    c.executescript(SCHEMA)
    return c


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def log_step(run_id, step, status, filename=None, sql=None, detail=None, started_at=None):
    with conn() as c:
        c.execute(
            "INSERT INTO pipeline_runs VALUES (?,?,?,?,?,?,?,?)",
            (run_id, step, status, filename, sql, detail, started_at or now(), now()),
        )
