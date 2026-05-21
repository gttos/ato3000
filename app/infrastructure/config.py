from pydantic_settings import BaseSettings, SettingsConfigDict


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


settings = Settings()
