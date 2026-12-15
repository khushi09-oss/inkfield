import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

const PDF = {
  id: "11111111-1111-1111-1111-111111111111",
  filename: "invoice.pdf",
  media_type: "application/pdf",
  size_bytes: 2048,
  page_count: 2,
  created_at: "2026-12-03T10:00:00Z",
  reading_status: "done",
};
const PHOTO = {
  id: "22222222-2222-2222-2222-222222222222",
  filename: "photo.png",
  media_type: "image/png",
  size_bytes: 3_145_728,
  page_count: 1,
  created_at: "2026-12-03T11:00:00Z",
  reading_status: "needs_ocr",
};

type Reply = () => Response | Promise<Response>;
let routes: Record<string, Reply>;
let calls: { route: string; init: RequestInit | undefined }[];

const json =
  (body: unknown, status = 200): Reply =>
  () =>
    Response.json(body, { status });
const reading = (status: string, extra: object = {}) =>
  json({ status, reason: null, pages: [], ...extra });
const readingOf = (id: string) => `GET /api/documents/${id}/reading`;
const fieldsOf = (id: string) => `GET /api/documents/${id}/fields`;
const NOT_FOUND = { status: "not_found", value: null };
const FIELDS = {
  definition: {
    fields: [
      { key: "invoice_number", type: "string" },
      { key: "invoice_date", type: "date" },
      { key: "total", type: "decimal" },
    ],
  },
  fields: {
    invoice_number: {
      status: "found",
      value: "INV-9",
      raw_text: "INV-9",
      source: { page: 1 },
      method: "rules",
    },
    invoice_date: { status: "unreadable", value: null, raw_text: "03/04/2026" },
    total: NOT_FOUND,
  },
  review: [],
  ai: { available: false, ran: false },
};
const askOf = (id: string) => `POST /api/documents/${id}/fields/ai`;
const withGemini = (ran: boolean) => ({ ...FIELDS, ai: { available: true, ran } });
const SELLER = {
  status: "found",
  method: "gemini",
  value: {
    name: { status: "found", value: "Seller Ltd", method: "gemini" },
    tax_id: { status: "not_found", value: null },
  },
};
const called = (route: string) => calls.filter((call) => call.route === route);

beforeEach(() => {
  calls = [];
  routes = {
    "GET /api/documents": json([PDF, PHOTO]),
    [fieldsOf(PDF.id)]: json(FIELDS),
  };
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const route = `${init?.method ?? "GET"} ${url}`;
    calls.push({ route, init });
    const reply = routes[route];
    if (!reply) throw new Error(`unexpected request: ${route}`);
    return reply();
  });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function open(name: string) {
  fireEvent.click(await screen.findByRole("link", { name }));
}

const listed = () => screen.findByRole("link", { name: "invoice.pdf" });
const rows = () => screen.getAllByRole("row").slice(1); // Without the header row.

function choose(file: File) {
  fireEvent.change(screen.getByLabelText("Upload a document"), { target: { files: [file] } });
}

test("lists documents, newest first, with their status", async () => {
  render(<App />);
  await listed();

  expect(rows().map((row) => row.textContent)).toEqual([
    expect.stringContaining("photo.png"),
    expect.stringContaining("invoice.pdf"),
  ]);
  expect(rows()[0]?.textContent).toContain("Needs scan reading");
  expect(rows()[1]?.textContent).toContain("Read");
});

test("searches by name and filters by status", async () => {
  render(<App />);
  await listed();

  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "PHOTO" } });
  expect(rows()).toHaveLength(1);
  expect(rows()[0]?.textContent).toContain("photo.png");

  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Read (1)" }));
  expect(rows()[0]?.textContent).toContain("invoice.pdf");

  fireEvent.click(screen.getByRole("button", { name: "In progress (0)" }));
  expect(screen.getByText("No documents match.")).toBeDefined();
});

test("updates the list while a document is being read", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  routes["GET /api/documents"] = json([{ ...PDF, reading_status: "waiting" }]);
  render(<App />);
  await listed();
  expect(rows()[0]?.textContent).toContain("Waiting");

  routes["GET /api/documents"] = json([PDF]);
  await act(() => vi.advanceTimersByTimeAsync(2_000));
  expect(rows()[0]?.textContent).not.toContain("Waiting");

  const after = called("GET /api/documents").length;
  await act(() => vi.advanceTimersByTimeAsync(10_000));
  expect(called("GET /api/documents")).toHaveLength(after);
});

test("offers an upload when there are no documents", async () => {
  routes["GET /api/documents"] = json([]);

  render(<App />);

  expect(await screen.findByText("No documents yet")).toBeDefined();
  expect(screen.getByText(/Drop a file here/)).toBeDefined();
});

test("shows the original PDF beside its text, and goes back", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  render(<App />);

  await open("invoice.pdf");

  const frame = await screen.findByTitle("Original document");
  expect(frame.getAttribute("src")).toBe(
    `/api/documents/${PDF.id}/file#toolbar=0&navpanes=0&view=FitH`,
  );

  fireEvent.click(screen.getByRole("link", { name: "All documents" }));
  expect(await screen.findByRole("table")).toBeDefined();
});

test("shows an original photo as a picture", async () => {
  routes[readingOf(PHOTO.id)] = reading("needs_ocr");
  render(<App />);

  await open("photo.png");

  const picture = await screen.findByRole("img", { name: "Original document: photo.png" });
  expect(picture.getAttribute("src")).toBe(`/api/documents/${PHOTO.id}/file`);
});

test("uploads a dropped file", async () => {
  routes["POST /api/documents"] = json(PDF, 201);
  routes[readingOf(PDF.id)] = reading("waiting");
  render(<App />);
  await listed();
  const file = new File(["%PDF-"], "invoice.pdf", { type: "application/pdf" });

  fireEvent.drop(screen.getByRole("main"), { dataTransfer: { files: [file], types: ["Files"] } });

  expect(await screen.findByRole("heading", { name: "invoice.pdf" })).toBeDefined();
  expect(called("POST /api/documents")[0]?.init?.body).toBe(file);
});

test("takes one dropped file at a time", async () => {
  render(<App />);
  await listed();
  const file = new File(["%PDF-"], "a.pdf", { type: "application/pdf" });

  fireEvent.drop(screen.getByRole("main"), {
    dataTransfer: { files: [file, file], types: ["Files"] },
  });

  expect((await screen.findByRole("alert")).textContent).toContain("one file at a time");
  expect(called("POST /api/documents")).toHaveLength(0);
});

test.each([
  ["the request fails", () => Promise.reject(new TypeError("network down"))],
  ["the server errors", () => new Response("oops", { status: 502 })],
  ["the body is unexpected", () => Response.json({ hello: "world" })],
])("says so and can retry when %s", async (_name, reply: Reply) => {
  routes["GET /api/documents"] = reply;
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("Can’t reach Inkfield");

  routes["GET /api/documents"] = json([PDF]);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));

  expect(await listed()).toBeDefined();
});

test("shows the text of each page", async () => {
  routes[readingOf(PDF.id)] = reading("done", {
    pages: [
      { number: 1, text: "<b>Total 250</b>", has_text: true },
      { number: 2, text: "", has_text: false },
    ],
  });
  render(<App />);

  await open("invoice.pdf");

  // Shown as written, never as HTML.
  expect(await screen.findByText("<b>Total 250</b>")).toBeDefined();
  expect(screen.getByText(/No text found on this page/)).toBeDefined();
});

test("explains that scans and photos cannot be read yet", async () => {
  routes[readingOf(PHOTO.id)] = reading("needs_ocr");
  render(<App />);

  await open("photo.png");

  expect(await screen.findByText(/scan or photo/)).toBeDefined();
  expect(screen.queryByRole("button", { name: "Read again" })).toBeNull();
});

test("explains a failure and reads again", async () => {
  routes[readingOf(PDF.id)] = reading("failed", { reason: "timed_out" });
  routes[`POST /api/documents/${PDF.id}/reading`] = reading("waiting");
  render(<App />);
  await open("invoice.pdf");
  expect(await screen.findByText(/took too long/)).toBeDefined();

  routes[readingOf(PDF.id)] = reading("done", {
    pages: [{ number: 1, text: "second try", has_text: true }],
  });
  fireEvent.click(screen.getByRole("button", { name: "Read again" }));

  expect(await screen.findByText("second try")).toBeDefined();
  const [post] = called(`POST /api/documents/${PDF.id}/reading`);
  expect(post?.init?.headers).toEqual({ "Content-Type": "application/json" });
});

test("keeps checking while waiting, and warns when it takes long", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  routes[readingOf(PDF.id)] = reading("waiting");
  render(<App />);
  await open("invoice.pdf");
  expect(await screen.findByText("Waiting to be read.")).toBeDefined();
  expect(screen.queryByText(/helper may not be running/)).toBeNull();

  await act(() => vi.advanceTimersByTimeAsync(18_000));
  expect(screen.getByText(/helper may not be running/)).toBeDefined();

  routes[readingOf(PDF.id)] = reading("done", {
    pages: [{ number: 1, text: "arrived", has_text: true }],
  });
  await act(() => vi.advanceTimersByTimeAsync(2_000));
  expect(screen.getByText("arrived")).toBeDefined();

  const after = called(readingOf(PDF.id)).length;
  await act(() => vi.advanceTimersByTimeAsync(10_000));
  expect(called(readingOf(PDF.id))).toHaveLength(after);
});

test("uploads a file and opens it", async () => {
  routes["GET /api/documents"] = json([]);
  const added = { ...PDF, filename: "bill ü.pdf" };
  routes["POST /api/documents"] = () => {
    routes["GET /api/documents"] = json([added]);
    return Response.json(added, { status: 201 });
  };
  routes[readingOf(PDF.id)] = reading("waiting");
  render(<App />);
  await screen.findByText("No documents yet");

  const file = new File(["%PDF-"], "bill ü.pdf", { type: "application/pdf" });
  choose(file);

  expect(await screen.findByRole("heading", { name: "bill ü.pdf" })).toBeDefined();
  const [post] = called("POST /api/documents");
  expect(post?.init?.body).toBe(file);
  expect(post?.init?.headers).toEqual({
    "Content-Type": "application/pdf",
    "X-Filename": "bill%20%C3%BC.pdf",
  });
});

test("shows why the server refused a file", async () => {
  routes["POST /api/documents"] = json(
    {
      problems: [
        { location: "file", code: "damaged_file", message: "The file could not be read." },
      ],
    },
    422,
  );
  render(<App />);
  await listed();

  choose(new File(["x"], "broken.pdf", { type: "application/pdf" }));

  expect((await screen.findByRole("alert")).textContent).toContain("The file could not be read.");
});

test("says when a file is too large", async () => {
  routes["POST /api/documents"] = () => new Response("Content Too Large", { status: 413 });
  render(<App />);
  await listed();

  choose(new File(["x"], "huge.pdf", { type: "application/pdf" }));

  expect((await screen.findByRole("alert")).textContent).toContain("too large");
});

test("does not send a file of the wrong type", async () => {
  render(<App />);
  await listed();

  choose(new File(["x"], "notes.txt", { type: "text/plain" }));

  expect((await screen.findByRole("alert")).textContent).toContain("PDF, JPEG or PNG");
  expect(called("POST /api/documents")).toHaveLength(0);
});

test("deletes only after confirming", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[`DELETE /api/documents/${PDF.id}`] = () => {
    routes["GET /api/documents"] = json([PHOTO]);
    return new Response(null, { status: 204 });
  };
  render(<App />);
  await open("invoice.pdf");

  fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
  fireEvent.click(screen.getByRole("button", { name: "Keep it" }));
  expect(called(`DELETE /api/documents/${PDF.id}`)).toHaveLength(0);

  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  fireEvent.click(screen.getByRole("button", { name: "Yes, delete" }));

  expect(await screen.findByRole("link", { name: "photo.png" })).toBeDefined();
  expect(screen.queryByRole("link", { name: "invoice.pdf" })).toBeNull();
  const [request] = called(`DELETE /api/documents/${PDF.id}`);
  expect(request).toBeDefined();
});

test("cannot start a second upload by dragging the preview", async () => {
  routes[readingOf(PHOTO.id)] = reading("needs_ocr");
  render(<App />);

  await open("photo.png");

  const picture = await screen.findByRole("img", { name: "Original document: photo.png" });
  expect(picture.getAttribute("draggable")).toBe("false");
});

test("does not call a new upload missing when the list cannot be refreshed", async () => {
  routes["GET /api/documents"] = json([]);
  routes["POST /api/documents"] = () => {
    routes["GET /api/documents"] = () => new Response("down", { status: 502 });
    return Response.json(PDF, { status: 201 });
  };
  render(<App />);
  await screen.findByText("No documents yet");

  choose(new File(["%PDF-"], "invoice.pdf", { type: "application/pdf" }));

  expect((await screen.findByRole("alert")).textContent).toContain("Can’t reach Inkfield");
  expect(await screen.findByRole("link", { name: "All documents" })).toBeDefined();
  expect(screen.queryByText(/no longer exists/)).toBeNull();
});

test("shows the fields found, and marks what needs checking", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  render(<App />);

  await open("invoice.pdf");

  expect(await screen.findByText("INV-9")).toBeDefined();
  expect(screen.getByText(/page 1/)).toBeDefined();
  expect(screen.getByText("Invoice number")).toBeDefined();
  expect(screen.getByText("Check this")).toBeDefined();
  expect(screen.getByText("03/04/2026")).toBeDefined();
  expect(screen.getByText("Not found")).toBeDefined();
  expect(screen.getByText(/Found 1 of 3 fields/)).toBeDefined();
});

test("does not ask for fields until the document is read", async () => {
  routes[readingOf(PDF.id)] = reading("waiting");
  render(<App />);

  await open("invoice.pdf");

  expect(await screen.findByText("Waiting to be read.")).toBeDefined();
  expect(called(fieldsOf(PDF.id))).toHaveLength(0);
  expect(screen.queryByText("Fields")).toBeNull();
});

test("says when the fields cannot be loaded", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[fieldsOf(PDF.id)] = json({ detail: "The fields could not be read." }, 500);
  render(<App />);

  await open("invoice.pdf");

  expect(await screen.findByText("The fields could not be read.")).toBeDefined();
});

test("says AI is switched off, and offers no button", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  render(<App />);

  await open("invoice.pdf");

  expect(await screen.findByText(/AI is switched off/)).toBeDefined();
  expect(screen.queryByRole("button", { name: /Fill missing fields/ })).toBeNull();
});

test("asks Gemini only when the button is pressed, and marks what it found", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[fieldsOf(PDF.id)] = json(withGemini(false));
  routes[askOf(PDF.id)] = json({
    ...withGemini(true),
    fields: { ...FIELDS.fields, total: SELLER },
  });
  render(<App />);
  await open("invoice.pdf");

  const button = await screen.findByRole("button", { name: "Fill missing fields with AI" });
  expect(screen.getByText(/Sends this document.s text to Google/)).toBeDefined();
  expect(called(askOf(PDF.id))).toHaveLength(0);

  fireEvent.click(button);

  expect(await screen.findByText("Seller Ltd")).toBeDefined();
  expect(screen.getAllByText(/filled by AI/i).length).toBeGreaterThan(0);
  expect(screen.getByText(/Found 2 of 3 fields/)).toBeDefined();
  expect(screen.queryByRole("button", { name: /Fill missing fields/ })).toBeNull();
  const post = called(askOf(PDF.id))[0]?.init;
  expect(post?.headers).toEqual({ "Content-Type": "application/json" });
});

test("shows why Gemini could not help and lets the person try again", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[fieldsOf(PDF.id)] = json(withGemini(false));
  routes[askOf(PDF.id)] = json({ detail: "Gemini could not be reached." }, 502);
  render(<App />);
  await open("invoice.pdf");

  fireEvent.click(await screen.findByRole("button", { name: "Fill missing fields with AI" }));

  expect(await screen.findByText("Gemini could not be reached.")).toBeDefined();
  expect(screen.getByRole("button", { name: "Fill missing fields with AI" })).toBeDefined();
  expect(screen.getByText("INV-9")).toBeDefined(); // The rules' fields stay.
});

const totalOf = (method: string, id = PDF.id) => `${method} /api/documents/${id}/fields/total`;
const CORRECTED = {
  ...FIELDS,
  fields: { ...FIELDS.fields, total: { status: "found", value: "275.00", method: "person" } },
};

async function editTotal(value: string) {
  fireEvent.click(await screen.findByRole("button", { name: "Edit Total" }));
  fireEvent.change(screen.getByLabelText("Total"), { target: { value } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
}

test("saves a correction and marks it", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[totalOf("PUT")] = json(CORRECTED);
  render(<App />);
  await open("invoice.pdf");

  await editTotal("275.00");

  expect(await screen.findByText("275.00")).toBeDefined();
  expect(screen.getByText(/corrected by you/)).toBeDefined();
  expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  expect(called(totalOf("PUT"))[0]?.init?.body).toBe(JSON.stringify({ value: "275.00" }));
});

test("keeps the editor open and says why a value was refused", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[totalOf("PUT")] = json({ problems: [{ message: "Enter a number." }] }, 422);
  render(<App />);
  await open("invoice.pdf");

  await editTotal("ten");

  expect(await screen.findByText("Enter a number.")).toBeDefined();
  expect(screen.getByRole("button", { name: "Save" })).toBeDefined();
});

test("cancelling an edit sends nothing", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  render(<App />);
  await open("invoice.pdf");

  fireEvent.click(await screen.findByRole("button", { name: "Edit Total" }));
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

  expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
  expect(called(totalOf("PUT"))).toHaveLength(0);
});

test("undoes a correction", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[fieldsOf(PDF.id)] = json(CORRECTED);
  routes[totalOf("DELETE")] = json(FIELDS);
  render(<App />);
  await open("invoice.pdf");

  fireEvent.click(await screen.findByRole("button", { name: "Undo your change to Total" }));

  expect(await screen.findByText("Not found")).toBeDefined();
  expect(screen.queryByText(/corrected by you/)).toBeNull();
});

const from = (value: unknown, method = "rules") => ({ status: "found", value, method });
const INVOICE = {
  definition: {
    fields: [
      { key: "seller", type: "object" },
      { key: "currency", type: "string" },
      { key: "due_date", type: "date" },
      { key: "line_items", type: "array" },
      { key: "total", type: "decimal" },
      { key: "discount", type: "decimal" },
    ],
  },
  fields: {
    seller: from({ name: from("Bluefern Ltd", "gemini") }, "gemini"),
    currency: from("EUR"),
    due_date: from("2026-12-31", "gemini"),
    line_items: from(
      [from({ line_total: from("120.00"), description: from("A4 paper box") }, "gemini")],
      "gemini",
    ),
    total: from("168.00"),
    discount: NOT_FOUND,
  },
  review: [],
  ai: { available: true, ran: true },
};

async function openInvoice() {
  routes[readingOf(PDF.id)] = reading("done");
  routes[fieldsOf(PDF.id)] = json(INVOICE);
  render(<App />);
  await open("invoice.pdf");
}

test("puts the total, due date and what to check first", async () => {
  await openInvoice();

  expect(await screen.findByText("Total EUR 168.00")).toBeDefined();
  expect(screen.getByText("Due 2026-12-31")).toBeDefined();
  expect(screen.getByText("3 to check")).toBeDefined(); // Seller, due date and line items.
});

test("shows line items as a table, description first", async () => {
  await openInvoice();

  const cell = await screen.findByRole("cell", { name: "A4 paper box" });
  const headers = [...cell.closest("table")!.querySelectorAll("th")];
  expect(headers.map((header) => header.textContent)).toEqual(["Description", "Line total"]);
});

test("folds away what was not found, where it can still be added", async () => {
  await openInvoice();

  const summary = await screen.findByText("1 field not found");
  const fold = summary.closest("details");
  expect(fold?.open).toBe(false);
  expect(fold?.textContent).toContain("Discount");
  expect(fold?.querySelector('[aria-label="Edit Discount"]')).not.toBeNull();
});

async function downloaded() {
  const link = await screen.findByRole("link", { name: "Download JSON" });
  const href = link.getAttribute("href") ?? "";
  return {
    filename: link.getAttribute("download"),
    data: JSON.parse(decodeURIComponent(href.slice(href.indexOf(",") + 1))) as unknown,
  };
}

test("downloads the plain values as JSON, saying which still need checking", async () => {
  await openInvoice();

  const { filename, data } = await downloaded();
  expect(filename).toBe("invoice.json");
  expect(data).toEqual({
    document: "invoice.pdf",
    fields: {
      seller: { name: "Bluefern Ltd" },
      currency: "EUR",
      due_date: "2026-12-31",
      line_items: [{ line_total: "120.00", description: "A4 paper box" }],
      total: "168.00",
      discount: null,
    },
    needs_check: ["seller", "due_date", "line_items"],
    corrected: [],
  });
});

test("never puts an unclear value in the download, and names your corrections", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[fieldsOf(PDF.id)] = json({
    ...FIELDS,
    fields: { ...FIELDS.fields, total: { status: "found", value: "275.00", method: "person" } },
  });
  render(<App />);
  await open("invoice.pdf");

  const { data } = await downloaded();
  expect(data).toMatchObject({
    fields: { invoice_number: "INV-9", invoice_date: null, total: "275.00" },
    needs_check: ["invoice_date"],
    corrected: ["total"],
  });
});

const SUMMARY = {
  vendor: "Bluefern Ltd",
  total: "168.00",
  currency: "EUR",
  due_date: "2026-12-31",
  to_check: 2,
};

test("shows who each invoice is from, how much, by when, and what to check", async () => {
  routes["GET /api/documents"] = json([{ ...PDF, summary: SUMMARY }]);
  render(<App />);
  await listed();

  const row = rows()[0]?.textContent;
  expect(row).toContain("Bluefern Ltd");
  expect(row).toContain("EUR 168.00");
  expect(row).toContain("2026-12-31");
  expect(row).toContain("2 to check");
});

test("says when no total was found", async () => {
  const summary = { ...SUMMARY, total: null, to_check: 0 };
  routes["GET /api/documents"] = json([{ ...PDF, summary }]);
  render(<App />);
  await listed();

  expect(rows()[0]?.textContent).toContain("No total found");
});

test("finds an invoice by its vendor", async () => {
  routes["GET /api/documents"] = json([{ ...PDF, summary: SUMMARY }, PHOTO]);
  render(<App />);
  await listed();

  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "bluefern" } });
  expect(rows()).toHaveLength(1);
  expect(rows()[0]?.textContent).toContain("invoice.pdf");
});

test("shows what AI suggests for an unclear value, and offers it when editing", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[fieldsOf(PDF.id)] = json({ ...FIELDS, suggestions: { invoice_date: "2026-03-04" } });
  render(<App />);
  await open("invoice.pdf");

  expect(await screen.findByText("AI suggests 2026-03-04")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Edit Invoice date" }));
  expect(screen.getByLabelText<HTMLInputElement>("Invoice date").value).toBe("2026-03-04");
});

test("says when a required field is missing, without folding it away", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[fieldsOf(PDF.id)] = json({
    ...FIELDS,
    review: [{ location: "total", code: "missing_required", message: "No value." }],
  });
  render(<App />);
  await open("invoice.pdf");

  const warning = await screen.findByText("Required, but not found");
  expect(warning.closest("details")).toBeNull();
});

test("fetches the list again before saying a document no longer exists", async () => {
  const added = { ...PDF, id: "33333333-3333-3333-3333-333333333333", filename: "new.pdf" };
  routes[readingOf(PDF.id)] = reading("done");
  routes[readingOf(added.id)] = reading("done");
  routes[fieldsOf(added.id)] = json(FIELDS);
  render(<App />);
  await open("invoice.pdf");
  await screen.findByText("INV-9");

  // Uploaded elsewhere after this page loaded its list, then opened by its address.
  routes["GET /api/documents"] = json([added, PDF, PHOTO]);
  act(() => {
    window.location.hash = `/documents/${added.id}`;
  });

  expect(screen.queryByText(/no longer exists/)).toBeNull();
  expect(await screen.findByRole("heading", { name: "new.pdf" })).toBeDefined();
});

test("explains the dotted underline only when AI filled something in", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  render(<App />);
  await open("invoice.pdf");

  expect(await screen.findByText("1 to check")).toBeDefined();
  expect(screen.queryByText(/dotted underline/)).toBeNull();
});

test("says in one line what needs a person", async () => {
  routes["GET /api/documents"] = json([{ ...PDF, summary: SUMMARY }, PHOTO]);
  render(<App />);
  await listed();

  expect(screen.getByText("1 invoice needs checking · 1 not read")).toBeDefined();
});

test("says when everything is read and nothing needs checking", async () => {
  routes["GET /api/documents"] = json([{ ...PDF, summary: { ...SUMMARY, to_check: 0 } }]);
  render(<App />);
  await listed();

  expect(screen.getByText("Everything is read and nothing needs checking.")).toBeDefined();
});

test("shows reading progress, and stops at Reading when a reading fails", async () => {
  routes[readingOf(PDF.id)] = reading("failed", { reason: "timed_out" });
  render(<App />);
  await open("invoice.pdf");
  await screen.findByText(/took too long/);

  const steps = screen
    .getAllByRole("listitem")
    .filter((item) => item.className.startsWith("step-"));
  expect(steps.map((item) => item.className)).toEqual([
    "step-done",
    "step-stop",
    "step-todo",
    "step-todo",
  ]);
});

test("marks every step done once the fields are found", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  render(<App />);
  await open("invoice.pdf");
  await screen.findByText("INV-9"); // A found field, so the fields have loaded.

  const steps = screen
    .getAllByRole("listitem")
    .filter((item) => item.className.startsWith("step-"));
  expect(steps.map((item) => item.className)).toEqual(Array(4).fill("step-done"));
});

test("lets a phone switch between the details and the original", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  render(<App />);
  await open("invoice.pdf");
  await screen.findByText("Fields");

  const details = screen.getByRole("button", { name: "Details" });
  const original = screen.getByRole("button", { name: "Original" });
  expect(details.getAttribute("aria-pressed")).toBe("true");

  fireEvent.click(original);

  expect(original.getAttribute("aria-pressed")).toBe("true");
  expect(details.getAttribute("aria-pressed")).toBe("false");
  expect(document.querySelector(".review")?.getAttribute("data-view")).toBe("original");
});
