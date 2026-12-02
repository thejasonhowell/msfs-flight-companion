# Changelog

## Unreleased

- Added an on-demand airport brief with runway dimensions, surfaces, frequencies, and estimated wind components.

- Added a responsive Flight deck view, active-leg and direct-to waypoint lines, and a nearby airport information panel.\n\n- Added a primary flight display view with attitude, airspeed and altitude tapes, magnetic heading, vertical speed, and autopilot targets.

- Excluded the pilot's own aircraft from nearby traffic using the simulator object ID or registration and position. Used the model title when traffic reports a localization token.\n\n- Reduced map and traffic redraws, paused hidden tabs and idle SimConnect sessions, and added a map redraw pause control.

- Added active GPS waypoint guidance, local simulated weather, and nearby airport, VOR, and NDB layers.

- Added nearby aircraft search and sorting, persistent map themes, and a control to center the map on a selected contact.

- Added aircraft type to nearby traffic and an own-aircraft transmit indicator when the simulator reports it.

- Added a dark ADS-B-style traffic map with directional aircraft markers, a distance-sorted list, and a selected-aircraft telemetry panel and trail.

- Added Steam library detection and a `MSFS_SIMCONNECT_DLL` override so installations on different drives can find SimConnect.
- Added setup, demo, troubleshooting, and private Tailscale access instructions.

## 0.1.0 — 2026-12-01

- Added a Windows desktop companion with GPS position, a breadcrumb trail, and aircraft systems readings.
- Added a browser dashboard served locally with support for private access through Tailscale Serve.
- Added an interactive street map with aircraft heading, recent flight trail, and a follow toggle.
- Added gauges for indicated airspeed, altitude, true heading, and vertical speed.
- Added nearby simulator aircraft markers with aircraft ID, altitude, and ground speed.
- Added COM1, COM2, NAV1, and NAV2 active and standby frequencies and the transponder squawk to the web dashboard.



