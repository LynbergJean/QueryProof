from pathlib import Path

from psycopg_pool import AsyncConnectionPool

from .settings import Settings

SCHEMA = Path(__file__).with_name("schema.sql")
WAIT_SECONDS = 5


def make_pool(settings: Settings) -> AsyncConnectionPool:
    return AsyncConnectionPool(
        settings.database_url,
        kwargs={"password": settings.database_password},
        min_size=1,
        max_size=10,
        timeout=WAIT_SECONDS,
        open=False,
    )


async def create_tables(pool: AsyncConnectionPool) -> None:
    async with pool.connection() as connection:
        await connection.execute(SCHEMA.read_text())
