from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ato3000"
    checkpoint_db_url: str = "postgresql://postgres:postgres@localhost:5432/ato3000"
    log_level: str = "INFO"
    worker_poll_interval_seconds: int = 2
    worker_max_attempts: int = 3
    environment: str = "development"

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.environment == "production":
            if not self.openai_api_key:
                raise ValueError("OPENAI_API_KEY is required in production")
            if "localhost" in self.database_url or "localhost" in self.checkpoint_db_url:
                raise ValueError("Database URLs should not use localhost in production")
        return self

settings = Settings()
