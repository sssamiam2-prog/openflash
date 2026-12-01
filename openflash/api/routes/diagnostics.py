from fastapi import APIRouter

from openflash import __version__
from openflash.api.deps import get_state
from openflash.database import db
from openflash.hardware.base import AdapterCapabilities

router = APIRouter()


@router.get("/diagnostics")
async def diagnostics():
    st = get_state()
    conn = st.connection.refresh_state()
    caps = []
    if st.connection.adapter:
        caps = sorted(c.value for c in st.connection.adapter.capabilities())
    return {
        "app": "OpenFlash",
        "version": __version__,
        "safety_mode": "vehicle_armed" if st.vehicle.status()["arm"]["armed"] else "simulation_default",
        "connection": conn.model_dump(mode="json"),
        "monitor": st.monitor.stats(),
        "recording": st.recorder.status(),
        "simulation": st.simulator.status(),
        "lighting": st.lighting.preview().model_dump(mode="json"),
        "horn": st.horn.preview().model_dump(mode="json"),
        "vehicle": st.vehicle.status(),
        "adapter_capabilities": caps,
        "recent_logs": await db.recent_diagnostics(30),
        "hal_future": [
            AdapterCapabilities.SOCKETCAN.value,
            "esp32",
            "obdlink",
        ],
    }


@router.get("/health")
def health():
    return {"status": "ok", "app": "OpenFlash", "version": __version__}
