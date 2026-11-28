# ADR 0009: Schema format and versioning

**Status:** Accepted (2026-11-28)

## Context

ADR 0002 says a schema describes what to extract, but left the format open.

## Problem

How are schemas written, checked and kept stable over time?

## Decision

- A small JSON format of our own: single values, nested groups, repeating lists, and named types reused within one schema.
- Saved versions never change. A database constraint keeps version numbers unique.
- A result is separate from its schema. Each value is `found`, `not_found` or `unreadable`; nothing is filled in or corrected.
- Errors (broken data) are kept apart from review flags (honest gaps).

## Alternatives considered

JSON Schema: well known, but far more features than we can check safely, and extraction instructions would be add-ons. One row per field: easy to query, but nesting and versioning become complicated.

## Consequences

We maintain the checks ourselves. Even a typo fix creates a version. Custom text patterns, checks across fields and sharing types between schemas are not supported. The shape of `source`, `confidence` and `method` may change with the first real extraction.
