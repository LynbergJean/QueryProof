from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.settings import settings
from app.db.mongo_db import create_client, prepare


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.mongo = create_client()
    await prepare(app.state.mongo[settings.MONGO_MAIN_DB_NAME])
    yield
    await app.state.mongo.close()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)
