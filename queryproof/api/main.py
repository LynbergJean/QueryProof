import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ..semantic import Guide
from .errors import add_error_handlers
from .logs import set_up_logging
from .routes import auth, health, queries, tables, users
from .security import Tokens
from .settings import Settings
from .store import make_pool
from .tracking import add_request_tracking

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await app.state.pool.open()
    logger.info("QueryProof started")
    yield
    await app.state.pool.close()
    logger.info("QueryProof stopped")


def create_app(settings: Settings | None = None) -> FastAPI:
    set_up_logging()
    settings = settings or Settings.from_env()
    app = FastAPI(title="QueryProof", lifespan=lifespan)
    app.state.settings = settings
    app.state.guide = Guide()
    app.state.pool = make_pool(settings)
    app.state.tokens = Tokens(settings.jwt_secret, settings.token_minutes)
    add_error_handlers(app)
    add_request_tracking(app)
    for routes in (health, tables, auth, users, queries):
        app.include_router(routes.router)
    return app
