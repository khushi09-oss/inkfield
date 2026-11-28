// @vitest-environment node
import { createServer, type ViteDevServer } from "vite";
import { afterAll, beforeAll, expect, test } from "vitest";

// Starts the real dev server with the project's configuration.
let server: ViteDevServer;
let address: string;

beforeAll(async () => {
  server = await createServer({ configFile: "vite.config.ts", server: { port: 5187 } });
  await server.listen();
  address = server.resolvedUrls?.local[0] ?? "";
}, 30_000);

afterAll(() => server.close());

test.each(["http://localhost:9999", "http://127.0.0.1:3000", "https://evil.example"])(
  "gives pages from %s no permission to call the API",
  async (origin) => {
    const response = await fetch(new URL("api/schemas", address), {
      method: "OPTIONS",
      headers: { origin, "access-control-request-method": "POST" },
    });

    expect(response.headers.get("access-control-allow-origin")).toBeNull();
  },
);
