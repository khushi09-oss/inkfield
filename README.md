# Inkfield

A schema-driven document extraction platform.

**Status: early.** You can define, check, version and read schemas, upload, list and delete documents, and have the text inside digital PDFs read in the background. A web page does upload (including drag and drop), a searchable list, the original beside its text, and delete; schemas are managed through the API. Simple rules find invoice fields in digital PDFs and the page shows them. Gemini, off by default, can fill the fields the rules missed when you press a button (made-up documents only). You can correct single-value fields by hand. OCR for scans and photos, and correcting line items, are not built. A document's fields can be downloaded as JSON.

## Problem

Useful data is locked in invoices, receipts, contracts, forms and reports. Tools built for one document type do not carry over to the next.

## Objectives

Let a user define what to extract (a schema), process documents with rules, specialist models and language models, check the results by hand, and export them. The [schema system](docs/architecture/schemas.md), [document upload](docs/architecture/documents.md) [reading digital PDFs](docs/architecture/reading.md) and [finding fields with rules and Gemini](docs/architecture/fields.md) are implemented.

## Stack

- API: Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL
- Web: React, TypeScript, Vite
- Everything runs natively; no Docker

## Architecture

A modular monolith: one web app, one API, a background worker and PostgreSQL. See the [overview](docs/architecture/overview.md).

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
uv run alembic upgrade heads   # creates or updates the tables
uv run uvicorn --factory inkfield.main:create_app --reload
```

Second terminal, the worker that reads documents:

```powershell
cd apps/api
uv run python -m inkfield.worker
```

Third terminal:

```powershell
cd apps/web
npm ci
npm run dev
```

Open http://localhost:5173 to upload a document and see its text. There is no login: use made-up documents. Check the database with `curl.exe http://localhost:8000/health/ready`.

Save an example schema (from the repository root):

```powershell
$definition = Get-Content -Raw apps/api/tests/examples/invoice.json | ConvertFrom-Json
$body = @{ name = 'invoice'; definition = $definition } | ConvertTo-Json -Depth 20
Invoke-RestMethod -Method Post -Uri http://localhost:8000/schemas -ContentType 'application/json' -Body $body
Invoke-RestMethod http://localhost:8000/schemas
```

There is no login. The API accepts requests from this computer only.

**Do not use real or sensitive documents yet.** There is no login, and files and their text are stored unencrypted; see [document upload](docs/architecture/documents.md).

## Tests and checks

After `uv sync` and `npm ci`:

```powershell
./scripts/check.ps1
```

Database tests are skipped unless `INKFIELD_TEST_DATABASE_URL` is set; see [setup](docs/development/setup.md#database). GitHub runs the same script, with a database, on every pull request.

## Layout

```text
apps/api/   Python API, tests, database migrations
apps/web/   React website
scripts/    database setup and checks
docs/       engineering documentation
```

## Documentation

- [Architecture](docs/architecture/overview.md)
- [Schemas](docs/architecture/schemas.md)
- [Document upload](docs/architecture/documents.md)
- [Reading digital PDFs](docs/architecture/reading.md)
- [Finding fields with rules and Gemini](docs/architecture/fields.md)
- [Decisions](docs/decisions/README.md)
- [Setup and conventions](docs/development/setup.md), [security](docs/development/security.md)
- API reference: `/docs` on the running server

## License

[Apache-2.0](LICENSE)
