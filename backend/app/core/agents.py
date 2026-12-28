from dataclasses import dataclass

from fastapi import Request
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient
from queryproof.agent import DEFAULT_MODEL, Agent, serializer
from queryproof.database import Database
from queryproof.models import ModelClient
from queryproof.routing import Router, make_router
from queryproof.screening import SCREEN_MODEL, Screener
from queryproof.semantic import Guide
from queryproof.sessions import Helper, make_helper

from app.core.settings import settings


@dataclass
class AgentMaker:
    database: Database
    guide: Guide
    model: ModelClient
    screener: Screener | None = None
    router: Router | None = None
    checkpointer: BaseCheckpointSaver | None = None
    mongo: MongoClient | None = None
    helper: Helper | None = None

    def for_tables(self, tables: list[str]) -> Agent:
        return Agent(
            self.database.limited_to(tables),
            self.guide,
            self.model,
            screener=self.screener,
            router=self.router,
            checkpointer=self.checkpointer,
        )

    def close(self) -> None:
        self.database.close()
        if self.mongo is not None:
            self.mongo.close()


def create_checkpointer(mongo: MongoClient, db_name: str) -> MongoDBSaver:
    return MongoDBSaver(
        mongo,
        db_name=db_name,
        ttl=settings.SAVED_QUESTION_HOURS * 3600,
        serde=serializer(),
    )


def create_agent_maker() -> AgentMaker:
    guide = Guide("all")
    mongo = MongoClient(settings.MONGO_DB_URL, tz_aware=True)
    return AgentMaker(
        Database(guide.tables),
        guide,
        ModelClient(DEFAULT_MODEL),
        Screener(ModelClient(SCREEN_MODEL)),
        make_router(guide),
        create_checkpointer(mongo, settings.MONGO_MAIN_DB_NAME),
        mongo,
        make_helper(),
    )


def get_agent_maker(request: Request) -> AgentMaker:
    return request.app.state.agents
