import { expect, test } from "@playwright/test";
import { choose, login, widget } from "../../../../tests/e2e/helpers.js";

const USER = "application/toolbar/user";
const TABS = `${USER}/preferences/window/tabs`;
const FORM = `${TABS}/orcid/form`;
const ADDRESS = "https://orcid.org/0000-0002-1825-0097";

// The server gets the answers in `web.json`. In the browser, the page of ORCID is replaced by one that agrees at once
test("a user connects the account with an ORCID iD", async ({ page }) => {
  await login(page, "admin");
  await choose(page, USER, "preferences");
  await expect(widget(page, TABS)).toBeVisible();
  const tab = page.getByText("ORCID", { exact: true }).filter({ visible: true });
  await expect(tab).toHaveCount(0);

  // The tab appears as soon as the server is registered
  const address = new URL(page.url()).origin;
  const settings = "/api/v1/plugins/access_admin/plugin-settings/orcid";
  const registered = await page.request.put(settings, { data: { address, client_id: "APP-1", site: "orcid" } });
  expect(registered.ok(), await registered.text()).toBe(true);
  const stored = await page.request.put("/api/v1/secrets/orcid.client_secret", { data: { value: "secret" } });
  expect(stored.ok(), await stored.text()).toBe(true);
  await tab.click();
  await expect(widget(page, `${FORM}/address`)).toBeHidden();

  let answer = "error=access_denied";
  await page.context().route("https://orcid.org/oauth/authorize?**", route => {
    const query = new URL(route.request().url()).searchParams;
    const location = `${query.get("redirect_uri")}?state=${query.get("state")}&${answer}`;
    return route.fulfill({ contentType: "text/html", body: `<a id="agree" href="${location.replaceAll("&", "&amp;")}">Agree</a>` });
  });
  const visit = async () => {
    const popup = page.waitForEvent("popup");
    await widget(page, `${FORM}/connect`).click();
    return await popup;
  };
  // The user changes their mind, in Bibliograph and at ORCID
  const first = await visit();
  await first.locator("#agree").waitFor();
  await widget(page, `${FORM}/stop`).click();
  await expect(widget(page, `${FORM}/stop`)).toBeHidden();
  await (await visit()).locator("#agree").click();
  await expect(widget(page, `${FORM}/problem`)).toContainText("you have not agreed");

  answer = "code=right";
  await (await visit()).locator("#agree").click();
  await expect(widget(page, `${FORM}/address`)).toHaveText(ADDRESS);
  await expect(widget(page, `${FORM}/address`).locator("a")).toHaveAttribute("href", ADDRESS);
  await expect(widget(page, `${FORM}/text`)).toContainText("Josiah Carberry");
  await expect(widget(page, `${FORM}/problem`)).toBeHidden();
  if (process.env.SCREENSHOT) {
    await page.screenshot({ path: process.env.SCREENSHOT });
  }

  await widget(page, `${FORM}/disconnect`).click();
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, `${FORM}/connect`)).toBeVisible();
  await expect(widget(page, `${FORM}/address`)).toBeHidden();
});
