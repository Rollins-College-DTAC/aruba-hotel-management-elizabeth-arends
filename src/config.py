"""Configuration and paths for the Aruba Turnover & Gap Pulse ETL pipeline."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
INCOMING = ROOT / "data" / "incoming"
PROCESSED = ROOT / "data" / "processed"
TINYDB_PATH = ROOT / "db" / "raw_tinydb.json"
SQLITE_PATH = ROOT / "db" / "clean.sqlite"
LISTINGS_CSV = ROOT / "airbnb_listings.csv"

# Anomaly threshold on batch mean turnover duration (z-score)
Z_THRESHOLD = float(os.getenv("Z_THRESHOLD", "2.0"))
# Confidence threshold required for Jev (System 1) to act autonomously
JEV_ACT_CONFIDENCE = float(os.getenv("JEV_ACT_CONFIDENCE", "0.90"))
# Aruba turnover bounds: normal 60-160 min (11am checkout -> 3pm checkin = 240 min max)
MAX_PLAUSIBLE_TURNOVER_MIN = 240.0
MIN_PLAUSIBLE_TURNOVER_MIN = 20.0

# Keep repository lean when GitHub Actions commits every 5 minutes
MAX_ROWS = 2000
MAX_PROCESSED_FILES = 50

for p in (INCOMING, PROCESSED, SQLITE_PATH.parent):
    p.mkdir(parents=True, exist_ok=True)
