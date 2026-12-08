"""Load normalized Airbnb reservations (cleaner assignments, gap prices, revenue) into SQLite."""
from .config import MAX_ROWS
from .runlog import conn

INSERT_SQL = (
    "INSERT INTO records "
    "(ts, listing_id, unit, unit_type, zone, cleaner, reservation_code, check_in, check_out, "
    "nights, base_rate, est_revenue, gap_nights, gap_discount, gap_suggested_rate, gap_value_usd, "
    "amenity_focus, listing_title, source_file, run_id) "
    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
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
