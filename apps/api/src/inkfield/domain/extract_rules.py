"""Fill in invoice fields with simple rules. A rule that is not sure leaves the field alone.

A field is found only when its label and its value are on the same line. The clearest label wins
("grand total" over "total"). A date or amount that could be read two ways, or two equally clear
lines that disagree, are kept as written (`unreadable`), never guessed. English labels only.
"""

import re
from collections.abc import Callable, Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from inkfield.domain.invoice import INVOICE_DEFINITION
from inkfield.domain.reading import Page

MAX_LINE = 300  # Longer lines are cut, so one huge line cannot slow the rules down.
MAX_TEXT = 200

_CODES = ("USD", "EUR", "GBP", "INR", "JPY", "CAD", "AUD", "CHF", "CNY", "SGD", "AED", "NZD")
CURRENCY_SYMBOLS = {"€": "EUR", "£": "GBP", "₹": "INR"}
_CODE = "|".join(_CODES)

_MONTHS = {
    name: number
    for number, name in enumerate(
        "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1
    )
}
_MONTH = "|".join(_MONTHS)

# What one parser returns: (status, value, text as written), or None when the line has no value.
Parsed = tuple[str, str | None, str]


def _number(text: str) -> Parsed | None:
    match = re.match(
        rf"\s*:?\s*(?:(?:{_CODE}|(?:Rs|RS)\.?)(?![A-Za-z])\s*)?[$€£₹]?\s*(-?\d[\d.,\s]*\d|-?\d)",
        text,
    )
    if match is None:
        return None
    raw = match.group(1)
    rest = text[match.end() :]
    if rest.lstrip().startswith("%"):  # A rate, not an amount.
        return None
    if re.match(r"\s*(?:items?|units?|pcs|pieces?|pages?|lines?|products?|qty)\b", rest, re.I):
        return None  # A count: "Total 3 items".
    # Commas mean thousands: 1,234.50, or 1,18,000.00 as written in India.
    if re.fullmatch(r"-?(\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})+,\d{3})(\.\d+)?", raw):
        return "found", raw.replace(",", ""), raw
    if re.fullmatch(r"-?\d+(\.\d+)?", raw):
        return "found", raw, raw
    return "unreadable", None, raw  # 12,50 or 1 250: could be read two ways.


def _date(text: str) -> Parsed | None:
    text = text[:60]
    if match := re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text):
        year, month, day = (int(part) for part in match.groups())
        return _made(year, month, day, match.group())
    if match := re.search(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})\b", text):
        first, second, year_text = match.groups()
        a, b = int(first), int(second)
        if len(year_text) == 2 or (a <= 12 and b <= 12 and a != b):
            return "unreadable", None, match.group()
        day, month = (a, b) if a > 12 or a == b else (b, a)
        return _made(int(year_text), month, day, match.group())
    if match := re.search(
        rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH})[a-z]*\.?,?\s+(\d{{4}})\b", text, re.I
    ):
        day_text, name, year_text = match.groups()
        return _made(int(year_text), _MONTHS[name.lower()], int(day_text), match.group())
    if match := re.search(
        rf"\b({_MONTH})[a-z]*\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", text, re.I
    ):
        name, day_text, year_text = match.groups()
        return _made(int(year_text), _MONTHS[name.lower()], int(day_text), match.group())
    return None


def _made(year: int, month: int, day: int, raw: str) -> Parsed:
    try:
        return "found", date(year, month, day).isoformat(), raw
    except ValueError:
        return "unreadable", None, raw


def _token(text: str) -> Parsed | None:
    """An identifier such as INV-2026-001. It must contain a digit."""
    match = re.match(r"[\s:#.\-]*((?=[\w\-/.]*\d)\w[\w\-/.]{0,39})", text)
    if match is None or re.match(r"\s+of\s+\d", text[match.end() :]):  # "Invoice 2 of 3".
        return None
    raw = match.group(1).rstrip(".-/")
    return "found", raw, raw


def _words(text: str) -> Parsed | None:
    match = re.match(r"[\s:\-]*(\S.*)", text)
    if match is None:
        return None
    raw = match.group(1).strip()[:MAX_TEXT]
    return "found", raw, raw


def _rule(
    parse: Callable[[str], Parsed | None], *labels: str
) -> tuple[list[re.Pattern[str]], Callable[[str], Parsed | None]]:
    """How to read a field, and the labels that start its line, clearest first."""
    return [re.compile(rf"\W*(?:{label})(?![A-Za-z])(.*)", re.I) for label in labels], parse


_RULES = {
    "invoice_number": _rule(_token, r"invoice\s*(?:no\.?|number|num\.?|#)", r"invoice"),
    # A bare "date" must be followed by its value: not "date due" or "date of birth".
    "invoice_date": _rule(
        _date,
        r"invoice\s+date|date\s+of\s+issue|issue\s+date",
        rf"date(?=\s*(?:[:\-]|\d|(?:{_MONTH})|$))",
    ),
    "due_date": _rule(_date, r"due\s+date|payment\s+due(?:\s+date)?|date\s+due|due\s+on"),
    "purchase_order_reference": _rule(
        _token, r"(?:purchase\s+order|p\.?o\.?)(?:\s*(?:no\.?|number|num\.?|#))?"
    ),
    "payment_terms": _rule(_words, r"payment\s+terms?|terms\s+of\s+payment"),
    "subtotal": _rule(_number, r"sub[\s\-]?total"),
    "discount": _rule(_number, r"discount"),
    "shipping": _rule(
        _number, r"shipping(?:\s+charges?|\s+(?:and|&)\s+handling)?|freight|delivery\s+charges?"
    ),
    "total": _rule(_number, r"grand\s+total", r"invoice\s+total|total\s+amount", r"total"),
    "amount_paid": _rule(_number, r"amount\s+paid"),
    "balance_due": _rule(_number, r"balance\s+due|amount\s+due|total\s+due"),
}


def _entry(status: str, value: str | None, raw: str, page: int) -> dict[str, Any]:
    return {
        "status": status,
        "value": value,
        "raw_text": raw,
        "source": {"page": page},
        "method": "rules",
    }


def _best(pages: Sequence[Page], key: str) -> dict[str, Any] | None:
    """What the clearest label says, if every line with that label agrees."""
    labels, parse = _RULES[key]
    for pattern in labels:
        entries = []
        for page in pages:
            for line in page.text.splitlines():
                match = pattern.match(line[:MAX_LINE])
                if match and (parsed := parse(match.group(1))):
                    entries.append(_entry(*parsed, page.number))
        if entries:
            return _agreed(entries, amounts=parse is _number)
    return None


def _agreed(entries: list[dict[str, Any]], amounts: bool) -> dict[str, Any]:
    def meaning(entry: dict[str, Any]) -> object:
        if entry["value"] is None:
            return entry["raw_text"]
        return Decimal(entry["value"]) if amounts else entry["value"]  # 10 and 10.00 agree.

    if len({meaning(entry) for entry in entries}) == 1:
        return entries[0]
    written = list(dict.fromkeys(entry["raw_text"] for entry in entries))[:5]
    return _entry("unreadable", None, " or ".join(written), entries[0]["source"]["page"])


def dates_in(text: str) -> set[str]:
    """Every date in the text that can only be read one way, as YYYY-MM-DD."""
    shapes = (
        r"\b\d{4}-\d{2}-\d{2}\b",
        r"\b\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}\b",
        rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MONTH})[a-z]*\.?,?\s+\d{{4}}\b",
        rf"\b(?:{_MONTH})[a-z]*\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\b",
    )
    found = set()
    for shape in shapes:
        for match in re.finditer(shape, text, re.I):
            parsed = _date(match.group())
            if parsed and parsed[1]:
                found.add(parsed[1])
    return found


def _currency(pages: Sequence[Page]) -> dict[str, Any] | None:
    """The currency, only when the document names exactly one."""
    seen: dict[str, tuple[str, int]] = {}
    for page in pages:
        for found in re.finditer(rf"\b({_CODE})\b|([€£₹])", page.text):
            raw = found.group()
            seen.setdefault(CURRENCY_SYMBOLS.get(raw, raw), (raw, page.number))
    if len(seen) != 1:
        return None
    code, (raw, number) = next(iter(seen.items()))
    return _entry("found", code, raw, number)


def extract_invoice(pages: Sequence[Page]) -> dict[str, Any]:
    """A result for the invoice definition, shaped for `check_result`."""
    result: dict[str, Any] = {
        field["key"]: {"status": "not_found", "value": None}
        for field in INVOICE_DEFINITION["fields"]
    }
    for key in _RULES:
        if entry := _best(pages, key):
            result[key] = entry
    if entry := _currency(pages):
        result["currency"] = entry
    return result
