from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Assumes a source checkout; pass real environment variables if ever installed elsewhere.
REPOSITORY_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    """Configuration from environment variables, with the root .env file as a local fallback."""

    model_config = SettingsConfigDict(
        env_prefix="INKFIELD_",
        env_ignore_empty=True,  # An empty storage folder would mean the repository root.
        env_file=REPOSITORY_ROOT / ".env",
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: SecretStr
    max_upload_mb: int = Field(25, gt=0)
    max_pdf_pages: int = Field(50, gt=0)
    max_image_megapixels: int = Field(50, gt=0)
    check_timeout_seconds: float = Field(10, gt=0)
    storage_dir: Path = REPOSITORY_ROOT / "var" / "documents"
    # Gemini is used only when it is switched on and a key is given. It sends document text to
    # Google, so keep it off until logins and consent exist, and use made-up documents only.
    gemini_enabled: bool = False
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field("gemini-3.5-flash-lite", pattern=r"^[A-Za-z0-9._-]{1,64}$")
    gemini_timeout_seconds: float = Field(30, gt=0)

    @field_validator("storage_dir")
    @classmethod
    def resolve_from_repository(cls, value: Path) -> Path:
        return REPOSITORY_ROOT / value  # An absolute path is kept as it is.

    @field_validator("database_url")
    @classmethod
    def require_postgresql(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("database_url must start with postgresql+psycopg://")
        return value
