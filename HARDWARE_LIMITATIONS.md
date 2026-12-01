# OpenFlash — Hardware Limitations

Documented against a **2019 Ford F-150 Lariat**, **ELM327 USB OBD-II** adapter (previously used successfully with FORScan), physical **HS-CAN / MS-CAN** selector, Windows development host, and eventual **Raspberry Pi 3** deployment.

## Vgate vLinker FD BT 3.0

Preferred wireless adapter for this project (Ford MS-CAN without a physical switch).

| Topic | Reality |
| --- | --- |
| Transport | **Classic Bluetooth SPP** → OS virtual COM port after pairing |
| Phone browsers | **Cannot** open SPP via Web Bluetooth (BLE-only). Use phone PWA `/m` over Wi‑Fi to the OpenFlash host. |
| iPhone | BT 3.0 model unsupported; need FD+ BT4.0 / WiFi variant for iOS ecosystems |
| MS-CAN | Software switch (`STP 53` / STN path) — better than cheap ELM + toggle cable |
| Monitoring | Stronger than generic clones; still not SocketCAN-class for dense bus traffic |

See [DEVICES.md](DEVICES.md).

## ELM327 (generic / clone)

| Topic | Reality |
| --- | --- |
| Bus monitoring (`ATMA`) | Supported on many clones but **lossy**, timing-imprecise, and prone to lockups under busy HS-CAN traffic. |
| Throughput | Far below a dedicated CAN interface. Expect dropped frames on a live F-150 HS-CAN. |
| MS-CAN | Most cheap ELM327 dongles **do not** software-switch Ford Mid-Speed CAN. Access depends on a **dual-network OBD cable + physical HS/MS switch**. |
| Protocol set | ISO 15765-4 CAN (protocols 6–9) is the relevant set for modern Fords; J1850/ISO9141 rarely apply to 2019 F-150. |
| Firmware variance | “ELM327 v1.5” clones vary wildly. Identify with `ATI` / `AT@1`; do not assume STN/OBDLink commands exist. |
| TX / programming | OpenFlash **never** uses the ELM327 for experimental frame injection or module configuration on a vehicle. |
| FORScan parity | FORScan may use vendor extensions / STN chips. Feature parity with FORScan is **not** a goal of v0.1. |

## Ford F-150 (2019) network notes

- **HS-CAN** (~500 kbit/s): powertrain / gateway-facing traffic visible at the OBD port on many configurations.
- **MS-CAN** (~125 kbit/s): body modules; often requires the dual-network cable and correct switch position.
- **Gateway / security**: Modern Fords mediate diagnostics. OpenFlash will **not** attempt gateway bypass, challenge-response defeat, or module reprogramming.
- Lighting modules are **not** controlled by OpenFlash over the live bus. The lighting UI is simulation-only.

## Physical HS/MS selector

Software records the operator-selected bus label (`HS-CAN` / `MS-CAN`) and may send a soft protocol hint (`ATSP6` for HS). The **switch position is authoritative**. Mismatch = empty or confusing traffic.

## Raspberry Pi 3

- Prefer powered USB hub for ELM327 adapters that brown-out Pi ports.
- Bind FastAPI to `0.0.0.0:8080` for phone configuration on the LAN.
- CPU is adequate for UI + modest mock/sim traffic; live `ATMA` parsing is fine, but do not expect SocketCAN-class performance until a CAN HAT / SLCAN adapter is added.

## Vehicle lighting TX (explicit arm)

Lighting can run on the truck after you **arm Vehicle control** (risk + legal checkboxes).

Requirements:
1. Adapter connected (vLinker FD recommended for MS-CAN)
2. Live monitor running (for steering-wheel learn / press detect)
3. Learned button signature + bound pattern
4. Non-empty `config/f150_2019_lighting_map.json` frames for the channels you use

OpenFlash does **not** ship reverse-engineered BCM IDs for your VIN — you capture/configure frames for your truck. Illegal flashing-light use on public roads is on you.

Horn remains simulation-only in this build.

## What OpenFlash verifies before vehicle use

1. Serial port discovery / candidate heuristics  
2. Adapter identify (`ATI`, voltage where available)  
3. Best-effort `ATMA` recognition probe  
4. Default simulation mode; TX only after explicit arm + configured map

## Recommended upgrades (see ROADMAP)

1. OBDLink MX+/CX or STN-based adapter for reliable monitoring  
2. SocketCAN (Pi CAN HAT / USB-CAN) for research-grade capture  
3. Isolated bench harness with a separate adapter before any TX experimentation
