import type { FieldEntry, Fields } from "./api/documents";

const textOf = (entry?: FieldEntry) =>
  entry?.status === "found" && typeof entry.value === "string" ? entry.value : null;

/** Who wrote a value decides its ink. */
const inkOf = (entry?: FieldEntry) => (entry?.method ? `ink-${entry.method}` : undefined);

/** The answer first: who it is from, how much, by when, and what still needs a person. */
export function Summary({ fields }: { fields: Fields }) {
  const { seller, total, currency, due_date: due } = fields.fields;
  const from = textOf((seller?.value as Record<string, FieldEntry> | null | undefined)?.name);
  const amount = textOf(total);
  const entries = Object.values(fields.fields);
  const toCheck = entries.filter(
    (e) => e.status === "unreadable" || (e.status === "found" && e.method === "gemini"),
  ).length;
  const corrected = entries.some((e) => e.method === "person");

  return (
    <div className="summary">
      {from && <p className={inkOf(seller)}>{from}</p>}
      {amount && (
        <p className={`summary-total ${inkOf(total) ?? ""}`}>
          {["Total", textOf(currency), amount].filter(Boolean).join(" ")}
        </p>
      )}
      {textOf(due) && <p className={inkOf(due)}>{`Due ${textOf(due)}`}</p>}
      {(toCheck > 0 || corrected) && (
        <p className="legend">
          {toCheck > 0 && <span className="check">{`${toCheck} to check`}</span>}
          {toCheck > 0 && <span className="ink-gemini">Underlined: filled by AI or unclear</span>}
          {corrected && <span className="ink-person">Blue: your changes</span>}
        </p>
      )}
    </div>
  );
}
