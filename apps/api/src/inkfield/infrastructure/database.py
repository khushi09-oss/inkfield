from sqlalchemy import Engine, create_engine, text


def make_engine(url: str) -> Engine:
    """Create an engine. No connection is opened until it is first used."""
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


def ping(engine: Engine) -> None:
    """Raise SQLAlchemyError if the database cannot answer a query."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
