import type { DocumentSummary, Reading, ReadingStatus } from "./api/documents";

export const nameOf = (document: DocumentSummary) => document.filename ?? "Unnamed document";

export const kindOf = (document: DocumentSummary) =>
  document.media_type === "application/pdf" ? "PDF" : "Image";

export function sizeOf(document: DocumentSummary): string {
  const kilobytes = Math.max(1, Math.round(document.size_bytes / 1024));
  return kilobytes < 1024 ? `${kilobytes} KB` : `${(kilobytes / 1024).toFixed(1)} MB`;
}

export const addedOn = (document: DocumentSummary) =>
  new Date(document.created_at).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });

/** The short label on a status tag. */
export const STATUS_LABELS: Record<ReadingStatus, string> = {
  not_started: "Not read",
  waiting: "Waiting",
  reading: "Reading",
  done: "Read",
  needs_ocr: "Needs scan reading",
  failed: "Failed",
};

export const inProgress = (status: ReadingStatus) => status === "waiting" || status === "reading";

const FAILURES: Record<string, string> = {
  damaged_file: "The file seems to be damaged.",
  password_protected: "The file is locked with a password.",
  timed_out: "Reading took too long and was stopped.",
  too_much_text: "The file has more text than Inkfield can take.",
  over_memory: "The file needed more memory than is allowed.",
  reader_crashed: "The reader stopped unexpectedly.",
  reader_error: "The reader ran into a problem.",
  file_missing: "The stored file is missing. Delete this document and upload it again.",
  unavailable: "Storage or the database was unavailable.",
  interrupted: "Reading was interrupted.",
};

export function explainStatus(reading: Reading): string {
  switch (reading.status) {
    case "not_started":
      return "This document has not been read yet.";
    case "waiting":
      return "Waiting to be read.";
    case "reading":
      return "Reading your document.";
    case "done":
      return "The text below was read from this document.";
    case "needs_ocr":
      return "This is a scan or photo. Reading those is not built yet.";
    case "failed":
      return `Not read. ${FAILURES[reading.reason ?? ""] ?? "Something went wrong."}`;
  }
}

/** A field's key written for a person: invoice_number becomes "Invoice number". */
export const labelOf = (key: string) => {
  const words = key.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};
