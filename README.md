# OpenFlash

Programmable automotive **CAN bus research** and **lighting simulation** platform, inspired by the Speed Turtle Easy Flash Module workflow — built for a **2019 Ford F-150 Lariat** research setup with an **ELM327 USB** adapter.

> **Safety default:** vehicle communication is **read-only**. Simulated lighting and flash patterns are **not** linked to live CAN transmit.

## Features (v0.1)

1. Discover serial COM ports  
2. Identify ELM327 firmware / voltage / protocols  
3. Connect / disconnect with monitor verification  
4. Manual HS-CAN / MS-CAN selection (physical switch still required)  
5. Read-only CAN monitoring where the adapter supports it  
6. Real-time timestamped message stream  
7. Filter, search, group-by-ID  
8. Record / export / compare sessions  
9. Simulated vehicle network  
10. Graphical lighting preview + pattern editor (simulation only)  
11. JSON configuration profiles  
12. Mobile-friendly dashboard (Pi-ready)

## Quick start (Windows — USB / Bluetooth OBD)

Double-click **`Start-OpenFlash.bat`** (or run `Start-OpenFlash.ps1`).

That starts OpenFlash on this PC at `0.0.0.0:8080`, prints your phone Wi‑Fi URLs, and opens the desktop UI.

### Hardware workflow

1. **Laptop:** plug USB OBD, or pair Bluetooth OBD (vLinker FD BT 3.0) in Windows Settings → COM port appears  
2. **OpenFlash:** Refresh ports → Connect (vLinker FD / ELM / Auto) → Start monitor  
3. **Phone (same Wi‑Fi):** open the Phone URL shown in the Connection panel (`http://<pc-ip>:8080/m`)  
4. **Lighting TX (optional):** click a monitor frame → Vehicle control → Assign to a channel ON/OFF → Arm only after verifying on YOUR truck  

Cloud/Render URL is UI-only — it cannot talk to a dongle on your desk.

### Access password

- **Local launcher:** unlocked by default  
- **Render / published:** set `OPENFLASH_ACCESS_PASSWORD=1041` (already in `render.yaml`)

### Deploy (Render)

Private repo: [github.com/sssamiam2-prog/openflash](https://github.com/sssamiam2-prog/openflash)

One-click Blueprint deploy: [Deploy to Render](https://render.com/deploy?repo=https://github.com/sssamiam2-prog/openflash)  
(Sign in with GitHub, approve repo access, then create the service.)

### Vgate vLinker FD BT 3.0

1. Pair the adapter in Windows Bluetooth settings.
2. Refresh ports in OpenFlash and select the new COM port.
3. Choose driver **Vgate vLinker FD** (software HS/MS-CAN).
4. On your phone (same Wi‑Fi): open `http://<pc-ip>:8080/m` → Add to Home Screen.

Classic Bluetooth cannot be opened by the browser itself — the phone UI talks to OpenFlash over Wi‑Fi while the PC/Pi holds the SPP link. Details: [DEVICES.md](DEVICES.md).

If no adapter is available, choose **Mock / simulation adapter**.

### Port scan only

```powershell
python scripts\discover_ports.py
```

## Raspberry Pi 3 (later)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m openflash --host 0.0.0.0 --port 8080
```

Configure from a phone on the same LAN.

## Architecture

```
openflash/
  hardware/     # HAL: ELM327, Mock, factory (ESP32/SocketCAN/OBDLink reserved)
  services/     # connection, monitor, recorder, simulator, lighting, profiles
  api/          # FastAPI REST + WebSocket
  static/       # responsive dashboard
```

## Safety

- `allow_vehicle_tx` is forced **false** in profiles and connection API  
- Adapter `transmit()` raises `PermissionError`  
- Lighting service never references the live adapter  
- Audit trail: `logs/safety_audit.log`

See [HARDWARE_LIMITATIONS.md](HARDWARE_LIMITATIONS.md) and [ROADMAP.md](ROADMAP.md).

## Tests

```powershell
pytest -q
```
