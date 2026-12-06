"""The built-in invoice definition."""

import json
from importlib import resources
from typing import Any

INVOICE_DEFINITION: dict[str, Any] = json.loads(
    resources.files("inkfield.domain").joinpath("invoice.json").read_text("utf-8")
)
