"""Generate messy Aruba Eagle Beach turnover & guest check-in CSVs each cycle."""
import csv
import datetime as dt
import random

from .config import INCOMING, LISTINGS_CSV

DATE_FMTS = ["%Y-%m-%d %H:%M", "%m/%d/%Y %I:%M %p", "%Y-%m-%dT%H:%M:%S"]

CLEANER_VARIANTS = ["Jose", "jose", "JOSE", "Miguel", "miguel", "MIGUEL", " Jose "]

ZONE_VARIANTS = {
    "Eagle Beach": ["Eagle Beach", "eagle beach", "Eagle Bch", "EAGLE BEACH"],
    "Superfood": ["Superfood", "superfood plaza", "Superfood Walk", "SUPERFOOD"],
    "Plunge Garden": ["Plunge Garden", "plunge pool", "Plunge BBQ", "PLUNGE GARDEN"],
}

NORMAL_NOTES = [
    "Plunge pool spotless, walked to Eagle Beach in 4 minutes!",
    "Super clean studio and cold AC right at 3pm check-in",
    "Loved the BBQ and hammock garden — five stars",
    "Easy self check-in near Superfood, stocked kitchen",
    "Fresh towels and spotless king bed, bon bini vibes",
    "Pool view balcony was great, quick check-in",
    "",
    "",
]

SPIKE_NOTES = [
    "Check-in delayed 45 min at 3pm, tile floor still wet",
    "Sand left on patio chairs and plunge pool needed skimming",
    "AC dripping in bedroom and trash bag not emptied before arrival",
    "Waited outside in Aruba heat until 3:50pm for cleaner to finish",
    "BBQ grill had grease from previous guest, kitchen counter sticky",
    "Room not ready on time, missing beach towels",
    "Slow turnover between guests, luggage left by door",
]


def _load_aruba_units():
    """Read real unit names, rates, and zones from airbnb_listings.csv."""
    units = []
    if LISTINGS_CSV.exists():
        with LISTINGS_CSV.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                name = (r.get("name") or "").strip()
                title = (r.get("title") or "").lower()
                if not name:
                    continue
                if "superfood" in name.lower() or "superfood" in title:
                    zone = "Superfood"
                elif "plunge" in name.lower() or "bbq" in name.lower() or "hammock" in title:
                    zone = "Plunge Garden"
                else:
                    zone = "Eagle Beach"
                rate = float(r.get("base_rate") or 140)
                units.append((name, zone, rate))
    return units or [
        ("Plunge BBQ Studio", "Plunge Garden", 140.0),
        ("Beach Condo A", "Eagle Beach", 170.0),
        ("Superfood Modern 1BR", "Superfood", 170.0),
        ("Paradise Villa", "Eagle Beach", 350.0),
    ]


def _messy_unit(name):
    return random.choice([name, name.lower(), name.upper(), f"  {name} "])


def _messy_duration(val):
    if random.random() < 0.06:
        # Intentional data-entry typo outlier (must be scrubbed before averaging!)
        return str(random.choice([420, 510, 600]))
    if random.random() < 0.08:
        return ""
    return random.choice([f"{val:.1f}", f"{val:.0f} min", f"{val:.0f}m"])


def _messy_rate(rate):
    jitter = rate * random.uniform(0.92, 1.15)
    return random.choice([f"${jitter:.0f}", f"{jitter:.0f} USD", f"{jitter:.0f}", ""])


def generate(n=None, spike=None, ts_override=None):
    """Write a messy Aruba turnover batch CSV into data/incoming/ and return its path."""
    units = _load_aruba_units()
    n = n or random.randint(10, 18)
    spike = (random.random() < 0.18) if spike is None else spike
    now = ts_override or dt.datetime.now()
    path = INCOMING / f"turnovers_{now:%Y%m%d_%H%M%S}_{random.randint(100,999)}.csv"

    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ts", "unit", "zone", "cleaner", "turnover_min", "nightly_rate", "guest_note"])
        for _ in range(n):
            unit_name, zone, base_rate = random.choice(units)
            # Normal Aruba turnover ~85 min; crunch spike ~142 min (threatening 3pm AST check-in)
            mean_min = 142.0 if spike else 85.0
            sd_min = 14.0 if spike else 11.0
            raw_min = max(40.0, random.gauss(mean_min, sd_min))
            note_pool = SPIKE_NOTES if spike else NORMAL_NOTES
            w.writerow([
                now.strftime(random.choice(DATE_FMTS)),
                _messy_unit(unit_name),
                random.choice(ZONE_VARIANTS[zone]),
                random.choice(CLEANER_VARIANTS),
                _messy_duration(raw_min),
                _messy_rate(base_rate),
                random.choice(note_pool),
            ])
    return path
