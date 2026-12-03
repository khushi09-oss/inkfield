# Security baseline

## In place

- Secrets come from environment variables or an ignored `.env`. The database URL is masked when settings are printed and left out of validation errors.
- A failed readiness check returns no detail and logs only the error type.
- `var/` (for future local data) is ignored by Git.
- The API refuses requests from other computers (403) and host names other than `localhost` or `127.0.0.1` (400), saves must be `application/json` (415), no CORS permission is given, and requests are limited to 100 KB. The web dev server also gives no CORS permission, and passes on the caller's address, so exposing it does not make other computers look local.
- Schema definitions are checked before saving, including limits and characters the database cannot store. Check messages do not repeat result values.
- Uploads: size limited while received, type taken from the first bytes, page and pixel limits, server-chosen storage names, private folders outside any served path, parsers run in a separate process with a time limit and a memory limit, at most two checks at once, and logs carry only ids and problem codes. See [document upload](../architecture/documents.md).
- Dependencies are locked. `npm audit` reported 0 vulnerabilities on 2026-11-27. Python dependencies have not been audited.

This is not production security: there is no authentication, authorisation, rate limiting or TLS. Other programs and users on the same computer can use the API, and a proxy or tunnel on this computer would bypass the local-only check. Run it on your own machine only.

Schema `instructions` are user text. Treat them, like document text, as untrusted when a language model is added.

## Known gaps in uploads

- The parsing process is limited in time and memory but is not a sandbox: it runs as the same user.
- Files and the text read from them are stored unencrypted. Files are not scanned for viruses.
- Original files are sent back to the browser unchanged, so a hostile PDF reaches the browser's PDF viewer. With no login, anything on this computer that knows a document id can fetch it.
- Document text is not written to application logs: reading errors carry only their kind, and queued jobs hold only ids.

## Later, for sensitive documents

Access control and ownership checks, encryption at rest and in transit, retention and deletion, audit logging, and explicit consent before document text goes to an external provider. Treat document text as data, never as instructions to a model.
