from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from openflash.api.deps import get_state

router = APIRouter()


class SelectVehicleRequest(BaseModel):
    id: str = Field(..., min_length=1)


class LightLayoutRequest(BaseModel):
    light_map: dict[str, Any]
    extras: dict[str, Any] | None = None


@router.get("/vehicles")
def list_vehicles():
    st = get_state()
    return {
        "vehicles": st.vehicles.list_vehicles(),
        "active_id": st.vehicles.active_id(),
    }


@router.get("/vehicles/active")
def get_active():
    return get_state().vehicles.get()


@router.get("/vehicles/{vehicle_id}")
def get_vehicle(vehicle_id: str):
    try:
        return get_state().vehicles.get(vehicle_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/vehicles/active")
def set_active(req: SelectVehicleRequest):
    try:
        return get_state().vehicles.set_active(req.id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/vehicles/{vehicle_id}/light-layout")
def save_light_layout(vehicle_id: str, body: LightLayoutRequest):
    try:
        return get_state().vehicles.save_light_layout(
            vehicle_id,
            light_map=body.light_map,
            extras=body.extras,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
