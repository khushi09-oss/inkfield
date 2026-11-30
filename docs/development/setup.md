# Setup and conventions

Quick start is in the [README](../../README.md). Developed on Windows. Automated checks run on Linux; local setup on other systems is untested, and `scripts/` is PowerShell.

## Database

`scripts/setup-database.ps1` creates a `inkfield` login and the `inkfield` and `inkfield_test` databases. It asks for the `postgres` password, then a new `inkfield` password. It is safe to run again and resets that password. The PostgreSQL `bin` folder must be on PATH.

To include the database tests (they erase schema data in `inkfield_test`):

```powershell
$env:INKFIELD_TEST_DATABASE_URL = 'postgresql+psycopg://inkfield:<password>@localhost:5432/inkfield_test'
./scripts/check.ps1
```

They are skipped when the variable is not set.

Apply migrations from `apps/api` with `uv run alembic upgrade heads` (Inkfield's and the job queue's). Create one with `uv run alembic revision --autogenerate --head 0002@head -m "..."` and review it. The job queue's migrations cannot be undone.

If PowerShell blocks scripts: `powershell -ExecutionPolicy Bypass -File scripts/check.ps1`.

## Tooling

| | Python | TypeScript |
|---|---|---|
| Version | 3.12 | strict mode |
| Packages and lockfile | uv, `uv.lock` | npm, `package-lock.json` |
| Lint and format | Ruff | ESLint, Prettier |
| Types | mypy strict | `tsc` |
| Tests | pytest | Vitest, Testing Library |

Python is held at 3.12 for compatibility with OCR and ML libraries later.

## Tests

- Unit and API tests are in `apps/api/tests/`. Integration tests are named `test_*_integration.py`.
- Website tests sit beside the code as `*.test.tsx`.
- Tests check real behaviour. There are no browser end-to-end tests yet.

## Git

Conventional Commits (`feat: ...`). Branches `feat/...`, `fix/...`, `docs/...`, `chore/...`. Changes reach `main` through pull requests.

## Later services

The worker is a second native process from the API codebase: `uv run python -m inkfield.worker` from `apps/api`. It needs the same settings as the API. Redis is added only if a decision requires it.
