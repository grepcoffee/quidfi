from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # App
    environment: str = "development"
    debug: bool = False
    secret_key: str = "change-me-in-production"
    allowed_origins: list[str] = ["http://localhost:5173"]

    # Database
    database_url: str = "postgresql+asyncpg://quidfi:quidfi@localhost:5432/quidfi"
    database_url_sync: str = "postgresql+psycopg2://quidfi:quidfi@localhost:5432/quidfi"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Session
    session_expire_seconds: int = 60 * 60 * 24 * 30  # 30 days
    session_cookie_name: str = "quidfi_session"
    secure_cookies: bool = False  # set True only when serving over HTTPS

    # Ollama (local AI fallback for PDF parsing)
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"

    # Email (optional)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "noreply@quidfi.local"

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        allowed = {"development", "testing", "production"}
        if v not in allowed:
            raise ValueError(f"environment must be one of {allowed}")
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_development(self) -> bool:
        return self.environment == "development"


settings = Settings()
