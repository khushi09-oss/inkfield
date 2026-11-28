# Security baseline

## In place

- Secrets come from environment variables or an ignored `.env`. The database URL is masked when settings are printed and left out of validation errors.
- A failed readiness check returns no detail and logs only the error type.
- `var/` (for future local data) is ignored by Git.
- The API refuses requests from other computers (403) and host names other than `localhost` or `127.0.0.1` (400), saves must be `application/json` (415), no CORS permission is given, and requests are limited to 100 KB. The web dev server also gives no CORS permission, and passes on the caller's address, so exposing it does not make other computers look local.
- Schema definitions are checked before saving, including limits and characters the database cannot store. Check messages do not repeat result values.
- Dependencies are locked. `npm audit` reported 0 vulnerabilities on 2026-11-27. Python dependencies have not been audited.

This is not production security: there is no authentication, authorisation, rate limiting or TLS. Other programs and users on the same computer can use the API, and a proxy or tunnel on this computer would bypass the local-only check. Run it on your own machine only.

Schema `instructions` are user text. Treat them, like document text, as untrusted when a language model is added.

## Required before uploads exist

- Enforce a size limit while reading, plus page-count and image-dimension limits.
- Allow-list file types and verify them from content, not the extension or client header.
- Generate storage names on the server; never use a client filename as a path.
- Store outside any web-served folder; never execute or render uploads as active content.
- Process in the worker with time and memory limits; parsers face hostile input.
- Keep document content and secrets out of errors and logs.

## Later, for sensitive documents

Access control and ownership checks, encryption at rest and in transit, retention and deletion, audit logging, and explicit consent before document text goes to an external provider. Treat document text as data, never as instructions to a model.
