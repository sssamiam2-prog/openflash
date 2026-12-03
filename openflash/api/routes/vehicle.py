from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from openflash.api.deps import get_state
from openflash.models.vehicle_control import GestureConfig, LightingCanMap, VehicleArmRequest

router = APIRouter()


class BindBody(BaseModel):
    pattern_id: str | None = None
    pattern_name: str | None = None


class LearnSaveBody(BaseModel):
    save: bool = True


class AssignFrameBody(BaseModel):
    channel: str
    state: Literal["on", "off"] = "on"
    can_id: str
    data_hex: str
    extended: bool = False
    replace: bool = True
    comment: str = ""


class AssignUdsBody(BaseModel):
    channel: str
    did_hex: str
    enable: bool = True


class ProbeBody(BaseModel):
    limit: int = Field(default=80, ge=1, le=400)


@router.get("/vehicle")
def status():
    return get_state().vehicle.status()


@router.post("/vehicle/arm")
def arm(req: VehicleArmRequest):
    try:
        arm_state = get_state().vehicle.arm(req)
        return {"arm": arm_state.model_dump(mode="json"), "status": get_state().vehicle.status()}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/vehicle/disarm")
def disarm():
    return {"arm": get_state().vehicle.disarm().model_dump(mode="json")}


@router.get("/vehicle/gesture")
def gesture():
    return get_state().vehicle.gesture_status().model_dump(mode="json")


@router.post("/vehicle/gesture")
def save_gesture(cfg: GestureConfig):
    return get_state().vehicle.save_gesture(cfg).model_dump(mode="json")


@router.post("/vehicle/gesture/learn/start")
def learn_start():
    return get_state().vehicle.start_learn().model_dump(mode="json")


@router.post("/vehicle/gesture/learn/stop")
def learn_stop(body: LearnSaveBody):
    return get_state().vehicle.stop_learn(save=body.save).model_dump(mode="json")


@router.post("/vehicle/gesture/bind")
def bind(body: BindBody):
    return get_state().vehicle.bind_pattern(body.pattern_id, body.pattern_name).model_dump(mode="json")


@router.get("/vehicle/lighting-map")
def get_map():
    return get_state().vehicle.get_map().model_dump(mode="json")


@router.post("/vehicle/lighting-map")
def save_map(lighting_map: LightingCanMap):
    return get_state().vehicle.save_map(lighting_map).model_dump(mode="json")


@router.post("/vehicle/lighting-map/assign")
def assign_map_frame(body: AssignFrameBody):
    try:
        updated = get_state().vehicle.assign_channel_frame(
            channel=body.channel,
            state=body.state,
            can_id=body.can_id,
            data_hex=body.data_hex,
            extended=body.extended,
            replace=body.replace,
            comment=body.comment,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "map": updated.model_dump(mode="json"),
        "status": get_state().vehicle.status(),
    }


@router.post("/vehicle/lighting-map/assign-uds")
def assign_uds_did(body: AssignUdsBody):
    try:
        updated = get_state().vehicle.assign_uds_did(
            channel=body.channel,
            did_hex=body.did_hex,
            enable=body.enable,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "map": updated.model_dump(mode="json"),
        "status": get_state().vehicle.status(),
    }


@router.post("/vehicle/bcm/probe-dids")
def probe_bcm_dids(body: ProbeBody):
    try:
        result = get_state().vehicle.probe_bcm_dids(limit=body.limit)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"probe": result, "status": get_state().vehicle.status()}
