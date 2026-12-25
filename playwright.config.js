import { defineConfig } from "@playwright/test";

const port = process.env.E2E_PORT ?? "8765";

export default defineConfig({
  testDir: ".",
  testMatch: ["tests/e2e/**/*.spec.js", "plugins/*/tests/e2e/**/*.spec.js"],
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    trace: "retain-on-failure",
    // The table creates only the rows that fit, and all tests add items to the same libraries
    viewport: { width: 1280, height: 1400 }
  },
  webServer: {
    command: `uv run python tests/e2e/server.py ${port}`,
    env: { PYTHONPATH: "server" },
    url: `http://127.0.0.1:${port}/api/v1/health`,
    reuseExistingServer: false
  }
});
