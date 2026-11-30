# Reading digital PDFs

The worker reads the text already inside a PDF. There is no OCR: scans and photos report `needs_ocr`.

## API

| Request | Does |
|---|---|
| `GET /documents/{id}/reading` | status, reason, and the pages when `done` |
| `POST /documents/{id}/reading` | reads again (202). Send `Content-Type: application/json`, no body |

Errors: 404, 409 for an image, 415, 503 database unavailable.

Each page has `number`, `text` and `has_text`.

| Status | Meaning |
|---|---|
| `not_started` | a PDF uploaded before reading existed |
| `waiting` | queued; stays so while no worker is running |
| `reading` | a worker has it |
| `done` | at least one page has text; pages without it are marked |
| `needs_ocr` | an image, or a PDF with no text on any page |
| `failed` | see `reason` |

Reasons: `damaged_file`, `password_protected`, `timed_out`, `too_much_text`, `over_memory`, `reader_crashed`, `reader_error`, `file_missing`, `unavailable`, `interrupted`.

## How it runs

- Uploading a PDF saves the record and queues the job in one database transaction.
- Run the worker with `uv run python -m inkfield.worker`. It reads one document at a time.
- Parsing happens in a separate process: no database credentials, error output discarded, 60 seconds, 1 GB of memory, at most 5,000,000 characters. These are constants in the code, not yet measured on real documents.
- A passing problem (storage unavailable, or a brief database error) is tried three times. A bad file fails at once.
- If the database goes away completely, the worker restarts itself every few seconds. The reading it was doing is not retried; start it again.
- A newer request replaces an earlier run. Deleting the document deletes its text.
- A reading that is interrupted is **not** retried by itself. It shows `failed` / `interrupted` after two minutes; start it again with `POST`.

## Limits

- The text is plain, per page, without positions or tables. It is provisional.
- A scan carrying a stamp or page number counts as having text. Fonts that extract as nonsense are not detected.
- Text is stored unencrypted.
- Stopping the worker can cut off the current reading, which then shows as interrupted.
- Some memory failures inside the PDF library are reported as `damaged_file` rather than `over_memory`.
- Finished jobs are kept in the queue's tables; nothing removes them yet.
- A database made before this feature needs `uv run alembic upgrade heads`. The queue's migrations cannot be undone.

See [ADR 0008](../decisions/0008-job-queue.md).
