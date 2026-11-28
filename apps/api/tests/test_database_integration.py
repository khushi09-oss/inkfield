import os

import pytest
from fastapi.testclient import TestClient

from inkfield.main import create_app
from inkfield.settings import Settings

URL = os.environ.get("INKFIELD_TEST_DATABASE_URL")


@pytest.mark.skipif(not URL, reason="INKFIELD_TEST_DATABASE_URL is not set")
def test_readiness_succeeds_against_a_real_database() -> None:
    assert URL
    with TestClient(create_app(Settings(database_url=URL, _env_file=None))) as client:
        response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
