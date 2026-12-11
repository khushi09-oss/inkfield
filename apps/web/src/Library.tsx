import { useState, type ReactNode } from "react";
import type { ListedDocument, ReadingStatus } from "./api/documents";
import { addedOn, inProgress, kindOf, nameOf, sizeOf } from "./describe";
import { StatusTag } from "./StatusTag";

const FILTERS: { label: string; matches: (status: ReadingStatus) => boolean }[] = [
  { label: "All", matches: () => true },
  { label: "Read", matches: (status) => status === "done" },
  { label: "In progress", matches: inProgress },
  { label: "Needs attention", matches: (status) => status !== "done" && !inProgress(status) },
];

type Props = { documents: ListedDocument[] | null; upload: ReactNode };

export function Library({ documents, upload }: Props) {
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState(0);

  const found = (documents ?? []).filter(
    (document) =>
      FILTERS[filter]?.matches(document.reading_status) &&
      nameOf(document).toLowerCase().includes(search.trim().toLowerCase()),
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
              aria-label="Search by name"
              placeholder="Search by name"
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
                <th scope="col">Status</th>
                <th scope="col" className="extra">
                  Type
                </th>
                <th scope="col" className="extra number">
                  Pages
                </th>
                <th scope="col" className="extra number">
                  Size
                </th>
                <th scope="col" className="extra">
                  Added
                </th>
              </tr>
            </thead>
            <tbody>
              {found.map((document) => (
                <tr key={document.id}>
                  <td className="name">
                    <a href={`#/documents/${document.id}`}>
                      <bdi>{nameOf(document)}</bdi>
                    </a>
                  </td>
                  <td>
                    <StatusTag status={document.reading_status} />
                  </td>
                  <td className="extra">{kindOf(document)}</td>
                  <td className="extra number">{document.page_count}</td>
                  <td className="extra number">{sizeOf(document)}</td>
                  <td className="extra">{addedOn(document)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {found.length === 0 && <p className="hint">No documents match.</p>}
          <p className="hint">You can also drop a file anywhere on this page.</p>
        </>
      )}
    </>
  );
}
