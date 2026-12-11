# Finding fields with rules

Once a digital PDF has been [read](reading.md), simple rules look for invoice fields in its text.
A language model (Gemini) can then be asked for the fields the rules missed. Scans and photos come later.

`GET /documents/{id}/fields` works the result out from the saved page text on each request and
returns it together with the definition it follows. Rules are cheap, so they are not stored. It answers `409` until
the reading is `done`, so scans and photos have no fields yet.

## How a field is found

- The definition is the built-in [invoice definition](../../apps/api/src/inkfield/domain/invoice.json).
- A rule needs a label and its value on the same line, for example `Invoice No: INV-9`. Labels are English.
- Every field has an entry: `found`, `not_found`, or `unreadable`. An entry that was found says which page it came from and `method: "rules"`. Rules give no confidence number.
- A date or amount that could be read two ways is `unreadable` and keeps its text as written. `03/04/2026` is not guessed. `12,50` is not guessed. `1,234.50` is read as 1234.50, and `1,18,000.00` as 118000.00.
- The clearest label wins wherever it is: `Grand Total` over `Total`, `Invoice Date` over `Date`. If equally clear lines disagree, the field is `unreadable` and shows both.
- Lines that only look like a label are skipped: `Date of birth`, `Total 3 items`, `Invoice 2 of 3`.
- The currency is set only when the document names exactly one code (such as `EUR`) or one of `€ £ ₹`. A `$` could be several currencies, so it is not used.
- Rules try: invoice number, invoice and due dates, purchase order, payment terms, subtotal, discount, shipping, total, amount paid, balance due and currency. Parties, taxes, line items and bank details are `not_found` until a later step.
- Every result is checked with the same result check as any other (`check_result`). A required field that was not found is returned as something for a person to review.

Code: `domain/extract_rules.py`, `domain/invoice.py`, `api/fields.py`.

## Correcting a field

A person can change any single-value field (text, date or amount). Groups and lists, such as the seller and line items, cannot be changed yet.

| Request | Does |
|---|---|
| `PUT /documents/{id}/fields/{key}` | `{"value": "275.00"}` saves it; empty or `null` means it is not on the document |
| `DELETE /documents/{id}/fields/{key}` | undoes it, showing what was found again |

Errors: 404 unknown or not correctable field, 409 not read yet, 422 value does not fit the field.

A correction wins over the rules and Gemini, shows `method: "person"`, and is kept when the document is read again; deleting the document deletes it. It is stored in `document_correction`, with what was shown before the first correction, so later we can measure what people change.

## Downloading

The page's **Download JSON** button builds the file in the browser from the fields it already has (`exportFields.ts`):

```json
{
  "document": "invoice.pdf",
  "fields": { "total": "168.00", "due_date": null },
  "needs_check": ["seller"],
  "corrected": ["total"]
}
```

Values are plain; anything missing or unreadable is `null`. Amounts stay as text so no digits are lost. `needs_check` lists fields filled by Gemini or unreadable; `corrected` lists fields a person set.

## Accuracy

On eight made-up invoices (`tests/test_accuracy.py`) the rules get 31 of 41 fields right, miss 10 and give no wrong value. The misses are values on the line below their label, a second field on the same line, and unfamiliar labels. This shows where the rules fail, not how they would do on real documents. Gemini has not been measured.

## Asking Gemini

`POST /documents/{id}/fields/ai` asks Gemini for the fields the rules did not find with certainty, saves what fits, and returns the same shape as `GET`. Decision: [ADR 0011](../decisions/0011-gemini-field-finder.md).

- **Off by default.** It needs `INKFIELD_GEMINI_ENABLED=true` and `INKFIELD_GEMINI_API_KEY` (see `.env.example`). Otherwise it answers `503`, and `ai.available` in the response is `false`.
- **A person presses a button.** The document's text is sent to Google only then, for that one document. Use made-up documents only: on the free tier Google may use and read what is sent.
- **Rules win.** Only fields the rules did not find are asked, and an answer never replaces a rule's value.
- **AI only fills what the rules did not see.** A value the rules saw but could not read, such as an ambiguous date, stays `unreadable`. Gemini's answer is returned in `suggestions` for a person to confirm with **Edit**.
- **The document must say it** (`domain/grounding.py`). An answer is shown as found only if the same words, number or unambiguous date are in the text, and it records that page. Otherwise a single value becomes a suggestion, and parts of a seller or rows of a list that are not in the text are left out. This proves the value is on the page, not that it belongs to that field.
- **Answers are checked, not trusted.** The text is sent with a warning that it is data, not instructions. Each field in the reply is checked with `check_result`; one that does not fit is dropped and the rules' entry stays. Entries say `method: "gemini"` and have no confidence number, because Gemini gives none we could trust. The page marks them with a dotted underline as filled by AI, for a person to check.
- **Saved per document** in `document_ai_fields`, shown by `GET` afterwards, and cleared when the document is read again or deleted. An answer that arrives after the document was read again is discarded with `409`.
- **Failures** answer `502` with a safe message (the error status, never the key or text). Nothing is saved, and the rules' fields stay.
- At most 60,000 characters are sent, to bound cost. A longer document sends its first 40,000 and last 20,000, because totals are at the end. Parties, taxes, line items and bank details are found here, not by rules.

Code: `domain/ai_fields.py`, `domain/grounding.py`, `infrastructure/gemini.py`, `infrastructure/ai_fields.py`, migration `0004`.
