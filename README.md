# Inkfield

A schema-driven document extraction platform.

**Status: foundation only.** There is an API with health checks and a web page that shows whether it can reach the API. Upload, OCR, extraction, review and export are not built.

## Problem

Useful data is locked in invoices, receipts, contracts, forms and reports. Tools built for one document type do not carry over to the next.

## Objectives

Let a user define what to extract (a schema), process documents with rules, specialist models and language models, check the results by hand, and export them. None of this is implemented yet.

## Stack

- API: Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL
- Web: React, TypeScript, Vite
- Everything runs natively; no Docker

## Architecture

A modular monolith: one web app, one API, PostgreSQL, and later a background worker. See the [overview](docs/architecture/overview.md).

## Quick start

Needs [uv](https://docs.astral.sh/uv/), Node.js 22.12+ or 24, and PostgreSQL. Commands are PowerShell, from the repository root.

```powershell
./scripts/setup-database.ps1    # once
Copy-Item .env.example .env     # then set your password
```

First terminal:

```powershell
cd apps/api
uv sync
uv run uvicorn --factory inkfield.main:create_app --reload
```

Second terminal:

```powershell
cd apps/web
npm ci
npm run dev
```

Open http://localhost:5173. Check the database with `curl.exe http://localhost:8000/health/ready`.

## Tests and checks

After `uv sync` and `npm ci`:

```powershell
./scripts/check.ps1
```

## Layout

```text
apps/api/   Python API, tests, database migrations
apps/web/   React website
scripts/    database setup and checks
docs/       engineering documentation
```

## Documentation

- [Architecture](docs/architecture/overview.md)
- [Decisions](docs/decisions/README.md)
- [Setup and conventions](docs/development/setup.md), [security](docs/development/security.md)
- API reference: `/docs` on the running server

## License

[Apache-2.0](LICENSE)
