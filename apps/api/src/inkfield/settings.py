from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# ponytail: assumes a source checkout; pass real environment variables if ever installed elsewhere.
REPOSITORY_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    """Configuration from environment variables, with the root .env file as a local fallback."""

    model_config = SettingsConfigDict(
        env_prefix="INKFIELD_",
        env_file=REPOSITORY_ROOT / ".env",
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: SecretStr

    @field_validator("database_url")
    @classmethod
    def require_postgresql(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("database_url must start with postgresql+psycopg://")
        return value
