import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The browser only talks to this dev server. It forwards /api and /health to the Python
// backend, so no API key or backend address ever appears in frontend code.
const BACKEND = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": BACKEND, "/health": BACKEND },
  },
  test: { environment: "node", include: ["src/__tests__/**/*.test.{js,jsx}"] },
});
