from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    APP_NAME: str
    MONGO_DB_URL: str
    MONGO_MAIN_DB_NAME: str
    MONGO_TEST_DB_NAME: str


settings = Settings()