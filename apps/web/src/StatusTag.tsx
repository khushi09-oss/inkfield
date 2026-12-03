import type { ReadingStatus } from "./api/documents";
import { STATUS_LABELS } from "./describe";

export function StatusTag({ status }: { status: ReadingStatus }) {
  return <span className={`tag tag-${status}`}>{STATUS_LABELS[status]}</span>;
}
