"""Extract raw incoming Aruba turnover CSVs into TinyDB (uncleaned) and log filenames."""
import csv
import shutil
from tinydb import TinyDB

from .config import INCOMING, MAX_PROCESSED_FILES, PROCESSED, TINYDB_PATH


def extract(run_id):
    db = TinyDB(TINYDB_PATH)
    files_t, raw_t = db.table("files"), db.table("raw")
    seen = {r["filename"] for r in files_t.all()}
    new_files = sorted(p for p in INCOMING.glob("*.csv") if p.name not in seen)

    ingested = []
    for p in new_files:
        with p.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))  # messy strings & free text kept as-is in TinyDB
        raw_t.insert_multiple({**r, "_file": p.name, "_run": run_id, "_cleaned": False} for r in rows)
        files_t.insert({"filename": p.name, "rows": len(rows), "run_id": run_id})
        print(f"[extract] {p.name}: {len(rows)} rows → TinyDB")
        shutil.move(str(p), str(PROCESSED / p.name))
        ingested.append(p.name)

    # Prune oldest processed files so periodic GitHub Actions commits stay lean
    old_files = sorted(PROCESSED.glob("*.csv"))[:-MAX_PROCESSED_FILES]
    for old in old_files:
        old.unlink(missing_ok=True)

    db.close()
    return ingested
