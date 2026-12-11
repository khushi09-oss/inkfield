import type { ReactNode } from "react";
import type { FieldEntry } from "./api/documents";
import { labelOf } from "./describe";

// The server does not keep an order inside groups, so the useful parts are put first.
const ORDER = ["name", "description", "full_text", "quantity", "unit", "unit_price", "rate"];
const rank = (key: string) => {
  const place = ORDER.indexOf(key);
  return place === -1 ? ORDER.length : place;
};

/** The parts of a group (a seller, one line item) that have something in them. */
function foundParts(value: unknown): [string, FieldEntry][] {
  if (typeof value !== "object" || value === null) return [];
  return Object.entries(value as Record<string, FieldEntry>)
    .filter(([, part]) => part.status !== "not_found")
    .sort(([a], [b]) => rank(a) - rank(b));
}

/** A value, coloured by who wrote it. The note says the same for those who cannot see colour. */
export function Ink({ entry, children }: { entry: FieldEntry; children: ReactNode }) {
  const note =
    entry.method === "gemini"
      ? "filled by AI, check it"
      : entry.method === "person"
        ? "corrected by you"
        : null;
  // Groups and tables get a coloured edge; single values get an underline.
  const block = typeof entry.value === "object" && entry.value !== null;
  const Tag = block ? "div" : "span";
  const ink = note ? `ink ink-${entry.method}` : "ink";
  return (
    <Tag className={block ? `${ink} ink-block` : ink} title={note ?? undefined}>
      {children}
      {note && <span className="sr-only"> ({note})</span>}
    </Tag>
  );
}

/** A found value, whether plain text, a group (a seller) or a list (line items). */
export function Value({ entry }: { entry: FieldEntry }) {
  if (entry.status === "unreadable") {
    return (
      <>
        <span className="check">Check this</span> <bdi>{entry.raw_text}</bdi>
      </>
    );
  }
  const value = entry.value;
  if (Array.isArray(value)) return <Items items={value as FieldEntry[]} />;
  if (typeof value === "object" && value !== null) return <Group value={value} />;
  return <bdi>{String(value)}</bdi>;
}

function Group({ value }: { value: object }) {
  return (
    <div className="group">
      {foundParts(value).map(([key, part]) => {
        if (key === "name") {
          return (
            <strong key={key}>
              <Value entry={part} />
            </strong>
          );
        }
        // An address in full already says its city and country.
        const whole = key === "address" && foundParts(part.value).find(([k]) => k === "full_text");
        const plain = whole || key === "full_text";
        return (
          <span key={key}>
            {!plain && <span className="muted">{labelOf(key)}: </span>}
            <Value entry={whole ? whole[1] : part} />
          </span>
        );
      })}
    </div>
  );
}

/** A list of groups as a table: one row each, one column for each part any of them has. */
function Items({ items }: { items: FieldEntry[] }) {
  const columns = [...new Set(items.flatMap((item) => foundParts(item.value).map(([k]) => k)))];
  columns.sort((a, b) => rank(a) - rank(b));
  if (columns.length === 0) {
    return (
      <div className="group">
        {items.map((item, index) => (
          <Value key={index} entry={item} />
        ))}
      </div>
    );
  }
  return (
    <div className="table-scroll">
      <table className="items-table">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column}>{labelOf(column)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((item, index) => {
            const parts = Object.fromEntries(foundParts(item.value));
            return (
              <tr key={index}>
                {item.status === "found" ? (
                  columns.map((column) => (
                    <td key={column}>{parts[column] && <Value entry={parts[column]} />}</td>
                  ))
                ) : (
                  <td colSpan={columns.length}>
                    <Value entry={item} />
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
