import { expect, test } from "@playwright/test";
import { LIST, ownServer, widget } from "../../../../tests/e2e/helpers.js";

const server = ownServer(2, "demo,guest_login");

test.use({ baseURL: server.baseURL });
test.beforeAll(server.start);
test.afterAll(server.stop);

test("a visitor without an account takes the tour", async ({ page }) => {
  await page.goto("/");
  await expect(widget(page, "application/login/guestNotice")).toContainText("deleted 7 days after your last visit");
  await widget(page, "application/login/guest").click();
  await widget(page, "application/toolbar/end/demo/welcome/start").click();
  await expect(widget(page, "application/toolbar/end/demo/card/main")).toHaveText("Show me");
  await page.reload();
  await expect(widget(page, "application/window")).toBeVisible();

  await widget(page, "application/toolbar/user").click();
  await widget(page, "application/toolbar/user/logout").click();
  await expect(widget(page, "application/login/guest")).toBeVisible();
});

test("a visitor looks around without the tour", async ({ page }) => {
  await page.goto("/");
  await widget(page, "application/login/guest").click();
  await widget(page, "application/toolbar/end/demo/welcome/cancel").click();
  await expect(widget(page, LIST)).toContainText("Living law");
  await expect(widget(page, "application/toolbar/end/demo/card")).toBeHidden();
});

test("shows why nobody else can come in", async ({ page }) => {
  await page.route("**/api/v1/session/guest", route =>
    route.fulfill({ status: 429, json: { code: "too_many_attempts", message: "There are too many guests" } }));
  await page.goto("/");
  await widget(page, "application/login/guest").click();
  await expect(widget(page, "application/login/message")).toHaveText("There are too many guests");
  await expect(widget(page, "application/login/guest")).toBeEnabled();
});
