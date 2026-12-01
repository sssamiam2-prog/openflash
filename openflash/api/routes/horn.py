from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from openflash.api.deps import get_state
from openflash.models.horn import HornPattern

router = APIRouter()


class MuteBody(BaseModel):
    muted: bool = True


class HonkBody(BaseModel):
    duration_ms: int = Field(default=250, ge=50, le=2000)
    frequency_hz: float = Field(default=420, ge=80, le=2000)


@router.get("/horn/preview")
def preview():
    return get_state().horn.preview().model_dump(mode="json")


@router.get("/horn/patterns")
def patterns():
    return {"patterns": get_state().horn.list_patterns()}


@router.post("/horn/patterns")
def upsert(pattern: HornPattern):
    pattern.execution_mode = "simulation_only"
    try:
        return get_state().horn.upsert_pattern(pattern).model_dump(mode="json")
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.delete("/horn/patterns/{pattern_id}")
def delete(pattern_id: str):
    try:
        get_state().horn.delete_pattern(pattern_id)
        return {"ok": True}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/horn/play/{pattern_id}")
def play(pattern_id: str):
    try:
        return get_state().horn.play(pattern_id).model_dump(mode="json")
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Pattern not found") from exc


@router.post("/horn/stop")
def stop():
    return get_state().horn.stop().model_dump(mode="json")


@router.post("/horn/honk")
def honk(body: HonkBody):
    return get_state().horn.manual_honk(
        duration_ms=body.duration_ms,
        frequency_hz=body.frequency_hz,
    ).model_dump(mode="json")


@router.post("/horn/mute")
def mute(body: MuteBody):
    return get_state().horn.set_muted(body.muted).model_dump(mode="json")
