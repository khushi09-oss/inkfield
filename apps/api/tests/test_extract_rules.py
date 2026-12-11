from typing import Any

import pytest

from inkfield.domain.definition import check_definition
from inkfield.domain.extract_rules import extract_invoice
from inkfield.domain.invoice import INVOICE_DEFINITION
from inkfield.domain.reading import Page
from inkfield.domain.result import check_result


def read(*pages: str) -> dict[str, Any]:
    return extract_invoice([Page(n, text, bool(text)) for n, text in enumerate(pages, 1)])


def value(result: dict[str, Any], key: str) -> object:
    entry = result[key]
    return entry["value"] if entry["status"] == "found" else entry["status"]


def test_the_built_in_definition_is_valid() -> None:
    assert check_definition(INVOICE_DEFINITION) == []


def test_every_field_has_an_entry_and_the_result_is_valid() -> None:
    result = read("Invoice No: INV-2026-001\nInvoice Date: 2026-04-03\nTotal: $1,250.50")
    assert set(result) == {field["key"] for field in INVOICE_DEFINITION["fields"]}
    errors = [i for i in check_result(INVOICE_DEFINITION, result) if i.severity == "error"]
    assert errors == []


def test_text_without_labels_finds_nothing_and_invents_nothing() -> None:
    result = read("Thank you for your business. 1250.50 and 2026-04-03 appear here.")
    assert {value(result, key) for key in result} == {"not_found"}


def test_an_empty_document_finds_nothing() -> None:
    assert {value(read(""), key) for key in read("")} == {"not_found"}


def test_simple_fields_are_found_with_where_they_came_from() -> None:
    result = read(
        "ACME Ltd",
        "Invoice No: INV-2026-001\nPO Number: PO-77\nPayment terms: Net 30 days",
    )
    assert value(result, "invoice_number") == "INV-2026-001"
    assert value(result, "purchase_order_reference") == "PO-77"
    assert value(result, "payment_terms") == "Net 30 days"
    entry = result["invoice_number"]
    assert entry["source"] == {"page": 2}
    assert entry["method"] == "rules"
    assert entry["raw_text"] == "INV-2026-001"


def test_the_invoice_number_is_not_taken_from_the_invoice_date_line() -> None:
    assert value(read("Invoice Date: 2026-04-03"), "invoice_number") == "not_found"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Invoice Date: 2026-04-03", "2026-04-03"),
        ("Invoice Date: 3 April 2026", "2026-04-03"),
        ("Invoice Date: Apr 3, 2026", "2026-04-03"),
        ("Invoice Date: 25/04/2026", "2026-04-25"),
        ("Invoice Date: 04/25/2026", "2026-04-25"),
    ],
)
def test_dates_are_found_when_only_one_reading_is_possible(text: str, expected: str) -> None:
    assert value(read(text), "invoice_date") == expected


def test_an_ambiguous_date_is_kept_as_written_and_not_guessed() -> None:
    entry = read("Invoice Date: 03/04/2026")["invoice_date"]
    assert entry["status"] == "unreadable"
    assert entry["value"] is None
    assert entry["raw_text"] == "03/04/2026"


def test_an_impossible_date_is_unreadable() -> None:
    assert read("Due Date: 31/02/2026")["due_date"]["status"] == "unreadable"


@pytest.mark.parametrize(
    ("line", "key", "expected"),
    [
        ("Total: $1,250.50", "total", "1250.50"),
        ("Grand Total 250", "total", "250"),
        ("Total Amount: INR 99,999.00", "total", "99999.00"),
        ("Subtotal: 1,000.00", "subtotal", "1000.00"),
        ("Amount Due: 75.25", "balance_due", "75.25"),
        ("Balance due €40.00", "balance_due", "40.00"),
        ("Shipping: 12.00", "shipping", "12.00"),
        ("Discount: 5.00", "discount", "5.00"),
        ("Amount Paid: 100.00", "amount_paid", "100.00"),
    ],
)
def test_amounts(line: str, key: str, expected: str) -> None:
    assert value(read(line), key) == expected


def test_subtotal_is_not_mistaken_for_the_total() -> None:
    assert value(read("Subtotal: 1,000.00"), "total") == "not_found"


def test_an_amount_written_with_a_decimal_comma_is_not_guessed() -> None:
    entry = read("Total: 12,50")["total"]
    assert entry["status"] == "unreadable"
    assert entry["raw_text"] == "12,50"


def test_currency_from_one_clear_code_or_symbol() -> None:
    assert value(read("Total: EUR 10.00"), "currency") == "EUR"
    assert value(read("Total: €10.00"), "currency") == "EUR"
    assert value(read("Total: ₹10.00"), "currency") == "INR"


def test_currency_is_not_guessed_from_a_dollar_sign_or_mixed_codes() -> None:
    assert value(read("Total: $10.00"), "currency") == "not_found"
    assert value(read("Total: EUR 10.00\nOr USD 11.00"), "currency") == "not_found"


def test_what_rules_do_not_try_is_not_found() -> None:
    result = read("Seller: ACME Ltd\nBank: 1234567\nWidget 2 x 5.00 10.00")
    for key in ("seller", "buyer", "line_items", "taxes", "bank_details"):
        assert result[key] == {"status": "not_found", "value": None}


def test_a_later_page_can_fill_a_gap() -> None:
    result = read("Total: 10.00", "Due Date: 2026-05-01")
    assert value(result, "total") == "10.00"
    assert result["due_date"]["source"] == {"page": 2}


@pytest.mark.parametrize(
    "line, key",
    [
        ("Date due: 2026-02-01", "invoice_date"),
        ("Date of birth: 1990-05-04", "invoice_date"),
        ("Total 3 items", "total"),
        ("Invoice 2 of 3", "invoice_number"),
    ],
)
def test_a_line_that_only_looks_like_a_label_is_left_alone(line: str, key: str) -> None:
    assert value(read(line), key) == "not_found"


def test_a_clearer_label_beats_a_vaguer_one_wherever_it_is() -> None:
    assert value(read("Total: 100.00\nTax: 18.00\nGrand Total: 118.00"), "total") == "118.00"
    assert value(read("Date: 2026-01-01\nInvoice Date: 2026-02-02"), "invoice_date") == "2026-02-02"


def test_two_equally_clear_labels_that_disagree_are_not_chosen_between() -> None:
    entry = read("Total: 10.00", "Total: 99.00")["total"]
    assert entry["status"] == "unreadable"
    assert entry["raw_text"] == "10.00 or 99.00"


def test_the_same_amount_written_twice_is_found() -> None:
    assert value(read("Total: 10.00", "Total: 10"), "total") == "10.00"


@pytest.mark.parametrize(
    "line, expected",
    [
        ("Total: 1,18,000.00", "118000.00"),
        ("Total: Rs. 500.00", "500.00"),
        ("Total: Rs 12,34,567", "1234567"),
    ],
)
def test_indian_amounts(line: str, expected: str) -> None:
    assert value(read(line), "total") == expected


def test_a_huge_page_is_handled_quickly() -> None:
    text = ("Item " + "9" * 50 + " , " * 20 + "\n") * 20_000
    assert value(read(text), "total") == "not_found"


def test_unclear_values_still_make_a_valid_result() -> None:
    result = read("Invoice Date: 03/04/2026\nDue Date: 31/02/2026\nTotal: 12,50\nTotal: EUR 1\nGBP")
    assert result["invoice_date"]["status"] == "unreadable"
    assert result["total"]["status"] == "unreadable"
    errors = [i for i in check_result(INVOICE_DEFINITION, result) if i.severity == "error"]
    assert errors == []
