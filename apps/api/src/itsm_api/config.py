"""Runtime configuration. Secrets come from the environment, never from git."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env",), extra="ignore")

    database_url: str
    database_migrator_url: str
    postgres_superuser_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
