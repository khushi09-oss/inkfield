# ADR 0010: Upload checking and storage

**Status:** Accepted (2026-11-28)

## Context

Extraction needs documents. Uploaded files are untrusted, and there is no background worker yet (ADR 0008).

## Problem

Where and how are files checked and stored?

## Decision

- Check during the upload request. Parsers run in a separate short-lived process with a time limit.
- Store the original in a private local folder (accepting the folder ADR 0006 proposed) and a record in PostgreSQL.
- Accept the raw file as the request body, so other websites cannot send it without permission.
- Use `pypdf` (BSD-3-Clause) for page counts and `Pillow` (MIT-CMU) for image headers.

## Alternatives considered

Check in a background worker: safer, but needs the unapproved job queue. Files inside the database: one backup, but it grows fast.

## Consequences

Immediate answers and little machinery. **The checking process has no memory limit**, so a hostile file can exhaust the computer's memory. Files are unencrypted. A future upload screen must send the raw file.
