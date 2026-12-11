# Document upload

A file is checked, stored unchanged and recorded. A digital PDF is then queued so its [text can be read](reading.md).

Checking runs in a separate process with a time limit and a memory limit (1 GB by default), at most two at once. A file that exceeds the memory limit is refused as `damaged_file`. The process is not a sandbox, and there is no virus scan.

## API

| Request | Does |
|---|---|
| `POST /documents` | uploads one file (201) |
| `GET /documents` | lists records, newest first, each with its `reading_status` and, once read, a `summary`: `vendor`, `total`, `currency`, `due_date` and `to_check` (fields filled by AI or unclear). Corrections are included |
| `GET /documents/{id}` | one record |
| `GET /documents/{id}/fields` | invoice fields [found with rules](fields.md), once the reading is done |
| `GET /documents/{id}/file` | the original file, unchanged, for showing in the web page |
| `DELETE /documents/{id}` | removes the file and the record (204) |

The upload body is the file itself, not a web form, with `Content-Type` `application/pdf`, `image/jpeg` or `image/png`. The original name is optional: `X-Filename`, percent-encoded UTF-8. It is a label only.

The file is untrusted when sent back: its type is the one checked at upload (`nosniff`), other sites may not embed it (`Cross-Origin-Resource-Policy`), it is not cached, and images carry a policy that lets nothing run. A PDF may only be framed by Inkfield's own page and is shown by the browser's PDF viewer.

```powershell
curl.exe -X POST http://localhost:8000/documents -H "Content-Type: application/pdf" -H "X-Filename: sample.pdf" --data-binary "@sample.pdf"
```

A record holds `id`, `filename`, `media_type`, `size_bytes`, `page_count` (1 for an image), `width`, `height`, `sha256` and `created_at`.

Errors: 404, 413 too large, 415 content type, 422 with a `problems` list (`empty_file`, `type_mismatch`, `damaged_file`, `password_protected`, `too_many_pages`, `too_many_pixels`, `check_timed_out`, `invalid_filename`), 503 database or storage unavailable.

## Settings

| Environment variable | Default |
|---|---|
| `INKFIELD_MAX_UPLOAD_MB` | 25 |
| `INKFIELD_MAX_PDF_PAGES` | 50 |
| `INKFIELD_MAX_IMAGE_MEGAPIXELS` | 50 |
| `INKFIELD_CHECK_TIMEOUT_SECONDS` | 10 |
| `INKFIELD_STORAGE_DIR` | `var/documents` (relative paths start at the repository root) |

The defaults are estimates, not measured on real documents. Restart the server after changing them.

## Limits of the checks

- Every encrypted PDF is refused, including ones that open without a password.
- The checking process is not given the API's settings or database credentials as environment variables, but it runs as the same user.
- Images are not decoded, so a damaged image with a good header can be accepted.
- Scripts or attachments inside a PDF are never run by Inkfield, but the file is shown unchanged in the browser's PDF viewer. There is no virus scan.
- HEIC and TIFF are not accepted.

## Storage

- Files are stored **unencrypted** in `files/`, named by document id. Temporary files go in `tmp/`.
- Both folders are created private to the account running the API. Administrators and programs running as you can still read them. On Windows, permissions of folders that already existed are not repaired.
- The folders are created at startup only. If they disappear, uploads and deletes answer 503.
- Delete removes the file first, then the record. It is not secure erasure.
- If you change `INKFIELD_STORAGE_DIR`, move the old files too; otherwise deleting an old record leaves its file behind.
- A crash mid-upload can leave a stray file. There is no automatic cleanup.

See [ADR 0010](../decisions/0010-upload-storage.md).
