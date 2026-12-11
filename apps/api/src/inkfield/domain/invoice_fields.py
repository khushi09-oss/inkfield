"""Putting an invoice's fields together from their three sources, and summing them up."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from inkfield.domain.corrections import corrected_entry
from inkfield.domain.extract_rules import extract_invoice
from inkfield.domain.grounding import ground
from inkfield.domain.invoice import INVOICE_DEFINITION
from inkfield.domain.reading import Page


def found_fields(pages: Sequence[Page], from_ai: Mapping[str, Any] | None) -> dict[str, Any]:
    """Rules first; AI fills only what the rules did not find, and only from the document.

    A value the rules saw but could not read stays unread: AI may suggest, not decide.
    """
    result = extract_invoice(list(pages))
    types = INVOICE_DEFINITION.get("types", {})
    specs = {spec["key"]: spec for spec in INVOICE_DEFINITION["fields"]}
    for key, entry in (from_ai or {}).items():
        if key not in result or result[key].get("status") != "not_found":
            continue
        if grounded := ground(specs[key], entry, pages, types):
            result[key] = grounded
        elif isinstance(entry.get("value"), str):  # Not in the text: a person must look.
            result[key] = {"status": "unreadable", "value": None, "method": "gemini"}
    return result


def ai_suggestions(from_ai: Mapping[str, Any] | None, fields: Mapping[str, Any]) -> dict[str, str]:
    """AI's value for each field a person still has to read for themselves."""
    return {
        key: entry["value"]
        for key, entry in (from_ai or {}).items()
        if fields.get(key, {}).get("status") == "unreadable" and isinstance(entry.get("value"), str)
    }


def current_fields(
    pages: Sequence[Page],
    from_ai: Mapping[str, Any] | None,
    corrections: Mapping[str, str | None],
) -> dict[str, Any]:
    """What is shown: what was found, with a person's corrections on top."""
    result = found_fields(pages, from_ai)
    for key, value in corrections.items():
        if key in result:
            result[key] = corrected_entry(value)
    return result


@dataclass(frozen=True)
class Summary:
    """The few things a person scans a list of invoices for."""

    vendor: str | None
    total: str | None
    currency: str | None
    due_date: str | None
    to_check: int  # Fields filled by AI or unclear, that nobody has confirmed.


def _text(entry: Any) -> str | None:
    if not isinstance(entry, Mapping) or entry.get("status") != "found":
        return None
    value = entry.get("value")
    return value if isinstance(value, str) else None


def _needs_check(entry: Mapping[str, Any]) -> bool:
    status = entry.get("status")
    return status == "unreadable" or (status == "found" and entry.get("method") == "gemini")


def summarise(fields: Mapping[str, Any]) -> Summary:
    seller = fields.get("seller", {}).get("value")
    return Summary(
        vendor=_text(seller.get("name")) if isinstance(seller, Mapping) else None,
        total=_text(fields.get("total")),
        currency=_text(fields.get("currency")),
        due_date=_text(fields.get("due_date")),
        to_check=sum(_needs_check(entry) for entry in fields.values()),
    )
