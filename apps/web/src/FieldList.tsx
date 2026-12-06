import type { FieldEntry, Fields } from "./api/documents";
import { labelOf } from "./describe";

function show(entry: FieldEntry) {
  if (entry.status === "not_found") return <span className="muted">Not found</span>;
  if (entry.status === "unreadable") {
    return (
      <>
        <span className="check">Check this</span> <bdi>{entry.raw_text}</bdi>
      </>
    );
  }
  const text = typeof entry.value === "string" ? entry.value : JSON.stringify(entry.value);
  return (
    <>
      <bdi>{text}</bdi>
      {entry.source && <span className="muted"> · page {entry.source.page}</span>}
    </>
  );
}

/** What was found, field by field. Anything unsure is marked for a person to check. */
export function FieldList({ fields }: { fields: Fields }) {
  const keys = fields.definition.fields.map((field) => field.key);
  const found = keys.filter((key) => fields.fields[key]?.status === "found").length;
  return (
    <>
      <p className="hint">
        Simple rules found {found} of {keys.length} fields. The rest were not found, or are not read
        by rules yet.
      </p>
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
