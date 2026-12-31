from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", hide_input_in_errors=True)

    APP_NAME: str
    MONGO_DB_URL: str
    MONGO_MAIN_DB_NAME: str
    MONGO_TEST_DB_NAME: str
    JWT_SECRET_KEY: SecretStr
    ACCESS_TOKEN_EXPIRE_MINUTES: int
    QUERY_LIMIT: int
    QUERY_LIMIT_SECONDS: int
    QUERY_MIN_GAP_SECONDS: int
    DAILY_QUESTION_LIMIT: int
    PAUSE_MINUTES: int
    BAN_AFTER_BLOCKS: int
    BAN_WINDOW_HOURS: int
    SAVED_QUESTION_HOURS: int
    SESSION_TOKEN_LIMIT: int


settings = Settings()