from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from openflash.api.deps import get_state

router = APIRouter()


class StartBody(BaseModel):
    name: str | None = None
    bus: str = "UNKNOWN"
    max_messages: int = 100_000


class CompareBody(BaseModel):
    a_id: str
    b_id: str


@router.get("/recordings")
async def list_recordings():
    return {"recordings": await get_state().recorder.list_recordings()}


@router.get("/recordings/status")
def status():
    return get_state().recorder.status()


@router.post("/recordings/start")
def start(body: StartBody):
    try:
        return get_state().recorder.start(name=body.name, bus=body.bus, max_messages=body.max_messages)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/recordings/stop")
async def stop():
    try:
        return await get_state().recorder.stop()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/recordings/{recording_id}/stats")
def stats(recording_id: str):
    try:
        return get_state().recorder.stats_for(recording_id).model_dump(mode="json")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/recordings/{recording_id}/export")
def export(recording_id: str, fmt: str = "json"):
    try:
        path = get_state().recorder.export(recording_id, fmt=fmt)
        return FileResponse(path, filename=path.name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/recordings/compare")
def compare(body: CompareBody):
    try:
        return get_state().recorder.compare(body.a_id, body.b_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
