# ADR 0001: Modular monolith

**Status:** Accepted (recorded 2026-11-27)

## Context

A new product with a small team and unproven boundaries.

## Problem

How should the backend be divided?

## Decision

One backend codebase with clear internal modules.

## Alternatives considered

Microservices: independent scaling and deployment, at the cost of network failure handling and operations work not justified yet.

## Consequences

Simple to run and change. Boundaries rely on discipline. A module can be split out later if measurements justify it.
