import logging

import pytest

from inkfield import worker


def test_the_worker_starts_again_after_a_failure(caplog: pytest.LogCaptureFixture) -> None:
    runs: list[int] = []
    waits: list[float] = []

    def run() -> None:
        runs.append(1)
        if len(runs) < 3:
            raise ConnectionError("postgresql://user:secret@host")

    with caplog.at_level(logging.ERROR):
        worker.keep_running(run, waits.append)

    assert len(runs) == 3
    assert waits == [worker.RESTART_SECONDS] * 2
    assert "ConnectionError" in caplog.text
    assert "secret" not in caplog.text
