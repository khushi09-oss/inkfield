"""Check that a schema definition makes sense before it is saved."""

from collections.abc import Callable
from graphlib import CycleError, TopologicalSorter
from typing import Any

from inkfield.domain.issues import Issue
from inkfield.domain.values import is_key, parse_date, parse_decimal, parse_integer

MAX_DEPTH = 6
MAX_FIELDS = 200
MAX_TYPES = 50
MAX_OPTIONS = 100
MAX_LONG_TEXT = 2000
MAX_SHORT_TEXT = 200
MAX_ITEMS = 10_000

_FIELD_ONLY = {"key", "required"}
_COMMON = {"type", "label", "description", "instructions"}
_SETTINGS: dict[str, set[str]] = {
    "string": {"min_length", "max_length", "format"},
    "integer": {"min", "max"},
    "decimal": {"min", "max"},
    "boolean": set(),
    "date": {"min", "max"},
    "enum": {"options"},
    "object": {"fields", "use"},
    "array": {"items", "min_items", "max_items"},
}
_BOUND_PARSERS: dict[str, Callable[[object], Any]] = {
    "integer": parse_integer,
    "decimal": parse_decimal,
    "date": parse_date,
}


def check_definition(definition: object) -> list[Issue]:
    """Return every problem found. An empty list means the definition can be saved."""
    checker = _Checker()
    checker.definition(definition)
    return checker.issues


def _storable(value: str) -> bool:
    """PostgreSQL cannot store NUL characters or unpaired surrogates."""
    return "\x00" not in value and not any("\ud800" <= char <= "\udfff" for char in value)


class _Checker:
    def __init__(self) -> None:
        self.issues: list[Issue] = []
        self.types: dict[str, object] = {}

    def add(self, location: str, code: str, message: str) -> None:
        self.issues.append(Issue(location, code, message))

    def definition(self, definition: object) -> None:
        if not isinstance(definition, dict):
            self.add("", "wrong_type", "A definition must be an object.")
            return
        self.unknown(definition, {"format_version", "description", "types", "fields"}, "")
        if parse_integer(definition.get("format_version")) != 1:
            self.add("format_version", "invalid_version", "format_version must be 1.")
        self.text(definition, "description", MAX_LONG_TEXT, "description")
        self.named_types(definition.get("types", {}))
        self.group(definition.get("fields"), "fields", 0)
        self.expanded_size(definition.get("fields"))

    def unknown(self, spec: dict[Any, Any], allowed: set[str], location: str) -> None:
        if set(spec) - allowed:
            self.add(location, "unknown_property", "There is a property that is not recognised.")

    def text(self, spec: dict[Any, Any], name: str, limit: int, location: str) -> None:
        if name not in spec:
            return
        value = spec[name]
        if not isinstance(value, str):
            self.add(location, "wrong_type", "Must be text.")
        elif len(value) > limit:
            self.add(location, "too_long", f"Must be at most {limit} characters.")
        elif not _storable(value):
            self.add(location, "invalid_text", "Contains a character that cannot be stored.")

    def named_types(self, types: object) -> None:
        if not isinstance(types, dict):
            self.add("types", "wrong_type", "types must be an object.")
            return
        if len(types) > MAX_TYPES:
            self.add("types", "too_many", f"At most {MAX_TYPES} named types are allowed.")
            return
        valid = {name: fields for name, fields in types.items() if is_key(name)}
        if len(valid) != len(types):
            self.add("types", "invalid_key", "A type name breaks the key rule.")
        self.types = valid
        for name, fields in valid.items():
            self.group(fields, f"types.{name}", 0)

    def group(self, fields: object, location: str, depth: int) -> None:
        if not isinstance(fields, list):
            self.add(location, "wrong_type", "Must be a list of fields.")
            return
        if not fields:
            self.add(location, "empty", "A group needs at least one field.")
        seen: set[str] = set()
        for index, field in enumerate(fields):
            here = f"{location}[{index}]"
            if not isinstance(field, dict):
                self.add(here, "wrong_type", "A field must be an object.")
                continue
            key = field.get("key")
            if not is_key(key):
                self.add(f"{here}.key", "invalid_key", "The key breaks the key rule.")
            elif key in seen:
                self.add(f"{here}.key", "duplicate_key", "The key is already used in this group.")
            else:
                seen.add(str(key))
            if not isinstance(field.get("required", False), bool):
                self.add(f"{here}.required", "wrong_type", "required must be true or false.")
            self.value_spec(field, here, depth, _FIELD_ONLY)

    def value_spec(self, spec: dict[Any, Any], location: str, depth: int, extra: set[str]) -> None:
        kind = spec.get("type")
        if not isinstance(kind, str) or kind not in _SETTINGS:
            self.add(f"{location}.type", "unknown_type", "Unknown type.")
            return
        self.unknown(spec, _COMMON | _SETTINGS[kind] | extra, location)
        self.text(spec, "label", MAX_SHORT_TEXT, f"{location}.label")
        self.text(spec, "description", MAX_LONG_TEXT, f"{location}.description")
        self.text(spec, "instructions", MAX_LONG_TEXT, f"{location}.instructions")

        if kind == "string":
            self.size_range(spec, "min_length", "max_length", None, location)
            self.string_format(spec, location)
        elif kind in _BOUND_PARSERS:
            self.bounds(spec, _BOUND_PARSERS[kind], location)
        elif kind == "enum":
            self.options(spec.get("options"), f"{location}.options")
        elif kind in {"object", "array"}:
            if depth >= MAX_DEPTH:
                self.add(location, "too_deep", f"Nesting is limited to {MAX_DEPTH} levels.")
            elif kind == "object":
                self.object_spec(spec, location, depth + 1)
            else:
                self.array_spec(spec, location, depth + 1)

    def string_format(self, spec: dict[Any, Any], location: str) -> None:
        if "format" not in spec:
            return
        if spec["format"] != "currency_code":
            self.add(f"{location}.format", "invalid_value", "Unknown format.")
            return
        low = parse_integer(spec.get("min_length"))
        high = parse_integer(spec.get("max_length"))
        if (low is not None and low > 3) or (high is not None and high < 3):
            self.add(location, "impossible_range", "A currency code has three letters.")

    def object_spec(self, spec: dict[Any, Any], location: str, depth: int) -> None:
        if ("fields" in spec) == ("use" in spec):
            self.add(location, "fields_or_use", "Give exactly one of fields or use.")
        elif "fields" in spec:
            self.group(spec["fields"], f"{location}.fields", depth)
        elif not isinstance(spec["use"], str) or spec["use"] not in self.types:
            self.add(f"{location}.use", "unknown_name", "No type has this name.")

    def array_spec(self, spec: dict[Any, Any], location: str, depth: int) -> None:
        self.size_range(spec, "min_items", "max_items", MAX_ITEMS, location)
        items = spec.get("items")
        if not isinstance(items, dict):
            self.add(f"{location}.items", "wrong_type", "items must describe one entry.")
            return
        self.value_spec(items, f"{location}.items", depth, set())

    def size_range(
        self,
        spec: dict[Any, Any],
        low_name: str,
        high_name: str,
        ceiling: int | None,
        location: str,
    ) -> None:
        found: dict[str, int] = {}
        for name in (low_name, high_name):
            if name not in spec:
                continue
            value = parse_integer(spec[name])
            if value is None or value < 0 or (ceiling is not None and value > ceiling):
                self.add(f"{location}.{name}", "invalid_value", "Must be a size within limits.")
            else:
                found[name] = value
        if len(found) == 2 and found[low_name] > found[high_name]:
            self.add(location, "impossible_range", "The minimum is above the maximum.")

    def bounds(self, spec: dict[Any, Any], parse: Callable[[object], Any], location: str) -> None:
        found: dict[str, Any] = {}
        for name in ("min", "max"):
            if name not in spec:
                continue
            value = parse(spec[name])
            if value is None:
                self.add(f"{location}.{name}", "invalid_value", "Not written as this type.")
            else:
                found[name] = value
        if len(found) == 2 and found["min"] > found["max"]:
            self.add(location, "impossible_range", "The minimum is above the maximum.")

    def options(self, options: object, location: str) -> None:
        valid = (
            isinstance(options, list)
            and 0 < len(options) <= MAX_OPTIONS
            and all(
                isinstance(o, str) and 0 < len(o) <= MAX_SHORT_TEXT and _storable(o)
                for o in options
            )
            and len(set(options)) == len(options)
        )
        if not valid:
            self.add(location, "invalid_value", "Give 1 to 100 different, non-empty choices.")

    def expanded_size(self, root: object) -> None:
        """Count fields and depth with every use expanded, without actually expanding."""
        graph = {name: self.uses(fields, 0) for name, fields in self.types.items()}
        try:
            order = list(TopologicalSorter(graph).static_order())
        except CycleError:
            self.add("types", "circular_use", "A type uses itself, directly or indirectly.")
            return
        sizes: dict[str, tuple[int, int]] = {}
        for name in order:
            sizes[name] = self.measure_group(self.types[name], sizes, 0)
        count, depth = self.measure_group(root, sizes, 0)
        if count > MAX_FIELDS:
            self.add("fields", "too_many_fields", f"At most {MAX_FIELDS} fields are allowed.")
        if depth > MAX_DEPTH:
            self.add("fields", "too_deep", f"Nesting is limited to {MAX_DEPTH} levels.")

    def uses(self, node: object, level: int) -> set[str]:
        """Names of the types a list of fields refers to."""
        if level > MAX_DEPTH:
            return set()
        found: set[str] = set()
        for spec in node if isinstance(node, list) else [node]:
            if not isinstance(spec, dict):
                continue
            use = spec.get("use")
            if isinstance(use, str) and use in self.types:
                found.add(use)
            for child in (spec.get("fields"), spec.get("items")):
                if child is not None:
                    found |= self.uses(child, level + 1)
        return found

    def measure_group(
        self, fields: object, sizes: dict[str, tuple[int, int]], level: int
    ) -> tuple[int, int]:
        count = depth = 0
        for field in fields if isinstance(fields, list) else []:
            inner_count, inner_depth = self.measure_value(field, sizes, level)
            count += 1 + inner_count
            depth = max(depth, inner_depth)
        return count, depth

    def measure_value(
        self, spec: object, sizes: dict[str, tuple[int, int]], level: int
    ) -> tuple[int, int]:
        if not isinstance(spec, dict) or level > MAX_DEPTH:
            return 0, 0
        if spec.get("type") == "array":
            count, depth = self.measure_value(spec.get("items"), sizes, level + 1)
        elif spec.get("type") == "object":
            use = spec.get("use")
            if isinstance(use, str) and use in sizes:
                count, depth = sizes[use]
            else:
                count, depth = self.measure_group(spec.get("fields"), sizes, level + 1)
        else:
            return 0, 0
        return count, depth + 1
