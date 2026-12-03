import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

const PDF = {
  id: "11111111-1111-1111-1111-111111111111",
  filename: "invoice.pdf",
  media_type: "application/pdf",
  size_bytes: 2048,
  page_count: 2,
  created_at: "2026-12-03T10:00:00Z",
};
const PHOTO = {
  id: "22222222-2222-2222-2222-222222222222",
  filename: "photo.png",
  media_type: "image/png",
  size_bytes: 3_145_728,
  page_count: 1,
  created_at: "2026-12-03T11:00:00Z",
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
const called = (route: string) => calls.filter((call) => call.route === route);

beforeEach(() => {
  calls = [];
  routes = { "GET /api/documents": json([PDF, PHOTO]) };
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
});

async function open(name: string) {
  fireEvent.click(await screen.findByRole("button", { name: new RegExp(name) }));
}

function choose(file: File) {
  fireEvent.change(screen.getByLabelText("Upload a document"), { target: { files: [file] } });
}

test("lists documents, newest first", async () => {
  render(<App />);

  const list = await screen.findByRole("list", { name: "Documents" });
  const items = within(list).getAllByRole("listitem");

  expect(items.map((item) => item.textContent)).toEqual([
    expect.stringContaining("photo.png"),
    expect.stringContaining("invoice.pdf"),
  ]);
  expect(items[1]?.textContent).toContain("2 pages");
});

test("says what to do when there are no documents", async () => {
  routes["GET /api/documents"] = json([]);

  render(<App />);

  expect(await screen.findByText(/No documents yet/)).toBeDefined();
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

  expect(await screen.findByRole("button", { name: /invoice\.pdf/ })).toBeDefined();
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
  routes["POST /api/documents"] = json(added, 201);
  routes[readingOf(PDF.id)] = reading("waiting");
  render(<App />);
  await screen.findByText(/No documents yet/);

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
  await screen.findByRole("button", { name: /invoice\.pdf/ });

  choose(new File(["x"], "broken.pdf", { type: "application/pdf" }));

  expect((await screen.findByRole("alert")).textContent).toContain("The file could not be read.");
});

test("says when a file is too large", async () => {
  routes["POST /api/documents"] = () => new Response("Content Too Large", { status: 413 });
  render(<App />);
  await screen.findByRole("button", { name: /invoice\.pdf/ });

  choose(new File(["x"], "huge.pdf", { type: "application/pdf" }));

  expect((await screen.findByRole("alert")).textContent).toContain("too large");
});

test("does not send a file of the wrong type", async () => {
  render(<App />);
  await screen.findByRole("button", { name: /invoice\.pdf/ });

  choose(new File(["x"], "notes.txt", { type: "text/plain" }));

  expect((await screen.findByRole("alert")).textContent).toContain("PDF, JPEG or PNG");
  expect(called("POST /api/documents")).toHaveLength(0);
});

test("deletes only after confirming", async () => {
  routes[readingOf(PDF.id)] = reading("done");
  routes[`DELETE /api/documents/${PDF.id}`] = () => new Response(null, { status: 204 });
  render(<App />);
  await open("invoice.pdf");

  fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
  fireEvent.click(screen.getByRole("button", { name: "Keep it" }));
  expect(called(`DELETE /api/documents/${PDF.id}`)).toHaveLength(0);

  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  fireEvent.click(screen.getByRole("button", { name: "Yes, delete" }));

  expect(await screen.findByText(/Choose a document/)).toBeDefined();
  expect(screen.queryByRole("button", { name: /invoice\.pdf/ })).toBeNull();
  const [request] = called(`DELETE /api/documents/${PDF.id}`);
  expect(request).toBeDefined();
});
