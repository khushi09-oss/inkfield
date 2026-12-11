import type { FieldEntry, Fields } from "./api/documents";

const textOf = (entry?: FieldEntry) =>
  entry?.status === "found" && typeof entry.value === "string" ? entry.value : null;

/** Values AI filled in carry the same dotted mark here as in the list. */
const inkOf = (entry?: FieldEntry) => (entry?.method === "gemini" ? "ink-gemini" : undefined);

/** The answer first: who it is from, how much, by when, and what still needs a person. */
export function Summary({ fields }: { fields: Fields }) {
  const { seller, total, currency, due_date: due } = fields.fields;
  const from = textOf((seller?.value as Record<string, FieldEntry> | null | undefined)?.name);
  const amount = textOf(total);
  const entries = Object.values(fields.fields);
  const filledByAi = entries.filter((e) => e.status === "found" && e.method === "gemini").length;
  const toCheck = filledByAi + entries.filter((e) => e.status === "unreadable").length;

  return (
    <div className="summary">
      {from && <p className={inkOf(seller)}>{from}</p>}
      {amount && (
        <p className={`summary-total ${inkOf(total) ?? ""}`}>
          {["Total", textOf(currency), amount].filter(Boolean).join(" ")}
        </p>
      )}
      {textOf(due) && <p className={inkOf(due)}>{`Due ${textOf(due)}`}</p>}
      {toCheck > 0 && (
        <p className="legend">
          <span className="check">{`${toCheck} to check`}</span>
          {filledByAi > 0 && (
            <span className="muted">A dotted underline means AI filled it in.</span>
          )}
        </p>
      )}
    </div>
  );
}
