# Supported adapters

## Vgate vLinker FD BT 3.0 (primary wireless target)

[Alibaba listing](https://www.alibaba.com/product-detail/Vgate-VLinker-FD-ELM327-BT-3_1600952080237.html) · Vgate Ford-oriented OBD adapter

| Item | Detail |
| --- | --- |
| Link | Classic **Bluetooth 3.0 SPP** (Android / Windows). **Not iPhone** on BT 3.0. |
| Commands | ELM327/ELM329 **AT** + STN **ST** |
| Ford buses | **HS-CAN + MS-CAN in software** (no HS/MS switch cable) |
| Also | SW-CAN (GM), large USART buffer, sleep mode |
| OpenFlash driver | `vlinker_fd` |

### How OpenFlash uses it

1. Pair the adapter in **Windows Bluetooth settings** (or `bluetoothctl` on Pi).
2. A virtual serial port appears (`COMx` / `/dev/rfcomm0`).
3. Select **Vgate vLinker FD** (or Auto) and that port in the UI.
4. Choose **HS-CAN** or **MS-CAN** — OpenFlash sends `ATSP6` / `STP 36` or `STP 53`.

### Phone app reality check

Browsers only expose **BLE** via Web Bluetooth. **vLinker FD BT 3.0 is Classic SPP**, so the phone **cannot** open it directly from Chrome.

**Supported phone workflow (built):**

1. PC or Raspberry Pi runs OpenFlash and holds the Bluetooth SPP link.
2. Phone opens the PWA at `http://<host-ip>:8080/m` on the same Wi‑Fi.
3. Add to Home Screen for an app icon.

**If you need direct phone↔dongle Bluetooth in a browser later:** buy **vLinker FD+ BT 4.0 (BLE)** or use a native Android wrapper with SPP. OpenFlash’s HAL is ready for a BLE path; Classic SPP stays host-mediated.

## Generic USB ELM327

Driver: `elm327`. Works with your existing USB dongle + physical HS/MS switch if present.

## Mock

Driver: `mock`. No hardware required for UI / lighting / recorder development.
