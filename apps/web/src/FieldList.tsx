import type { FieldEntry, Fields } from "./api/documents";
import { labelOf } from "./describe";

/** A found value, whether plain text, a group of values (a seller) or a list (line items). */
function Value({ entry }: { entry: FieldEntry }) {
  const value = entry.value;
  if (Array.isArray(value)) {
    return (
      <ol className="items">
        {(value as FieldEntry[]).map((item, index) => (
          <li key={index}>
            <Value entry={item} />
          </li>
        ))}
      </ol>
    );
  }
  if (typeof value === "object" && value !== null) {
    const parts = Object.entries(value as Record<string, FieldEntry>).filter(
      ([, part]) => part.status !== "not_found",
    );
    return (
      <ul className="items">
        {parts.map(([key, part]) => (
          <li key={key}>
            <span className="muted">{labelOf(key)}: </span>
            <Value entry={part} />
          </li>
        ))}
      </ul>
    );
  }
  return <bdi>{String(value)}</bdi>;
}

function show(entry: FieldEntry) {
  if (entry.status === "not_found") return <span className="muted">Not found</span>;
  if (entry.status === "unreadable") {
    return (
      <>
        <span className="check">Check this</span> <bdi>{entry.raw_text}</bdi>
      </>
    );
  }
  return (
    <>
      <Value entry={entry} />
      {entry.source && <span className="muted"> · page {entry.source.page}</span>}
      {entry.method === "gemini" && <span className="check"> · found by Gemini, check it</span>}
    </>
  );
}

type Props = { fields: Fields; asking: boolean; onAsk: () => void };

/** What was found, field by field. Anything unsure is marked for a person to check. */
export function FieldList({ fields, asking, onAsk }: Props) {
  const keys = fields.definition.fields.map((field) => field.key);
  const found = keys.filter((key) => fields.fields[key]?.status === "found").length;
  const { available, ran } = fields.ai;
  return (
    <>
      <p className="hint">
        {ran ? "Rules and Gemini" : "Simple rules"} found {found} of {keys.length} fields. The rest
        were not found{ran ? "." : ", or are not read by rules yet."}
      </p>
      {!ran && available && (
        <p>
          <button type="button" className="button" onClick={onAsk} disabled={asking}>
            {asking ? "Asking Gemini…" : "Ask Gemini for the missing fields"}
          </button>
          <span className="hint">
            {" "}
            Sends this document’s text to Google. Use made-up documents only.
          </span>
        </p>
      )}
      {!available && !ran && (
        <p className="hint">Gemini is switched off, so only simple rules ran.</p>
      )}
      <dl className="fields">
        {keys.map((key) => {
          const entry = fields.fields[key];
          return entry ? (
            <div key={key} className="field">
              <dt>{labelOf(key)}</dt>
              <dd>{show(entry)}</dd>
            </div>
          ) : null;
        })}
      </dl>
    </>
  );
}
