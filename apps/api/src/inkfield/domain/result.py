"""Check an extraction result against a schema definition. Nothing is ever corrected."""

import re
from typing import Any, Literal

from inkfield.domain.definition import MAX_ITEMS
from inkfield.domain.issues import Issue
from inkfield.domain.values import is_key, parse_date, parse_decimal, parse_integer

MAX_RAW_TEXT = 10_000

_CURRENCY_CODE = re.compile(r"[A-Z]{3}")
_STATUSES = ("found", "not_found", "unreadable")
_ENTRY_PROPERTIES = {"status", "value", "raw_text", "source", "confidence", "method"}


def check_result(definition: dict[str, Any], result: object) -> list[Issue]:
    """Return errors and review flags. `definition` must have passed check_definition."""
    checker = _Checker(definition.get("types", {}))
    checker.group(definition["fields"], result, "")
    return checker.issues


class _Checker:
    def __init__(self, types: dict[str, Any]) -> None:
        self.types = types
        self.issues: list[Issue] = []
        self.limits: dict[int, tuple[Any, Any]] = {}

    def add(
        self,
        location: str,
        code: str,
        message: str,
        severity: Literal["error", "review"] = "error",
    ) -> None:
        self.issues.append(Issue(location, code, message, severity))

    def group(self, fields: list[dict[str, Any]], values: object, location: str) -> None:
        if not isinstance(values, dict):
            self.add(location, "wrong_type", "Must be an object with one entry per field.")
            return
        # Unknown names are not echoed: they may contain document text.
        if set(values) - {field["key"] for field in fields}:
            self.add(location, "unknown_entry", "There is an entry that is not in the schema.")
        for field in fields:
            key = field["key"]
            here = f"{location}.{key}" if location else key
            if key in values:
                self.entry(field, values[key], here, in_list=False)
            else:
                self.add(here, "missing_entry", "The result has no entry for this field.")

    def entry(self, spec: dict[str, Any], entry: object, location: str, in_list: bool) -> None:
        if not isinstance(entry, dict):
            self.add(location, "wrong_type", "An entry must be an object.")
            return
        if set(entry) - _ENTRY_PROPERTIES:
            self.add(location, "unknown_property", "There is a property that is not recognised.")
        self.provenance(entry, location)

        status = entry.get("status")
        allowed = ("found", "unreadable") if in_list else _STATUSES
        if not isinstance(status, str) or status not in allowed:
            self.add(f"{location}.status", "invalid_status", "Not an allowed status.")
        elif "value" not in entry:
            self.add(f"{location}.value", "missing_value", "An entry must have a value.")
        elif status == "found":
            self.value(spec, entry["value"], location)
        elif entry["value"] is not None:
            self.add(f"{location}.value", "value_not_allowed", "The value must be null.")
        elif in_list:
            self.add(location, "unreadable_item", "A list entry could not be read.", "review")
        elif spec.get("required", False):
            self.add(location, "missing_required", "A required field has no value.", "review")

    def provenance(self, entry: dict[Any, Any], location: str) -> None:
        if "raw_text" in entry:
            raw = entry["raw_text"]
            if not isinstance(raw, str) or len(raw) > MAX_RAW_TEXT:
                self.add(f"{location}.raw_text", "invalid_raw_text", "Not acceptable text.")
        confidence = entry.get("confidence")
        if confidence is not None and not _is_fraction(confidence):
            self.add(f"{location}.confidence", "invalid_confidence", "Must be from 0 to 1.")
        if "method" in entry and not is_key(entry["method"]):
            self.add(f"{location}.method", "invalid_method", "Not a short code.")
        if "source" in entry:
            self.source(entry["source"], f"{location}.source")

    def source(self, source: object, location: str) -> None:
        if not isinstance(source, dict):
            self.add(location, "invalid_source", "source must be an object.")
            return
        if set(source) - {"page", "box"}:
            self.add(location, "invalid_source", "source has an unknown property.")
        page = parse_integer(source.get("page"))
        if page is None or page < 1:
            self.add(f"{location}.page", "invalid_page", "page must be 1 or more.")
        if "box" not in source:
            return
        box = source["box"]
        if not (
            isinstance(box, list)
            and len(box) == 4
            and all(_is_fraction(side) for side in box)
            and box[0] < box[2]
            and box[1] < box[3]
        ):
            self.add(f"{location}.box", "invalid_box", "Not a box within the page.")

    def value(self, spec: dict[str, Any], value: object, location: str) -> None:
        kind = spec["type"]
        if kind == "object":
            fields = self.types[spec["use"]] if "use" in spec else spec["fields"]
            self.group(fields, value, location)
        elif kind == "array":
            self.array(spec, value, location)
        elif kind == "string":
            self.string(spec, value, location)
        elif kind == "boolean":
            if not isinstance(value, bool):
                self.wrong_type(location)
        elif kind == "enum":
            if not isinstance(value, str) or value not in spec["options"]:
                self.add(location, "not_an_option", "Not one of the choices.")
        else:
            parse = {"integer": parse_integer, "decimal": parse_decimal, "date": parse_date}[kind]
            parsed: Any = parse(value)
            if parsed is None:
                self.wrong_type(location)
                return
            # A limit can be very long, so read it once, not once per value.
            if id(spec) not in self.limits:
                self.limits[id(spec)] = parse(spec.get("min")), parse(spec.get("max"))
            low, high = self.limits[id(spec)]
            if (low is not None and parsed < low) or (high is not None and parsed > high):
                self.add(location, "out_of_range", "Outside the allowed range.")

    def wrong_type(self, location: str) -> None:
        self.add(location, "wrong_type", "Not written as this type.")

    def string(self, spec: dict[str, Any], value: object, location: str) -> None:
        if not isinstance(value, str):
            self.wrong_type(location)
            return
        too_short = len(value) < spec.get("min_length", 0)
        too_long = "max_length" in spec and len(value) > spec["max_length"]
        if too_short or too_long:
            self.add(location, "out_of_range", "The length is outside the allowed range.")
        if spec.get("format") == "currency_code" and not _CURRENCY_CODE.fullmatch(value):
            self.add(location, "wrong_format", "Must be three capital letters.")

    def array(self, spec: dict[str, Any], value: object, location: str) -> None:
        if not isinstance(value, list):
            self.wrong_type(location)
            return
        size = len(value)
        if size > MAX_ITEMS:
            self.add(location, "wrong_size", f"At most {MAX_ITEMS} entries can be checked.")
            return
        if size < spec.get("min_items", 0) or size > spec.get("max_items", MAX_ITEMS):
            self.add(location, "wrong_size", "The number of entries is not allowed.")
        for index, item in enumerate(value):
            self.entry(spec["items"], item, f"{location}[{index}]", in_list=True)


def _is_fraction(value: object) -> bool:
    """A number from 0 to 1. The comparison is false for NaN and infinity."""
    return isinstance(value, int | float) and not isinstance(value, bool) and 0 <= value <= 1
