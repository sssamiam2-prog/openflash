"""Realtime WebSocket stream for monitor + lighting preview."""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from openflash.api.deps import get_state

logger = logging.getLogger("openflash.api.websocket")
router = APIRouter()


@router.websocket("/ws/live")
async def live_feed(websocket: WebSocket) -> None:
    await websocket.accept()
    st = get_state()
    queue: asyncio.Queue = asyncio.Queue(maxsize=500)
    loop = asyncio.get_running_loop()

    def _on_msg(msg) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, msg.model_dump(mode="json"))
        except Exception:
            pass

    st.monitor.add_listener(_on_msg)
    try:
        while True:
            # Drain burst of messages
            batch = []
            try:
                # Keep this short so lighting chase patterns (sub-150ms steps) stay sequential
                first = await asyncio.wait_for(queue.get(), timeout=0.05)
                batch.append(first)
                while len(batch) < 50:
                    try:
                        batch.append(queue.get_nowait())
                    except asyncio.QueueEmpty:
                        break
            except asyncio.TimeoutError:
                pass

            preview = st.lighting.preview().model_dump(mode="json")
            arm = st.vehicle.status().get("arm") or {}
            preview["live_vehicle_linked"] = bool(arm.get("armed") and arm.get("lighting_tx_enabled"))
            horn = st.horn.preview().model_dump(mode="json")
            conn = st.connection.refresh_state().model_dump(mode="json")
            await websocket.send_json(
                {
                    "type": "tick",
                    "messages": batch,
                    "stats": st.monitor.stats(),
                    "connection": conn,
                    "lighting": preview,
                    "horn": horn,
                    "vehicle": st.vehicle.status(),
                    "recording": st.recorder.status(),
                    "simulation": st.simulator.status(),
                    "discovery": st.discovery.status().model_dump(mode="json"),
                }
            )
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception:
        logger.exception("WebSocket error")
    finally:
        # remove listener — identity based
        try:
            st.monitor._listeners = [cb for cb in st.monitor._listeners if cb is not _on_msg]
        except Exception:
            pass
