"""A value from AI counts as found only when the document actually says it."""

from typing import Any

import pytest

from inkfield.domain.invoice_fields import ai_suggestions, current_fields
from inkfield.domain.reading import Page


def ai(value: object) -> dict[str, Any]:
    return {"status": "found", "value": value, "method": "gemini"}


def shown(text: str, **from_ai: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    pages = [Page(1, text, True)]
    fields = current_fields(pages, from_ai, {})
    return fields, ai_suggestions(from_ai, fields)


def test_a_made_up_value_is_not_shown_as_found() -> None:
    fields, suggestions = shown("Thank you for your order", invoice_number=ai("MADE-UP-999"))

    assert fields["invoice_number"]["status"] == "unreadable"
    assert fields["invoice_number"]["value"] is None
    assert suggestions == {"invoice_number": "MADE-UP-999"}


def test_a_value_in_the_document_is_found_with_its_page() -> None:
    fields, suggestions = shown("Reference  XK-204\nthank you", invoice_number=ai("XK-204"))

    assert fields["invoice_number"]["value"] == "XK-204"
    assert fields["invoice_number"]["source"] == {"page": 1}
    assert suggestions == {}


def test_an_ambiguous_date_stays_ambiguous_and_ai_only_suggests() -> None:
    fields, suggestions = shown("Due Date: 03/04/2026", due_date=ai("2026-03-04"))

    assert fields["due_date"]["status"] == "unreadable"
    assert fields["due_date"]["raw_text"] == "03/04/2026"
    assert suggestions == {"due_date": "2026-03-04"}


@pytest.mark.parametrize(
    "text, key, value",
    [
        ("Please pay 1,18,000.00 now", "total", "118000.00"),
        ("Please pay 1.234,50 now", "total", "1234.50"),
        ("Please pay 168 now", "total", "168.00"),
        ("Pay by 5 March 2026", "due_date", "2026-03-05"),
        ("Pay by March 5, 2026", "due_date", "2026-03-05"),
        ("Pay by 2026-03-05", "due_date", "2026-03-05"),
        ("Amounts in €", "currency", "EUR"),
        ("Pay within\nthirty days", "payment_terms", "Pay within thirty days"),
    ],
)
def test_the_same_thing_written_another_way_counts(text: str, key: str, value: str) -> None:
    fields, _ = shown(text, **{key: ai(value)})

    assert fields[key]["status"] == "found"


@pytest.mark.parametrize(
    "text, key, value",
    [
        ("Please pay 168.00", "total", "999.00"),
        ("Pay by 03/04/2026", "due_date", "2026-03-04"),  # Could also be 3 April.
        ("Amounts in $", "currency", "USD"),  # Many countries use dollars.
        ("Ref INV-90", "invoice_number", "INV-9"),  # Part of another word.
    ],
)
def test_what_the_document_does_not_say_does_not_count(text: str, key: str, value: str) -> None:
    fields, suggestions = shown(text, **{key: ai(value)})

    assert fields[key]["status"] == "unreadable"
    assert suggestions[key] == value


def test_an_invented_part_of_a_group_is_left_out() -> None:
    seller = ai({"name": ai("Bluefern Ltd"), "tax_id": ai("GB000000000")})

    fields, _ = shown("Bluefern Ltd, Sampletown", seller=seller)

    parts = fields["seller"]["value"]
    assert parts["name"]["value"] == "Bluefern Ltd"
    assert parts["tax_id"] == {"status": "not_found", "value": None}


def test_a_group_that_is_all_invented_is_not_shown() -> None:
    fields, _ = shown("Nothing here", seller=ai({"name": ai("Ghost Ltd")}))

    assert fields["seller"] == {"status": "not_found", "value": None}


def test_a_list_keeps_only_the_rows_the_document_has() -> None:

    def row(what: str) -> dict[str, Any]:
        return ai({"description": ai(what)})

    lines = ai([row("A4 paper"), row("Gold bars")])

    fields, _ = shown("A4 paper 10 12.00", line_items=lines)

    assert [r["value"]["description"]["value"] for r in fields["line_items"]["value"]] == [
        "A4 paper"
    ]
