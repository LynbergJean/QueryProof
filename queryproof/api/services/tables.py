from ..records import Table
from ..repositories.tables import TableRepository


class TableService:
    def __init__(self, tables: TableRepository):
        self.tables = tables

    async def list_tables(self) -> list[Table]:
        raise NotImplementedError

    async def get_table(self, name: str) -> Table:
        raise NotImplementedError
