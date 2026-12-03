"""LAN / host readiness info for phone + OBD setup."""

from __future__ import annotations

import io
import socket
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from openflash import __version__
from openflash.api.deps import get_state
from openflash.config import settings
from openflash.hardware.discovery import discover_ports, identify_elm_candidates, identify_vlinker_candidates
from openflash.services import public_access

router = APIRouter()


class PublicBaseBody(BaseModel):
    url: str = Field(default="", description="https://….trycloudflare.com or empty to clear")


def _lan_ipv4() -> list[str]:
    ips: list[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip.startswith("127."):
                continue
            if ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    # Fallback: UDP trick to pick the outbound interface
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if not ip.startswith("127.") and ip not in ips:
            ips.insert(0, ip)
    except OSError:
        pass
    return ips


@router.get("/host")
def host_info(request: Request):
    st = get_state()
    ports = discover_ports()
    vlinker = identify_vlinker_candidates(ports)
    elm = identify_elm_candidates(ports)
    conn = st.connection.refresh_state()
    configured = st.vehicle.status()["map"]["configured_channels"]
    ips = _lan_ipv4()
    port = request.url.port or settings.port
    phone_urls = [f"http://{ip}:{port}/m" for ip in ips]
    scout_urls = [f"http://{ip}:{port}/m#scout" for ip in ips]
    public_base = public_access.get_public_base_url()
    public_scout = public_access.scout_url()
    public_phone = public_access.phone_url()
    if public_scout:
        scout_urls = [public_scout] + scout_urls
    if public_phone:
        phone_urls = [public_phone] + phone_urls
    status = getattr(conn.status, "value", str(conn.status))
    connected = status in {"connected", "monitoring", "simulation"}
    monitoring = status == "monitoring"
    checklist = {
        "server_reachable": True,
        "password_gate": bool((settings.access_password or "").strip()),
        "serial_ports_seen": len(ports) > 0,
        "obd_candidate_seen": bool(vlinker or elm),
        "adapter_connected": connected,
        "monitoring": monitoring,
        "lighting_map_ready": len(configured) > 0,
        "vehicle_tx_armed": bool(st.vehicle.status()["arm"]["armed"]),
        "public_tunnel": bool(public_base),
    }
    adapter = conn.adapter
    return {
        "app": "OpenFlash",
        "version": __version__,
        "bind_host": settings.host,
        "port": settings.port,
        "lan_ips": ips,
        "phone_urls": phone_urls,
        "scout_urls": scout_urls,
        "desktop_urls": [f"http://{ip}:{port}/" for ip in ips],
        "public_base_url": public_base or None,
        "public_scout_url": public_scout,
        "public_phone_url": public_phone,
        "password_required": checklist["password_gate"],
        "ports": {
            "count": len(ports),
            "obd_candidates": len(vlinker) + len(elm),
            "vlinker_candidates": [p.device for p in vlinker],
            "elm_candidates": [p.device for p in elm],
        },
        "connection": {
            "status": status,
            "connected": connected,
            "monitoring": monitoring,
            "adapter": adapter.adapter_type if adapter else None,
            "port": adapter.port if adapter else None,
        },
        "lighting_map": {
            "configured_channels": configured,
            "ready_for_tx": len(configured) > 0,
        },
        "checklist": checklist,
        "next_steps": _next_steps(checklist),
        "github_pages_hint": "https://sssamiam2-prog.github.io/openflash/",
    }


@router.post("/host/public-base")
def set_public_base(body: PublicBaseBody):
    try:
        url = public_access.set_public_base_url(body.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "public_base_url": url or None,
        "public_scout_url": public_access.scout_url(),
        "public_phone_url": public_access.phone_url(),
    }


@router.get("/host/qr")
def host_qr(
    request: Request,
    target: Literal["scout", "phone", "desktop"] = Query(default="scout"),
    ip: str | None = Query(default=None, description="Optional LAN IP; default first non-loopback"),
):
    """PNG QR code that opens the phone / Scout UI on this host."""
    try:
        import qrcode
    except ImportError as exc:
        raise HTTPException(
            status_code=500,
            detail="qrcode package not installed — run: pip install 'qrcode[pil]'",
        ) from exc

    # Prefer public tunnel URL so QR works off the home Wi‑Fi
    public = public_access.get_public_base_url()
    if public and not ip:
        if target == "scout":
            url = f"{public}/m#scout"
        elif target == "desktop":
            url = f"{public}/"
        else:
            url = f"{public}/m"
    else:
        ips = _lan_ipv4()
        if ip:
            if ip not in ips and not ip.startswith("127."):
                ips = [ip] + ips
            elif ip in ips:
                ips = [ip] + [x for x in ips if x != ip]
        if not ips:
            ips = ["127.0.0.1"]

        port = request.url.port or settings.port
        chosen = ips[0]
        if target == "scout":
            url = f"http://{chosen}:{port}/m#scout"
        elif target == "desktop":
            url = f"http://{chosen}:{port}/"
        else:
            url = f"http://{chosen}:{port}/m"

    img = qrcode.make(url, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(
        content=buf.getvalue(),
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-OpenFlash-QR-URL": url,
        },
    )


def _next_steps(checklist: dict[str, bool]) -> list[str]:
    steps: list[str] = []
    if not checklist["serial_ports_seen"]:
        steps.append("Plug in USB OBD or pair Bluetooth OBD in Windows, then Refresh ports.")
    elif not checklist["obd_candidate_seen"]:
        steps.append("Select the COM port for your dongle (★ marks likely OBD adapters).")
    if not checklist["adapter_connected"]:
        steps.append("Click Connect (vLinker FD for Ford MS-CAN, or ELM327 for USB).")
    if checklist["adapter_connected"] and not checklist["monitoring"]:
        steps.append("Click Start monitor to capture bus traffic.")
    if not checklist["lighting_map_ready"]:
        steps.append(
            "On Vehicle control: select a monitor frame → assign it to a light channel ON/OFF to build the TX map."
        )
    if checklist["lighting_map_ready"] and not checklist["vehicle_tx_armed"]:
        steps.append("Arm Vehicle control (checkboxes) only after verifying frames on YOUR truck.")
    if not checklist.get("public_tunnel"):
        steps.append(
            "Off-network Light Scout: run scripts/Start-PublicTunnel.ps1 (Cloudflare) then scan the QR — "
            "or paste the tunnel HTTPS URL under Public access."
        )
    if not steps:
        steps.append("Ready — phone UI is at /m (LAN or public tunnel); lighting TX can be armed if intended.")
    return steps
