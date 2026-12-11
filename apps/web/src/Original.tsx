import { useState } from "react";
import { fileUrl, type DocumentSummary } from "./api/documents";
import { nameOf } from "./describe";

/** The uploaded file itself. PDFs use the browser's viewer, with its zoom and page controls. */
export function Original({ document }: { document: DocumentSummary }) {
  const [actualSize, setActualSize] = useState(false);
  const [broken, setBroken] = useState(false);
  const url = fileUrl(document.id);
  const isPdf = document.media_type === "application/pdf";

  return (
    <section className="original" aria-label="Original">
      <div className="original-bar">
        <span>Original</span>
        {!isPdf && (
          <button type="button" aria-pressed={actualSize} onClick={() => setActualSize((v) => !v)}>
            Actual size
          </button>
        )}
        <a href={url} target="_blank" rel="noreferrer">
          Open in a new tab
        </a>
      </div>
      {isPdf ? (
        // Thumbnails closed and the page fitted to the width, or little of it is visible.
        <iframe title="Original document" src={`${url}#toolbar=0&navpanes=0&view=FitH`} />
      ) : broken ? (
        <p className="hint">The picture could not be shown.</p>
      ) : (
        <div className="picture">
          <img
            draggable={false} // Dragging it onto the page would upload a copy.
            src={url}
            alt={`Original document: ${nameOf(document)}`}
            className={actualSize ? "actual" : undefined}
            onError={() => setBroken(true)}
          />
        </div>
      )}
    </section>
  );
}
