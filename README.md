# MSFS 2020 Flight Companion

A read-only companion for Microsoft Flight Simulator 2020 on Windows. Use the desktop window on the simulator PC or open the web dashboard on another device through Tailscale.

## Features

- GPS coordinates, heading, altitude above sea level and terrain, ground speed, and recent flight trail.
- Airspeed, vertical speed, gear and flap handle positions, autopilot, fuel, battery, main bus voltage, and engine 1 readings.
- Web moving map with zoom, aircraft follow, and nearby simulator traffic within 20 nautical miles. Select a traffic marker or a row in the traffic list for aircraft type, position, altitude, relative altitude, ground speed, true heading, range, bearing, an estimated climb or descent rate, and a recent trail.
- Search nearby aircraft by callsign or type, sort the traffic list, and center the map on a selected contact. Choose Dark radar, Street, or High contrast. The browser remembers your theme.
- Web GPS guidance shows the active waypoint, direct line, distance, ETE, desired track, and cross-track error when available. Local simulated weather and toggleable airport, VOR, and NDB markers use SimConnect data.
- **Flight deck** puts the PFD beside the moving map on wider displays and stacks them on narrower screens. The map distinguishes the active GPS leg from the direct line to the waypoint. The airport picker shows nearby airport distance, bearing, elevation, and coordinates.
- **Airport brief** requests simulated runway dimensions, surfaces, and radio frequencies on demand. Wind components use simulated wind at your aircraft and can differ from surface wind at the selected airport.
- The **Flight display** view shows attitude, airspeed, barometric altitude, magnetic heading, vertical speed, and autopilot selections. Switching to it suspends map redraws.\n- Web gauges for indicated airspeed, altitude, heading, and vertical speed. The web radios panel shows COM1, COM2, NAV1, and NAV2 active and standby frequencies plus the transponder squawk.

Aircraft and add-ons vary in the data they expose. A dash indicates an unavailable reading. Nearby contacts come from the simulator. The own-aircraft marker highlights when SimConnect reports the pilot transmitting. The built-in ATC voice, message transcript, and speaker identity remain in MSFS.

## Requirements

- Windows and **64-bit Python 3.12**. The desktop window uses Tkinter, which is included in the standard Windows Python installation.
- **Microsoft Flight Simulator 2020** and a compatible **64-bit SimConnect.dll**. The app checks Steam's registered libraries. For another install layout, point the app to your own DLL using the environment variable below.
- Internet access in the browser for Leaflet and OpenStreetMap tiles. The simulator connection and telemetry server run locally.

No pip packages are required. SimConnect is supplied by your simulator installation or SDK. Dev Mode is optional.

## Quick start

1. Extract the ZIP or clone the repository. Keep the four application files together.
2. Start MSFS 2020 and load into a flight.
3. Double-click `Flight Companion.pyw` for the desktop window, or double-click `Start Flight Dashboard.cmd` and open [the local dashboard](http://127.0.0.1:8765/) in a browser. Keep the server window open.

If the app cannot find the DLL, set its full path in PowerShell before launching. Use the actual path on your machine.

```powershell
$env:MSFS_SIMCONNECT_DLL = 'D:\Games\MicrosoftFlightSimulator\SimConnect.dll'
python '.\Flight Web.py'
# For the desktop version, run python '.\Flight Companion.pyw' instead.
```

To try the interface without starting the simulator, use `python '.\Flight Web.py' --demo` or `python '.\Flight Companion.pyw' --demo`. Demo data is labeled in the interface.

## Open it from another device with Tailscale

1. Sign in to Tailscale on the simulator PC and the viewing device using the same tailnet.
2. Start the dashboard on the simulator PC. Its HTTP server listens on `127.0.0.1:8765`.
3. Run the following in an Administrator PowerShell on the simulator PC, then open the HTTPS URL it prints on the other device. If Tailscale prompts you to enable HTTPS, follow the prompt. [Tailscale Serve documentation](https://tailscale.com/docs/features/tailscale-serve)

```powershell
tailscale serve --bg --https=8765 http://127.0.0.1:8765
```

Serve keeps the route available to authorized devices on your tailnet. Restart the dashboard server after reboot. To remove the route, run `tailscale serve --https=8765 off`. Browsers fetch map tiles from OpenStreetMap for the area shown, so the tile service receives requests for that region.

## Troubleshooting

- If the browser competes with the sim for resources, use **Pause map redraw** to freeze the map while gauges and aircraft readings continue to update. Hidden dashboard tabs suspend polling. The map draws up to 32 visible traffic icons, and the list shows the first 40 sorted matches. Search still covers every reported contact.

- **Waiting for Flight Simulator** means SimConnect hasn't connected yet. Start the sim and load a flight on the same PC as the app.
- **SimConnect unavailable** means the DLL or one of its dependencies could not load. Check the DLL path and use 64-bit Python. Run `python '.\Flight Companion.pyw' --probe` for a connection check.
- **Dashboard works locally but a second device cannot reach it** means you should check `tailscale serve status` and confirm both devices are connected to the same tailnet and allowed by its access policy.
- If the map is blank but readings update, check that the viewer can reach the Leaflet CDN and OpenStreetMap tile server.

Aircraft data uses [Microsoft SimConnect](https://docs.flightsimulator.com/html/Programming_Tools/SimConnect/SimConnect_API_Reference.htm). The web map uses [Leaflet](https://leafletjs.com/) and [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).




## License

Flight Companion is licensed under GPL-3.0-only. See [LICENSE](LICENSE). SimConnect, Leaflet, and OpenStreetMap data have their own terms.
