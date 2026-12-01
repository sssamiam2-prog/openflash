from fastapi import APIRouter

from openflash.api.deps import get_state

router = APIRouter()


@router.get("/ports")
def list_ports():
    return get_state().connection.list_ports()
