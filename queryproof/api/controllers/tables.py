from ..services.tables import TableService
from ..shapes import TableDetail, TableSummary


class TableController:
    def __init__(self, service: TableService):
        self.service = service

    async def list_tables(self) -> list[TableSummary]:
        raise NotImplementedError

    async def get_table(self, name: str) -> TableDetail:
        raise NotImplementedError
