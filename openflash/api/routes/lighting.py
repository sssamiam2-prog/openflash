from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from openflash.api.deps import get_state
from openflash.models.lighting import FlashPattern

router = APIRouter()


class ManualBody(BaseModel):
    channel: str
    intensity: float = Field(ge=0.0, le=1.0)


def _with_live(preview: dict) -> dict:
    arm = get_state().vehicle.status().get("arm") or {}
    preview["live_vehicle_linked"] = bool(arm.get("armed") and arm.get("lighting_tx_enabled"))
    return preview


@router.get("/lighting/preview")
def preview():
    return _with_live(get_state().lighting.preview().model_dump(mode="json"))


@router.get("/lighting/patterns")
def patterns():
    return {"patterns": get_state().lighting.list_patterns()}


@router.post("/lighting/patterns")
def upsert(pattern: FlashPattern):
    pattern.execution_mode = "simulation_only"
    return get_state().lighting.upsert_pattern(pattern).model_dump(mode="json")


@router.delete("/lighting/patterns/{pattern_id}")
def delete(pattern_id: str):
    try:
        get_state().lighting.delete_pattern(pattern_id)
        return {"ok": True}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/lighting/play/{pattern_id}")
def play(pattern_id: str):
    try:
        return _with_live(get_state().lighting.play(pattern_id).model_dump(mode="json"))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Pattern not found") from exc


@router.post("/lighting/stop")
def stop():
    return _with_live(get_state().lighting.stop().model_dump(mode="json"))


@router.post("/lighting/manual")
def manual(body: ManualBody):
    try:
        return _with_live(
            get_state().lighting.set_manual(body.channel, body.intensity).model_dump(mode="json")
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail="Unknown channel") from exc


@router.post("/lighting/all-off")
def all_off():
    return _with_live(get_state().lighting.all_off().model_dump(mode="json"))
