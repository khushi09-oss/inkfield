from sqlalchemy import Engine, MetaData, create_engine, text

# Every table is registered here so migrations can compare against it.
metadata = MetaData(naming_convention={"pk": "pk_%(table_name)s"})


def make_engine(url: str) -> Engine:
    """Create an engine. No connection is opened until it is first used."""
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
        hide_parameters=True,  # Errors and logs must not carry stored values.
    )


def ping(engine: Engine) -> None:
    """Raise SQLAlchemyError if the database cannot answer a query."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
