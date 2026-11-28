# ADR 0007: Native local development without Docker

**Status:** Accepted (2026-11-27)

## Context

Development should run entirely on the local machine, without Docker.

## Problem

How are services run during development?

## Decision

Install and run them natively. No Dockerfiles or Compose files.

## Alternatives considered

Docker Compose, more reproducible, rejected in favour of native services.

## Consequences

Setup depends on each machine. Services without good Windows support need an alternative. Cloud packaging is undecided.
