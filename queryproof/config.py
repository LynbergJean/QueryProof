"""Settings, read from environment variables or a local .env file."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env_file(path: Path = ROOT / ".env") -> None:
    """Copy KEY=value lines into the environment, without replacing what is set."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        key, separator, value = line.partition("=")
        if separator and value.strip() and not key.lstrip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip())


load_env_file()

ORACLE_DSN = os.environ.get("ORACLE_DSN", "localhost:1521/FREEPDB1")
OWNER = "QUERYPROOF"
READER = "QUERYPROOF_READER"


def secret(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} is not set. Copy .env.example to .env and fill it in.")
    return value
