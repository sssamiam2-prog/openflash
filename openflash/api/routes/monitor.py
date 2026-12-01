from fastapi import APIRouter
from pydantic import BaseModel, Field

from openflash.api.deps import get_state

router = APIRouter()


class FilterBody(BaseModel):
    ids: list[str | int] | None = None
    search: str | None = None
    group_by_id: bool | None = None


@router.get("/monitor/messages")
def messages(limit: int = 200):
    st = get_state()
    return {
        "messages": st.monitor.snapshot(limit=limit),
        "stats": st.monitor.stats(),
    }


@router.get("/monitor/grouped")
def grouped():
    return {"groups": get_state().monitor.grouped(), "stats": get_state().monitor.stats()}


@router.get("/monitor/stats")
def stats():
    return get_state().monitor.stats()


@router.post("/monitor/filter")
def set_filter(body: FilterBody):
    f = get_state().monitor.set_filter(ids=body.ids, search=body.search, group_by_id=body.group_by_id)
    return {
        "ids": sorted(f.ids),
        "search": f.search,
        "group_by_id": f.group_by_id,
    }


@router.post("/monitor/clear")
def clear():
    get_state().monitor.clear()
    return {"ok": True}
