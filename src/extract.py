"""Extract raw Airbnb iCal (.ics) feed snapshots into TinyDB and log ingested filenames."""
import shutil
from tinydb import TinyDB

from .config import INCOMING, MAX_PROCESSED_FILES, PROCESSED, TINYDB_PATH


def _parse_raw_ics_events(text):
    """Unfold RFC 5545 lines and return raw VEVENT property dictionaries as-is."""
    unfolded = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith((" ", "\t")) and unfolded:
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)

    events = []
    cur = None
    for line in unfolded:
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT" and cur is not None:
            events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key, val = line.split(":", 1)
            cur[key.split(";", 1)[0].upper()] = val
    return events


def extract(run_id):
    db = TinyDB(TINYDB_PATH)
    files_t, raw_t = db.table("files"), db.table("raw")
    seen = {r["filename"] for r in files_t.all()}
    new_files = sorted(p for p in INCOMING.glob("*.ics") if p.name not in seen)

    ingested = []
    for p in new_files:
        with p.open("r", encoding="utf-8") as f:
            events = _parse_raw_ics_events(f.read())
        raw_t.insert_multiple({**ev, "_file": p.name, "_run": run_id, "_cleaned": False} for ev in events)
        files_t.insert({"filename": p.name, "events": len(events), "run_id": run_id})
        print(f"[extract] {p.name}: {len(events)} Airbnb iCal events → TinyDB")
        shutil.move(str(p), str(PROCESSED / p.name))
        ingested.append(p.name)

    old_files = sorted(PROCESSED.glob("*.ics"))[:-MAX_PROCESSED_FILES]
    for old in old_files:
        old.unlink(missing_ok=True)

    db.close()
    return ingested
