# Runs every quality check. Stops at the first failure.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent

function Invoke-Step {
    param([string]$Directory, [string]$Command)
    Write-Host "`n> $Command  ($Directory)"
    Push-Location (Join-Path $root $Directory)
    try {
        Invoke-Expression $Command
        if ($LASTEXITCODE -ne 0) { throw "failed: $Command" }
    }
    finally { Pop-Location }
}

Invoke-Step 'apps/api' 'uv run --locked ruff check .'
Invoke-Step 'apps/api' 'uv run --locked ruff format --check .'
Invoke-Step 'apps/api' 'uv run --locked mypy'
Invoke-Step 'apps/api' 'uv run --locked pytest'
Invoke-Step 'apps/web' 'npm run lint'
Invoke-Step 'apps/web' 'npm run format:check'
Invoke-Step 'apps/web' 'npm test'
Invoke-Step 'apps/web' 'npm run build'
Write-Host "`nAll checks passed."
