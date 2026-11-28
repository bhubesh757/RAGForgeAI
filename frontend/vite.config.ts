/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

/** Backend origin the dev server proxies `/api` to (override with VITE_DEV_API_ORIGIN). */
const DEFAULT_DEV_API_ORIGIN = "http://localhost:8000";
/** Public base path of the built app (VITE_BASE_PATH, e.g. "/RAGForgeAI/" for GitHub Pages). */
const DEFAULT_BASE_PATH = "/";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  return {
    base: env.VITE_BASE_PATH ?? DEFAULT_BASE_PATH,
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
    },
    server: {
      proxy: {
        "/api": { target: env.VITE_DEV_API_ORIGIN ?? DEFAULT_DEV_API_ORIGIN, changeOrigin: true },
      },
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      css: false,
      restoreMocks: true,
      // jsdom + user-event integration tests are CPU-bound when files run in parallel.
      testTimeout: 20_000,
    },
  };
});
