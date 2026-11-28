import pytest
from fastapi.testclient import TestClient

from inkfield.main import create_app
from inkfield.settings import Settings

NO_DATABASE = "postgresql+psycopg://nobody:x@127.0.0.1:1/none?connect_timeout=1"


def get_health(peer: str, host: str = "localhost") -> int:
    app = create_app(Settings(database_url=NO_DATABASE, _env_file=None))
    client = TestClient(app, base_url=f"http://{host}", client=(peer, 50000))
    status: int = client.get("/health").status_code
    return status


@pytest.mark.parametrize("peer", ["127.0.0.1", "127.8.9.10", "::1", "::ffff:127.0.0.1"])
def test_this_computer_is_accepted(peer: str) -> None:
    assert get_health(peer) == 200


@pytest.mark.parametrize("peer", ["192.168.1.20", "10.0.0.5", "8.8.8.8", "fe80::1", "testclient"])
def test_other_computers_are_refused(peer: str) -> None:
    assert get_health(peer) == 403


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "localhost:5173", "127.0.0.1:8000"])
def test_local_host_names_are_accepted(host: str) -> None:
    assert get_health("127.0.0.1", host) == 200


@pytest.mark.parametrize("host", ["evil.example", "localhost.evil.example", "192.168.1.20"])
def test_other_host_names_are_refused(host: str) -> None:
    assert get_health("127.0.0.1", host) == 400
