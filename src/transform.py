"""Clean raw TinyDB turnover records and tag Aruba guest notes via the Haiku expert."""
import csv
import json
import re
import pandas as pd
from tinydb import Query, TinyDB

from .config import (
    LISTINGS_CSV,
    MAX_PLAUSIBLE_TURNOVER_MIN,
    MIN_PLAUSIBLE_TURNOVER_MIN,
    TINYDB_PATH,
)
from .moe_router import ask

ZONE_MAP = {
    "eagle beach": "Eagle Beach",
    "eagle bch": "Eagle Beach",
    "superfood": "Superfood",
    "superfood plaza": "Superfood",
    "superfood walk": "Superfood",
    "plunge garden": "Plunge Garden",
    "plunge pool": "Plunge Garden",
    "plunge bbq": "Plunge Garden",
}

CLEANER_MAP = {
    "jose": "Jose",
    "miguel": "Miguel",
}


def _canonical_units():
    mapping = {}
    if LISTINGS_CSV.exists():
        with LISTINGS_CSV.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                name = (r.get("name") or "").strip()
                if name:
                    mapping[name.lower()] = name
    return mapping


def _parse_num(v):
    m = re.search(r"[\d.]+", str(v or ""))
    return float(m.group()) if m else None


def _fallback_tag(note):
    """Deterministic keyword fallback when Claude runs in dry-run mode (no API key)."""
    txt = (note or "").lower()
    if not txt.strip():
        return {"sentiment": "neutral", "topic": "other"}
    if any(w in txt for w in ("delayed", "waited", "not ready", "slow", "3:50")):
        return {"sentiment": "negative", "topic": "checkin_delay"}
    if any(w in txt for w in ("ac ", "dripping", "leak")):
        return {"sentiment": "negative", "topic": "ac_maintenance"}
    if any(w in txt for w in ("sand", "wet", "grease", "sticky", "trash", "missing")):
        return {"sentiment": "negative", "topic": "cleanliness"}
    if any(w in txt for w in ("plunge", "bbq", "hammock", "pool")):
        return {"sentiment": "positive", "topic": "pool_bbq"}
    if any(w in txt for w in ("spotless", "clean", "loved", "great", "easy", "five stars")):
        return {"sentiment": "positive", "topic": "praise"}
    return {"sentiment": "neutral", "topic": "other"}


def transform(run_id):
    db = TinyDB(TINYDB_PATH)
    raw = db.table("raw")
    Q = Query()
    rows = raw.search(Q._cleaned == False)
    if not rows:
        db.close()
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    unit_map = _canonical_units()

    # Normalize timestamps, canonical names, and numeric fields
    df["ts"] = pd.to_datetime(df["ts"], format="mixed", errors="coerce")
    df["unit"] = df["unit"].fillna("").astype(str).str.strip().str.lower().map(
        lambda s: unit_map.get(s, s.title() if s else "Unknown Unit")
    )
    df["zone"] = df["zone"].fillna("").astype(str).str.strip().str.lower().map(ZONE_MAP).fillna("Eagle Beach")
    df["cleaner"] = df["cleaner"].fillna("").astype(str).str.strip().str.lower().map(CLEANER_MAP).fillna("Unassigned")

    # Scrub typo outliers (> 240 min or < 20 min) BEFORE computing batch median
    df["turnover_min"] = df["turnover_min"].map(_parse_num)
    outlier_mask = (df["turnover_min"] > MAX_PLAUSIBLE_TURNOVER_MIN) | (df["turnover_min"] < MIN_PLAUSIBLE_TURNOVER_MIN)
    df.loc[outlier_mask, "turnover_min"] = None
    med_turn = df["turnover_min"].median()
    df["turnover_min"] = df["turnover_min"].fillna(med_turn if pd.notna(med_turn) else 85.0)

    df["nightly_rate"] = df["nightly_rate"].map(_parse_num)
    med_rate = df["nightly_rate"].median()
    df["nightly_rate"] = df["nightly_rate"].fillna(med_rate if pd.notna(med_rate) else 150.0)

    df["guest_note"] = df["guest_note"].fillna("").astype(str).str.strip()
    df = df.dropna(subset=["ts"]).drop_duplicates(subset=["ts", "unit", "cleaner", "turnover_min", "guest_note"])

    # System 2 (Haiku expert): batch-classify all free-text Aruba guest notes
    notes = df["guest_note"].tolist()
    reply = ask(
        "clean",
        run_id,
        "For each Aruba vacation rental guest note, return a JSON list of objects "
        '{"sentiment": "positive"|"neutral"|"negative", '
        '"topic": "cleanliness"|"pool_bbq"|"ac_maintenance"|"checkin_delay"|"praise"|"other"}. '
        "Return ONLY valid JSON.\n" + json.dumps(notes),
    )
    try:
        tags = json.loads(reply)
        if not isinstance(tags, list) or len(tags) != len(notes):
            raise ValueError("tag length mismatch")
    except (json.JSONDecodeError, ValueError):
        tags = [_fallback_tag(n) for n in notes]

    df["sentiment"] = [t.get("sentiment", "neutral") for t in tags]
    df["topic"] = [t.get("topic", "other") for t in tags]

    raw.update({"_cleaned": True}, Q._cleaned == False)
    db.close()

    df["source_file"] = df["_file"]
    df["run_id"] = run_id
    cols = [
        "ts", "unit", "zone", "cleaner", "turnover_min", "nightly_rate",
        "guest_note", "sentiment", "topic", "source_file", "run_id",
    ]
    return df[cols]
