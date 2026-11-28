import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows that the API is reachable", async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ status: "ok" }));
  vi.stubGlobal("fetch", fetchMock);

  render(<App />);

  expect(await screen.findByText("API: connected")).toBeDefined();
  expect(fetchMock).toHaveBeenCalledWith("/api/health");
});

test.each([
  ["the request fails", () => Promise.reject(new TypeError("network down"))],
  ["the server errors", () => Promise.resolve(new Response("oops", { status: 502 }))],
  ["the body is unexpected", () => Promise.resolve(Response.json({ hello: "world" }))],
])("shows that the API is unreachable when %s", async (_name, reply) => {
  vi.stubGlobal("fetch", vi.fn(reply));

  render(<App />);

  expect(await screen.findByText("API: not reachable")).toBeDefined();
});
