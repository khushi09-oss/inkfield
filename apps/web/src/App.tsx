import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import {
  ACCEPTED_TYPES,
  listDocuments,
  uploadDocument,
  type DocumentSummary,
} from "./api/documents";
import { DocumentView } from "./DocumentView";
import { details, nameOf } from "./describe";

const newestFirst = (documents: DocumentSummary[]) =>
  [...documents].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));

export function App() {
  const [documents, setDocuments] = useState<DocumentSummary[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [listProblem, setListProblem] = useState<string | null>(null);
  const [uploadProblem, setUploadProblem] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const load = useCallback(
    () =>
      listDocuments().then(
        (found) => {
          setDocuments(newestFirst(found));
          setListProblem(null);
        },
        (error: Error) => setListProblem(error.message),
      ),
    [],
  );

  useEffect(() => {
    void load();
  }, [load]);

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const input = event.target;
    const file = input.files?.[0];
    if (!file) return;
    input.value = ""; // So the same file can be chosen again.
    setUploadProblem(null);
    if (!ACCEPTED_TYPES.includes(file.type)) {
      setUploadProblem("Choose a PDF, JPEG or PNG file.");
      return;
    }
    setUploading(true);
    try {
      const added = await uploadDocument(file);
      setDocuments((current) => newestFirst([added, ...(current ?? [])]));
      setSelected(added.id);
    } catch (error) {
      setUploadProblem((error as Error).message);
    } finally {
      setUploading(false);
    }
  }

  const open = documents?.find((document) => document.id === selected);

  return (
    <>
      <header className="top">
        <h1>Inkfield</h1>
        <label className={uploading ? "upload busy" : "upload"}>
          <span aria-hidden="true">{uploading ? "Uploading…" : "Upload a document"}</span>
          <input
            type="file"
            aria-label="Upload a document"
            accept={ACCEPTED_TYPES.join(",")}
            onChange={upload}
            disabled={uploading}
          />
        </label>
      </header>

      {uploadProblem && (
        <p role="alert" className="problem banner">
          {uploadProblem}
        </p>
      )}

      <main className="desk">
        <nav aria-label="Your documents">
          {listProblem && (
            <div role="alert" className="problem">
              <p>{listProblem}</p>
              <button type="button" onClick={() => void load()}>
                Try again
              </button>
            </div>
          )}
          {documents === null && !listProblem && <p className="hint">Loading documents…</p>}
          {documents?.length === 0 && (
            <p className="hint">No documents yet. Upload a PDF, JPEG or PNG to start.</p>
          )}
          {documents && documents.length > 0 && (
            <ul aria-label="Documents" className="documents">
              {documents.map((document) => (
                <li key={document.id}>
                  <button
                    type="button"
                    aria-current={document.id === selected ? "true" : undefined}
                    onClick={() => setSelected(document.id)}
                  >
                    <bdi className="name">{nameOf(document)}</bdi>
                    <span className="details">{details(document)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </nav>

        <div className="reader">
          {open ? (
            <DocumentView
              key={open.id}
              document={open}
              onDeleted={() => {
                setDocuments((current) => (current ?? []).filter((d) => d.id !== open.id));
                setSelected(null);
              }}
            />
          ) : (
            <p className="hint">Choose a document to see the text read from it.</p>
          )}
        </div>
      </main>

      <footer>Test copy without logins. Use made-up documents only.</footer>
    </>
  );
}
