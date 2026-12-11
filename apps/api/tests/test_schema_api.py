"""Requests that must be refused before the database is needed."""

import json
from collections.abc import Iterator

import pytest
from conftest import local_client
from fastapi.testclient import TestClient

from inkfield.main import create_app
from inkfield.settings import Settings

NO_DATABASE = "postgresql+psycopg://nobody:x@127.0.0.1:1/none?connect_timeout=1"
JSON = {"content-type": "application/json"}
VALID = {"format_version": 1, "fields": [{"key": "a", "type": "string"}]}


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(Settings(database_url=NO_DATABASE, _env_file=None))
    with local_client(app) as test_client:
        yield test_client


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded", None])
def test_saving_requires_the_json_content_type(
    client: TestClient, content_type: str | None
) -> None:
    headers = {"content-type": content_type} if content_type else {}
    body = json.dumps({"name": "a", "definition": VALID})

    assert client.post("/schemas", content=body, headers=headers).status_code == 415
    assert client.post("/schemas/a/versions", content=body, headers=headers).status_code == 415


def test_large_requests_are_refused(client: TestClient) -> None:
    body = b" " * (100 * 1024 + 1)

    assert client.post("/schemas", content=body, headers=JSON).status_code == 413
    chunks = iter([body[:60_000], body[60_000:]])
    assert client.post("/schemas", content=chunks, headers=JSON).status_code == 413


def test_an_invalid_schema_lists_every_problem(client: TestClient) -> None:
    definition = {"format_version": 1, "fields": [{"key": "A", "type": "nope"}]}

    response = client.post("/schemas", json={"name": "Bad Name", "definition": definition})

    assert response.status_code == 422
    assert [(p["location"], p["code"]) for p in response.json()["problems"]] == [
        ("name", "invalid_key"),
        ("definition.fields[0].key", "invalid_key"),
        ("definition.fields[0].type", "unknown_type"),
    ]


def test_a_very_broken_schema_gets_a_short_reply(client: TestClient) -> None:
    definition = {"format_version": 1, "fields": [0] * 5000}

    response = client.post("/schemas", json={"name": "a", "definition": definition})

    assert response.status_code == 422
    problems = response.json()["problems"]
    assert len(problems) == 101
    assert problems[-1]["code"] == "too_many_problems"
    assert len(response.content) < 20_000


@pytest.mark.parametrize(
    "body",
    [
        "{",
        "[]",
        "{}",
        '{"name": "a"}',
        '{"name": 1, "definition": {}}',
        '{"name": "a", "definition": {}, "\\ud800": 1}',
        '{"name": "a", "definition": NaN}',
        '{"name": "\\ud800", "definition": 1}',
        "[" * 50_000,
        '{"name": "a", "definition": ' + "1" * 10_000 + "}",
    ],
    ids=range(10),
)
def test_hostile_bodies_get_a_client_error(client: TestClient, body: str) -> None:
    response = client.post("/schemas", content=body, headers=JSON)

    assert response.status_code in {400, 422}


@pytest.mark.parametrize(
    "path",
    ["/schemas/a%00b", "/schemas/UPPER", "/schemas/a%00b/versions", "/schemas/a%00b/versions/1"],
)
def test_names_that_cannot_exist_are_not_found(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("number", ["0", "99999999999999999999", "one"])
def test_impossible_version_numbers_are_rejected(client: TestClient, number: str) -> None:
    assert client.get(f"/schemas/a/versions/{number}").status_code == 422


def test_other_websites_are_given_no_permission(client: TestClient) -> None:
    response = client.options(
        "/schemas",
        headers={"origin": "https://evil.example", "access-control-request-method": "POST"},
    )

    assert "access-control-allow-origin" not in response.headers


def test_there_is_no_way_to_change_or_delete(client: TestClient) -> None:
    assert client.delete("/schemas/a").status_code == 405
    assert client.put("/schemas/a", json={}).status_code == 405
    assert client.delete("/schemas/a/versions/1").status_code == 405


def test_an_unreachable_database_is_reported_as_unavailable(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    responses = [
        client.get("/schemas"),
        client.post("/schemas", json={"name": "a", "definition": VALID}),
    ]

    for response in responses:
        assert response.status_code == 503
        assert response.json() == {"detail": "The database is unavailable."}
    assert "nobody" not in caplog.text
