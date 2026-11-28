# ADR 0003: Hybrid rules, specialist models and LLMs

**Status:** Accepted (recorded 2026-11-27)

## Context

Extraction tasks differ in difficulty, cost and need for predictability.

## Problem

Which technique should do the work?

## Decision

Deterministic rules where they suffice, specialist OCR and vision models where useful, LLMs for suitable semantic tasks, with validation, confidence handling and human review.

## Alternatives considered

LLM only: simpler, but costlier and harder to verify. Rules only: predictable, but brittle on varied layouts.

## Consequences

More moving parts, and each stage needs evaluation. Providers sit behind replaceable interfaces.
