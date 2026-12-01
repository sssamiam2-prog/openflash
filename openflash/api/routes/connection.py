from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from openflash.api.deps import get_state
from openflash.models.connection import ConnectionRequest

router = APIRouter()


class BusBody(BaseModel):
    can_bus: str


@router.get("/connection")
def get_connection():
    return get_state().connection.refresh_state().model_dump(mode="json")


@router.post("/connection/connect")
async def connect(req: ConnectionRequest):
    # Hard enforce read-only
    req.read_only = True
    try:
        state = await get_state().connection.connect(req)
        return state.model_dump(mode="json")
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/connection/disconnect")
async def disconnect():
    state = await get_state().connection.disconnect()
    return state.model_dump(mode="json")


@router.post("/connection/monitor/start")
def start_monitor():
    try:
        return get_state().connection.start_monitor().model_dump(mode="json")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/connection/monitor/stop")
def stop_monitor():
    return get_state().connection.stop_monitor().model_dump(mode="json")


@router.post("/connection/bus")
def set_bus(body: BusBody):
    try:
        return get_state().connection.set_bus(body.can_bus).model_dump(mode="json")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
