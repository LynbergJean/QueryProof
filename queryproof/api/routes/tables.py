from fastapi import APIRouter

from ..dependencies import Tables
from ..shapes import TableDetail, TableSummary

router = APIRouter(prefix="/tables", tags=["tables"])


@router.get("")
async def list_tables(controller: Tables) -> list[TableSummary]:
    return await controller.list_tables()


@router.get("/{name}")
async def get_table(name: str, controller: Tables) -> TableDetail:
    return await controller.get_table(name)
