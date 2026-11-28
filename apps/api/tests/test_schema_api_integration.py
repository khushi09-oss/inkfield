import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import local_client
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from inkfield.main import create_app
from inkfield.settings import Settings

EXAMPLES = Path(__file__).parent / "examples"
FIRST = {"format_version": 1, "fields": [{"key": "a", "type": "string"}]}
SECOND = {"format_version": 1, "fields": [{"key": "b", "type": "string"}]}


@pytest.fixture
def client(engine: Engine, database_url: str) -> Iterator[TestClient]:
    app = create_app(Settings(database_url=database_url, _env_file=None))
    with local_client(app) as test_client:
        yield test_client


def test_create_version_list_and_read(client: TestClient) -> None:
    created = client.post("/schemas", json={"name": "invoice", "definition": FIRST})
    assert created.status_code == 201
    assert (created.json()["name"], created.json()["version"]) == ("invoice", 1)

    updated = client.post("/schemas/invoice/versions", json={"definition": SECOND})
    assert (updated.status_code, updated.json()["version"]) == (201, 2)

    assert client.get("/schemas").json() == [{"name": "invoice", "latest_version": 2}]
    assert client.get("/schemas/invoice").json()["definition"] == SECOND
    assert [v["version"] for v in client.get("/schemas/invoice/versions").json()] == [1, 2]
    assert client.get("/schemas/invoice/versions/1").json()["definition"] == FIRST


@pytest.mark.parametrize("name", ["invoice", "purchase_order", "lab_report"])
def test_each_example_can_be_saved_with_no_special_code(client: TestClient, name: str) -> None:
    definition = json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))

    response = client.post("/schemas", json={"name": name, "definition": definition})

    assert response.status_code == 201
    assert response.json()["definition"] == definition


def test_an_invalid_new_version_is_not_saved(client: TestClient) -> None:
    client.post("/schemas", json={"name": "invoice", "definition": FIRST})

    response = client.post("/schemas/invoice/versions", json={"definition": {}})

    assert response.status_code == 422
    assert len(client.get("/schemas/invoice/versions").json()) == 1


def test_conflicts_and_missing_things(client: TestClient) -> None:
    body = {"name": "invoice", "definition": FIRST}
    client.post("/schemas", json=body)

    assert client.post("/schemas", json=body).status_code == 409
    assert client.get("/schemas/nope").status_code == 404
    assert client.get("/schemas/invoice/versions/2").status_code == 404
    assert client.post("/schemas/nope/versions", json={"definition": FIRST}).status_code == 404
