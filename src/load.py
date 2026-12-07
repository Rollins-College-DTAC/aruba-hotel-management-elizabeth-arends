"""Load cleaned Aruba turnover rows into SQLite and keep table size bounded."""
from .config import MAX_ROWS
from .runlog import conn

INSERT_SQL = (
    "INSERT INTO records "
    "(ts, unit, zone, cleaner, turnover_min, nightly_rate, guest_note, sentiment, topic, source_file, run_id) "
    "VALUES (?,?,?,?,?,?,?,?,?,?,?)"
)

TRIM_SQL = (
    f"DELETE FROM records WHERE rowid NOT IN "
    f"(SELECT rowid FROM records ORDER BY rowid DESC LIMIT {MAX_ROWS})"
)


def load(df):
    if df.empty:
        return INSERT_SQL
    df = df.assign(ts=df["ts"].astype(str))
    with conn() as c:
        c.executemany(INSERT_SQL, df.itertuples(index=False, name=None))
        c.execute(TRIM_SQL)
    return INSERT_SQL
