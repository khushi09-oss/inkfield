# ADR 0011: Gemini as the first language-model field finder

**Status:** Accepted (recorded 2026-12-06)

## Context

[ADR 0003](0003-hybrid-pipeline.md) allows language models behind a replaceable interface. Simple rules find only the easy invoice fields, and parties, taxes, line items and bank details need a model.

## Problem

How does the first language model join extraction without sending document text out by accident, trusting its answers, or tying the code to one provider?

## Decision

- The domain defines `FieldFinder` (`domain/ai_fields.py`): it takes a prompt and returns parsed JSON. Gemini is one adapter (`infrastructure/gemini.py`). It uses the standard library over HTTPS, so there is no new dependency.
- Gemini runs only when `INKFIELD_GEMINI_ENABLED=true` and `INKFIELD_GEMINI_API_KEY` is set. It is off by default.
- It runs only when a person presses a button for one document. That press is the consent for that document. Nothing is sent otherwise.
- Only fields the rules did not find are asked. Rules win: Gemini never replaces a field the rules found.
- The answer is data. Each field is wrapped and checked with `check_result`; a field that does not fit is dropped alone. Nothing is corrected. Gemini gives no confidence number, so none is recorded; `method` says `gemini`.
- Accepted fields are saved per document (`document_ai_fields`) and cleared when the document is read again or deleted.
- Redirects are not followed, and errors never contain the key, the document text or the answer.

## Alternatives considered

- Ask every field every time: costs more and lets a model overwrite fields the rules already settled.
- A background job for each upload: sends text without a person choosing to, which conflicts with the consent rule until logins exist.
- Google's Python library: another dependency for one request.

## Consequences

Document text goes to Google when the button is pressed. On Gemini's free tier, Google may use and read what is sent, so only made-up documents may be used until logins and a real consent step exist. Results may be wrong; the page marks them for a person to check. Scans and photos still have no text to send.
