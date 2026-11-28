import json
import time
from pathlib import Path
from typing import Any

import pytest

from inkfield.domain.result import check_result

EXAMPLES = Path(__file__).parent / "examples"


def found(value: object, **extra: Any) -> dict[str, Any]:
    return {"status": "found", "value": value, **extra}


MISSING: dict[str, Any] = {"status": "not_found", "value": None}
UNREADABLE: dict[str, Any] = {"status": "unreadable", "value": None, "raw_text": "03/04/26"}


def check(spec: dict[str, Any], entry: object) -> list[tuple[str, str, str]]:
    """Check one entry against a schema holding the single field `a`."""
    definition = {"format_version": 1, "fields": [{"key": "a", **spec}]}
    return [(i.location, i.code, i.severity) for i in check_result(definition, {"a": entry})]


@pytest.mark.parametrize(
    ("spec", "value"),
    [
        ({"type": "string", "min_length": 1, "max_length": 3}, "abc"),
        ({"type": "string"}, ""),
        ({"type": "string", "format": "currency_code"}, "INR"),
        ({"type": "integer", "min": 1, "max": 2}, 2),
        ({"type": "decimal", "min": "0", "max": "10.50"}, "10.5"),
        ({"type": "boolean"}, False),
        ({"type": "date", "min": "2026-01-01"}, "2026-01-01"),
        ({"type": "enum", "options": ["x"]}, "x"),
        ({"type": "array", "items": {"type": "string"}}, []),
    ],
)
def test_good_values_are_accepted(spec: dict[str, Any], value: object) -> None:
    assert check(spec, found(value)) == []


@pytest.mark.parametrize(
    ("spec", "value", "code"),
    [
        ({"type": "string"}, 1, "wrong_type"),
        ({"type": "string"}, None, "wrong_type"),
        ({"type": "string", "min_length": 2}, "a", "out_of_range"),
        ({"type": "string", "max_length": 2}, "abc", "out_of_range"),
        ({"type": "string", "format": "currency_code"}, "inr", "wrong_format"),
        ({"type": "integer"}, True, "wrong_type"),
        ({"type": "integer"}, 1.0, "wrong_type"),
        ({"type": "integer", "max": 1}, 2, "out_of_range"),
        ({"type": "decimal"}, 10.5, "wrong_type"),
        ({"type": "decimal"}, "1e5", "wrong_type"),
        ({"type": "decimal"}, "NaN", "wrong_type"),
        ({"type": "decimal", "min": "0"}, "-0.01", "out_of_range"),
        ({"type": "boolean"}, 0, "wrong_type"),
        ({"type": "date"}, "03/04/2026", "wrong_type"),
        ({"type": "date"}, "2026-02-30", "wrong_type"),
        ({"type": "date", "max": "2026-01-01"}, "2026-01-02", "out_of_range"),
        ({"type": "enum", "options": ["x"]}, "X", "not_an_option"),
        ({"type": "object", "fields": [{"key": "b", "type": "string"}]}, [], "wrong_type"),
        ({"type": "array", "items": {"type": "string"}}, {}, "wrong_type"),
        ({"type": "array", "items": {"type": "string"}, "min_items": 1}, [], "wrong_size"),
        (
            {"type": "array", "items": {"type": "string"}, "max_items": 1},
            [found("x"), found("y")],
            "wrong_size",
        ),
        ({"type": "array", "items": {"type": "string"}}, [UNREADABLE] * 10_001, "wrong_size"),
    ],
)
def test_bad_values_are_errors(spec: dict[str, Any], value: object, code: str) -> None:
    assert check(spec, found(value)) == [("a", code, "error")]


@pytest.mark.parametrize("entry", [MISSING, UNREADABLE])
def test_required_but_absent_is_a_review_flag_not_an_error(entry: dict[str, Any]) -> None:
    assert check({"type": "string", "required": True}, entry) == [
        ("a", "missing_required", "review")
    ]
    assert check({"type": "string"}, entry) == []


@pytest.mark.parametrize(
    ("entry", "location", "code"),
    [
        ("text", "a", "wrong_type"),
        ({"value": "x"}, "a.status", "invalid_status"),
        ({"status": [], "value": None}, "a.status", "invalid_status"),
        ({"status": "guessed", "value": None}, "a.status", "invalid_status"),
        ({"status": "not_found"}, "a.value", "missing_value"),
        ({"status": "not_found", "value": "invented"}, "a.value", "value_not_allowed"),
        (found("x", extra=1), "a", "unknown_property"),
        (found("x", raw_text=None), "a.raw_text", "invalid_raw_text"),
        (found("x", raw_text="y" * 10_001), "a.raw_text", "invalid_raw_text"),
        (found("x", confidence=1.5), "a.confidence", "invalid_confidence"),
        (found("x", confidence=True), "a.confidence", "invalid_confidence"),
        (found("x", confidence=float("nan")), "a.confidence", "invalid_confidence"),
        (found("x", confidence=float("inf")), "a.confidence", "invalid_confidence"),
        (found("x", confidence=10**400), "a.confidence", "invalid_confidence"),
        (found("x", method="Not A Code"), "a.method", "invalid_method"),
        (found("x", source=None), "a.source", "invalid_source"),
        (found("x", source={}), "a.source.page", "invalid_page"),
        (found("x", source={"page": 0}), "a.source.page", "invalid_page"),
        (found("x", source={"page": True}), "a.source.page", "invalid_page"),
        (found("x", source={"page": 1, "line": 2}), "a.source", "invalid_source"),
        (found("x", source={"page": 1, "box": [0, 0, 1]}), "a.source.box", "invalid_box"),
        (found("x", source={"page": 1, "box": [0.5, 0, 0.5, 1]}), "a.source.box", "invalid_box"),
        (found("x", source={"page": 1, "box": [0, 1, 1, 0]}), "a.source.box", "invalid_box"),
        (found("x", source={"page": 1, "box": [0, 0, 2, 1]}), "a.source.box", "invalid_box"),
        (found("x", source={"page": 1, "box": [False, 0, 1, 1]}), "a.source.box", "invalid_box"),
        (
            found("x", source={"page": 1, "box": [0, 0, float("nan"), 1]}),
            "a.source.box",
            "invalid_box",
        ),
    ],
)
def test_malformed_entries_are_errors(entry: object, location: str, code: str) -> None:
    assert (location, code, "error") in check({"type": "string"}, entry)


def test_complete_provenance_is_accepted() -> None:
    entry = found(
        "x",
        raw_text="x",
        source={"page": 1, "box": [0, 0.1, 1, 0.2]},
        confidence=None,
        method="ocr",
    )

    assert check({"type": "string"}, entry) == []
    assert check({"type": "string"}, entry | {"confidence": 0}) == []


def test_missing_and_unknown_entries_are_errors_without_echoing_names() -> None:
    definition = {"format_version": 1, "fields": [{"key": "a", "type": "string"}]}

    issues = check_result(definition, {"s3cret-value": MISSING})

    assert {(i.location, i.code) for i in issues} == {("a", "missing_entry"), ("", "unknown_entry")}
    assert "s3cret-value" not in str(issues)


def test_a_result_must_be_an_object() -> None:
    definition = {"format_version": 1, "fields": [{"key": "a", "type": "string"}]}

    assert [i.code for i in check_result(definition, [])] == ["wrong_type"]


def test_list_entries_cannot_be_not_found_and_unreadable_ones_are_flagged() -> None:
    spec = {"type": "array", "items": {"type": "integer"}}

    assert check(spec, found([MISSING, UNREADABLE, found("x")])) == [
        ("a[0].status", "invalid_status", "error"),
        ("a[1]", "unreadable_item", "review"),
        ("a[2]", "wrong_type", "error"),
    ]


def test_groups_report_nested_locations_and_skip_absent_groups() -> None:
    party = [{"key": "name", "type": "string", "required": True}]
    definition = {
        "format_version": 1,
        "types": {"party": party},
        "fields": [
            {"key": "seller", "type": "object", "use": "party"},
            {"key": "buyer", "type": "object", "use": "party"},
        ],
    }

    issues = check_result(definition, {"seller": found({"name": MISSING}), "buyer": MISSING})

    assert [(i.location, i.code) for i in issues] == [("seller.name", "missing_required")]


def blank(spec: dict[str, Any], types: dict[str, Any]) -> dict[str, Any]:
    """A result with every group present once and every single value not found."""
    if spec["type"] == "object":
        fields = types[spec["use"]] if "use" in spec else spec["fields"]
        return found({child["key"]: blank(child, types) for child in fields})
    if spec["type"] == "array":
        entry = blank(spec["items"], types)
        return found([entry] if entry["status"] == "found" else [])
    return MISSING


@pytest.mark.parametrize("name", ["invoice", "purchase_order", "lab_report"])
def test_each_example_checks_a_result_without_special_code(name: str) -> None:
    definition = json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))
    root = {"type": "object", "fields": definition["fields"]}
    result = blank(root, definition.get("types", {}))["value"]

    issues = check_result(definition, result)

    assert issues
    assert {i.severity for i in issues} == {"review"}


def test_unreadable_entries_count_towards_the_list_size() -> None:
    spec = {"type": "array", "items": {"type": "string"}, "max_items": 1}

    assert check(spec, found([found("x"), UNREADABLE])) == [
        ("a", "wrong_size", "error"),
        ("a[1]", "unreadable_item", "review"),
    ]


def test_a_huge_limit_is_not_read_again_for_every_value() -> None:
    spec = {"type": "array", "items": {"type": "decimal", "max": "9" * 100_000}}
    started = time.perf_counter()

    assert check(spec, found([found("1")] * 2_000)) == []

    # Reading the limit each time takes over 2 s; reading it once takes milliseconds.
    assert time.perf_counter() - started < 1
