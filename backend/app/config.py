"""Application configuration from environment variables."""

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Database
    database_url: str = "sqlite+aiosqlite:///./cakemate_dev.db"

    # For testing with SQLite
    test_database_url: str = "sqlite+aiosqlite:///./test.db"

    # Auth
    secret_key: str = "dev-secret-not-for-production"
    google_client_id: str = ""
    google_client_secret: str = ""

    # App
    domain: str = "localhost"
    debug: bool = True

    model_config = {"env_file": ".env", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
