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
