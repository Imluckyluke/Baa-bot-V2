from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import List


class Settings(BaseSettings):
    BOT_TOKEN: str
    OPERATOR_IDS: List[int] = []
    DATABASE_URL: str = "postgresql+asyncpg://baabot:baabot@db:5432/baabot"
    REDIS_URL: str = "redis://redis:6379/0"
    LOG_LEVEL: str = "INFO"

    @field_validator("OPERATOR_IDS", mode="before")
    @classmethod
    def parse_ids(cls, v):
        if isinstance(v, str):
            v = v.strip("[]")
            return [int(x.strip()) for x in v.split(",") if x.strip()]
        return v

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def fix_url(cls, v):
        if isinstance(v, str):
            if v.startswith("postgres://"):
                v = v.replace("postgres://", "postgresql+asyncpg://", 1)
            elif v.startswith("postgresql://") and "+asyncpg" not in v:
                v = v.replace("postgresql://", "postgresql+asyncpg://", 1)
        return v

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
