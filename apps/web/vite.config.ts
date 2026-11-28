import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    // By default Vite lets other pages on this computer call through the proxy.
    cors: false,
    // The browser calls /api/...; the dev server forwards it to the local API.
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        rewrite: (path) => path.replace(/^\/api/, ""),
        // Pass on the caller's address so the API can refuse other computers.
        xfwd: true,
      },
    },
  },
  test: { environment: "jsdom" },
});
