from fastapi import APIRouter

from app.services.tools import TOOLS

router = APIRouter(tags=["Tools"])


@router.get("/tools")
def list_tools():
    return [{"name": t.name, "description": t.description} for t in TOOLS.values()]