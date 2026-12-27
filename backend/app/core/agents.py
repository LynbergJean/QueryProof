from dataclasses import dataclass

from fastapi import Request
from queryproof.agent import DEFAULT_MODEL, Agent
from queryproof.database import Database
from queryproof.models import ModelClient
from queryproof.semantic import Guide


@dataclass
class AgentMaker:
    database: Database
    guide: Guide
    model: ModelClient

    def for_tables(self, tables: list[str]) -> Agent:
        return Agent(self.database.limited_to(tables), self.guide, self.model)

    def close(self) -> None:
        self.database.close()


def create_agent_maker() -> AgentMaker:
    guide = Guide("all")
    return AgentMaker(Database(guide.tables), guide, ModelClient(DEFAULT_MODEL))


def get_agent_maker(request: Request) -> AgentMaker:
    return request.app.state.agents
