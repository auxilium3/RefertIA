import { defineConfig, devices } from "@playwright/test";

// Prove end-to-end sul sistema avviato con docker compose e database vuoto (RNF-FLE-02: Chrome, Firefox ed Edge).
const eseguibile = process.env.CHROME_PATH;
export default defineConfig({
  testDir: "prove",
  timeout: 90_000,
  workers: 1,   // le prove usano gli stessi pazienti
  use: { baseURL: process.env.URL_REFERTIA ?? "https://localhost:8443", ignoreHTTPSErrors: true, locale: "it-IT", screenshot: "only-on-failure" },
  projects: [
    { name: "chrome", use: { ...devices["Desktop Chrome"], permissions: ["clipboard-read", "clipboard-write"], launchOptions: eseguibile ? { executablePath: eseguibile } : {} } },
    { name: "firefox", use: devices["Desktop Firefox"] },
    { name: "edge", use: { ...devices["Desktop Edge"], channel: "msedge" } },
  ],
});
