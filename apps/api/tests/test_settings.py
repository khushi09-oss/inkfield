import pytest
from pydantic import ValidationError

from inkfield.settings import Settings


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INKFIELD_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_database_url_is_hidden_when_printed() -> None:
    settings = Settings(database_url="postgresql+psycopg://u:s3cret-value@h/db", _env_file=None)

    assert "s3cret-value" not in repr(settings)


def test_non_postgresql_url_is_rejected_without_echoing_it() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(database_url="mysql://u:s3cret-value@h/db", _env_file=None)

    assert "s3cret-value" not in str(error.value)


def test_gemini_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ENABLED", "API_KEY", "MODEL"):
        monkeypatch.delenv(f"INKFIELD_GEMINI_{name}", raising=False)

    settings = Settings(database_url="postgresql+psycopg://u:p@h/db", _env_file=None)

    assert settings.gemini_enabled is False
    assert settings.gemini_api_key is None


def test_the_gemini_key_is_hidden_and_a_strange_model_name_is_refused() -> None:
    url = "postgresql+psycopg://u:p@h/db"
    settings = Settings(database_url=url, gemini_api_key="key-value-123", _env_file=None)

    assert "key-value-123" not in repr(settings)
    with pytest.raises(ValidationError):
        Settings(database_url=url, gemini_model="../evil?x=1", _env_file=None)
