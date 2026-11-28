# ADR 0004: Local first with a cloud path

**Status:** Accepted (recorded 2026-11-27)

## Context

Development happens on one machine; cloud deployment is wanted later.

## Problem

How do we avoid blocking either?

## Decision

Run locally first. Keep cloud specifics in infrastructure code. Take settings from the environment.

## Alternatives considered

Cloud first: closer to production, but costs money and needs accounts before there is a product.

## Consequences

Cloud behaviour stays unverified until deployed.
