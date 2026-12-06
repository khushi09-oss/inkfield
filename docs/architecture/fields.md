# Finding fields with rules

Once a digital PDF has been [read](reading.md), simple rules look for invoice fields in its text.
This is the first step of extraction. Language models and scans come later.

`GET /documents/{id}/fields` works the result out from the saved page text on each request and
returns it together with the definition it follows. Nothing is stored yet. It answers `409` until
the reading is `done`, so scans and photos have no fields yet.

## How a field is found

- The definition is the built-in [invoice definition](../../apps/api/src/inkfield/domain/invoice.json).
- A rule needs a label and its value on the same line, for example `Invoice No: INV-9`. Labels are English.
- Every field has an entry: `found`, `not_found`, or `unreadable`. An entry that was found says which page it came from and `method: "rules"`. Rules give no confidence number.
- A date or amount that could be read two ways is `unreadable` and keeps its text as written. `03/04/2026` is not guessed. `12,50` is not guessed. `1,234.50` is read as 1234.50.
- The currency is set only when the document names exactly one code (such as `EUR`) or one of `€ £ ₹`. A `$` could be several currencies, so it is not used.
- Rules try: invoice number, invoice and due dates, purchase order, payment terms, subtotal, discount, shipping, total, amount paid, balance due and currency. Parties, taxes, line items and bank details are `not_found` until a later step.
- Every result is checked with the same result check as any other (`check_result`). A required field that was not found is returned as something for a person to review.

Code: `domain/extract_rules.py`, `domain/invoice.py`, `api/fields.py`.
