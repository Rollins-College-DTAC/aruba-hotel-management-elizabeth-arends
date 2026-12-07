"""Three statistical methods over cleaned Aruba turnover batches.

Method 1 — Descriptive: batch mean & sample standard deviation
Method 2 — Trend:       ordinary least-squares regression slope across load-ordered batches
Method 3 — Anomaly:     z-score of the latest batch mean vs. prior batch history

Note: Batches are ordered by MIN(rowid) (load order), NOT ts, because minute-truncated
timestamps can scramble batch sequence and corrupt the z-score baseline.
"""
import numpy as np
import pandas as pd

from .runlog import conn, now

BATCH_SQL = (
    "SELECT run_id, AVG(turnover_min) AS mean_turnover_min, "
    "COUNT(*) AS n_units, AVG(nightly_rate) AS avg_rate, MAX(ts) AS ts "
    "FROM records GROUP BY run_id ORDER BY MIN(rowid)"
)


def analyze(run_id):
    with conn() as c:
        batches = pd.read_sql(BATCH_SQL, c)

    if batches.empty:
        return {"mean_turnover_min": 0.0, "std_dev_turnover_min": 0.0, "trend_slope": 0.0, "z_latest": 0.0}

    y = batches["mean_turnover_min"].to_numpy(dtype=float)
    out = []

    # Method 1: Descriptive statistics (mean + sample std dev + median)
    mu = float(np.mean(y))
    sd = float(np.std(y, ddof=1)) if len(y) > 1 else 0.0
    med = float(np.median(y))
    out.append(("mean_turnover_min", mu, r"\bar{x}=\frac{1}{n}\sum_{i=1}^{n}x_i", BATCH_SQL))
    out.append(("std_dev_turnover_min", sd, r"s=\sqrt{\frac{1}{n-1}\sum_{i=1}^{n}(x_i-\bar{x})^2}", BATCH_SQL))
    out.append(("median_turnover_min", med, r"\tilde{x}=\operatorname{median}(x_1,\dots,x_n)", BATCH_SQL))

    # Method 2: Trend (least-squares linear regression slope per batch)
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

    # Method 3: Anomaly detection (z-score of latest batch vs. prior history)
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
