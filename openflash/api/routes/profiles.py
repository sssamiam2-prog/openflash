from fastapi import APIRouter, HTTPException

from openflash.api.deps import get_state
from openflash.models.profile import AppProfile

router = APIRouter()


@router.get("/profiles")
def list_profiles():
    return {"profiles": get_state().profiles.list_profiles()}


@router.get("/profiles/{name}")
def load(name: str):
    try:
        return get_state().profiles.load(name).model_dump(mode="json")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/profiles")
def save(profile: AppProfile):
    path = get_state().profiles.save(profile)
    return {"ok": True, "path": str(path), "name": profile.name}


@router.delete("/profiles/{name}")
def delete(name: str):
    try:
        get_state().profiles.delete(name)
        return {"ok": True}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
