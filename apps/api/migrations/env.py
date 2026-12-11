from alembic import context

from inkfield.infrastructure import corrections, documents, readings, schemas  # noqa: F401 - registers tables
from inkfield.infrastructure.database import make_engine, metadata
from inkfield.settings import Settings

target_metadata = metadata


def ours(name: str | None, type_: str, _: object) -> bool:
    """Leave the job queue's tables out when comparing the database with our tables."""
    return not (type_ == "table" and name is not None and name.startswith("procrastinate_"))


def run_migrations() -> None:
    settings = Settings()
    engine = make_engine(settings.database_url.get_secret_value())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, include_name=ours)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
