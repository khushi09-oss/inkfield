"""Putting an invoice's fields together from their three sources, and summing them up."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from inkfield.domain.corrections import corrected_entry
from inkfield.domain.extract_rules import extract_invoice
from inkfield.domain.reading import Page


def found_fields(pages: Sequence[Page], from_ai: Mapping[str, Any] | None) -> dict[str, Any]:
    """Rules first; what AI found fills only the fields the rules did not settle."""
    result = extract_invoice(list(pages))
    for key, entry in (from_ai or {}).items():
        if key in result and result[key].get("status") != "found":
            result[key] = entry
    return result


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
