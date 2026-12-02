import argparse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import runpy
import threading
import time

ROOT = Path(__file__).resolve().parent
desktop = runpy.run_path(str(ROOT / "Flight Companion.pyw"))
PAGE = (ROOT / "Flight Dashboard.html").read_bytes()
FIELDS = desktop["FIELDS"] + desktop["RADIOS"]
snapshot = b"{}"

def elapsed_tx(now, started):
    return (now - started) % 8 < 3

def collect(stop, demo):
    global snapshot
    client = None
    error = False
    if not demo:
        try:
            client = desktop["SimConnect"](desktop["RADIOS"], traffic=True)
        except (OSError, AttributeError):
            error = True
    track = deque(maxlen=600)
    started = time.monotonic()
    retry = 0
    try:
        while not stop.is_set():
            now = time.monotonic()
            values = {}
            traffic = []
            status = "SimConnect unavailable" if error else "Waiting for Flight Simulator"
            if demo:
                status = "Demo telemetry"
                values = desktop["demo_values"](now - started)
                values.update(enumerate((119.15, 121.7, 122.8, 124.85, 110.3, 113.6, 109.5, 114.7, 0x1200, int(elapsed_tx(now, started))), 18))
                traffic = [{"id": 1, "lat": 40.70, "lon": -89.60, "altitude": 4200,
                            "heading": 95, "speed": 140, "label": "DEMO01", "type": "C172"}]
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
                else:
                    track.clear()
            if 0 in values and 1 in values:
                point = (values[0], values[1])
                if not track or track[-1] != point:
                    track.append(point)
            snapshot = json.dumps({"status": status, "values": values, "track": list(track),
                                   "fields": FIELDS, "traffic": traffic}, allow_nan=False).encode()
            stop.wait(1)
    finally:
        if client:
            client.disconnect()

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            body, mime = PAGE, "text/html; charset=utf-8"
        elif path == "/api/telemetry":
            body, mime = snapshot, "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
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

