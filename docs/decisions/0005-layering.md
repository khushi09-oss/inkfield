# ADR 0005: Separate API, domain and infrastructure

**Status:** Accepted (recorded 2026-11-27)

## Context

Business logic must stay testable and independent of providers.

## Problem

Where does each kind of code go?

## Decision

api for HTTP, domain for rules, infrastructure for external systems. Domain depends on neither of the others.

## Alternatives considered

Logic in route handlers: less code at first, harder to test and to reuse from a worker.

## Consequences

Some mapping code. Not enforced by a tool yet.
