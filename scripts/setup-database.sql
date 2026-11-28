-- Run through setup-database.ps1. Safe to run again: existing objects are kept.
SELECT 'CREATE ROLE inkfield LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'inkfield') \gexec

\echo Now choose the password for the inkfield login.
\password inkfield

SELECT 'CREATE DATABASE inkfield OWNER inkfield'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'inkfield') \gexec

SELECT 'CREATE DATABASE inkfield_test OWNER inkfield'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'inkfield_test') \gexec
