import ctypes as c
import math
import os
from pathlib import Path
import re
import struct
import winreg
import sys
import time
import tkinter as tk
from collections import deque

def find_simconnect():
    override = os.environ.get("MSFS_SIMCONNECT_DLL")
    if override:
        return Path(override).expanduser().resolve(strict=True)

    steam_roots = [Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam"]
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam_roots.insert(0, Path(winreg.QueryValueEx(key, "SteamPath")[0]))
    except OSError:
        pass

    libraries = list(steam_roots)
    for root in steam_roots:
        try:
            manifest = (root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            continue
        libraries.extend(Path(value.replace("\\\\", "\\")) for value in re.findall(r'"path"\s+"([^"]+)"', manifest))
    for library in dict.fromkeys(libraries):
        candidate = library / "steamapps" / "common" / "MicrosoftFlightSimulator" / "SimConnect.dll"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("Set MSFS_SIMCONNECT_DLL to the full path of your installed 64-bit SimConnect.dll.")

# Group, display name, SimVar, requested unit, display format.
FIELDS = [
    ("Position", "Latitude", "PLANE LATITUDE", "degrees", ".6f"),
    ("Position", "Longitude", "PLANE LONGITUDE", "degrees", ".6f"),
    ("Position", "Altitude MSL", "PLANE ALTITUDE", "feet", ",.0f"),
    ("Position", "Altitude AGL", "PLANE ALT ABOVE GROUND", "feet", ",.0f"),
    ("Position", "Ground speed", "GROUND VELOCITY", "knots", ".0f"),
    ("Position", "True heading", "PLANE HEADING DEGREES TRUE", "degrees", ".0f"),
    ("Flight", "Indicated airspeed", "AIRSPEED INDICATED", "knots", ".0f"),
    ("Flight", "Vertical speed", "VERTICAL SPEED", "feet per minute", "+,.0f"),
    ("Flight", "On ground", "SIM ON GROUND", "bool", ""),
    ("Flight", "Flap handle", "FLAPS HANDLE PERCENT", "percent over 100", "pct"),
    ("Flight", "Gear handle down", "GEAR HANDLE POSITION", "bool", ""),
    ("Flight", "Autopilot", "AUTOPILOT MASTER", "bool", ""),
    ("Systems", "Fuel remaining", "FUEL TOTAL QUANTITY", "gallons", ".1f"),
    ("Systems", "Battery", "ELECTRICAL MASTER BATTERY:1", "bool", ""),
    ("Systems", "Main bus voltage", "ELECTRICAL MAIN BUS VOLTAGE:1", "volts", ".1f"),
    ("Systems", "Engine 1 combustion", "GENERAL ENG COMBUSTION:1", "bool", ""),
    ("Systems", "Engine 1 RPM", "GENERAL ENG RPM:1", "rpm", ",.0f"),
    ("Systems", "Engine 1 N1", "TURB ENG N1:1", "percent", ".1f"),
]
RADIOS = [
    ("Radios", f"{radio}{index} {mode.lower()}", f"{radio} {mode} FREQUENCY:{index}", "MHz", ".3f")
    for radio in ("COM", "NAV") for index in (1, 2) for mode in ("ACTIVE", "STANDBY")
] + [("Radios", "Transponder", "TRANSPONDER CODE:1", "BCO16", "squawk"),
     ("Radios", "Pilot transmitting", "PILOT TRANSMITTING", "bool", "")]
FIRST_REQUEST = 100
TRAFFIC_REQUEST = 200
TRAFFIC_PACKET = struct.Struct("<5d32s32s128s")

def packet_values(raw, field_count=len(FIELDS)):
    if len(raw) < 12:
        return None
    size, _, kind = struct.unpack_from("<III", raw)
    if 48 <= min(size, len(raw)) and kind == 8:
        request = struct.unpack_from("<I", raw, 12)[0]
        value = struct.unpack_from("<d", raw, 40)[0]
        if FIRST_REQUEST <= request < FIRST_REQUEST + field_count and math.isfinite(value):
            return request - FIRST_REQUEST, value
    return None

class SimConnect:
    def __init__(self, extra_fields=(), traffic=False):
        self.fields = [*FIELDS, *extra_fields]
        self.traffic_enabled = traffic
        self.traffic = {}
        self.next_traffic = 0
        dll_path = find_simconnect()
        with os.add_dll_directory(str(dll_path.parent)):
            dll = c.WinDLL(str(dll_path))
        self.handle = c.c_void_p()
        self.values = {}
        self.last_data = 0
        U, H = c.c_uint32, c.c_void_p
        signatures = {
            "Open": [c.POINTER(H), c.c_char_p, H, U, H, U],
            "Close": [H],
            "AddToDataDefinition": [H, U, c.c_char_p, c.c_char_p, U, c.c_float, U],
            "RequestDataOnSimObject": [H, U, U, U, U, U, U, U, U],
            "RequestDataOnSimObjectType": [H, U, U, U, U],
            "GetNextDispatch": [H, c.POINTER(H), c.POINTER(U)],
        }
        for name, args in signatures.items():
            fn = getattr(dll, "SimConnect_" + name)
            fn.argtypes, fn.restype = args, c.c_int32
            setattr(self, name, fn)

    def connect(self):
        result = self.Open(c.byref(self.handle), b"MSFS Flight Companion", None, 0, None, 0)
        if result < 0:
            self.handle = c.c_void_p()
            return
        for index, (_, _, name, unit, _) in enumerate(self.fields, FIRST_REQUEST):
            # Separate definitions let other gauges survive unsupported aircraft data.
            if self.AddToDataDefinition(self.handle, index, name.encode(), unit.encode(), 4, 0, 0xFFFFFFFF) >= 0:
                self.RequestDataOnSimObject(self.handle, index, index, 0, 4, 0, 0, 0, 0)

        if self.traffic_enabled:
            fields = (
                ("PLANE LATITUDE", "degrees", 4),
                ("PLANE LONGITUDE", "degrees", 4),
                ("PLANE ALTITUDE", "feet", 4),
                ("PLANE HEADING DEGREES TRUE", "degrees", 4),
                ("GROUND VELOCITY", "knots", 4),
                ("ATC ID", None, 6),
                ("ATC MODEL", None, 6),
                ("TITLE", None, 8),
            )
            for name, unit, kind in fields:
                self.AddToDataDefinition(self.handle, TRAFFIC_REQUEST, name.encode(),
                                         unit.encode() if unit else None, kind, 0, 0xFFFFFFFF)

    def nearby(self, now):
        self.traffic = {key: value for key, value in self.traffic.items() if now - value[0] < 9}
        return [target for _, target in self.traffic.values()]

    def read_traffic(self, raw, now):
        if len(raw) < 40 + TRAFFIC_PACKET.size:
            return
        request, object_id = struct.unpack_from("<II", raw, 12)
        if request != TRAFFIC_REQUEST or not object_id:
            return
        lat, lon, altitude, heading, speed, identifier, model, title = TRAFFIC_PACKET.unpack_from(raw, 40)
        if not all(map(math.isfinite, (lat, lon, altitude, heading, speed))) or abs(lat) > 90 or abs(lon) > 180:
            return
        own_lat, own_lon = self.values.get(0), self.values.get(1)
        if own_lat is not None and own_lon is not None and abs(lat - own_lat) < 0.00015 and abs(lon - own_lon) < 0.00015:
            return
        def decode(raw_text):
            return raw_text.split(b"\0", 1)[0].decode("utf-8", errors="replace").strip()

        model_name = decode(model)
        title_name = decode(title)
        self.traffic[object_id] = (now, {
            "id": object_id, "lat": lat, "lon": lon, "altitude": altitude,
            "heading": heading % 360, "speed": speed,
            "label": decode(identifier) or f"Aircraft {object_id}",
            "type": model_name if model_name and not model_name.startswith(("TT:", "TT.")) else title_name,
        })

    def disconnect(self):
        if self.handle:
            self.Close(self.handle)
        self.handle = c.c_void_p()
        self.values.clear()
        self.traffic.clear()
        self.next_traffic = 0
        self.last_data = 0

    def poll(self):
        now = time.monotonic()
        if self.traffic_enabled and self.last_data and now - self.last_data < 5 and now >= self.next_traffic:
            self.RequestDataOnSimObjectType(self.handle, TRAFFIC_REQUEST, TRAFFIC_REQUEST, 37040, 2)
            self.next_traffic = now + 3
        pointer, length = c.c_void_p(), c.c_uint32()
        for _ in range(128):
            if self.GetNextDispatch(self.handle, c.byref(pointer), c.byref(length)) < 0:
                break
            if not pointer or length.value < 12:
                break
            raw = c.string_at(pointer, length.value)
            kind = struct.unpack_from("<I", raw, 8)[0]
            if kind == 3:
                self.disconnect()
                break
            if kind == 9 and self.traffic_enabled:
                self.read_traffic(raw, now)
                continue
            item = packet_values(raw, len(self.fields))
            if item:
                index, value = item
                self.values[index] = value
                self.last_data = time.monotonic()

BG, CARD, INK, MUTED, ACCENT = "#0c1822", "#152735", "#e5edf3", "#9eb4c5", "#76e0c5"

def demo_values(elapsed):
    angle = elapsed / 23
    return dict(enumerate((
        40.664 + 0.055 * math.sin(angle), -89.693 + 0.075 * math.cos(angle),
        2800 + 150 * math.sin(angle), 2200 + 150 * math.sin(angle),
        112, (angle * -57.3) % 360, 108, 390 * math.cos(angle),
        0, 0.10, 1, 0, max(0, 32 - elapsed / 360), 1, 28.2, 1, 2320, 0,
    )))

class Dashboard:
    def __init__(self, root, client, demo=False):
        self.root, self.client, self.demo = root, client, demo
        self.started = time.monotonic()
        self.next_connect = 0
        self.track = deque(maxlen=900)
        self.current = None
        self.labels = {}
        root.title("MSFS 2020 Flight Companion")
        root.configure(bg=BG)
        root.geometry("950x640")
        root.minsize(720, 570)
        root.protocol("WM_DELETE_WINDOW", self.close)

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=22, pady=(16, 10))
        self.label(header, "Flight Companion", 23).pack(side="left")
        self.status = self.label(header, "", 11, fg=ACCENT)
        self.status.pack(side="right")

        self.canvas = tk.Canvas(root, bg=CARD, height=210, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=22)
        self.canvas.bind("<Configure>", lambda _: self.draw_track())

        row = tk.Frame(root, bg=BG)
        row.pack(fill="x", padx=17, pady=10)
        for col, group in enumerate(("Position", "Flight", "Systems")):
            row.columnconfigure(col, weight=1, uniform="gauges")
            card = tk.Frame(row, bg=CARD, padx=12, pady=7)
            card.grid(row=0, column=col, sticky="nsew", padx=5)
            self.label(card, group, 14, bg=CARD, fg=ACCENT).pack(anchor="w", pady=(1, 4))
            for index, (section, name, _, _, _) in enumerate(FIELDS):
                if section != group:
                    continue
                line = tk.Frame(card, bg=CARD)
                line.pack(fill="x", pady=2)
                self.label(line, name, 10, bg=CARD, fg=MUTED).pack(side="left")
                value = self.label(line, "—", 10, bg=CARD)
                value.pack(side="right", padx=(6, 0))
                self.labels[index] = value

        footer = tk.Frame(root, bg=BG)
        footer.pack(fill="x", padx=22, pady=(0, 12))
        self.note = self.label(footer, "Aircraft telemetry via SimConnect", 10, fg=MUTED)
        self.note.pack(side="left")
        for title, func in (("Copy GPS", self.copy_gps), ("Clear track", self.clear_track)):
            tk.Button(footer, text=title, command=func, bg=CARD, fg=INK,
                      activebackground=ACCENT, relief="flat", padx=12, pady=5).pack(side="right", padx=(6, 0))
        self.tick()

    def label(self, parent, value, size, bg=BG, fg=INK):
        return tk.Label(parent, text=value, bg=bg, fg=fg, font=("Segoe UI", size))

    def copy_gps(self):
        if self.current is not None:
            lat, lon = self.current
            self.root.clipboard_clear()
            self.root.clipboard_append(f"{lat:.6f}, {lon:.6f}")
            self.note.configure(text="Coordinates copied")

    def clear_track(self):
        self.track.clear()
        self.draw_track()

    def draw_track(self):
        canvas = self.canvas
        canvas.delete("all")
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w < 100 or h < 90:
            return
        for i in range(1, 6):
            canvas.create_line(w * i / 6, 40, w * i / 6, h - 8, fill="#20394b")
        for i in range(1, 4):
            y = 40 + (h - 48) * i / 4
            canvas.create_line(8, y, w - 8, y, fill="#20394b")
        canvas.create_text(14, 19, anchor="w", text="GPS TRACK", fill=INK, font=("Segoe UI", 11, "bold"))
        canvas.create_text(w - 14, 19, anchor="e", text="North up · local track", fill=MUTED, font=("Segoe UI", 10))
        if not self.track:
            canvas.create_text(w / 2, h / 2, text="Track appears when position is available", fill=MUTED)
            return
        lat, lon = self.track[-1]
        longitude_scale = max(0.01, abs(math.cos(math.radians(lat))))
        coords = [(((x - lon + 180) % 360 - 180) * longitude_scale, y - lat) for y, x in self.track]
        lo_x, hi_x = min(x for x, _ in coords), max(x for x, _ in coords)
        lo_y, hi_y = min(y for _, y in coords), max(y for _, y in coords)
        scale = min((w - 42) / max(hi_x - lo_x, 0.002), (h - 66) / max(hi_y - lo_y, 0.002))
        mid_x, mid_y = (lo_x + hi_x) / 2, (lo_y + hi_y) / 2
        points = [(w / 2 + (x - mid_x) * scale, (h + 32) / 2 - (y - mid_y) * scale) for x, y in coords]
        if len(points) > 1:
            canvas.create_line(*[v for xy in points for v in xy], fill=ACCENT, width=2)
        x, y = points[-1]
        canvas.create_oval(x - 5, y - 5, x + 5, y + 5, fill=ACCENT, outline=INK)

    def tick(self):
        now = time.monotonic()
        values = {}
        if self.demo:
            status, values = "DEMO · simulated data", demo_values(now - self.started)
        elif self.client is None:
            status = "SimConnect DLL unavailable"
        else:
            client = self.client
            if not client.handle and now >= self.next_connect:
                client.connect()
                self.next_connect = now + 2
            if client.handle:
                client.poll()
            if client.last_data and now - client.last_data < 5:
                status, values = "LIVE · MSFS 2020", client.values
            elif client.handle:
                status = "Connected · load or resume a flight"
            else:
                status = "Waiting for Flight Simulator"
        self.status.configure(text=status)
        self.current = (values[0], values[1]) if 0 in values and 1 in values else None
        if self.current and (not self.track or self.track[-1] != self.current):
            self.track.append(self.current)
            self.draw_track()
        for index, label in self.labels.items():
            value = values.get(index)
            _, _, _, unit, spec = FIELDS[index]
            if value is None:
                display = "—"
            elif unit == "bool":
                display = "Yes" if value else "No"
            elif spec == "pct":
                display = f"{value:.0%}"
            else:
                suffix = { "knots": " kt", "feet": " ft", "feet per minute": " ft/min",
                           "degrees": "°", "gallons": " gal", "volts": " V", "rpm": " rpm", "percent": "%" }[unit]
                display = format(value, spec) + suffix
            label.configure(text=display)
        self.root.after(1000, self.tick)

    def close(self):
        if self.client:
            self.client.disconnect()
        self.root.destroy()

if __name__ == "__main__":
    demo = "--demo" in sys.argv or "--smoke" in sys.argv
    client = None
    error = ""
    if not demo:
        try:
            client = SimConnect()
        except (OSError, AttributeError) as exc:
            error = str(exc)
    if "--probe" in sys.argv:
        if client is None:
            sys.exit(error)
        client.connect()
        for _ in range(30):
            if not client.handle:
                break
            client.poll()
            if client.values:
                break
            time.sleep(0.1)
        print(f"DLL loaded; connected={bool(client.handle)}; telemetry fields={len(client.values)}")
        client.disconnect()
        sys.exit()
    root = tk.Tk()
    app = Dashboard(root, client, demo)
    if error:
        app.note.configure(text="Set MSFS_SIMCONNECT_DLL to your installed SimConnect.dll")
    if "--smoke" in sys.argv:
        root.after(1300, app.close)
    root.mainloop()


