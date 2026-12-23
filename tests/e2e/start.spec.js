import { expect, test } from "@playwright/test";

test("the compiled client starts and is found by object ID", async ({ page }) => {
  /** @type {string[]} */
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));

  await page.goto("/");
  await page.waitForFunction(() => window.qx?.core?.Id?.getQxObject("application"));

  const title = await page.evaluate(() => window.qx.core.Id.getQxObject("application/title").getValue());
  expect(title).toBe("Bibliograph");
  await expect(page.locator('[data-qx-object-id="application/title"]')).toBeVisible();
  expect(errors).toEqual([]);
});
