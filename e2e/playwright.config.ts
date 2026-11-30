import { defineConfig } from "@playwright/test";

// The app is reached through the frontend, exactly like a real user's browser would.
// In Docker the frontend's service name is the host: http://frontend:3000.
export default defineConfig({
  testDir: "./tests",
  timeout: 120_000,
  expect: { timeout: 15_000 },
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
