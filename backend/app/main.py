from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.agents import create_agent_maker
from app.core.settings import settings
from app.db.mongo_db import create_client, prepare
from app.routers import admin, appeals, auth, queries, schema_map, sessions


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.mongo = create_client()
    await prepare(app.state.mongo[settings.MONGO_MAIN_DB_NAME])
    app.state.agents = create_agent_maker()
    yield
    app.state.agents.close()
    await app.state.mongo.close()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(queries.router)
app.include_router(schema_map.router)
app.include_router(sessions.router)
app.include_router(appeals.router)


@app.exception_handler(RequestValidationError)
async def hide_inputs(request: Request, error: RequestValidationError) -> JSONResponse:
    details = [{"loc": item["loc"], "msg": item["msg"], "type": item["type"]} for item in error.errors()]
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": details})
