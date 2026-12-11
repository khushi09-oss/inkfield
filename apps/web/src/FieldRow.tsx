import { useState, type FormEvent, type ReactNode } from "react";
import type { FieldEntry } from "./api/documents";

type Props = {
  className: string;
  label: string;
  type: string;
  entry: FieldEntry;
  /** AI's guess, ready in the box so a person only has to confirm it. */
  suggestion?: string;
  onSave: (value: string) => Promise<void>;
  onUndo: () => Promise<void>;
  /** The value as shown when not being edited. */
  children: ReactNode;
};

/** One single-value field that a person can correct. */
export function FieldRow(props: Props) {
  const { className, label, type, entry, suggestion, onSave, onUndo, children } = props;
  const [draft, setDraft] = useState<string | null>(null); // null: not being edited.
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function act(action: () => Promise<void>) {
    setBusy(true);
    setProblem(null);
    try {
      await action();
      setDraft(null);
    } catch (error) {
      setProblem((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent) {
    event.preventDefault(); // Without this the browser reloads the page.
    if (draft !== null) void act(() => onSave(draft));
  }

  function close() {
    setDraft(null);
    setProblem(null);
  }

  return (
    <div className={className}>
      <dt>{label}</dt>
      <dd>
        {draft === null ? (
          <>
            {children}
            <button
              type="button"
              className="link reveal"
              aria-label={`Edit ${label}`}
              onClick={() =>
                setDraft(entry.status === "found" ? String(entry.value) : (suggestion ?? ""))
              }
            >
              Edit
            </button>
            {entry.method === "person" && (
              <button
                type="button"
                className="link"
                aria-label={`Undo your change to ${label}`}
                disabled={busy}
                onClick={() => void act(onUndo)}
              >
                Undo
              </button>
            )}
            {suggestion && (
              <span className="suggestion muted">
                {entry.raw_text
                  ? `AI suggests ${suggestion}`
                  : `AI suggests ${suggestion}, but the document does not say it`}
              </span>
            )}
          </>
        ) : (
          <form className="edit" onSubmit={save}>
            <input
              aria-label={label}
              type={type === "date" ? "date" : "text"}
              inputMode={type === "decimal" ? "decimal" : undefined}
              value={draft}
              autoFocus
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => event.key === "Escape" && close()}
            />
            <button type="submit" className="button primary" disabled={busy}>
              Save
            </button>
            <button type="button" className="button" onClick={close}>
              Cancel
            </button>
            <span className="hint">Leave empty if it is not on the document.</span>
          </form>
        )}
        {problem && (
          <p role="alert" className="hint">
            {problem}
          </p>
        )}
      </dd>
    </div>
  );
}
