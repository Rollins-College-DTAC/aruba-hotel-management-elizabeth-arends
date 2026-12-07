"""Generate authentic Airbnb iCal (.ics) feed snapshots for the 44 Aruba Eagle Beach listings.

Uses Airbnb's exact RFC 5545 export format (PRODID:-//Airbnb Inc//Hosting Calendar 1.0//EN),
including folded DESCRIPTION lines, confirmation codes (HM...), phone last-4 digits, and
mixed Reserved stays + "Airbnb (Not available)" owner blocks.
"""
import csv
import datetime as dt
import random
import string

from .config import INCOMING, LISTINGS_CSV


def _load_listings():
    rows = []
    if LISTINGS_CSV.exists():
        with LISTINGS_CSV.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                lid = (r.get("listing_id") or "").strip()
                name = (r.get("name") or "").strip()
                if lid and name:
                    rows.append({
                        "listing_id": lid,
                        "name": name,
                        "title": (r.get("title") or name).strip(),
                        "type": (r.get("type") or "Studio").strip(),
                        "base_rate": float(r.get("base_rate") or 140),
                    })
    return rows or [{
        "listing_id": "31311548", "name": "Modern King Studio",
        "title": "Modern studio with King Bed near the Beach",
        "type": "Studio", "base_rate": 140.0,
    }]


def _fold(line):
    out = []
    while len(line) > 75:
        out.append(line[:75])
        line = " " + line[75:]
    out.append(line)
    return "\r\n".join(out)


def _code():
    return "HM" + "".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(8))


def _uid(lid):
    tok = "".join(random.choice("0123456789abcdef") for _ in range(16))
    return f"{lid}-{tok}@airbnb.com"


def generate(n=None, spike=None, ts_override=None):
    """Write a snapshot Airbnb iCal (.ics) feed batch into data/incoming/ and return its path."""
    listings = _load_listings()
    gap_surge = (random.random() < 0.18) if spike is None else spike
    now = ts_override or dt.datetime.now(dt.timezone.utc)
    today = now.date()

    # Normal sync: 15-19 stays with typical 1-3n gaps on ~30% of listings
    # Gap-surge sync (cancellations/staggered stays): 18-22 stays leaving 1-3n gaps on ~80% of listings
    n_events = n or (random.randint(19, 23) if gap_surge else random.randint(15, 19))
    chosen = random.sample(listings, min(n_events, len(listings)))

    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    path = INCOMING / f"airbnb_ical_{now:%Y%m%d_%H%M%S}_{random.randint(100,999)}.ics"

    lines = [
        "BEGIN:VCALENDAR",
        "PRODID:-//Airbnb Inc//Hosting Calendar 1.0//EN",
        "CALSCALE:GREGORIAN",
        "VERSION:2.0",
        "X-WR-CALNAME:Aruba Stays Eagle Beach Portfolio",
    ]

    for u in chosen:
        # ~10% of events in Airbnb iCal exports are owner blocks ("Airbnb (Not available)")
        is_block = (not gap_surge) and (random.random() < 0.10)
        offset = random.randint(1, 14)
        ci = today + dt.timedelta(days=offset)
        nights = random.choice([2, 3, 3, 4, 5, 6, 7])
        co = ci + dt.timedelta(days=nights)

        # Adjacent empty nights before next reservation: 1-3n gaps need discounted pricing
        if is_block:
            gap_nights = 0
        elif gap_surge:
            gap_nights = random.choice([1, 2, 2, 3, 3, 0])
        else:
            gap_nights = random.choice([0, 0, 0, 0, 1, 2, 3])

        lines += [
            "BEGIN:VEVENT",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{ci:%Y%m%d}",
            f"DTEND;VALUE=DATE:{co:%Y%m%d}",
            f"UID:{_uid(u['listing_id'])}",
            f"X-AIRBNB-LISTING-ID:{u['listing_id']}",
            f"X-AIRBNB-UNIT:{u['name']}",
            f"X-AIRBNB-GAP-NIGHTS:{gap_nights}",
        ]
        if is_block:
            lines.append("SUMMARY:Airbnb (Not available)")
        else:
            code = _code()
            phone4 = f"{random.randint(0, 9999):04d}"
            lines.append("SUMMARY:Reserved")
            lines.append(_fold(
                f"DESCRIPTION:Reservation URL: https://www.airbnb.com/hosting/reservations/details/{code}"
                f"\\nPhone Number (Last 4 Digits): {phone4}"
            ))
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return path
