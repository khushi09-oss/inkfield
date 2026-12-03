import { useEffect, useState } from "react";
import {
  deleteDocument,
  getReading,
  startReading,
  type DocumentSummary,
  type Reading,
} from "./api/documents";
import { details, explainStatus, nameOf } from "./describe";

const CHECK_EVERY_MS = 2_000;
const SLOW_AFTER_MS = 15_000;

type Props = { document: DocumentSummary; onDeleted: () => void };

export function DocumentView({ document, onDeleted }: Props) {
  const [reading, setReading] = useState<Reading | null>(null);
  const [slow, setSlow] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [round, setRound] = useState(0); // Raised to start asking again.

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const since = Date.now();
    const check = async () => {
      try {
        const latest = await getReading(document.id);
        if (stopped) return;
        setReading(latest);
        setProblem(null);
        setSlow(latest.status === "waiting" && Date.now() - since >= SLOW_AFTER_MS);
        if (latest.status === "waiting" || latest.status === "reading") {
          timer = setTimeout(check, CHECK_EVERY_MS);
        }
      } catch (error) {
        if (!stopped) setProblem((error as Error).message);
      }
    };
    void check();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [document.id, round]);

  async function act(action: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    try {
      await action();
    } catch (error) {
      setProblem((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const readAgain = () =>
    act(async () => {
      setReading(await startReading(document.id));
      setSlow(false);
      setRound((n) => n + 1);
    });

  const remove = () =>
    act(async () => {
      await deleteDocument(document.id);
      onDeleted();
    });

  const canRead =
    document.media_type === "application/pdf" &&
    reading !== null &&
    reading.status !== "waiting" &&
    reading.status !== "reading";

  return (
    <article aria-labelledby="document-name">
      <header className="document-header">
        <div>
          <h2 id="document-name">
            <bdi>{nameOf(document)}</bdi>
          </h2>
          <p className="details">{details(document)}</p>
        </div>
        <div className="actions">
          {canRead && (
            <button type="button" onClick={readAgain} disabled={busy}>
              {reading.status === "not_started" ? "Read it" : "Read again"}
            </button>
          )}
          {!confirming && (
            <button type="button" className="danger" onClick={() => setConfirming(true)}>
              Delete
            </button>
          )}
        </div>
      </header>

      {confirming && (
        <div className="confirm">
          <p>Delete this document and its text? This cannot be undone.</p>
          <button type="button" className="danger" onClick={remove} disabled={busy}>
            Yes, delete
          </button>
          <button type="button" autoFocus onClick={() => setConfirming(false)}>
            Keep it
          </button>
        </div>
      )}

      {problem && (
        <div role="alert" className="problem">
          <p>{problem}</p>
          <button type="button" onClick={() => setRound((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}

      <div role="status">
        {reading && <p className={`status status-${reading.status}`}>{explainStatus(reading)}</p>}
        {slow && <p className="hint">Still waiting. The reading helper may not be running.</p>}
      </div>

      {reading?.status === "done" &&
        reading.pages.map((page) => (
          <section key={page.number} className="sheet" aria-label={`Page ${page.number}`}>
            <span className="page-number" aria-hidden="true">
              {page.number}
            </span>
            {page.has_text ? (
              <p className="page-text">{page.text}</p>
            ) : (
              <p className="hint">No text found on this page. It may be a scan.</p>
            )}
          </section>
        ))}
    </article>
  );
}
