import type { FieldEntry, Fields } from "./api/documents";

/** Just the value, however deep. Anything missing or unclear becomes null, never a guess. */
function plain(entry: FieldEntry): unknown {
  if (entry.status !== "found") return null;
  const value = entry.value;
  if (Array.isArray(value)) return (value as FieldEntry[]).map(plain);
  if (typeof value === "object" && value !== null) {
    const parts = Object.entries(value as Record<string, FieldEntry>);
    return Object.fromEntries(parts.map(([key, part]) => [key, plain(part)]));
  }
  return value; // Amounts stay as text, so no digits are lost.
}

/** The file a person downloads: the values, and which of them nobody has checked yet. */
export function exportFields(filename: string, { definition, fields }: Fields) {
  const entries = definition.fields.flatMap(({ key }) =>
    fields[key] ? [[key, fields[key]] as const] : [],
  );
  const keysWhere = (test: (entry: FieldEntry) => boolean) =>
    entries.filter(([, entry]) => test(entry)).map(([key]) => key);

  return {
    document: filename,
    fields: Object.fromEntries(entries.map(([key, entry]) => [key, plain(entry)])),
    needs_check: keysWhere(
      (e) => e.status === "unreadable" || (e.status === "found" && e.method === "gemini"),
    ),
    corrected: keysWhere((e) => e.method === "person"),
  };
}

/** A link target holding the JSON itself, so downloading needs no server call. */
export const jsonHref = (data: unknown) =>
  `data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(data, null, 2))}`;
