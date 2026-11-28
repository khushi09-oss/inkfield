from alembic import context

from inkfield.infrastructure import documents, schemas  # noqa: F401 - registers tables
from inkfield.infrastructure.database import make_engine, metadata
from inkfield.settings import Settings

target_metadata = metadata


def run_migrations() -> None:
    settings = Settings()
    engine = make_engine(settings.database_url.get_secret_value())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
