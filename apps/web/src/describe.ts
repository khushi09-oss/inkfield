import type { DocumentSummary, Reading } from "./api/documents";

export const nameOf = (document: DocumentSummary) => document.filename ?? "Unnamed document";

export function details(document: DocumentSummary): string {
  const kind = document.media_type === "application/pdf" ? "PDF" : "Image";
  const pages = document.page_count === 1 ? "1 page" : `${document.page_count} pages`;
  const kilobytes = Math.max(1, Math.round(document.size_bytes / 1024));
  const size = kilobytes < 1024 ? `${kilobytes} KB` : `${(kilobytes / 1024).toFixed(1)} MB`;
  return `${kind}, ${pages}, ${size}`;
}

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
      return "Not read yet.";
    case "waiting":
      return "Waiting to be read.";
    case "reading":
      return "Reading now.";
    case "done":
      return "Read.";
    case "needs_ocr":
      return "This is a scan or photo. Reading those is not built yet.";
    case "failed":
      return `Not read. ${FAILURES[reading.reason ?? ""] ?? "Something went wrong."}`;
  }
}
