from pymongo import AsyncMongoClient

from app.core.settings import settings

client = AsyncMongoClient(settings.MONGO_DB_URL)


async def get_client():
    return client


async def get_db():
    return client[settings.MONGO_MAIN_DB_NAME]


async def get_test_db():
    return client[settings.MONGO_TEST_DB_NAME]


async def close_client():
    await client.close()
