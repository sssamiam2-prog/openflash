from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from openflash.api.deps import get_state
from openflash.models.discovery import (
    DiscoveryAssignRequest,
    DiscoveryMarkRequest,
    DiscoveryStartRequest,
)

router = APIRouter()


class BatchBody(BaseModel):
    max_steps: int = Field(default=80, ge=1, le=400)


class PulseBody(BaseModel):
    # How many ON/OFF flashes for the current DID before the user reports
    repeats: int = Field(default=1, ge=1, le=8)


@router.get("/discovery")
def discovery_status():
    return get_state().discovery.status().model_dump(mode="json")


@router.post("/discovery/start")
def discovery_start(req: DiscoveryStartRequest):
    try:
        return get_state().discovery.start(req).model_dump(mode="json")
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/discovery/pulse")
def discovery_pulse(body: PulseBody = PulseBody()):
    try:
        return get_state().discovery.pulse_next(repeats=body.repeats).model_dump(mode="json")
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/discovery/replay")
def discovery_replay(body: PulseBody = PulseBody()):
    """Re-flash the current DID without advancing — for walkers who missed it."""
    try:
        return get_state().discovery.replay_current(repeats=body.repeats).model_dump(mode="json")
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/discovery/mark")
def discovery_mark(req: DiscoveryMarkRequest):
    try:
        return get_state().discovery.mark(req).model_dump(mode="json")
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/discovery/batch")
def discovery_batch(body: BatchBody):
    try:
        return get_state().discovery.run_batch(max_steps=body.max_steps).model_dump(mode="json")
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/discovery/assign")
def discovery_assign(req: DiscoveryAssignRequest):
    try:
        return get_state().discovery.assign_hit(req)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/discovery/stop")
def discovery_stop():
    return get_state().discovery.stop().model_dump(mode="json")
