from functools import lru_cache
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://riskpilot:riskpilot_dev@localhost:5432/riskpilot"
    auto_create_tables: bool = False
    groq_api_key: SecretStr = SecretStr("")
    approval_key: SecretStr = SecretStr("")
    api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-120b"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

@lru_cache
def get_settings() -> Settings:
    return Settings()
