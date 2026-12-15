import type { ReadingStatus } from "./api/documents";

const STEPS = ["Waiting", "Reading", "Read", "Fields found"];

type Props = { status: ReadingStatus; fieldsFound: boolean; fieldsFailed: boolean };

/** Where a document is on the way from upload to fields, drawn as a ruled line. */
export function ReadingSteps({ status, fieldsFound, fieldsFailed }: Props) {
  if (status === "not_started") return null;

  // `at` is the step in progress; steps before it are done. A failed reading stops at "Reading".
  const stopped = status === "failed" || status === "needs_ocr";
  const at =
    status === "waiting" ? 0 : status === "reading" || stopped ? 1 : fieldsFound ? STEPS.length : 3;

  return (
    <ol className="steps" aria-label="Reading progress">
      {STEPS.map((label, index) => {
        const state = index < at ? "done" : index === at ? (stopped ? "stop" : "now") : "todo";
        // If the fields cannot be loaded, the last step is neither done nor under way.
        const shown = index === 3 && fieldsFailed && !fieldsFound ? "todo" : state;
        return (
          <li
            key={label}
            className={`step-${shown}`}
            aria-current={shown === "now" ? "step" : undefined}
          >
            {label}
            {shown === "done" && <span className="sr-only"> (done)</span>}
            {shown === "stop" && <span className="sr-only"> (stopped)</span>}
          </li>
        );
      })}
    </ol>
  );
}
