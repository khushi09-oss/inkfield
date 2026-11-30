from sqlalchemy import Engine, inspect


def test_the_queue_tables_exist_after_migration(engine: Engine) -> None:
    assert "procrastinate_jobs" in inspect(engine).get_table_names()
