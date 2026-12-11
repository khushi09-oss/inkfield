import { useState, useSyncExternalStore, type DragEvent } from "react";
import { ACCEPTED_TYPES, uploadDocument } from "./api/documents";
import { Library } from "./Library";
import { Review } from "./Review";
import { UploadButton } from "./UploadButton";
import { useDocuments } from "./useDocuments";

// The open document is kept in the address, so the browser's Back button works.
function useOpenId(): string | null {
  const hash = useSyncExternalStore(
    (changed) => {
      window.addEventListener("hashchange", changed);
      return () => window.removeEventListener("hashchange", changed);
    },
    () => window.location.hash,
  );
  return /^#\/documents\/([0-9a-f-]+)$/.exec(hash)?.[1] ?? null;
}

const show = (id: string | null) => {
  window.location.hash = id ? `/documents/${id}` : "/";
};

const carriesFiles = (event: DragEvent) => event.dataTransfer.types.includes("Files");

export function App() {
  const openId = useOpenId();
  const { documents, problem, load, checked } = useDocuments(openId);
  const [uploadProblem, setUploadProblem] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);

  async function upload(files: File[]) {
    const [file, ...more] = files;
    if (!file || uploading) return;
    setUploadProblem(null);
    if (more.length > 0) return setUploadProblem("Upload one file at a time.");
    if (!ACCEPTED_TYPES.includes(file.type)) {
      return setUploadProblem("Choose a PDF, JPEG or PNG file.");
    }
    setUploading(true);
    try {
      const added = await uploadDocument(file);
      await load();
      show(added.id);
    } catch (error) {
      setUploadProblem((error as Error).message);
    } finally {
      setUploading(false);
    }
  }

  const open = documents?.find((document) => document.id === openId);

  return (
    <div className="shell">
      <div className="sidebar">
        <a href="#/" className="brand">
          Inkfield
        </a>
        <nav aria-label="Main">
          <a href="#/" aria-current="page">
            Documents
          </a>
        </nav>
        <p className="warning">Test copy without logins. Use made-up documents only.</p>
      </div>

      <main
        className={dragging ? "dragging" : undefined}
        // Without preventDefault the browser would leave the page and open the file.
        onDragOver={(event) => {
          if (!carriesFiles(event)) return;
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
        }}
        onDrop={(event) => {
          if (!carriesFiles(event)) return;
          event.preventDefault();
          setDragging(false);
          void upload(Array.from(event.dataTransfer.files));
        }}
      >
        {uploadProblem && (
          <p role="alert" className="notice problem">
            {uploadProblem}
          </p>
        )}
        {problem && (
          <div role="alert" className="notice problem">
            <p>{problem}</p>
            <button type="button" className="button" onClick={() => void load()}>
              Try again
            </button>
          </div>
        )}

        {problem && documents === null ? null : openId === null ? (
          <Library
            documents={documents}
            upload={<UploadButton uploading={uploading} onFiles={(f) => void upload(f)} />}
          />
        ) : open ? (
          <Review
            key={open.id}
            document={open}
            // Refreshed first, so the deleted document does not flash up in the list.
            onDeleted={() => void load().then(() => show(null))}
          />
        ) : (
          <p className="hint">
            {/* With a stale list, a missing document may only be a new one. */}
            {problem ? "" : documents && checked ? "This document no longer exists. " : "Loading… "}
            <a href="#/">All documents</a>
          </p>
        )}
      </main>
    </div>
  );
}
