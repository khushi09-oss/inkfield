"""The Gemini connection, against a small local server that stands in for Google."""

import json
import threading
import time
from collections.abc import Callable, Iterator
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from inkfield.domain.ai_fields import FinderError
from inkfield.infrastructure.gemini import Gemini

Reply = Callable[[BaseHTTPRequestHandler], None]
seen: list[dict[str, Any]] = []


def answer_with(text: str) -> Reply:
    def reply(handler: BaseHTTPRequestHandler) -> None:
        body = json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()
        handler.send_response(200)
        handler.end_headers()
        handler.wfile.write(body)

    return reply


def status(code: int, location: str | None = None) -> Reply:
    def reply(handler: BaseHTTPRequestHandler) -> None:
        handler.send_response(code)
        if location:
            handler.send_header("location", location)
        handler.end_headers()

    return reply


@pytest.fixture
def server() -> Iterator[Callable[[Reply], str]]:
    """Start a server that runs `reply` for each request. Returns its address."""
    servers: list[HTTPServer] = []

    def start(reply: Reply) -> str:
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["content-length"])
                seen.append(
                    {"path": self.path, "key": self.headers["x-goog-api-key"]}
                    | json.loads(self.rfile.read(length))
                )
                reply(self)

            def log_message(self, *args: Any) -> None:
                pass

        http = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        servers.append(http)
        return f"http://127.0.0.1:{http.server_port}"

    seen.clear()
    yield start
    for http in servers:
        http.shutdown()
        http.server_close()


def test_an_answer_cut_off_half_way_is_a_plain_failure(server: Callable[[Reply], str]) -> None:
    def cut_off(handler: BaseHTTPRequestHandler) -> None:
        # A chunk that promises 0x500 bytes, sends one, and hangs up.
        handler.wfile.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n500\r\n{")
        handler.close_connection = True

    url = server(cut_off)

    with pytest.raises(FinderError):
        Gemini("the-key", "some-model", 5, url).find("What is the total?")


def test_the_question_goes_out_and_the_json_answer_comes_back(
    server: Callable[[Reply], str],
) -> None:
    url = server(answer_with('{"total": "5.00"}'))

    result = Gemini("the-key", "some-model", 5, url).find("What is the total?")

    assert result == {"total": "5.00"}
    request = seen[0]
    assert request["path"] == "/models/some-model:generateContent"
    assert request["key"] == "the-key"  # In a header, not in the address.
    assert request["contents"][0]["parts"][0]["text"] == "What is the total?"
    assert request["generationConfig"]["responseMimeType"] == "application/json"


@pytest.mark.parametrize("code", [400, 403, 429, 500])
def test_an_error_from_google_is_a_safe_message(server: Callable[[Reply], str], code: int) -> None:
    url = server(status(code))

    with pytest.raises(FinderError) as error:
        Gemini("the-key", "m", 5, url).find("q")

    assert str(code) in str(error.value)
    assert "the-key" not in str(error.value)


@pytest.mark.parametrize("text", ["not json", "", "[1,", '"just a string'])
def test_an_answer_that_is_not_json_is_refused(server: Callable[[Reply], str], text: str) -> None:
    with pytest.raises(FinderError):
        Gemini("k", "m", 5, server(answer_with(text))).find("q")


def test_an_unexpected_shape_is_refused(server: Callable[[Reply], str]) -> None:
    def odd(handler: BaseHTTPRequestHandler) -> None:
        handler.send_response(200)
        handler.end_headers()
        handler.wfile.write(b'{"candidates": []}')

    with pytest.raises(FinderError):
        Gemini("k", "m", 5, server(odd)).find("q")


def test_a_redirect_is_not_followed_so_the_key_stays_put(
    server: Callable[[Reply], str],
) -> None:
    elsewhere = server(answer_with('{"ok": 1}'))
    url = server(status(307, elsewhere + "/models/m:generateContent"))
    seen.clear()

    with pytest.raises(FinderError):
        Gemini("the-key", "m", 5, url).find("q")

    assert len(seen) == 1  # Only the first server was ever asked.


def test_a_slow_server_gives_up(server: Callable[[Reply], str]) -> None:
    def slow(handler: BaseHTTPRequestHandler) -> None:
        time.sleep(2)

    started = time.monotonic()
    with pytest.raises(FinderError):
        Gemini("k", "m", 0.3, server(slow)).find("q")

    assert time.monotonic() - started < 1.5


def test_nothing_is_listening() -> None:
    with pytest.raises(FinderError):
        Gemini("k", "m", 1, "http://127.0.0.1:9").find("q")


def test_amounts_keep_the_digits_gemini_sent(server: Callable[[Reply], str]) -> None:
    url = server(answer_with('{"total": 168.00, "big": 12345678901234567.89}'))

    result = Gemini("k", "m", 5, url).find("q")

    assert result == {"total": Decimal("168.00"), "big": Decimal("12345678901234567.89")}
    assert str(result["total"]) == "168.00"
