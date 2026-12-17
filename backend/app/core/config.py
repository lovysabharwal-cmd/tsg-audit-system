from functools import lru_cache

from pydantic import field_validator
from typing import Annotated

from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables or a .env file. No secrets in code."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "TSG Smart Audit Management System"
    APP_ENV: str = "development"
    SECRET_KEY: str
    DATABASE_URL: str
    ACCESS_TOKEN_MINUTES: int = 30
    REFRESH_TOKEN_DAYS: int = 14
    RESET_TOKEN_MINUTES: int = 30
    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    STORAGE_BACKEND: str = "local"
    LOCAL_STORAGE_DIR: str = "./storage"
    S3_BUCKET: str = ""
    S3_REGION: str = ""
    S3_ENDPOINT_URL: str = ""
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    MAX_UPLOAD_MB: int = 25

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def split_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator("SECRET_KEY")
    @classmethod
    def strong_secret(cls, v: str, info):
        if len(v) < 32 or v == "change-me":
            raise ValueError("SECRET_KEY must be set to a random value of at least 32 characters")
        return v

    @property
    def is_dev(self) -> bool:
        return self.APP_ENV in ("development", "test")


@lru_cache
def get_settings() -> Settings:
    return Settings()
