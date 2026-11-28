# ADR 0006: Storage strategy

**Status:** Partly accepted: PostgreSQL and object storage were decided at project start. The local folder is proposed, pending approval.

## Context

Structured data and uploaded files have different needs.

## Problem

Where is each kept?

## Decision

PostgreSQL for application data. Files behind a storage interface: a local folder first (proposed), S3 later. Redis only if a need appears.

## Alternatives considered

Files inside PostgreSQL: one backup, but a large database. A local S3-compatible server: closer to S3, one more service to run.

## Consequences

A local folder does not reproduce S3 behaviour. File storage is not implemented.
