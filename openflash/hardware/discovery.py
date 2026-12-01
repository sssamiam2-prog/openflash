"""Serial port discovery and ELM327 candidate heuristics."""

from __future__ import annotations

import logging
import re

import serial.tools.list_ports

from openflash.models.connection import PortInfo

logger = logging.getLogger("openflash.hardware.discovery")

# Common USB-serial bridge VIDs used by ELM327 clones / OBD adapters
ELM_VID_HINTS = {
    0x0403,  # FTDI
    0x10C4,  # Silicon Labs CP210x
    0x1A86,  # QinHeng CH340
    0x067B,  # Prolific
    0x04D8,  # Microchip
    0x26AC,  # OBDlink / ScanTool family (approx; varies)
}

ELM_DESC_RE = re.compile(
    r"ELM|OBD|STN|OBDLINK|CAN.?USB|USB.?SERIAL|CH340|CP210|FTDI|PROLIFIC",
    re.IGNORECASE,
)

VLINKER_DESC_RE = re.compile(
    r"vlinker|vgate|v.?linker",
    re.IGNORECASE,
)

BT_SERIAL_RE = re.compile(
    r"bluetooth|bthenum|standard serial over bluetooth",
    re.IGNORECASE,
)


def discover_ports() -> list[PortInfo]:
    """Enumerate available serial COM / tty devices (USB + Bluetooth SPP)."""
    ports: list[PortInfo] = []
    for p in serial.tools.list_ports.comports():
        desc = p.description or ""
        hwid = p.hwid or ""
        likely = False
        notes_parts: list[str] = []

        if p.vid and p.vid in ELM_VID_HINTS:
            likely = True
            notes_parts.append("USB-serial VID matches common OBD adapters")
        if ELM_DESC_RE.search(desc) or ELM_DESC_RE.search(hwid):
            likely = True
            notes_parts.append("description/hwid suggests OBD/ELM")
        if VLINKER_DESC_RE.search(desc) or VLINKER_DESC_RE.search(hwid):
            likely = True
            notes_parts.append("likely Vgate vLinker FD")
        if BT_SERIAL_RE.search(desc) or BT_SERIAL_RE.search(hwid):
            likely = True
            notes_parts.append(
                "Bluetooth SPP serial port — pair vLinker FD in OS settings first"
            )

        info = PortInfo(
            device=p.device,
            description=desc,
            hwid=hwid,
            manufacturer=p.manufacturer,
            vid=p.vid,
            pid=p.pid,
            serial_number=getattr(p, "serial_number", None),
            likely_elm327=likely,
            notes="; ".join(notes_parts),
        )
        ports.append(info)
        logger.debug("Port found: %s (%s) likely_elm=%s", info.device, info.description, likely)
    logger.info("Discovered %d serial port(s)", len(ports))
    return ports


def identify_elm_candidates(ports: list[PortInfo] | None = None) -> list[PortInfo]:
    ports = ports if ports is not None else discover_ports()
    return [p for p in ports if p.likely_elm327]


def identify_vlinker_candidates(ports: list[PortInfo] | None = None) -> list[PortInfo]:
    ports = ports if ports is not None else discover_ports()
    scored: list[PortInfo] = []
    for p in ports:
        blob = f"{p.description} {p.hwid} {p.notes}"
        if VLINKER_DESC_RE.search(blob) or (
            p.likely_elm327 and BT_SERIAL_RE.search(blob)
        ):
            scored.append(p)
    return scored


def infer_adapter_kind(port: PortInfo | None) -> str:
    """Pick factory key from port metadata."""
    if port is None:
        return "mock"
    blob = f"{port.description} {port.hwid} {port.notes}"
    if VLINKER_DESC_RE.search(blob):
        return "vlinker_fd"
    if BT_SERIAL_RE.search(blob) and port.likely_elm327:
        return "vlinker_fd"
    if port.likely_elm327:
        return "elm327"
    return "elm327"
