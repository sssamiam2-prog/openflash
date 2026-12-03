from fastapi import APIRouter, HTTPException

from openflash.api.deps import get_state

router = APIRouter()


@router.get("/mapping/playbooks")
async def list_playbooks():
    return get_state().mapping.list_playbooks()


@router.get("/mapping/playbooks/{playbook_id}")
async def get_playbook(playbook_id: str):
    try:
        return get_state().mapping.get(playbook_id)
    except FileNotFoundError:
        raise HTTPException(404, f"Playbook not found: {playbook_id}") from None


@router.get("/mapping/for-vehicle/{vehicle_id}")
async def playbooks_for_vehicle(vehicle_id: str):
    lab = get_state().mapping
    return {
        "vehicle_id": vehicle_id,
        "playbooks": lab.for_vehicle(vehicle_id),
        "experimental_candidates": lab.experimental_candidates(vehicle_id),
    }
