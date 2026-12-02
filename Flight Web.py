import argparse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from collections import OrderedDict
import re
from urllib.parse import parse_qs, urlsplit
from pathlib import Path
import runpy
import threading
import time

ROOT = Path(__file__).resolve().parent
desktop = runpy.run_path(str(ROOT / "Flight Companion.pyw"))
PAGE = (ROOT / "Flight Dashboard.html").read_bytes()
WEB_FIELDS = desktop["RADIOS"] + desktop["NAV_WEATHER"] + desktop["PFD_FIELDS"] + desktop["ROUTE_FIELDS"]
FIELDS = desktop["FIELDS"] + WEB_FIELDS
snapshot = b"{}"
last_view = 0.0
brief_lock = threading.Lock()
brief_cache = OrderedDict()
brief_pending = None
demo_mode = False

def demo_brief(ident):
    return {"airport":ident,"name":"Demo airport","runways":[
        {"heading":45,"length":8000,"width":150,"surface":1,"first":4,"firstSide":0,"second":22,"secondSide":0}],
        "frequencies":[{"type":6,"hz":119100000,"name":"Tower"}]}

def service_airport_brief(client, now):
    global brief_pending
    with brief_lock:
        if brief_pending is None:
            return
        ident, started = brief_pending
        started_request = client.airport_request if client else None
        if started_request and started_request["finished"]:
            result = {key:started_request[key] for key in ("airport","name","runways","frequencies")}
            result["status"] = "ready" if started_request.get("reported") else "unavailable"
            brief_cache[ident] = (now, result)
            client.airport_request = None
            brief_pending = None
        elif now - started > 10 or client is None:
            brief_cache[ident] = (now, {"status":"unavailable","airport":ident})
            if client:
                client.airport_request = None
            brief_pending = None
        elif client.handle and started_request is None:
            if not client.begin_airport_brief(ident):
                brief_cache[ident] = (now, {"status":"unavailable","airport":ident})
                brief_pending = None
        if len(brief_cache) > 24:
            brief_cache.popitem(last=False)

def airport_response(ident):
    global brief_pending
    if not re.fullmatch(r"[A-Z0-9]{2,6}", ident):
        return 400, {"status":"invalid"}
    if demo_mode:
        return 200, {"status":"ready", **demo_brief(ident)}
    with brief_lock:
        hit = brief_cache.get(ident)
        if hit and time.monotonic() - hit[0] < (1800 if hit[1]["status"] == "ready" else 15):
            return 200, hit[1]
        if brief_pending is None:
            brief_pending = (ident, time.monotonic())
        return 202, {"status":"loading","airport":ident}

def elapsed_tx(now, started):
    return (now - started) % 8 < 3

def collect(stop, demo):
    global snapshot
    client = None
    error = False
    if not demo:
        try:
            client = desktop["SimConnect"](WEB_FIELDS, traffic=True, navigation=True)
        except (OSError, AttributeError):
            error = True
    track = deque(maxlen=600)
    started = time.monotonic()
    retry = 0
    try:
        while not stop.is_set():
            now = time.monotonic()
            values = {}
            traffic, facilities, waypoint, previous_waypoint = [], [], "", ""
            status = "SimConnect unavailable" if error else "Waiting for Flight Simulator"
            if demo:
                status = "Demo telemetry"
                values = desktop["demo_values"](now - started)
                values.update(enumerate((1,40.82,-89.51,11.8,375,51,-0.12,250,14,18,1014,19312,2),28))
                values.update(enumerate((-5,12,2810,88,29.92,121,3500,95),41))
                values.update(enumerate((1,40.664,-89.693,51,0,0),49))
                previous_waypoint, waypoint = "KPIA", "DEMO1"
                facilities = [
                    {"id":"KPIA","kind":"Airport","lat":40.664,"lon":-89.693,"altitude":661,"range":2.5},
                    {"id":"PIA","kind":"VOR","lat":40.68,"lon":-89.79,"altitude":679,"range":6.0,"frequency":115200000},
                    {"id":"DEMO","kind":"NDB","lat":40.77,"lon":-89.73,"altitude":680,"range":8.0,"frequency":350000},
                ]
                values.update(enumerate((119.15, 121.7, 122.8, 124.85, 110.3, 113.6, 109.5, 114.7, 0x1200, int(elapsed_tx(now, started))), 18))
                traffic = [{"id": 1, "lat": 40.70, "lon": -89.60, "altitude": 4200,
                            "heading": 95, "speed": 140, "label": "DEMO01", "type": "C172"}]
            elif client and now - last_view > 15:
                if client.handle:
                    client.disconnect()
                track.clear()
                status = "Waiting for a dashboard viewer"
            elif client:
                if not client.handle and now >= retry:
                    client.connect()
                    retry = now + 2
                if client.handle:
                    client.poll()
                    status = "Connected · load or resume a flight"
                    if client.last_data and now - client.last_data < 5:
                        status, values = "Live telemetry", client.values
                        traffic = client.nearby(now)
                        facilities = client.nearby_facilities()
                        waypoint = client.waypoint_name
                        previous_waypoint = client.previous_waypoint_name
                else:
                    track.clear()
            if 0 in values and 1 in values:
                point = (values[0], values[1])
                if not track or track[-1] != point:
                    track.append(point)
            if not demo:
                service_airport_brief(client, now)
            snapshot = json.dumps({"status": status, "values": values, "track": list(track),
                                   "fields": FIELDS, "traffic": traffic, "facilities": facilities, "waypoint": waypoint, "previousWaypoint": previous_waypoint}, allow_nan=False).encode()
            stop.wait(1)
    finally:
        if client:
            client.disconnect()

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        global last_view
        path = self.path.split("?", 1)[0]
        status_code = 200
        if path == "/":
            body, mime = PAGE, "text/html; charset=utf-8"
        elif path == "/api/telemetry":
            if self.path != "/api/telemetry?ui=5":
                self.send_error(409, "Reload the dashboard to resume telemetry")
                return
            last_view = time.monotonic()
            body, mime = snapshot, "application/json"
        elif path == "/api/airport":
            last_view = time.monotonic()
            ident = parse_qs(urlsplit(self.path).query).get("icao", [""])[0].upper()
            status_code, data = airport_response(ident)
            body, mime = json.dumps(data).encode(), "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(status_code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    demo_mode = args.demo
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        stop = threading.Event()
        worker = threading.Thread(target=collect, args=(stop, args.demo), daemon=True)
        worker.start()
        print(f"Flight Dashboard at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            worker.join(timeout=3)

