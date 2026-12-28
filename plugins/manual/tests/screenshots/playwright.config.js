import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

const port = process.env.E2E_PORT ?? "8766";

/** Takes the screenshots of the manual again: `npm run build && npx playwright test --config plugins/manual/tests/screenshots`. They are not part of the tests */
export default defineConfig({
  testDir: ".",
  testMatch: "take.js",
  workers: 1,
  reporter: "list",
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    viewport: { width: 1200, height: 760 },
    deviceScaleFactor: 2,
    colorScheme: "light",
    locale: "en-US"
  },
  webServer: {
    command: `uv run python plugins/manual/tests/screenshots/server.py ${port}`,
    cwd: fileURLToPath(new URL("../../../../", import.meta.url)),
    env: { PYTHONPATH: "server" },
    url: `http://127.0.0.1:${port}/api/v1/health`,
    reuseExistingServer: false
  }
});
