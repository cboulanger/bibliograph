import { expect, test } from "@playwright/test";
import { choose, login, widget } from "../../../../tests/e2e/helpers.js";
import { startService } from "./service.js";

const ADMIN = "application/toolbar/admin";
const WINDOW = `${ADMIN}/inference/window`;
const SERVICES = `${WINDOW}/services-endpoints`;
const PREFERENCES = "application/toolbar/user/preferences/window";
const MODELS = `${PREFERENCES}/tabs/inference`;

/**
 * Opens the window with the services that administrators have added.
 *
 * @param {import("@playwright/test").Page} page
 * @returns {Promise<void>}
 */
async function openServices(page) {
  await choose(page, ADMIN, "inference");
  await expect(widget(page, WINDOW)).toBeVisible();
  await widget(page, WINDOW).getByText("Own endpoints", { exact: true }).click();
}

test("add a service, choose one of its models, and remove the service", async ({ page }) => {
  const service = await startService(() => "[]");
  try {
    await login(page, "admin");
    await openServices(page);
    await widget(page, `${SERVICES}/form/setting-name`).fill("Test server");
    await widget(page, `${SERVICES}/form/setting-address`).fill(service.address);
    await widget(page, `${SERVICES}/form/save`).click();
    await expect(widget(page, `${SERVICES}/list`)).toContainText("Test server");
    await page.evaluate(id => window.qx.core.Id.getQxObject(id).close(), WINDOW);

    await choose(page, "application/toolbar/user", "preferences");
    await widget(page, PREFERENCES).getByText("Language models", { exact: true }).click();
    await widget(page, `${MODELS}/list`).getByText("Test server/small").click();
    await widget(page, `${MODELS}/use`).click();
    await expect(widget(page, `${MODELS}/message`)).toContainText("You use the model Test server/small");
    await page.evaluate(id => window.qx.core.Id.getQxObject(id).close(), PREFERENCES);

    await openServices(page);
    await widget(page, `${SERVICES}/list`).getByText("Test server").click();
    await widget(page, `${SERVICES}/remove`).click();
    await widget(page, "application/dialog/ok").click();
    await expect(widget(page, `${SERVICES}/list`)).not.toContainText("Test server");
  } finally {
    await service.stop();
  }
});
