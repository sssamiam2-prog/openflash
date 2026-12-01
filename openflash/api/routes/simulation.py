from fastapi import APIRouter

from openflash.api.deps import get_state

router = APIRouter()


@router.get("/simulation")
def status():
    return get_state().simulator.status()


@router.post("/simulation/start")
def start():
    return get_state().simulator.start()


@router.post("/simulation/stop")
def stop():
    return get_state().simulator.stop()
