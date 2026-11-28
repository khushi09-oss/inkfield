# Creates the Inkfield login and its two databases on the local PostgreSQL server.
# Safe to run again; it also resets the inkfield password. Stores no passwords.
$ErrorActionPreference = 'Stop'

Write-Host 'First enter the postgres (administrator) password, chosen when PostgreSQL was installed.'
& psql -h localhost -p 5432 -U postgres -d postgres -q -v ON_ERROR_STOP=1 -f "$PSScriptRoot\setup-database.sql"
if ($LASTEXITCODE -ne 0) { Write-Host 'Setup failed. See the message above.'; exit 1 }
Write-Host 'Done. Put the inkfield password in .env.'
