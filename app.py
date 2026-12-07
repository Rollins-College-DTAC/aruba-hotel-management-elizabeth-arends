"""Web server (and Streamlit Cloud entry point) for the rental manager.

Local (standard library only):  python3 app.py            -> http://localhost:8000
Streamlit Cloud / local:        streamlit run app.py
"""
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import core
import demo
import listings
import sync

STATIC_DIR = Path(__file__).with_name("static")
INDEX = STATIC_DIR / "index.html"
SYNC_MINUTES = int(os.environ.get("SYNC_MINUTES", 60))  # 0 turns automatic sync off
SYNC_LOCK = threading.Lock()
INIT_LOCK = threading.Lock()


def ensure_db():
    """Create and seed the SQLite database on first run (thread-safe)."""
    with INIT_LOCK:
        if not core.DB_PATH.exists():
            import seed
            seed.seed()
            print("No database found, so I created one with sample data (python3 seed.py --empty for a blank one).")


def auto_sync():
    """Pull every feed on a timer so new bookings get cleaners without anyone clicking."""
    while True:
        time.sleep(SYNC_MINUTES * 60)
        with SYNC_LOCK:
            con = core.connect()
            try:
                sync.sync_all(con, fetch=demo.local_fetch(con))
            except Exception as e:  # keep the timer alive no matter what
                print("Auto-sync failed:", e)
            finally:
                con.close()


def dispatch_api(method, full_path, body=None):
    """Handle an /api/... request and return (status_code, payload_dict)."""
    url = urlparse(full_path)
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    path = url.path
    b = body if isinstance(body, dict) else {}

    con = core.connect()
    try:
        if method == "GET" and path == "/api/setup":
            data = core.setup(con)
            meta = listings.csv_metadata()
            for u in data["units"]:
                m = meta.get(u.get("airbnb_id") or "")
                if m:
                    u.update(m)
            data["demo"] = any(demo.is_demo_url(r[0]) for r in con.execute("SELECT url FROM feeds"))
            return 200, data
        if method == "GET" and path == "/api/pulse":
            day = q.get("day") or time.strftime("%Y-%m-%d")
            core.parse_date(day)
            in_house = con.execute(
                "SELECT COUNT(DISTINCT unit_id) FROM bookings WHERE check_in <= ? AND check_out > ?",
                (day, day)).fetchone()[0]
            check_ins = con.execute(
                "SELECT COUNT(*) FROM bookings WHERE check_in = ?", (day,)).fetchone()[0]
            check_outs = con.execute(
                "SELECT COUNT(*) FROM bookings WHERE check_out = ?", (day,)).fetchone()[0]
            tasks_today = con.execute(
                "SELECT unit_id, kind, cleaner_id, done FROM tasks WHERE day = ?", (day,)).fetchall()
            by_unit = {}
            for t in tasks_today:
                u = by_unit.setdefault(t["unit_id"], {"kinds": set(), "cleaner_id": t["cleaner_id"], "done": True})
                u["kinds"].add(t["kind"])
                if not t["done"]:
                    u["done"] = False
            turnovers = sum(1 for u in by_unit.values() if {"move_in", "move_out"} <= u["kinds"])
            jobs_total = len(by_unit)
            jobs_done = sum(1 for u in by_unit.values() if u["done"])
            cleaner_loads = {}
            for u in by_unit.values():
                cid = u["cleaner_id"]
                if cid is not None:
                    cleaner_loads[str(cid)] = cleaner_loads.get(str(cid), 0) + 1
            feeds = con.execute("SELECT last_sync, status FROM feeds").fetchall()
            last_sync = max((r["last_sync"] for r in feeds if r["last_sync"]), default=None)
            feed_problems = sum(1 for r in feeds if r["status"] and "|" in r["status"])
            return 200, {
                "day": day, "in_house": in_house, "check_ins": check_ins, "check_outs": check_outs,
                "turnovers": turnovers, "jobs_total": jobs_total, "jobs_done": jobs_done,
                "cleaner_loads": cleaner_loads, "feeds_connected": len(feeds),
                "feed_problems": feed_problems, "last_sync": last_sync,
            }
        # ---- fake Airbnb (demo only) ----
        if method == "POST" and path == "/api/demo/start":
            with SYNC_LOCK:
                results = demo.start(con)
            return 200, {"feeds": len(results), "added": sum(r["added"] for r in results)}
        if method == "POST" and path == "/api/demo/activity":
            return 200, {"events": demo.simulate_activity(con)}
        if method == "POST" and path == "/api/demo/stop":
            return 200, {"removed": demo.stop(con)}
        if method == "GET" and path == "/api/bookings":
            return 200, {"bookings": core.list_bookings(con, q["from"], q["to"])}
        if method == "POST" and path == "/api/bookings":
            bid = core.add_booking(con, int(b["unit_id"]), b.get("guest"), b.get("check_in"),
                                   b.get("check_out"), b.get("total"), b.get("source"))
            tasks = [dict(r) for r in con.execute(
                "SELECT t.kind, t.day, c.name AS cleaner FROM tasks t LEFT JOIN cleaners c ON c.id = t.cleaner_id "
                "WHERE t.booking_id = ? ORDER BY t.day", (bid,))]
            return 201, {"id": bid, "tasks": tasks}
        if m := re.fullmatch(r"/api/bookings/(\d+)", path):
            if method == "DELETE":
                core.delete_booking(con, int(m[1]))
                return 200, {"ok": True}
            if method == "PATCH":
                core.edit_booking(con, int(m[1]), b.get("guest"), b.get("total"))
                return 200, {"ok": True}
        if method == "GET" and path == "/api/feeds":
            return 200, {"feeds": sync.list_feeds(con), "auto_minutes": SYNC_MINUTES}
        if method == "POST" and path == "/api/feeds":
            fid = sync.add_feed(con, int(b["unit_id"]), b.get("url"), b.get("source") or None)
            return 201, sync.sync_feed(con, fid, fetch=demo.local_fetch(con))
        if (m := re.fullmatch(r"/api/feeds/(\d+)", path)) and method == "DELETE":
            sync.remove_feed(con, int(m[1]))
            return 200, {"ok": True}
        if method == "POST" and path == "/api/sync":
            with SYNC_LOCK:
                return 200, {"results": sync.sync_all(con, fetch=demo.local_fetch(con))}
        if method == "GET" and path == "/api/tasks":
            return 200, {"tasks": core.list_tasks(con, q["from"], q["to"])}
        if (m := re.fullmatch(r"/api/tasks/(\d+)", path)) and method == "PATCH":
            core.update_task(con, int(m[1]), b.get("cleaner_id"), b.get("done"))
            return 200, {"ok": True}
        if (m := re.fullmatch(r"/api/units/(\d+)", path)) and method == "PATCH":
            listings.update_unit(con, int(m[1]), b.get("name"), b.get("building"), b.get("base_rate"))
            return 200, {"ok": True}
        if (m := re.fullmatch(r"/api/cleaners/(\d+)", path)) and method == "PATCH":
            core.rename_cleaner(con, int(m[1]), b.get("name"))
            return 200, {"ok": True}
        if method == "GET" and path == "/api/gaps":
            return 200, {"gaps": core.find_gaps(con)}
        if method == "GET" and path == "/api/revenue":
            return 200, core.revenue_report(con, q["month"])
        return 404, {"error": "Not found"}
    except core.BookingError as e:
        return 400, {"error": str(e)}
    except (KeyError, ValueError, TypeError, json.JSONDecodeError) as e:
        return 400, {"error": f"Bad request: {e}"}
    finally:
        con.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quieter console
        if not self.path.startswith("/api/"):
            return
        super().log_message(fmt, *args)

    def _send(self, status, body, content_type="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length) or b"{}") if length else {}

    def _handle(self, method):
        path = urlparse(self.path).path
        if method == "GET" and path == "/":
            return self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
        if method == "GET" and (m := re.fullmatch(re.escape(demo.DEMO_PATH) + r"(\d+)\.ics", path)):
            con = core.connect()
            try:
                return self._send(200, demo.ics_for(con, m[1]).encode(), "text/calendar; charset=utf-8")
            finally:
                con.close()
        try:
            body = self._body() if method in ("POST", "PATCH", "PUT") else None
        except json.JSONDecodeError as e:
            return self._send(400, {"error": f"Bad request: {e}"})
        status, payload = dispatch_api(method, self.path, body)
        return self._send(status, payload)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PATCH(self):
        self._handle("PATCH")

    def do_DELETE(self):
        self._handle("DELETE")


def _running_in_streamlit():
    try:
        from streamlit import runtime
        return runtime.exists()
    except Exception:
        return False


def run_streamlit():
    """Render the full HTML/JS Rental Manager inside Streamlit via a bidirectional component."""
    import streamlit as st
    import streamlit.components.v1 as components

    ensure_db()
    st.set_page_config(
        page_title="Aruba Stays · Rental Manager",
        page_icon="🌴",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(
        """<style>
        #MainMenu, header[data-testid="stHeader"], footer,
        div[data-testid="stToolbar"], div[data-testid="stDecoration"],
        div[data-testid="stStatusWidget"] { display: none !important; }
        html, body, .stApp, .stMain, section[data-testid="stMain"],
        .block-container, div[data-testid="stMainBlockContainer"] {
            height: 100vh !important;
            height: 100dvh !important;
            padding: 0 !important;
            margin: 0 !important;
            max-width: 100% !important;
            overflow: hidden !important;
            background: #f8f6f1 !important;
        }
        div[data-testid="stVerticalBlock"] { gap: 0 !important; }
        div[data-testid="stElementContainer"]:has(style) { display: none !important; }
        div[data-testid="stCustomComponentV1"],
        div[data-testid="stElementContainer"]:has(iframe) {
            height: 100vh !important;
            height: 100dvh !important;
            margin: 0 !important;
            padding: 0 !important;
        }
        iframe[title*="aruba_stays"],
        div[data-testid="stCustomComponentV1"] iframe {
            display: block !important;
            width: 100% !important;
            height: 100vh !important;
            height: 100dvh !important;
            border: 0 !important;
        }
        </style>""",
        unsafe_allow_html=True,
    )

    @st.cache_resource
    def _get_component():
        return components.declare_component("aruba_stays", path=str(STATIC_DIR.resolve()))

    def _handle_req(req):
        if isinstance(req, dict) and req.get("id") and req["id"] != st.session_state.get("_last_req_id"):
            status, data = dispatch_api(req.get("method", "GET"), req.get("path", ""), req.get("body"))
            st.session_state["_last_req_id"] = req["id"]
            st.session_state["_api_res"] = {"id": req["id"], "status": status, "data": data}
            return True
        return False

    # Fast path: handle any incoming API call before rendering the component (single round-trip)
    _handle_req(st.session_state.get("aruba_app"))

    aruba_component = _get_component()
    ret = aruba_component(res=st.session_state.get("_api_res"), key="aruba_app", default=None)

    # Fallback if a Streamlit version populates return value only after calling the component
    if _handle_req(ret):
        st.rerun()


def run_http():
    ensure_db()
    port = int(os.environ.get("PORT", 8000))
    print(f"Rental manager running at http://localhost:{port}")
    if SYNC_MINUTES > 0:
        threading.Thread(target=auto_sync, daemon=True).start()
        print(f"Calendar feeds sync every {SYNC_MINUTES} minutes (SYNC_MINUTES=0 turns this off)")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    if _running_in_streamlit():
        run_streamlit()
    else:
        run_http()
