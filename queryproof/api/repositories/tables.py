from ...semantic import Guide
from ..records import Table


class TableRepository:
    def __init__(self, guide: Guide):
        self.guide = guide

    async def find_all(self) -> list[Table]:
        raise NotImplementedError

    async def find(self, name: str) -> Table | None:
        raise NotImplementedError
