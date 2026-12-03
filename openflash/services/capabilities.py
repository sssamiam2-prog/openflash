"""Normalize per-vehicle OBD lighting capability metadata for the UI."""

from __future__ import annotations

from typing import Any


CHANNEL_LABELS = {
    "turn_l": "Left turn",
    "turn_r": "Right turn",
    "high_beam_l": "High beam L",
    "high_beam_r": "High beam R",
    "headlight_l": "Low beam L",
    "headlight_r": "Low beam R",
    "fog_l": "Fog L",
    "fog_r": "Fog R",
    "fog_rear": "Rear fog",
    "park_l": "Park L",
    "park_r": "Park R",
    "brake": "Brake",
    "reverse": "Reverse",
    "cargo": "Cargo",
    "bed": "Bed",
    "drl_l": "DRL L",
    "drl_r": "DRL R",
    "side_marker_l": "Side marker L",
    "side_marker_r": "Side marker R",
    "backup_camera": "Backup lamp",
}


def _default_caps() -> dict[str, Any]:
    return {
        "obd_lighting_tx": False,
        "status": "unsupported",
        "summary": "OBD lighting TX is not available for this vehicle in OpenFlash yet.",
        "preferred_bus": "HS-CAN",
        "supported_channels": [],
        "partial_channels": [],
        "unsupported_channels": [],
        "limitations": [],
        "research_notes": [],
        "next_steps": [],
        "mapping_playbook": None,
    }


def normalize_capabilities(profile: dict[str, Any]) -> dict[str, Any]:
    raw = dict(profile.get("capabilities") or {})
    caps = _default_caps()
    caps.update({k: v for k, v in raw.items() if v is not None})
    caps["preferred_bus"] = caps.get("preferred_bus") or profile.get("preferred_bus") or "HS-CAN"
    channels = list(profile.get("channels") or [])
    supported = set(caps.get("supported_channels") or [])
    partial = set(caps.get("partial_channels") or [])
    if "unsupported_channels" in raw:
        unsupported = list(raw.get("unsupported_channels") or [])
    else:
        unsupported = [c for c in channels if c not in supported and c not in partial]
    caps["supported_channels"] = sorted(supported)
    caps["partial_channels"] = sorted(partial)
    caps["unsupported_channels"] = unsupported
    caps["obd_lighting_tx"] = bool(caps.get("obd_lighting_tx")) and bool(supported or partial)
    if caps["obd_lighting_tx"] and caps.get("status") == "unsupported":
        caps["status"] = "live" if supported and not partial else "partial"
    return caps


def capability_banner(profile: dict[str, Any]) -> dict[str, Any]:
    caps = normalize_capabilities(profile)
    status = caps.get("status") or "unsupported"
    title = {
        "live": "OBD lighting ready",
        "partial": "Partial OBD lighting",
        "research": "Research only — not TX-ready",
        "unsupported": "OBD lighting not available",
        "preview_only": "Preview only — no OBD TX map",
    }.get(status, "Vehicle lighting status")
    return {
        "title": title,
        "status": status,
        "summary": caps.get("summary") or "",
        "obd_lighting_tx": caps.get("obd_lighting_tx", False),
        "preferred_bus": caps.get("preferred_bus"),
        "supported_channels": caps.get("supported_channels") or [],
        "partial_channels": caps.get("partial_channels") or [],
        "unsupported_channels": caps.get("unsupported_channels") or [],
        "limitations": caps.get("limitations") or [],
        "research_notes": caps.get("research_notes") or [],
        "next_steps": caps.get("next_steps") or [],
        "mapping_playbook": caps.get("mapping_playbook"),
        "channel_labels": CHANNEL_LABELS,
    }
