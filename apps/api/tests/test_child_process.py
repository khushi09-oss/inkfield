"""The sealed-off process that reads untrusted files."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from inkfield.infrastructure.child_process import ParserFailed, run

MB = 1024 * 1024
LIMIT = 300 * MB


def program(tmp_path: Path, body: str) -> list[str]:
    """A tiny made-up parser that returns what `body` returns."""
    script = tmp_path / "parser.py"
    lines = "\n".join(f"    {line}" for line in body.strip().splitlines())
    script.write_text(
        "import os, time\n"
        "from inkfield.infrastructure.child_process import serve\n"
        f"def parse():\n{lines}\n"
        "serve(parse)\n",
        encoding="utf-8",
    )
    return [str(script)]


def failure(tmp_path: Path, body: str, timeout: float = 30) -> str:
    with pytest.raises(ParserFailed) as caught:
        run(program(tmp_path, body), timeout=timeout, memory=LIMIT)
    return caught.value.reason


def test_the_answer_comes_back(tmp_path: Path) -> None:
    answer = run(program(tmp_path, "return {'pages': 2}"), timeout=30, memory=LIMIT)

    assert answer == {"pages": 2}


def test_it_is_not_given_our_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INKFIELD_DATABASE_URL", "secret")
    monkeypatch.setenv("PGPASSWORD", "secret")
    body = "return {'seen': [k for k in os.environ if k.upper().startswith(('INKFIELD_', 'PG'))]}"

    assert run(program(tmp_path, body), timeout=30, memory=LIMIT) == {"seen": []}


def test_a_modest_amount_of_memory_is_allowed(tmp_path: Path) -> None:
    body = f"return {{'size': len(bytearray({50 * MB}))}}"

    assert run(program(tmp_path, body), timeout=30, memory=LIMIT) == {"size": 50 * MB}


def test_too_much_memory_is_refused(tmp_path: Path) -> None:
    assert failure(tmp_path, f"return {{'size': len(bytearray({600 * MB}))}}") == "over_memory"


def test_a_parser_error_is_reported(tmp_path: Path) -> None:
    assert failure(tmp_path, "raise ValueError('the document says hello')") == "refused"


def test_a_parser_that_cannot_load_is_not_blamed_on_the_file(tmp_path: Path) -> None:
    assert failure(tmp_path, "import not_installed_library") == "crashed"


def test_a_crash_is_reported(tmp_path: Path) -> None:
    assert failure(tmp_path, "os._exit(7)") == "crashed"


def test_a_slow_parser_is_stopped(tmp_path: Path) -> None:
    assert failure(tmp_path, "time.sleep(60)", timeout=2) == "timed_out"


def test_it_stops_itself_if_nobody_is_waiting(tmp_path: Path) -> None:
    environment = {**os.environ, "PARSER_TIMEOUT": "1", "PARSER_MEMORY": str(LIMIT)}
    command = [sys.executable, "-I", *program(tmp_path, "time.sleep(60)")]

    done = subprocess.run(command, env=environment, timeout=30, capture_output=True)  # noqa: S603

    assert done.returncode != 0


def test_stopping_the_parent_does_not_interrupt_the_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, object] = {}
    real = subprocess.run

    def spy(*args: Any, **kwargs: Any) -> Any:
        seen.update(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(subprocess, "run", spy)

    run(program(tmp_path, "return {}"), timeout=30, memory=LIMIT)

    if sys.platform == "win32":
        assert seen["creationflags"] == subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        assert seen["start_new_session"] is True
