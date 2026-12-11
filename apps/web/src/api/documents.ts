export type DocumentSummary = {
  id: string;
  filename: string | null;
  media_type: string;
  size_bytes: number;
  page_count: number;
  created_at: string;
};

/** The few things a person scans a list of invoices for. */
export type InvoiceSummary = {
  vendor: string | null;
  total: string | null;
  currency: string | null;
  due_date: string | null;
  to_check: number;
};

/** A document in the list also says where its reading stands, and once read, what it holds. */
export type ListedDocument = DocumentSummary & {
  reading_status: ReadingStatus;
  summary?: InvoiceSummary | null;
};

export const fileUrl = (id: string) => `/api/documents/${id}/file`;

export type ReadingStatus = "not_started" | "waiting" | "reading" | "done" | "needs_ocr" | "failed";

export type Page = { number: number; text: string; has_text: boolean };

export type Reading = { status: ReadingStatus; reason: string | null; pages: Page[] };

export type FieldEntry = {
  status: "found" | "not_found" | "unreadable";
  value: unknown;
  raw_text?: string;
  source?: { page: number };
  method?: string;
};

/** What was found in a document, one entry per field of the definition. */
export type Fields = {
  definition: { fields: { key: string; type: string }[] };
  fields: Record<string, FieldEntry>;
  review: { location: string; code: string; message: string }[];
  /** What AI thinks an unreadable field says. A person decides. */
  suggestions?: Record<string, string>;
  /** Gemini can be asked only when it is switched on; `ran` once it has been asked. */
  ai: { available: boolean; ran: boolean };
};

export const ACCEPTED_TYPES = ["application/pdf", "image/jpeg", "image/png"];

const UNREACHABLE = "Can’t reach Inkfield. Check that the app is running.";

/** An error whose message can be shown to a person. */
export class ApiError extends Error {}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError(UNREACHABLE);
  }
  if (!response.ok) throw new ApiError(await explain(response));
  return response;
}

/** The server's own words for a refusal, where it sent any. */
async function explain(response: Response): Promise<string> {
  if (response.status === 413) return "That file is too large.";
  const body = (await response.json().catch(() => null)) as {
    detail?: unknown;
    problems?: { message: string }[];
  } | null;
  if (body?.problems?.length) return body.problems.map((problem) => problem.message).join(" ");
  if (typeof body?.detail === "string") return body.detail;
  return UNREACHABLE;
}

async function readJson<T>(response: Response, looksRight: (body: unknown) => boolean): Promise<T> {
  const body: unknown = await response.json().catch(() => null);
  if (!looksRight(body)) throw new ApiError(UNREACHABLE);
  return body as T;
}

const isDocument = (body: unknown) => typeof body === "object" && body !== null && "id" in body;
const isFields = (body: unknown) =>
  typeof body === "object" &&
  body !== null &&
  "fields" in body &&
  "definition" in body &&
  "ai" in body;
const isReading = (body: unknown) =>
  typeof body === "object" && body !== null && "status" in body && "pages" in body;

export async function listDocuments(): Promise<ListedDocument[]> {
  return readJson(
    await send("/documents"),
    (body) => Array.isArray(body) && body.every(isDocument),
  );
}

export async function uploadDocument(file: File): Promise<DocumentSummary> {
  const response = await send("/documents", {
    method: "POST",
    headers: { "Content-Type": file.type, "X-Filename": encodeURIComponent(file.name) },
    body: file,
  });
  return readJson(response, isDocument);
}

export async function deleteDocument(id: string): Promise<void> {
  await send(`/documents/${id}`, { method: "DELETE" });
}

export async function getReading(id: string): Promise<Reading> {
  return readJson(await send(`/documents/${id}/reading`), isReading);
}

export async function startReading(id: string): Promise<Reading> {
  const response = await send(`/documents/${id}/reading`, {
    method: "POST",
    // Required even without a body: it is what stops other websites from calling the API.
    headers: { "Content-Type": "application/json" },
  });
  return readJson(response, isReading);
}

export async function getFields(id: string): Promise<Fields> {
  return readJson(await send(`/documents/${id}/fields`), isFields);
}

/** Sends this document's text to Gemini, so call it only when the person asks. */
export async function askGemini(id: string): Promise<Fields> {
  const response = await send(`/documents/${id}/fields/ai`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  return readJson(response, isFields);
}

/** Save a person's value for one field. An empty value means it is not on the document. */
export async function correctField(id: string, key: string, value: string): Promise<Fields> {
  const response = await send(`/documents/${id}/fields/${key}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ value }),
  });
  return readJson(response, isFields);
}

/** Drop a correction, so what was found shows again. */
export async function undoCorrection(id: string, key: string): Promise<Fields> {
  return readJson(await send(`/documents/${id}/fields/${key}`, { method: "DELETE" }), isFields);
}
