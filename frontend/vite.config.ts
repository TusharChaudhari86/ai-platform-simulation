import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Dev: `pnpm dev` proxies the API to the FastAPI server on 8500. Sign-in returns to 8500, so use the built UI for that.
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": new URL("./src", import.meta.url).pathname } },
  server: { proxy: { "/api": "http://localhost:8500", "/auth": "http://localhost:8500" } },
  test: { environment: "node" },
});
