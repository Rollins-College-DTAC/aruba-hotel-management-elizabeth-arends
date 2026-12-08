"""Three statistical methods over Airbnb iCal sync batches (Cleaners · 1-3n Gaps · Revenue).

Key Metric: Recoverable 1-3 night gap revenue (`gap_value_usd`) per Airbnb sync batch,
tracked alongside estimated portfolio revenue (`est_revenue`) and Jose/Miguel cleaner balance.

Method 1 — Descriptive: mean, sample std dev, and median of 1-3n gap value ($)
Method 2 — Trend:       OLS linear regression slope across load-ordered batches (`MIN(rowid)`)
Method 3 — Anomaly:     z-score of the latest Airbnb sync batch vs. prior batch history
"""
import numpy as np
import pandas as pd

from .runlog import conn, now

BATCH_SQL = (
    "SELECT run_id, ROUND(SUM(gap_value_usd), 0) AS gap_value_usd, "
    "SUM(CASE WHEN gap_nights > 0 THEN 1 ELSE 0 END) AS gap_count, "
    "SUM(gap_nights) AS gap_nights, COUNT(*) AS bookings, "
    "ROUND(SUM(est_revenue), 0) AS est_revenue, MAX(ts) AS ts "
    "FROM records GROUP BY run_id ORDER BY MIN(rowid)"
)


def analyze(run_id):
    with conn() as c:
        batches = pd.read_sql(BATCH_SQL, c)

    if batches.empty:
        return {
            "mean_gap_value_usd": 0.0, "std_dev_gap_value_usd": 0.0,
            "median_gap_value_usd": 0.0, "trend_slope": 0.0, "z_latest": 0.0,
        }

    y = batches["gap_value_usd"].to_numpy(dtype=float)
    out = []

    # Method 1: Descriptive
    mu = float(np.mean(y))
    sd = float(np.std(y, ddof=1)) if len(y) > 1 else 0.0
    med = float(np.median(y))
    out.append(("mean_gap_value_usd", mu, r"\bar{x}=\frac{1}{n}\sum_{i=1}^{n}x_i", BATCH_SQL))
    out.append(("std_dev_gap_value_usd", sd, r"s=\sqrt{\frac{1}{n-1}\sum_{i=1}^{n}(x_i-\bar{x})^2}", BATCH_SQL))
    out.append(("median_gap_value_usd", med, r"\tilde{x}=\operatorname{median}(x_1,\dots,x_n)", BATCH_SQL))

    # Method 2: Trend (least-squares slope across load-ordered sync batches)
    slope = 0.0
    if len(y) > 2:
        x = np.arange(len(y), dtype=float)
        slope = float(np.polyfit(x, y, 1)[0])
    out.append((
        "trend_slope",
        slope,
        r"\beta_1=\frac{\sum_{i=1}^{n}(t_i-\bar{t})(x_i-\bar{x})}{\sum_{i=1}^{n}(t_i-\bar{t})^2}",
        BATCH_SQL,
    ))

    # Method 3: Anomaly (z-score of latest Airbnb sync batch vs. prior history)
    z_latest = 0.0
    if len(y) > 3:
        hist = y[:-1]
        hist_sd = float(np.std(hist, ddof=1)) or 1.0
        z_latest = float((y[-1] - float(np.mean(hist))) / hist_sd)
    out.append((
        "z_latest",
        z_latest,
        r"z=\frac{x_{\text{latest}}-\bar{x}_{\text{hist}}}{s_{\text{hist}}}",
        BATCH_SQL,
    ))

    with conn() as c:
        c.executemany(
            "INSERT INTO stats VALUES (?,?,?,?,?)",
            [(now(), run_id, name, round(val, 4), formula) for name, val, formula, _ in out],
        )

    return {name: round(val, 4) for name, val, _, _ in out}
