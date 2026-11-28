# ADR 0006: Storage strategy

**Status:** Accepted: PostgreSQL and object storage were decided at project start; the local folder was accepted with [ADR 0010](0010-upload-storage.md).

## Context

Structured data and uploaded files have different needs.

## Problem

Where is each kept?

## Decision

PostgreSQL for application data. Files behind a storage interface: a local folder first, S3 later. Redis only if a need appears.

## Alternatives considered

Files inside PostgreSQL: one backup, but a large database. A local S3-compatible server: closer to S3, one more service to run.

## Consequences

A local folder does not reproduce S3 behaviour. Only the local folder is implemented.
