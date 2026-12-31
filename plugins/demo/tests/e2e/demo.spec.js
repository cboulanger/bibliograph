import { spawn } from "node:child_process";
import { expect, test } from "@playwright/test";
import { EDITOR, login, widget } from "../../../../tests/e2e/helpers.js";

/*
 * These tests have a server of their own, because `demo` welcomes every user, also those of the tests that run at the same
 * time.
 */
const PORT = Number(process.env.E2E_PORT ?? "8765") + 1;
const DEMO = "application/toolbar/end/demo";
const TABLE = "application/workspace/references/list/table";

test.use({ baseURL: `http://127.0.0.1:${PORT}` });

/** @type {import("node:child_process").ChildProcess} */
let server;

test.beforeAll(async () => {
  const env = { ...process.env, PYTHONPATH: "server", BIBLIOGRAPH_ENABLED_PLUGINS: "demo" };
  // A group of processes, because "uv" starts another one
  server = spawn("uv", ["run", "python", "tests/e2e/server.py", String(PORT)], { env, stdio: "ignore", detached: true });
  const isUp = () => fetch(`http://127.0.0.1:${PORT}/api/v1/health`).then(({ ok }) => ok, () => false);
  await expect.poll(isUp, { timeout: 25_000 }).toBe(true);
});

test.afterAll(() => process.kill(-server.pid));

/**
 * @param {import("@playwright/test").Page} page
 * @param {string} [text] label that the first button of the card must have
 * @returns {import("@playwright/test").Locator}
 */
function button(page, text) {
  const main = widget(page, `${DEMO}/card/main`);
  return text ? main.filter({ hasText: text }) : main;
}

/**
 * @param {import("@playwright/test").Page} page
 * @param {string} user
 * @returns {Promise<void>}
 */
async function startTour(page, user) {
  await login(page, user);
  await widget(page, `${DEMO}/welcome/start`).click();
  await expect(button(page, "Show me")).toBeVisible();
}

test("leads through all chapters", async ({ page }) => {
  test.setTimeout(70_000);
  await startTour(page, "ann");
  const card = widget(page, `${DEMO}/card`);
  await expect(async () => {
    const label = await button(page).innerText();
    expect(label, await card.innerText()).toMatch(/^(Show me|Next|All chapters)/);
    if (label !== "All chapters") {
      const before = await card.innerText();
      await button(page).click();
      await expect(card).not.toHaveText(before, { useInnerText: true });
    }
    expect(label).toBe("All chapters");
  }).toPass({ intervals: [50], timeout: 60_000 });
  await button(page, "All chapters").click();
  await expect(widget(page, `${DEMO}/window/summary`)).toHaveText(/^(\d+) of \1 chapters completed$/);
  await expect(card).toBeHidden();
  // Nothing covers the window
  await widget(page, `${DEMO}/window/close`).click();
});

test("notices what the user does", async ({ page }) => {
  await startTour(page, "carl");
  const card = widget(page, `${DEMO}/card`);
  await page.locator(`[data-qx-object-id$="/CLASSICS"]`).click();
  await button(page, "Next").click();
  await widget(page, TABLE).getByText("Grundlegung der Soziologie des Rechts").click();
  await button(page, "Next").click();
  await widget(page, `${EDITOR}/toolbar/notes`).click();
  await button(page, "Next").click();
  await expect(card).toContainText("“Find your way” is completed");
  await button(page, "Next: Search").click();

  const field = widget(page, "application/toolbar/end/search").locator("input");
  for (const search of ["Ehrlich", "author:nelken year:2000-"]) {
    await expect(button(page, "Show me")).toBeVisible();
    await field.fill(search);
    await field.press("Enter");
    await button(page, "Next").click();
  }
  await button(page, "Next: Cite").click();

  await expect(button(page, "Show me")).toBeVisible();
  await widget(page, "application/toolbar/citations").getByText("Cite").click();
  await expect(widget(page, "application/workspace/references/citations")).toContainText("Ehrlich");
  await button(page, "Next").click();
  await expect(card).toContainText("Choose another style");
  // The card is above the window that blocks everything else
  await button(page, "Show me").click();
  await expect(card).toContainText("The entry has changed");
});

test("notices the search, the link and the relation", async ({ page }) => {
  test.setTimeout(60_000);
  await login(page, "lea");
  await widget(page, `${DEMO}/welcome/cancel`).click();
  const card = widget(page, `${DEMO}/card`);
  const start = async id => {
    await widget(page, DEMO).click();
    await widget(page, `${DEMO}/window/chapters/${id}/start`).click();
    await expect(button(page, "Show me")).toBeVisible();
  };

  await start("crossref");
  const sources = "application/toolbar/references-import/sources/window";
  await widget(page, "application/toolbar/references-import").getByText("Import").click();
  await button(page, "Next").click();
  await page.evaluate(id => {
    const box = window.qx.core.Id.getQxObject(id);
    box.setSelection(box.getChildren().filter(item => item.getModel() === "crossref"));
  }, `${sources}/source`);
  await widget(page, `${sources}/text`).fill("Finding");
  await widget(page, `${sources}/text`).press("Enter");
  await button(page, "Next").click();
  await expect(button(page, "Show me")).toBeVisible();
  await widget(page, `${sources}/table`).getByText("The second finding").click();
  await widget(page, `${sources}/import`).click();
  await expect(card).toContainText("The item is in your library now");
  await widget(page, "application/dialog/ok").click();
  await widget(page, `${DEMO}/card/quit`).click();

  // The window of the last chapter is closed
  await start("gnd");
  await expect(widget(page, sources)).toBeHidden();
  const links = "application/workspace/references/authorities";
  await widget(page, `${EDITOR}/main/creators/links-0`).click();
  await button(page, "Next").click();
  await expect(card).toContainText("Choose “GND”");
  await button(page, "Show me").click();
  await button(page, "Next").click();
  await expect(card).toContainText("Click on “Save”");
  await widget(page, `${links}/save`).click();
  await expect(card).toContainText("The person is linked now");
  await widget(page, `${DEMO}/card/quit`).click();

  await start("citation_links");
  await widget(page, `${EDITOR}/toolbar/citation_links-citing`).click();
  await button(page, "Next").click();
  await expect(button(page, "Show me")).toBeVisible();
  await widget(page, `${EDITOR}/citation_links-citing/table`).getByText("What is Legal Pluralism?").click();
  await button(page, "Next").click();
  await expect(button(page, "Show me")).toBeVisible();
  await widget(page, `${EDITOR}/toolbar/citation_links-cited_by`).click();
  await button(page, "Next").click();
  await expect(button(page, "Show me")).toBeVisible();
  await widget(page, `${EDITOR}/toolbar/relations`).click();
  await widget(page, `${EDITOR}/relations/add`).click();
  const relation = "application/workspace/references/relation";
  await widget(page, `${relation}/search`).fill("The Sociological Concept of Law");
  await widget(page, `${relation}/find`).click();
  await widget(page, `${relation}/found`).getByText("The Sociological Concept of Law").click();
  await widget(page, `${relation}/save`).click();
  await expect(card).toContainText("Citing is only one kind of relation");
});

test("continues where the user has stopped", async ({ page }) => {
  await startTour(page, "bob");
  await button(page, "Show me").click();
  await button(page, "Next").click();
  await expect(widget(page, `${DEMO}/card/number`)).toHaveText("2 of 3");
  await widget(page, `${DEMO}/card/quit`).click();
  await expect(widget(page, `${DEMO}/card`)).toContainText("Everything stays as it is");
  await expect(widget(page, TABLE)).toContainText("Grundlegung der Soziologie des Rechts");

  await page.reload();
  await expect(widget(page, "application/window")).toBeVisible();
  await widget(page, DEMO).click();
  await expect(widget(page, `${DEMO}/window/chapters/folders/description`)).toHaveText("Stopped at step 2 of 3");
  await expect(widget(page, `${DEMO}/welcome/start`)).toBeHidden();
  await widget(page, `${DEMO}/window/chapters/folders/start`).click();
  await expect(widget(page, `${DEMO}/card/number`)).toHaveText("2 of 3");

  // Leads back after the user has gone elsewhere
  const field = widget(page, "application/toolbar/end/search").locator("input");
  await field.fill("xyz");
  await field.press("Enter");
  await button(page, "Take me there").click();
  await expect(button(page, "Show me")).toBeVisible();
  await expect(field).toHaveValue("");
});

test("forgets the progress and renews the library", async ({ page }) => {
  await login(page, "mia");
  await widget(page, `${DEMO}/welcome/cancel`).click();
  await widget(page, DEMO).click();
  await widget(page, `${DEMO}/window/chapters/search/start`).click();
  for (const label of ["Show me", "Next", "Show me", "Next", "Next: "]) {
    await expect(button(page, label)).toBeVisible();
    if (label !== "Next: ") {
      await button(page, label).click();
    }
  }
  await widget(page, `${DEMO}/card/other`).click();
  await expect(widget(page, `${DEMO}/window/summary`)).toHaveText(/^1 of /);
  await widget(page, `${DEMO}/window/forget`).click();
  await expect(widget(page, `${DEMO}/window/summary`)).toHaveText(/^0 of /);
  await widget(page, `${DEMO}/window/reset`).click();
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, "application/dialog")).toContainText("as it was at first");
});
