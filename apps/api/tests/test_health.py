from collections.abc import Iterator

import pytest
from conftest import local_client
from fastapi.testclient import TestClient

from inkfield.main import create_app
from inkfield.settings import Settings

# Port 1 has no PostgreSQL server, so connecting fails quickly and for real.
UNREACHABLE = "postgresql+psycopg://nobody:s3cret-value@127.0.0.1:1/none?connect_timeout=1"


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(Settings(database_url=UNREACHABLE, _env_file=None))
    with local_client(app) as test_client:
        yield test_client


def test_liveness_does_not_need_the_database(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_reports_unreachable_database_without_leaking_it(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert "s3cret-value" not in response.text + caplog.text
