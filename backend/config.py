from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    # Supabase connection string, or "memory" to keep everything in memory (tests and local preview)
    database_url: str = "memory"

    # Sign-in. An empty team passcode means the team page needs no passcode; the Admin page always needs its password
    team_passcode: str = ""
    admin_password: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_days: int = 7  # long enough to cover the camp

    # CORS (comma-separated to allow more than one site)
    frontend_url: str = "http://localhost:3000"

    # Ezra: models are tried in this order; a provider with no key is skipped
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    openrouter_api_key: str = ""
    # chosen by scripts/model_test.py on 30 Nov 2026: both answered 9 of 9 with sources; Haiku was the faster
    openrouter_model: str = "anthropic/claude-haiku-5.5"
    openrouter_backup_model: str = "qwen/qwen3.8-flash"
    ai_timeout_seconds: int = 8

    model_config = SettingsConfigDict(env_file=".env")


@lru_cache()
def get_settings() -> Settings:
    return Settings()
