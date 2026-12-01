# OpenFlash Development Roadmap

## Completed in v0.1

- [x] Project structure (Python package, FastAPI, static UI, SQLite, JSON profiles)
- [x] Serial port discovery (PySerial)
- [x] ELM327 identify / protocol list / baud list / monitor probe
- [x] Connect / disconnect / read-only monitor controls
- [x] Manual HS-CAN / MS-CAN selection (label + soft protocol hint)
- [x] Real-time timestamped message view (WebSocket)
- [x] Filter / search / group-by-ID
- [x] Recording, JSON/CSV export, session compare
- [x] Simulated vehicle network
- [x] Graphical lighting preview + flash pattern editor (simulation only)
- [x] Configuration profiles with safety clamps
- [x] Dashboard with connection + diagnostics
- [x] HAL stubs for future ESP32 / SocketCAN / OBDLink
- [x] **Vgate vLinker FD** driver (`vlinker_fd`) with software MS-CAN
- [x] Phone PWA at `/m` (Wi‑Fi control; Classic BT via host)

## Near-term (v0.2)

- [ ] Live vLinker FD soak test on F-150 HS-CAN + MS-CAN (read-only)
- [ ] Validate `STP 53` / alternate MS-CAN sequences against your firmware build
- [ ] Windows Bluetooth auto-pairing helper script
- [ ] Recording bookmarks / annotations
- [ ] Better CAN ID decode tables (user-supplied DBC-lite JSON)
- [ ] systemd unit + Wi-Fi AP notes for Raspberry Pi 3 headless boot
- [ ] Optional Capacitor/Android SPP wrapper for *direct* phone↔vLinker (no host)

## Mid-term (v0.3) — HAL expansions

- [ ] **BLE** path for vLinker FD+ BT4.0 / Web Bluetooth direct mode
- [ ] **SocketCAN** adapter (`python-can`) for Pi CAN HATs
- [ ] **ESP32** bridge protocol (USB-UART or Wi-Fi JSON frames)
- [ ] Adapter capability negotiation UI

## Later / carefully gated

- [ ] Isolated **bench TX** path behind explicit hardware interlock + software kill-switch
- [ ] Flash pattern → bench CAN translation (never auto-wired to vehicle port)
- [ ] Multi-session diff visualizations
- [ ] Optional auth for LAN exposure on Pi

## Non-goals

- Bypassing vehicle security gateways
- Modifying OEM module configurations on a customer vehicle
- Claiming FORScan / dealership-tool parity
- Enabling vehicle TX in default builds
