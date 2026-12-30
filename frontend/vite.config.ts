import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // In sviluppo le chiamate a /api vanno al backend locale, come fa nginx in produzione.
  server: { proxy: { "/api": { target: "http://localhost:8000", rewrite: (p) => p.replace(/^\/api/, "") } } },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
