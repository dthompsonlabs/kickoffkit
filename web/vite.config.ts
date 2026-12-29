import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  build: { outDir: "../src/kickoffkit/static", emptyOutDir: true, assetsInlineLimit: 0 },
  server: { host: "127.0.0.1", port: 4300, proxy: { "/api": { target: "http://127.0.0.1:4301", changeOrigin: false } } },
  test: { include: ["src/**/*.test.ts"] },
});
