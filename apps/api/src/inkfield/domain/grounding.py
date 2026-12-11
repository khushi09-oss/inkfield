"""Keep only what the document says. A model can invent a value that looks perfectly valid.

A value counts when the same thing is written somewhere in the text: the same words, the same
number in any common notation, or a date that can only be read that way. This shows the value
is on the page, not that it is in the right field, so a person should still check it.
"""

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from inkfield.domain.extract_rules import CURRENCY_SYMBOLS, dates_in
from inkfield.domain.reading import Page

_NOT_FOUND: dict[str, Any] = {"status": "not_found", "value": None}


def ground(
    spec: Mapping[str, Any],
    entry: Mapping[str, Any],
    pages: Sequence[Page],
    types: Mapping[str, Any],
) -> dict[str, Any] | None:
    """The entry with anything not in the document removed, or `None` if nothing is left."""
    kind, value = spec["type"], entry.get("value")
    if entry.get("status") != "found":
        return None
    if kind == "object" and isinstance(value, Mapping):
        parts = {}
        for field in types[spec["use"]] if "use" in spec else spec["fields"]:
            part = value.get(field["key"], _NOT_FOUND)
            parts[field["key"]] = ground(field, part, pages, types) or dict(_NOT_FOUND)
        if all(part["status"] == "not_found" for part in parts.values()):
            return None
        return {**entry, "value": parts}
    if kind == "array" and isinstance(value, list):
        items = [kept for item in value if (kept := ground(spec["items"], item, pages, types))]
        return {**entry, "value": items} if items else None
    if not isinstance(value, str):
        return dict(entry)
    for page in pages:
        if _says(spec, value, page.text):
            return {**entry, "source": {"page": page.number}}
    return None


def _says(spec: Mapping[str, Any], value: str, text: str) -> bool:
    if spec.get("format") == "currency_code":
        symbols = [symbol for symbol, code in CURRENCY_SYMBOLS.items() if code == value]
        return bool(re.search(rf"\b{re.escape(value)}\b", text)) or any(s in text for s in symbols)
    if spec["type"] in ("decimal", "integer"):
        try:
            wanted = abs(Decimal(value))
        except InvalidOperation:
            return False
        return wanted in _numbers(text)
    if spec["type"] == "date":
        return value in dates_in(text)
    wanted_words = _words(value)
    return bool(wanted_words.strip()) and wanted_words in _words(text)


def _words(text: str) -> str:
    """Just the words, so line breaks and punctuation do not matter."""
    return f" {' '.join(re.findall(r'\w+', text.casefold()))} "


def _numbers(text: str) -> set[Decimal]:
    found = set()
    for written in re.findall(r"\d(?:[\d.,]*\d)?", text):
        # 1,234.50 and 1,18,000.00 use commas for thousands; 1.234,50 is the other way round.
        if re.fullmatch(r"\d{1,3}(\.\d{3})*,\d{1,2}", written):
            written = written.replace(".", "").replace(",", ".")
        try:
            found.add(Decimal(written.replace(",", "")))
        except InvalidOperation:
            continue  # Something like 1.2.3.
    return found
