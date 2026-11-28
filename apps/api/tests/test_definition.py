import json
from pathlib import Path
from typing import Any

import pytest

from inkfield.domain.definition import check_definition

EXAMPLES = sorted((Path(__file__).parent / "examples").glob("*.json"))


def schema(*fields: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"format_version": 1, "fields": list(fields), **extra}


def text(key: str = "name", **extra: Any) -> dict[str, Any]:
    return {"key": key, "type": "string", **extra}


def field(type_: object, **extra: Any) -> dict[str, Any]:
    return {"key": "a", "type": type_, **extra}


def use(name: str, key: str = "a") -> dict[str, Any]:
    return {"key": key, "type": "object", "use": name}


def codes(definition: object) -> set[tuple[str, str]]:
    return {(issue.location, issue.code) for issue in check_definition(definition)}


def only_codes(definition: object) -> set[str]:
    return {issue.code for issue in check_definition(definition)}


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda path: path.stem)
def test_examples_are_accepted(path: Path) -> None:
    assert check_definition(json.loads(path.read_text(encoding="utf-8"))) == []


def test_there_are_three_examples() -> None:
    assert [path.stem for path in EXAMPLES] == ["invoice", "lab_report", "purchase_order"]


@pytest.mark.parametrize(
    ("definition", "expected"),
    [
        ([], ("", "wrong_type")),
        ({"fields": [text()]}, ("format_version", "invalid_version")),
        ({"format_version": True, "fields": [text()]}, ("format_version", "invalid_version")),
        ({"format_version": 1}, ("fields", "wrong_type")),
        (schema(), ("fields", "empty")),
        (schema(text(), extra=1), ("", "unknown_property")),
        (schema(text(requried=True)), ("fields[0]", "unknown_property")),
        (schema(text("Bad Key")), ("fields[0].key", "invalid_key")),
        (schema(text("a\n")), ("fields[0].key", "invalid_key")),
        (schema(text(), text()), ("fields[1].key", "duplicate_key")),
        (schema(field("money")), ("fields[0].type", "unknown_type")),
        (schema(field([])), ("fields[0].type", "unknown_type")),
        (schema(text(required="yes")), ("fields[0].required", "wrong_type")),
        (schema(text(label="x" * 201)), ("fields[0].label", "too_long")),
        (schema(text(instructions="x" * 2001)), ("fields[0].instructions", "too_long")),
        (schema(text(min_length=-1)), ("fields[0].min_length", "invalid_value")),
        (schema(text(min_length=True)), ("fields[0].min_length", "invalid_value")),
        (schema(text(min_length=5, max_length=1)), ("fields[0]", "impossible_range")),
        (schema(text(format="email")), ("fields[0].format", "invalid_value")),
        (schema(text(min="1")), ("fields[0]", "unknown_property")),
        (schema(field("integer", min=1.5)), ("fields[0].min", "invalid_value")),
        (schema(field("decimal", min=1)), ("fields[0].min", "invalid_value")),
        (schema(field("decimal", min="NaN")), ("fields[0].min", "invalid_value")),
        (schema(field("decimal", min="2", max="1.5")), ("fields[0]", "impossible_range")),
        (schema(field("date", max="2026-02-30")), ("fields[0].max", "invalid_value")),
        (schema(field("enum")), ("fields[0].options", "invalid_value")),
        (schema(field("enum", options=["x", "x"])), ("fields[0].options", "invalid_value")),
        (
            schema(field("enum", options=[str(n) for n in range(101)])),
            ("fields[0].options", "invalid_value"),
        ),
        (schema(field("object")), ("fields[0]", "fields_or_use")),
        (
            schema(field("object", fields=[text()], use="t"), types={"t": [text()]}),
            ("fields[0]", "fields_or_use"),
        ),
        (schema(use("nope")), ("fields[0].use", "unknown_name")),
        (schema(field("array")), ("fields[0].items", "wrong_type")),
        (
            schema(field("array", items={"type": "string", "required": True})),
            ("fields[0].items", "unknown_property"),
        ),
        (
            schema(field("array", items={"type": "string"}, min_items=10_001)),
            ("fields[0].min_items", "invalid_value"),
        ),
        (schema(text(), types={f"t{n}": [text()] for n in range(51)}), ("types", "too_many")),
        # Characters PostgreSQL cannot store.
        (schema(text(description="a\x00b")), ("fields[0].description", "invalid_text")),
        (schema(text(label="\ud800")), ("fields[0].label", "invalid_text")),
        (schema(field("enum", options=["\x00"])), ("fields[0].options", "invalid_value")),
    ],
)
def test_problem_is_reported_where_it_is(definition: object, expected: tuple[str, str]) -> None:
    assert expected in codes(definition)


def test_all_problems_are_returned_together() -> None:
    found = codes(schema(text("A"), {"key": "b", "type": "nope"}))

    assert found == {("fields[0].key", "invalid_key"), ("fields[1].type", "unknown_type")}


def test_items_may_describe_themselves() -> None:
    items = {"type": "string", "label": "Ref", "description": "d", "instructions": "i"}

    assert check_definition(schema(field("array", items=items))) == []


@pytest.mark.parametrize(
    "types",
    [{"t": [use("t")]}, {"t": [use("u")], "u": [use("t")]}],
    ids=["itself", "through_another"],
)
def test_circular_types_are_rejected(types: dict[str, Any]) -> None:
    assert "circular_use" in only_codes(schema(text(), types=types))


def nested(levels: int) -> dict[str, Any]:
    result = text()
    for _ in range(levels):
        result = field("object", fields=[result])
    return result


def test_six_levels_are_allowed_and_seven_are_not() -> None:
    assert check_definition(schema(nested(6))) == []
    assert "too_deep" in only_codes(schema(nested(7)))


def test_very_deep_input_does_not_crash() -> None:
    assert "too_deep" in only_codes(schema(nested(5000)))


def test_field_limit_counts_expanded_types() -> None:
    types = {"t": [text(f"f{n}") for n in range(99)]}
    at_limit = [use("t", "a"), use("t", "b")]

    assert check_definition(schema(*at_limit, types=types)) == []
    assert ("fields", "too_many_fields") in codes(schema(*at_limit, text("c"), types=types))


def test_types_that_double_each_time_are_rejected_quickly() -> None:
    # Expanding this naively would visit 2**49 fields.
    types: dict[str, Any] = {"t0": [text()]}
    for n in range(1, 50):
        types[f"t{n}"] = [use(f"t{n - 1}", "a"), use(f"t{n - 1}", "b")]

    assert {"too_many_fields", "too_deep"} <= only_codes(schema(use("t49"), types=types))


def test_messages_do_not_repeat_values() -> None:
    issues = check_definition(schema(text(format="s3cret-value")))

    assert issues and all("s3cret-value" not in issue.message for issue in issues)


@pytest.mark.parametrize("limits", [{"min_length": 4}, {"max_length": 2}])
def test_lengths_a_currency_code_cannot_have_are_impossible(limits: dict[str, Any]) -> None:
    definition = schema(text(format="currency_code", **limits))

    assert ("fields[0]", "impossible_range") in codes(definition)
