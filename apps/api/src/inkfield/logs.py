"""Log set-up shared by the API and the worker."""

import logging


def write_log_lines(*names: str) -> None:
    """Show information lines from these loggers. Uvicorn configures only its own."""
    for name in names:
        package = logging.getLogger(name)
        package.setLevel(logging.INFO)
        if not package.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(levelname)s: %(name)s: %(message)s"))
            package.addHandler(handler)
