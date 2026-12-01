/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig, searchForWorkspaceRoot } from "vite";

// The landing page shows the repository's public images (docs/images) without copying them. Only that
// folder is opened up to the dev server, never the rest of the repository (data/ holds private photos).
const DOCS_IMAGES = fileURLToPath(new URL("../docs/images", import.meta.url));

// In development the app calls /api on its own origin and Vite forwards it to the Python API,
// so no CORS setup is needed locally. In production, VITE_API_BASE points at the deployed API.
const API = process.env.INKHAND_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": API },
    fs: { allow: [searchForWorkspaceRoot(process.cwd()), DOCS_IMAGES] },
  },
  preview: { port: 4173, proxy: { "/api": API } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    restoreMocks: true,
  },
});
