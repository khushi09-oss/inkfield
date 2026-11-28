from conftest import local_client

from inkfield.main import create_app
from inkfield.settings import Settings


def test_readiness_succeeds_against_a_real_database(database_url: str) -> None:
    settings = Settings(database_url=database_url, _env_file=None)
    with local_client(create_app(settings)) as client:
        response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
