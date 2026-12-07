"""Normalize Airbnb iCal events from TinyDB and solve the 3 Aruba host problems:

1. Cleaner assignment: balance Jose vs. Miguel by daily job load across the 44 units.
2. 1-3 night gap pricing: apply -25% (1n) / -20% (2n) / -15% (3n) off unit base_rate.
3. Revenue figures: estimate stay revenue (base_rate × nights) since Airbnb iCal omits prices.

Also uses Claude Haiku (System 2) to classify each Airbnb listing title into an amenity focus.
"""
import csv
import json
import re
from collections import defaultdict
import pandas as pd
from tinydb import Query, TinyDB

from .config import LISTINGS_CSV, TINYDB_PATH
from .moe_router import ask

CODE_RE = re.compile(r"/details/([A-Z0-9]{6,})")
GAP_DISCOUNT = {1: 0.25, 2: 0.20, 3: 0.15}
CLEANERS = ["Jose", "Miguel"]


def _listing_catalog():
    cat = {}
    if LISTINGS_CSV.exists():
        with LISTINGS_CSV.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                lid = (r.get("listing_id") or "").strip()
                name = (r.get("name") or "").strip()
                title = (r.get("title") or name).strip()
                utype = (r.get("type") or "Studio").strip()
                rate = float(r.get("base_rate") or 140)
                if not lid:
                    continue
                low = f"{name} {title}".lower()
                if "superfood" in low:
                    zone = "Superfood"
                elif "plunge" in low or "bbq" in low or "hammock" in low:
                    zone = "Plunge Garden"
                else:
                    zone = "Eagle Beach"
                cat[lid] = {"unit": name, "title": title, "unit_type": utype, "base_rate": rate, "zone": zone}
    return cat


def _fallback_amenity(title):
    low = (title or "").lower()
    if "plunge" in low:
        return "Plunge Pool"
    if "bbq" in low or "grill" in low or "hammock" in low:
        return "BBQ & Hammock"
    if "villa" in low:
        return "Private Villa"
    if "superfood" in low:
        return "Superfood Walk"
    if "pool" in low:
        return "Pool View"
    return "Eagle Beach Walk"


def _assign_cleaner(day, daily_loads, total_loads):
    """Pick Jose or Miguel: fewest jobs on `day`, then fewest total jobs in this batch."""
    best = min(CLEANERS, key=lambda c: (daily_loads[(day, c)], total_loads[c], c))
    daily_loads[(day, best)] += 1
    total_loads[best] += 1
    return best


def transform(run_id):
    db = TinyDB(TINYDB_PATH)
    raw = db.table("raw")
    Q = Query()
    events = raw.search(Q._cleaned == False)
    if not events:
        db.close()
        return pd.DataFrame()

    catalog = _listing_catalog()
    daily_loads = defaultdict(int)
    total_loads = defaultdict(int)
    parsed = []

    for ev in events:
        summary = (ev.get("SUMMARY") or "").strip()
        if "not available" in summary.lower():
            continue  # Skip Airbnb owner blocks

        lid = (ev.get("X-AIRBNB-LISTING-ID") or "").strip()
        meta = catalog.get(lid, {})
        unit = meta.get("unit") or (ev.get("X-AIRBNB-UNIT") or "Unknown Unit").strip()
        title = meta.get("title") or unit
        unit_type = meta.get("unit_type") or "Studio"
        zone = meta.get("zone") or "Eagle Beach"
        base_rate = float(meta.get("base_rate") or 140.0)

        desc = ev.get("DESCRIPTION") or ""
        m = CODE_RE.search(desc)
        code = m.group(1) if m else "AIRBNB"

        gap_n = int(ev.get("X-AIRBNB-GAP-NIGHTS") or 0)
        discount = GAP_DISCOUNT.get(gap_n, 0.0)
        suggested_rate = round(base_rate * (1.0 - discount)) if gap_n in GAP_DISCOUNT else 0.0
        gap_value = round(suggested_rate * gap_n, 2) if gap_n in GAP_DISCOUNT else 0.0

        ci_raw = (ev.get("DTSTART") or "").strip()
        cleaner = _assign_cleaner(ci_raw, daily_loads, total_loads)

        parsed.append({
            "ts": ev.get("DTSTAMP"),
            "uid": ev.get("UID"),
            "listing_id": lid,
            "unit": unit,
            "unit_type": unit_type,
            "zone": zone,
            "cleaner": cleaner,
            "reservation_code": code,
            "check_in": ci_raw,
            "check_out": (ev.get("DTEND") or "").strip(),
            "base_rate": base_rate,
            "gap_nights": gap_n if gap_n in GAP_DISCOUNT else 0,
            "gap_discount": discount,
            "gap_suggested_rate": suggested_rate,
            "gap_value_usd": gap_value,
            "listing_title": title,
            "source_file": ev.get("_file"),
            "run_id": run_id,
        })

    raw.update({"_cleaned": True}, Q._cleaned == False)
    db.close()

    if not parsed:
        return pd.DataFrame()

    df = pd.DataFrame(parsed)
    df["ts"] = pd.to_datetime(df["ts"], format="mixed", errors="coerce")
    df["check_in_dt"] = pd.to_datetime(df["check_in"], format="%Y%m%d", errors="coerce")
    df["check_out_dt"] = pd.to_datetime(df["check_out"], format="%Y%m%d", errors="coerce")
    df = df.dropna(subset=["ts", "check_in_dt", "check_out_dt"]).drop_duplicates(subset=["uid"])

    df["nights"] = (df["check_out_dt"] - df["check_in_dt"]).dt.days.clip(lower=1)
    df["check_in"] = df["check_in_dt"].dt.strftime("%Y-%m-%d")
    df["check_out"] = df["check_out_dt"].dt.strftime("%Y-%m-%d")
    df["est_revenue"] = (df["nights"] * df["base_rate"]).fillna(0.0).round(2)

    # System 2 (Claude Haiku): classify each Airbnb listing title into an Aruba amenity focus
    titles = df["listing_title"].tolist()
    reply = ask(
        "clean",
        run_id,
        "For each Airbnb listing title in Aruba, classify its primary selling amenity into ONE of: "
        '["Plunge Pool", "BBQ & Hammock", "Superfood Walk", "Pool View", "Private Villa", "Eagle Beach Walk"]. '
        "Return ONLY a JSON list of strings.\n" + json.dumps(titles),
    )
    try:
        cleaned_reply = reply.strip()
        if cleaned_reply.startswith("```"):
            cleaned_reply = cleaned_reply.strip("`").lstrip("json").strip()
        tags = json.loads(cleaned_reply)
        if not isinstance(tags, list) or len(tags) != len(titles):
            raise ValueError("length mismatch")
    except (json.JSONDecodeError, ValueError):
        tags = [_fallback_amenity(t) for t in titles]

    df["amenity_focus"] = [str(x).strip() for x in tags]

    cols = [
        "ts", "listing_id", "unit", "unit_type", "zone", "cleaner", "reservation_code",
        "check_in", "check_out", "nights", "base_rate", "est_revenue",
        "gap_nights", "gap_discount", "gap_suggested_rate", "gap_value_usd",
        "amenity_focus", "listing_title", "source_file", "run_id",
    ]
    return df[cols]
