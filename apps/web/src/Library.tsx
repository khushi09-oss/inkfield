import { useState, type ReactNode } from "react";
import type { ListedDocument, ReadingStatus } from "./api/documents";
import { addedOn, inProgress, nameOf } from "./describe";
import { StatusTag } from "./StatusTag";

const FILTERS: { label: string; matches: (status: ReadingStatus) => boolean }[] = [
  { label: "All", matches: () => true },
  { label: "Read", matches: (status) => status === "done" },
  { label: "In progress", matches: inProgress },
  { label: "Needs attention", matches: (status) => status !== "done" && !inProgress(status) },
];

/** A dash, so an empty cell does not look like a fault. */
const NONE = <span className="muted">–</span>;

/** For a read invoice, say what still needs a person. Otherwise, where its reading stands. */
function Status({ document }: { document: ListedDocument }) {
  const summary = document.summary;
  if (summary && summary.to_check > 0) {
    return <span className="tag tag-waiting">{summary.to_check} to check</span>;
  }
  if (summary && summary.total === null) {
    return <span className="tag tag-waiting">No total found</span>;
  }
  return <StatusTag status={document.reading_status} />;
}

type Props = { documents: ListedDocument[] | null; upload: ReactNode };

export function Library({ documents, upload }: Props) {
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState(0);

  const wanted = search.trim().toLowerCase();
  const found = (documents ?? []).filter(
    (document) =>
      FILTERS[filter]?.matches(document.reading_status) &&
      [nameOf(document), document.summary?.vendor ?? ""].some((text) =>
        text.toLowerCase().includes(wanted),
      ),
  );

  return (
    <>
      <header className="page-header">
        <h1>Documents</h1>
        {upload}
      </header>

      {documents === null && <p className="hint">Loading documents…</p>}

      {documents?.length === 0 && (
        <div className="drop-area">
          {/* Decorative, so screen readers skip it. Drawn with Hairline. */}
          <img src="/empty-tray.svg" alt="" width="220" height="200" />
          <h2>No documents yet</h2>
          <p>Drop a file here, or use Upload. PDF, JPEG or PNG, one at a time.</p>
        </div>
      )}

      {documents && documents.length > 0 && (
        <>
          <div className="toolbar">
            <input
              type="search"
              aria-label="Search by name or vendor"
              placeholder="Search by name or vendor"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            <div className="filters" role="group" aria-label="Filter by status">
              {FILTERS.map(({ label, matches }, index) => (
                <button
                  key={label}
                  type="button"
                  aria-pressed={index === filter}
                  onClick={() => setFilter(index)}
                >
                  {label} ({documents.filter((d) => matches(d.reading_status)).length})
                </button>
              ))}
            </div>
          </div>

          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col" className="extra">
                  Vendor
                </th>
                <th scope="col" className="number">
                  Total
                </th>
                <th scope="col" className="extra">
                  Due
                </th>
                <th scope="col">Status</th>
                <th scope="col" className="extra">
                  Added
                </th>
              </tr>
            </thead>
            <tbody>
              {found.map((document) => {
                const { vendor, total, currency, due_date } = document.summary ?? {};
                return (
                  <tr key={document.id}>
                    <td className="name">
                      <a href={`#/documents/${document.id}`}>
                        <bdi>{nameOf(document)}</bdi>
                      </a>
                    </td>
                    <td className="extra">{vendor ? <bdi>{vendor}</bdi> : NONE}</td>
                    <td className="number">
                      {total ? <bdi>{[currency, total].filter(Boolean).join(" ")}</bdi> : NONE}
                    </td>
                    <td className="extra">{due_date ?? NONE}</td>
                    <td>
                      <Status document={document} />
                    </td>
                    <td className="extra">{addedOn(document)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {found.length === 0 && <p className="hint">No documents match.</p>}
          <p className="hint">You can also drop a file anywhere on this page.</p>
        </>
      )}
    </>
  );
}
