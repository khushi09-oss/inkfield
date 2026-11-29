"""How single values are written. Shared by the definition and result checks."""

import re
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

_KEY = re.compile(r"[a-z][a-z0-9_]{0,63}")
_DECIMAL = re.compile(r"-?[0-9]+(\.[0-9]+)?")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def is_key(value: object) -> bool:
    return isinstance(value, str) and _KEY.fullmatch(value) is not None


def parse_integer(value: object) -> int | None:
    # bool is a subclass of int in Python.
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def parse_decimal(value: object) -> Decimal | None:
    if isinstance(value, str) and _DECIMAL.fullmatch(value):
        return Decimal(value)
    return None


def parse_date(value: object) -> date | None:
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


# Types whose values and limits can be compared.
ORDERED_PARSERS: dict[str, Callable[[object], Any]] = {
    "integer": parse_integer,
    "decimal": parse_decimal,
    "date": parse_date,
}
