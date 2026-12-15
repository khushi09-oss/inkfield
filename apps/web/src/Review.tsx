import { useState } from "react";
import { deleteDocument, type ListedDocument } from "./api/documents";
import { addedOn, explainStatus, inProgress, kindOf, nameOf, sizeOf } from "./describe";
import { exportFields, jsonHref } from "./exportFields";
import { FieldList } from "./FieldList";
import { Original } from "./Original";
import { ReadingSteps } from "./ReadingSteps";
import { StatusTag } from "./StatusTag";
import { useFields } from "./useFields";
import { useReading } from "./useReading";

type Props = { document: ListedDocument; onDeleted: () => void };

/** One document: the original on the left, what was read from it on the right. */
export function Review({ document, onDeleted }: Props) {
  const { reading, slow, problem, retry, readAgain } = useReading(document.id);
  const {
    fields,
    problem: fieldsProblem,
    ask,
    asking,
    askProblem,
    correct,
    undo,
  } = useFields(document.id, reading?.status === "done");
  const [actionProblem, setActionProblem] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  // On a phone the original and the details take turns; wide screens show both.
  const [view, setView] = useState<"original" | "details">("details");

  async function act(action: () => Promise<void>) {
    setBusy(true);
    setActionProblem(null);
    try {
      await action();
    } catch (error) {
      setActionProblem((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const remove = () =>
    act(async () => {
      await deleteDocument(document.id);
      onDeleted();
    });

  const canRead =
    document.media_type === "application/pdf" && reading !== null && !inProgress(reading.status);
  const shownProblem = actionProblem ?? problem;

  return (
    <>
      <header className="review-header">
        <a href="#/" className="back">
          All documents
        </a>
        <h1>
          <bdi>{nameOf(document)}</bdi>
        </h1>
        <StatusTag status={reading?.status ?? document.reading_status} />
        <div className="actions">
          {reading?.status === "done" && fields && (
            <a
              className="button primary"
              download={`${nameOf(document).replace(/\.[^.]+$/, "")}.json`}
              href={jsonHref(exportFields(nameOf(document), fields))}
            >
              Download JSON
            </a>
          )}
          {canRead && (
            <button type="button" className="button" onClick={() => act(readAgain)} disabled={busy}>
              {reading.status === "not_started" ? "Read it" : "Read again"}
            </button>
          )}
          {!confirming && (
            <button type="button" className="button danger" onClick={() => setConfirming(true)}>
              Delete
            </button>
          )}
        </div>
      </header>

      {confirming && (
        <div className="notice confirm">
          <p>Delete this document and its text? This cannot be undone.</p>
          <button type="button" className="button danger" onClick={remove} disabled={busy}>
            Yes, delete
          </button>
          <button type="button" className="button" autoFocus onClick={() => setConfirming(false)}>
            Keep it
          </button>
        </div>
      )}

      {shownProblem && (
        <div role="alert" className="notice problem">
          <p>{shownProblem}</p>
          <button
            type="button"
            className="button"
            onClick={() => {
              setActionProblem(null);
              retry();
            }}
          >
            Try again
          </button>
        </div>
      )}

      <div className="view-switch" role="group" aria-label="Show">
        {(["details", "original"] as const).map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={view === name}
            onClick={() => setView(name)}
          >
            {name === "details" ? "Details" : "Original"}
          </button>
        ))}
      </div>

      <div className="review" data-view={view}>
        <Original document={document} />
        <div className="panel">
          {reading && (
            <ReadingSteps
              status={reading.status}
              fieldsFound={fields !== null && fields !== undefined}
              fieldsFailed={fieldsProblem !== null && fieldsProblem !== undefined}
            />
          )}
          <div role="status">
            {reading && (
              <p className={`banner banner-${reading.status}`}>
                {inProgress(reading.status) && <span className="spinner" aria-hidden="true" />}
                <span>{explainStatus(reading)}</span>
              </p>
            )}
            {slow && <p className="hint">Still waiting. The reading helper may not be running.</p>}
          </div>

          {reading?.status === "done" && (
            <section aria-labelledby="fields-found">
              <h2 id="fields-found">Fields</h2>
              {fieldsProblem && <p className="hint">{fieldsProblem}</p>}
              {askProblem && <p className="hint">{askProblem}</p>}
              {fields && (
                <FieldList
                  fields={fields}
                  asking={asking}
                  onAsk={ask}
                  onSave={correct}
                  onUndo={undo}
                />
              )}
            </section>
          )}

          {reading?.status === "done" && (
            <section aria-labelledby="text-read">
              <h2 id="text-read">Text read</h2>
              {reading.pages.map((page) => (
                <section key={page.number} className="sheet" aria-label={`Page ${page.number}`}>
                  <h3>Page {page.number}</h3>
                  {page.has_text ? (
                    <p className="page-text">{page.text}</p>
                  ) : (
                    <p className="hint">No text found on this page. It may be a scan.</p>
                  )}
                </section>
              ))}
            </section>
          )}

          <section aria-labelledby="file-details">
            <h2 id="file-details">File details</h2>
            <dl>
              <dt>Type</dt>
              <dd>{kindOf(document)}</dd>
              <dt>Pages</dt>
              <dd>{document.page_count}</dd>
              <dt>Size</dt>
              <dd>{sizeOf(document)}</dd>
              <dt>Added</dt>
              <dd>{addedOn(document)}</dd>
            </dl>
          </section>
        </div>
      </div>
    </>
  );
}
