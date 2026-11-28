# ADR 0002: Schema-driven extraction

**Status:** Accepted (recorded 2026-11-27)

## Context

Many document types must be supported.

## Problem

How do we avoid code specific to one business domain?

## Decision

A schema describes what to extract; the pipeline works from the schema.

## Alternatives considered

Per-document-type code: quicker for the first type, repeated work for every new one.

## Consequences

New types need a schema more than new code. The schema format is not yet designed.
