from alembic import context

from inkfield.infrastructure.database import make_engine
from inkfield.settings import Settings

# No models exist yet. Set this to the declarative base metadata with the first model.
target_metadata = None


def run_migrations() -> None:
    settings = Settings()
    engine = make_engine(settings.database_url.get_secret_value())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
