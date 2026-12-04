import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  testMatch: "vell-library.spec.ts",
  timeout: 30000,
  use: { baseURL: process.env.VELL_BASE_URL || "http://127.0.0.1:3100" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    {
      name: "mobile",
      use: { ...devices["iPhone 13"], defaultBrowserType: "chromium" },
    },
  ],
  webServer: process.env.VELL_BASE_URL
    ? undefined
    : {
        command: "npm run dev -- --port 3100",
        url: "http://127.0.0.1:3100/vell",
        reuseExistingServer: !process.env.CI,
        timeout: 120000,
      },
});
