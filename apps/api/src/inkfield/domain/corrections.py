"""A person's correction to one field. It wins over what the rules or a model found."""

from typing import Any

from inkfield.domain.definition import storable
from inkfield.domain.issues import Issue
from inkfield.domain.result import check_result

METHOD = "person"
MAX_VALUE = 2_000
# Single values only. Groups (a seller) and lists (line items) cannot be corrected yet.
_EDITABLE = {"string", "date", "decimal"}
_HOW_TO_WRITE = {
    "date": "Enter a date as YYYY-MM-DD, such as 2026-03-05.",
    "decimal": "Enter a number such as 1250.00, without commas or currency symbols.",
}


def editable_field(definition: dict[str, Any], key: str) -> dict[str, Any] | None:
    for spec in definition["fields"]:
        if spec["key"] == key and spec["type"] in _EDITABLE:
            return dict(spec)
    return None


def clean_value(value: str | None) -> str | None:
    """Nothing but spaces means "this is not on the document"."""
    return (value or "").strip() or None


def corrected_entry(value: str | None) -> dict[str, Any]:
    status = "found" if value is not None else "not_found"
    return {"status": status, "value": value, "method": METHOD}


def check_correction(spec: dict[str, Any], value: str | None) -> list[Issue]:
    """Why this value cannot be saved. An empty list means it can."""
    key = spec["key"]
    if value is None:
        return []
    if len(value) > MAX_VALUE:
        return [Issue(key, "too_long", f"Use at most {MAX_VALUE} characters.")]
    if not storable(value):
        return [Issue(key, "invalid_text", "Contains a character that cannot be stored.")]
    only_this = {"format_version": 1, "fields": [spec]}
    errors = [
        issue
        for issue in check_result(only_this, {key: corrected_entry(value)})
        if issue.severity == "error"
    ]
    if errors and spec["type"] in _HOW_TO_WRITE:
        return [Issue(key, errors[0].code, _HOW_TO_WRITE[spec["type"]])]
    return errors
