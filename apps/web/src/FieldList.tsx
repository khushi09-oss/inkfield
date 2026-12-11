import type { FieldEntry, Fields } from "./api/documents";
import { labelOf } from "./describe";
import { FieldRow } from "./FieldRow";
import { Summary } from "./Summary";
import { Ink, Value } from "./Values";

const EDITABLE = ["string", "date", "decimal"]; // The server allows the same ones.

/** Fields are grouped by kind, not by name, so any document type lays out sensibly. */
const SECTIONS = [
  { name: "details", types: ["string", "date", "boolean", "integer", "enum"] },
  { name: "parties", types: ["object"] },
  { name: "lists", types: ["array"] },
  { name: "amounts", types: ["decimal"] },
];

function show(entry: FieldEntry, required: boolean, suggestion?: string) {
  if (entry.status === "not_found") {
    if (entry.method === "person") return <Ink entry={entry}>Not on the document</Ink>;
    if (required) return <span className="check">Required, but not found</span>;
    return <span className="muted">Not found</span>;
  }
  // An unreadable value is nobody's answer yet, so it gets no "filled by AI" mark.
  const value = <Value entry={entry} />;
  return (
    <>
      {entry.status === "found" ? <Ink entry={entry}>{value}</Ink> : value}
      {entry.source && <span className="page muted"> page {entry.source.page}</span>}
      {suggestion && (
        <span className="suggestion muted">
          {entry.raw_text
            ? `AI suggests ${suggestion}`
            : `AI suggests ${suggestion}, but the document does not say it`}
        </span>
      )}
    </>
  );
}

type Props = {
  fields: Fields;
  asking: boolean;
  onAsk: () => void;
  onSave: (key: string, value: string) => Promise<void>;
  onUndo: (key: string) => Promise<void>;
};

/** What was found, most important first. Anything unsure is marked for a person to check. */
export function FieldList({ fields, asking, onAsk, onSave, onUndo }: Props) {
  const all = fields.definition.fields.filter(({ key }) => fields.fields[key]);
  const found = all.filter(({ key }) => fields.fields[key]!.status === "found").length;
  const required = new Set(
    fields.review.filter((p) => p.code === "missing_required").map((p) => p.location),
  );
  // A person's "not on the document" is an answer, and a required gap needs one: both stay out.
  const missing = all.filter(({ key }) => {
    const entry = fields.fields[key]!;
    return entry.status === "not_found" && entry.method !== "person" && !required.has(key);
  });
  const shown = all.filter((field) => !missing.includes(field));
  const { available, ran } = fields.ai;

  function row({ key, type }: { key: string; type: string }) {
    const entry = fields.fields[key]!;
    const className = key === "total" ? "field field-total" : "field";
    const suggestion = fields.suggestions?.[key];
    const shownValue = show(entry, required.has(key), suggestion);
    return EDITABLE.includes(type) ? (
      <FieldRow
        key={key}
        className={className}
        label={labelOf(key)}
        type={type}
        entry={entry}
        suggestion={suggestion}
        onSave={(value) => onSave(key, value)}
        onUndo={() => onUndo(key)}
      >
        {shownValue}
      </FieldRow>
    ) : (
      <div key={key} className={className}>
        <dt>{labelOf(key)}</dt>
        <dd>{shownValue}</dd>
      </div>
    );
  }

  return (
    <>
      <Summary fields={fields} />
      {!ran && available && (
        <p>
          <button type="button" className="button" onClick={onAsk} disabled={asking}>
            {asking ? "Filling in…" : "Fill missing fields with AI"}
          </button>
          <span className="hint">
            {" "}
            Sends this document’s text to Google. Use made-up documents only.
          </span>
        </p>
      )}
      {!available && !ran && <p className="hint">AI is switched off, so only simple rules ran.</p>}
      {SECTIONS.map(({ name, types }) => {
        const rows = shown.filter((field) => types.includes(field.type));
        return rows.length > 0 ? (
          <dl key={name} className={`fields fields-${name}`}>
            {rows.map(row)}
          </dl>
        ) : null;
      })}
      {missing.length > 0 && (
        <details className="missing">
          <summary>
            {missing.length} {missing.length === 1 ? "field" : "fields"} not found
          </summary>
          <dl className="fields">{missing.map(row)}</dl>
        </details>
      )}
      <p className="hint">
        Found {found} of {all.length} fields.
      </p>
    </>
  );
}
