#!/usr/bin/env python3
"""Enumerate serial ports and highlight likely ELM327 / OBD adapters."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from openflash.hardware.discovery import discover_ports, identify_elm_candidates


def main() -> int:
    ports = discover_ports()
    candidates = identify_elm_candidates(ports)
    print(f"Found {len(ports)} serial port(s)\n")
    if not ports:
        print("No adapters detected. Plug in the ELM327 USB cable and re-run.")
        print("You can still develop with the mock adapter in the OpenFlash UI.")
        return 1
    for p in ports:
        mark = " ★ likely OBD/ELM" if p.likely_elm327 else ""
        print(f"  {p.device}: {p.description}{mark}")
        print(f"      hwid={p.hwid}")
        if p.vid is not None:
            print(f"      vid:pid={p.vid:04X}:{p.pid:04X}" if p.pid is not None else f"      vid={p.vid:04X}")
        if p.notes:
            print(f"      notes={p.notes}")
        print()
    print("JSON:")
    print(json.dumps([p.model_dump() for p in ports], indent=2))
    print(f"\nELM candidates: {len(candidates)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
