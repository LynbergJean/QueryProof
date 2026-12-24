import os
from dataclasses import dataclass, field

from ..config import secret

SHORTEST_SECRET = 32


@dataclass(frozen=True)
class Settings:
    database_url: str
    database_password: str = field(repr=False)
    jwt_secret: str = field(repr=False)
    token_minutes: int = 30
    max_active_queries: int = 3

    def __post_init__(self):
        if len(self.jwt_secret) < SHORTEST_SECRET:
            raise SystemExit(
                f"JWT_SECRET needs at least {SHORTEST_SECRET} characters. "
                "Make one with: openssl rand -hex 32"
            )

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get(
                "APP_DATABASE_URL", "postgresql://queryproof@localhost:5432/queryproof"
            ),
            database_password=secret("QP_APP_PASSWORD"),
            jwt_secret=secret("JWT_SECRET"),
        )
