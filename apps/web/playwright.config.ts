import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:3000";

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL,
    viewport: { width: 1280, height: 720 },
    trace: "on-first-retry",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "pnpm dev",
    url: baseURL,
    reuseExistingServer: true,
    timeout: 120_000,
    env: {
      ...process.env,
      APP_BASE_URL: process.env.APP_BASE_URL ?? baseURL,
      API_BASE_URL: process.env.API_BASE_URL ?? "http://127.0.0.1:8000",
      OIDC_ISSUER: process.env.OIDC_ISSUER ?? "http://127.0.0.1:8080/realms/itsm",
      OIDC_CLIENT_ID: process.env.OIDC_CLIENT_ID ?? "itsm-web",
      AUTH_SECRET: process.env.AUTH_SECRET ?? "playwright-lab-auth-secret-not-for-prod",
    },
  },
});
