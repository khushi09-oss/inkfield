# Schemas

A schema lists what to look for in a document. Working examples: [invoice](../../apps/api/tests/examples/invoice.json), [purchase order](../../apps/api/tests/examples/purchase_order.json), [laboratory report](../../apps/api/tests/examples/lab_report.json).

## Definition

```json
{
  "format_version": 1,
  "types": {"party": [{"key": "name", "type": "string", "required": true}]},
  "fields": [
    {"key": "seller", "type": "object", "use": "party"},
    {"key": "lines", "type": "array",
     "items": {"type": "object", "fields": [{"key": "quantity", "type": "decimal", "min": "0"}]}}
  ]
}
```

Every field has `key` and `type`, and may have `label`, `description`, `instructions` and `required`. `items` takes the same except `key` and `required`. Keys and type names start with a lowercase letter, then lowercase letters, digits or `_`, up to 64 characters.

| Type | Value | Settings |
|---|---|---|
| `string` | text | `min_length`, `max_length`, `format` (`currency_code`) |
| `integer` | whole number | `min`, `max` |
| `decimal` | text such as `"10.50"` | `min`, `max` |
| `boolean` | `true` or `false` | |
| `date` | `"YYYY-MM-DD"` | `min`, `max` |
| `enum` | one of the choices | `options` |
| `object` | group of fields | exactly one of `fields`, `use` |
| `array` | list | `items`, `min_items`, `max_items` |

Limits: 100 KB per request, 6 levels of nesting, 200 fields after types are expanded, 50 types, 100 choices, 2,000 characters for descriptions and instructions, 200 for labels and choices.

## Results

One entry per field: `{"status": "...", "value": ...}`. `status` is `found`, `not_found` or `unreadable`; `value` is `null` unless found. List entries cannot be `not_found`. Optional: `raw_text` (up to 10,000 characters), `source` (`page`, and `box` as left, top, right, bottom fractions of the page), `confidence` (0 to 1 or `null`), `method`.

The check returns errors and review flags (required value absent, unreadable list entry). It runs as `check_result` in the domain layer; there is no endpoint yet because nothing produces results.

## API

| Request | Does |
|---|---|
| `POST /schemas` | `{"name": ..., "definition": ...}` creates version 1 |
| `GET /schemas` | names and latest versions |
| `GET /schemas/{name}` | latest definition |
| `POST /schemas/{name}/versions` | `{"definition": ...}` adds a version |
| `GET /schemas/{name}/versions` | version list |
| `GET /schemas/{name}/versions/{number}` | one version |

Errors: 400 unreadable JSON or wrong host name, 403 not this computer, 404, 409 name taken or simultaneous save, 413, 415, 422 with a `problems` list (the first 100, then `too_many_problems`), 503 database unavailable.

See [ADR 0009](../decisions/0009-schema-format.md) for the reasons.
