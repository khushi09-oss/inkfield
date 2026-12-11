"""How often the invoice rules get a field right, on made-up invoices.

Print the scorecard with `uv run pytest tests/test_accuracy.py -s`.

The invoices are invented and few, so the numbers show where the rules fail, not how well they
would do on real documents. Only the fields the rules attempt are scored. Gemini is not called.
"""

from collections import Counter

from inkfield.domain.extract_rules import extract_invoice
from inkfield.domain.reading import Page

# Each invoice: its text, and what a person reading it would write down.
INVOICES: list[tuple[str, dict[str, str]]] = [
    (
        """Northwind Supplies Ltd
Invoice No: NW-1001
Invoice Date: 2026-03-14
Due Date: 2026-04-13
Subtotal: 1,200.00
Shipping: 25.00
Total: EUR 1,225.00""",
        {
            "invoice_number": "NW-1001",
            "invoice_date": "2026-03-14",
            "due_date": "2026-04-13",
            "subtotal": "1200.00",
            "shipping": "25.00",
            "total": "1225.00",
            "currency": "EUR",
        },
    ),
    (
        """TAX INVOICE
Invoice # A-77
Date: 5 January 2026
PO Number: 4500012
Payment Terms: Net 30
Sub-total £400.00
VAT 20% £80.00
Grand Total £480.00
Amount Paid £100.00
Balance Due £380.00""",
        {
            "invoice_number": "A-77",
            "invoice_date": "2026-01-05",
            "purchase_order_reference": "4500012",
            "payment_terms": "Net 30",
            "subtotal": "400.00",
            "total": "480.00",
            "amount_paid": "100.00",
            "balance_due": "380.00",
            "currency": "GBP",
        },
    ),
    (
        # Values on the line below their labels.
        """Invoice Number
BL-2044
Invoice Date
March 3, 2026
Total Due
USD 950.00""",
        {
            "invoice_number": "BL-2044",
            "invoice_date": "2026-03-03",
            "balance_due": "950.00",
            "currency": "USD",
        },
    ),
    (
        # Two fields on one line.
        """Invoice No: C-9     Date: 2026-05-20
Subtotal: 90.00     Discount: 5.00
Total: 85.00 CHF""",
        {
            "invoice_number": "C-9",
            "invoice_date": "2026-05-20",
            "subtotal": "90.00",
            "discount": "5.00",
            "total": "85.00",
            "currency": "CHF",
        },
    ),
    (
        # Labels the rules may not know.
        """Inv. Ref: 2026/118
Dated: 2026-06-01
Please pay by: 2026-06-30
Net amount: 300.00
Amount payable: INR 354.00""",
        {
            "invoice_number": "2026/118",
            "invoice_date": "2026-06-01",
            "due_date": "2026-06-30",
            "subtotal": "300.00",
            "total": "354.00",
            "currency": "INR",
        },
    ),
    (
        # A table heading that starts with a label.
        """Invoice No: D-12
Date: 2026-07-07
Total items 3
Freight 12.50
Total 212.50""",
        {
            "invoice_number": "D-12",
            "invoice_date": "2026-07-07",
            "shipping": "12.50",
            "total": "212.50",
        },
    ),
    (
        # Lines that only look like the labels, and two kinds of total.
        """Invoice 1 of 2
Date of birth: 1990-05-04
Date due: 2026-02-01
Total 3 items
Total: 100.00
Grand Total: 118.00""",
        {"due_date": "2026-02-01", "total": "118.00"},
    ),
    (
        """Invoice No: IN-7
Date: 2026-08-01
Grand Total: Rs. 1,18,000.00""",
        {"invoice_number": "IN-7", "invoice_date": "2026-08-01", "total": "118000.00"},
    ),
]


def score() -> dict[str, Counter[str]]:
    """Per field: `right`, `missed` (nothing usable given) or `wrong` (a bad value given)."""
    totals: dict[str, Counter[str]] = {}
    for text, expected in INVOICES:
        result = extract_invoice([Page(1, text, True)])
        for key, entry in result.items():
            found = entry["value"] if entry["status"] == "found" else None
            if key in expected and found == expected[key]:
                outcome = "right"
            elif found is not None:
                outcome = "wrong"
            elif key in expected:
                outcome = "missed"
            else:
                continue
            totals.setdefault(key, Counter())[outcome] += 1
    return totals


def test_the_rules_do_not_get_worse() -> None:
    totals = score()
    overall = sum(totals.values(), Counter[str]())
    for key, counts in totals.items():
        print(
            f"{key:26} right {counts['right']}  missed {counts['missed']}  wrong {counts['wrong']}"
        )
    print(
        f"{'ALL':26} right {overall['right']}  missed {overall['missed']}  wrong {overall['wrong']}"
    )

    # Measured today: 31 of 41. Raise this when the rules improve.
    assert overall["right"] >= 31
    assert overall["wrong"] == 0  # Saying nothing is acceptable; a bad value is not.
