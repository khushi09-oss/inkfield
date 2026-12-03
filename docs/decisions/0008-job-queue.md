# ADR 0008: Background job queue

**Status:** Accepted (2026-11-30)

## Context

Document processing is slow. Redis and Celery were first proposed. ADR 0007 removed Docker, and Celery does not officially support Windows.

## Problem

What runs background jobs on a native Windows setup, and later on Linux?

## Decision

Procrastinate, which queues jobs in PostgreSQL. A job can be created in the same transaction as the record it belongs to.

## Alternatives considered

PgQueuer: also PostgreSQL, but its documentation did not state Windows support. Celery, RQ and Dramatiq: need another service. A queue table of our own: we would own every recovery fault.

## Consequences

No Redis to run. The queue's tables have their own migrations, which cannot be undone. Procrastinate is only manually tested on Windows, and a worker there cannot shut down gracefully, so an interrupted job is reported as failed and started again by the user. See https://procrastinate.readthedocs.io/en/stable/howto/basics/windows.html
