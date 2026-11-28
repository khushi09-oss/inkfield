# ADR 0008: Background job queue

**Status:** Proposed, pending approval

## Context

Document processing is slow. Redis and Celery were first proposed. ADR 0007 removed Docker, and Celery does not officially support Windows.

## Problem

What runs background jobs on a native Windows setup?

## Decision

Proposed: Procrastinate, which queues jobs in PostgreSQL. Nothing is installed.

## Alternatives considered

Celery on Windows with a Redis-compatible server. Celery and Redis inside WSL.

## Consequences

No Redis to run. Procrastinate is only manually tested on Windows, and a worker there cannot shut down gracefully. See https://procrastinate.readthedocs.io/en/main/howto/basics/windows.html
