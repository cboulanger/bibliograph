import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { expect, test } from "@playwright/test";
import { choose, EDITOR, enterCredentials, LIST, login, logout, openLibrary, PASSWORD, row, widget } from "../../../../tests/e2e/helpers.js";

const KEY = "key-for-e2e-tests";
const TITLE = `${EDITOR}/main/field-title`;
const STATUS = `${LIST}/toolbar/status/zotero`;
const RELATIONS = `${EDITOR}/relations`;
const RELATION = "application/workspace/references/relation";
const ADMIN = "application/toolbar/admin";
const LIBRARY = "application/toolbar/library";
const NEW = "application/sidebar/folders/new-library";
const CONNECT = `${NEW}/zotero/window`;
const OWN = "application/sidebar/folders/projects/own/tree";
const LIBRARIES = ["groups/7", "groups/8", "groups/9", "users/1", "groups/21=History of Law", "groups/22=Seminar", "groups/23=Reading group"];

/** @type {import("node:child_process").ChildProcess} */
let zotero;

/** @type {import("node:readline").Interface} what it prints */
let output;

/** Address of the simulated web API */
let endpoint = "";

/** @type {import("@playwright/test").APIRequestContext} of an administrator */
let admin;

test.beforeAll(async ({ playwright, baseURL }) => {
  zotero = spawn("uv", ["run", "python", "plugins/zotero/tests/e2e/zotero.py", KEY, ...LIBRARIES], {
    stdio: ["pipe", "pipe", "inherit"]
  });
  output = createInterface({ input: zotero.stdout });
  endpoint = await Promise.race([
    new Promise(resolve => output.once("line", resolve)),
    new Promise((_, reject) => zotero.once("exit", () => reject(new Error("The simulated Zotero does not run"))))
  ]);
  admin = await playwright.request.newContext({ baseURL });
  await admin.post("/api/v1/session", { data: { username: "admin", password: PASSWORD } });
  await expectSuccess(admin.put("/api/v1/plugins/access_admin/plugin-settings/zotero", { data: { endpoint, website: endpoint } }));
});

test.afterAll(async () => {
  zotero.stdin.end();
  await admin.dispose();
});

/**
 * @param {Promise<import("@playwright/test").APIResponse>} request
 * @returns {Promise<import("@playwright/test").APIResponse>}
 */
async function expectSuccess(request) {
  const response = await request;
  expect(response.ok(), await response.text()).toBe(true);
  return response;
}

/**
 * Changes what the key allows
 *
 * @param {"read-only"|"writable"} right
 * @returns {Promise<void>}
 */
function setRight(right) {
  return tellZotero(right);
}

/**
 * @param {string} command see `zotero.py`
 * @returns {Promise<void>}
 */
async function tellZotero(command) {
  const done = new Promise(resolve => output.once("line", resolve));
  zotero.stdin.write(`${command}\n`);
  await done;
}

/**
 * Changes something in the simulated Zotero, like another program would
 *
 * @param {string} group for example `groups/7`
 * @param {Array<Record<string, unknown>>} items
 * @returns {Promise<void>}
 */
async function writeToZotero(group, items) {
  const response = await admin.post(`${endpoint}/${group}/items`, { data: items, headers: { "Zotero-API-Key": KEY } });
  expect(response.ok()).toBe(true);
  expect((await response.json()).failed).toEqual({});
}

/**
 * @param {string} path for example `groups/7/items/ABCD2345`
 * @returns {Promise<Record<string, unknown>>} the data of an item in the simulated Zotero
 */
async function readFromZotero(path) {
  const response = await admin.get(`${endpoint}/${path}`, { headers: { "Zotero-API-Key": KEY } });
  return (await response.json()).data;
}

/**
 * Makes a library available to the users of the project "Project"
 *
 * @param {string} library
 * @returns {Promise<void>}
 */
async function share(library) {
  const { projects } = await (await admin.get("/api/v1/plugins/access_admin/overview")).json();
  const { id } = projects.find(({ name }) => name === "Project");
  await expectSuccess(admin.put(`/api/v1/plugins/access_admin/projects/${id}/libraries`, { data: { library } }));
}

test("a library with a copy, from its settings to a conflict", async ({ page, browser }) => {
  await writeToZotero("groups/7", [{ key: "AAAA2222", itemType: "book", title: "Written in Zotero" }]);

  // The administrator creates it
  await login(page, "admin");
  await choose(page, ADMIN, "access_admin-libraries");
  const section = `${ADMIN}/access_admin-libraries/window/libraries`;
  await choose(page, `${section}/add-menu`, "zotero");
  await widget(page, "application/dialog/input").fill("Zotero group");
  await widget(page, "application/dialog/ok").click();
  await widget(page, "application/dialog/ok").click();

  const form = `${section}/details/settings-zotero`;
  await widget(page, `${form}/setting-address`).fill("https://www.zotero.org/groups/7/some_name");
  await widget(page, `${form}/setting-api_key`).fill(KEY);
  const keys = widget(page, form).getByRole("link", { name: "https://www.zotero.org/settings/keys", exact: true });
  await expect(keys).toHaveAttribute("href", "https://www.zotero.org/settings/keys");
  await page.context().route("https://www.zotero.org/**", route => route.fulfill({ body: "Keys" }));
  const opened = page.waitForEvent("popup");
  await keys.click();
  await (await opened).close();
  // Fields appear with the choice they belong to, and what was entered stays
  await expect(widget(page, `${form}/setting-path`)).toBeVisible();
  await expect(widget(page, `${form}/setting-webdav_url`)).toHaveCount(0);
  await widget(page, `${form}/setting-storage`).click();
  await page.getByText("WebDAV server", { exact: true }).click();
  await expect(widget(page, `${form}/setting-webdav_url`)).toBeVisible();
  await expect(widget(page, `${form}/setting-path`)).toHaveCount(0);
  await expect(widget(page, `${form}/setting-address`)).toHaveValue("https://www.zotero.org/groups/7/some_name");
  await widget(page, `${form}/save`).click();
  await expect(widget(page, "application/dialog/message")).toContainText("The address of the WebDAV server");
  await widget(page, "application/dialog/ok").click();
  await widget(page, `${form}/setting-storage`).click();
  await page.getByText("Directory on the server", { exact: true }).click();
  await widget(page, `${form}/check`).click();
  await expect(widget(page, "application/dialog/message")).toContainText("It can be read and changed.");
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, `${form}/setting-api_key`)).toHaveValue("");
  await expect(widget(page, `${form}/setting-api_key`)).toHaveAttribute("placeholder", "Stored");
  await expect(widget(page, `${form}/remove-api_key`)).toBeVisible();
  // What was changed can be reset
  await expect(widget(page, `${form}/reset-address`)).toBeVisible();
  await expect(widget(page, `${form}/reset-mode`)).toHaveCount(0);
  await share("zotero-group");

  // Ann edits it, and Zotero gets the change
  const ann = await (await browser.newContext()).newPage();
  await login(ann, "ann");
  await openLibrary(ann, "zotero-group");
  await row(ann, "Written in Zotero").click();
  await expect(widget(ann, STATUS)).toContainText("up to date");
  await expect(widget(ann, TITLE)).toBeEnabled();
  await widget(ann, TITLE).fill("Changed by Ann");
  await widget(ann, TITLE).press("Tab");
  await expect.poll(async () => (await readFromZotero("groups/7/items/AAAA2222")).title).toBe("Changed by Ann");

  // A file goes to Zotero too, and can be opened
  await widget(ann, `${EDITOR}/toolbar/attachments`).click();
  const chooser = ann.waitForEvent("filechooser");
  await widget(ann, `${EDITOR}/attachments/toolbar/add`).click();
  await (await chooser).setFiles({ name: "text.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4") });
  const link = widget(ann, `${EDITOR}/attachments/viewer/toolbar/link`).locator("a");
  await expect(link).toHaveText("text.pdf");
  const file = await ann.request.get(await link.getAttribute("href"));
  expect(file.headers()["content-type"]).toBe("application/pdf");
  expect(await file.text()).toBe("%PDF-1.4");
  await expect(widget(ann, STATUS)).toContainText("up to date");

  // Both sides change the same field
  await writeToZotero("groups/7", [{ ...(await readFromZotero("groups/7/items/AAAA2222")), title: "Changed in Zotero" }]);
  await widget(ann, `${EDITOR}/toolbar/main`).click();
  await widget(ann, TITLE).fill("Changed again by Ann");
  await widget(ann, TITLE).press("Tab");
  await expect(widget(ann, STATUS)).toContainText("1 conflicts");
  await choose(ann, LIBRARY, "zotero");
  const view = `${LIBRARY}/zotero/window`;
  await expect(widget(ann, `${view}/conflicts`)).toContainText("Changed again by Ann");
  await expect(widget(ann, `${view}/differences`)).toContainText("In Zotero: Changed in Zotero");
  await widget(ann, `${view}/local`).click();
  await expect(widget(ann, `${view}/conflicts`)).toBeHidden();
  await expect.poll(async () => (await readFromZotero("groups/7/items/AAAA2222")).title).toBe("Changed again by Ann");
  await widget(ann, `${view}/close`).click();
  await ann.context().close();
});

test("a library that is used directly in Zotero", async ({ page }) => {
  await writeToZotero("groups/8", [
    { key: "BBBB2222", itemType: "book", title: "Only in Zotero" },
    { key: "CCCC2222", itemType: "book", title: "Cited in Zotero" }
  ]);
  await expectSuccess(admin.post("/api/v1/plugins/access_admin/libraries", { data: { id: "direct", name: "Direct", kind: "zotero" } }));
  const settings = { address: "groups/8", api_key: KEY, mode: "direct" };
  await expectSuccess(admin.put("/api/v1/plugins/access_admin/library-settings/direct/zotero", { data: settings }));
  await share("direct");

  await login(page, "ann");
  await openLibrary(page, "direct");
  await row(page, "Only in Zotero").click();
  await widget(page, TITLE).fill("Changed directly");
  await widget(page, TITLE).press("Tab");
  await expect.poll(async () => (await readFromZotero("groups/8/items/BBBB2222")).title).toBe("Changed directly");
  await expect(row(page, "Changed directly")).toBeVisible();

  // Relations are stored in a note of the item, which is not among its notes
  await widget(page, `${EDITOR}/toolbar/relations`).click();
  await widget(page, `${RELATIONS}/add`).click();
  await widget(page, `${RELATION}/predicate`).locator("input").fill("evidence");
  await widget(page, `${RELATION}/predicate`).locator("input").press("Enter");
  await widget(page, `${RELATION}/search`).fill("cited");
  await widget(page, `${RELATION}/find`).click();
  await widget(page, `${RELATION}/found`).getByText("Cited in Zotero").click();
  await widget(page, `${RELATION}/save`).click();
  await expect(widget(page, `${RELATIONS}/relation-0/target`)).toContainText("Cited in Zotero");
  const children = await admin.get(`${endpoint}/groups/8/items/BBBB2222/children`, { headers: { "Zotero-API-Key": KEY } });
  const [note] = await children.json();
  expect(note.data.note).toContain('cites as evidence: <a href="http://zotero.org/groups/8/items/CCCC2222">Cited in Zotero</a>');
  await expect(widget(page, `${EDITOR}/toolbar/notes`)).toHaveText("Notes");

  // There is nothing to synchronize, so the menu of the library has no entry for it
  await widget(page, LIBRARY).click();
  await expect(widget(page, `${LIBRARY}/zotero`)).toBeHidden();
});

test("a library that is open while its settings change", async ({ page }) => {
  await writeToZotero("groups/9", [{ key: "CCCC2222", itemType: "book", title: "Read-only at first" }]);
  await expectSuccess(admin.post("/api/v1/plugins/access_admin/libraries", { data: { id: "late", name: "Late", kind: "zotero" } }));
  await share("late");
  const configure = () => {
    const settings = { address: "groups/9", api_key: KEY, mode: "direct" };
    return expectSuccess(admin.put("/api/v1/plugins/access_admin/library-settings/late/zotero", { data: settings }));
  };
  await login(page, "ann");
  await page.evaluate(async () => {
    const manager = window.qx.core.Init.getApplication().getManager();
    await manager.call(window.bibliograph.api.actions.openLibrary, "late");
  });

  // Until now, the library could not be opened at all
  await setRight("read-only");
  try {
    await configure();
    await row(page, "Read-only at first").click();
    await expect(widget(page, STATUS)).toHaveText("Zotero: read-only");
    await expect(widget(page, `${EDITOR}/main/reader/title`)).toHaveText("Read-only at first");
    await widget(page, STATUS).click();
    await expect(widget(page, "application/dialog/message")).toContainText("the key for Zotero does not allow changes");
    await widget(page, "application/dialog/ok").click();
  } finally {
    await setRight("writable");
  }
  await configure();
  await expect(widget(page, TITLE)).toBeEnabled();
  await expect(widget(page, STATUS)).toHaveText("");
});

test("a user connects libraries with the own key", async ({ page }) => {
  await writeToZotero("groups/21", [{ itemType: "book", title: "Living Law" }]);
  const users = "/api/v1/plugins/access_admin/users";
  const { id } = await (await expectSuccess(admin.post(users, { data: { username: "zoe", password: PASSWORD, name: "Zoe" } }))).json();
  await expectSuccess(admin.put(`${users}/${id}`, { data: { name: "Zoe", is_admin: false, is_active: true, may_create: true } }));
  await login(page, "zoe");

  // The first time, the window asks for the key
  await choose(page, NEW, "zotero");
  await expect(widget(page, `${CONNECT}/connect`)).toBeVisible();
  await widget(page, `${CONNECT}/key`).fill("wrong");
  await widget(page, `${CONNECT}/key`).press("Enter");
  await expect(widget(page, `${CONNECT}/problem`)).toContainText("The key may be missing or wrong");
  await widget(page, `${CONNECT}/key`).fill(KEY);
  await widget(page, `${CONNECT}/show-libraries`).click();
  const line = name => `${CONNECT}/libraries/${name}`;
  await expect(widget(page, line("users-1"))).toContainText("Library of ann");
  await expect(widget(page, line("groups-21"))).toContainText("Private group");

  // Tick two, one with another name. One of them does not exist any more
  await widget(page, `${CONNECT}/filter`).fill("law");
  await expect(widget(page, line("groups-22"))).toBeHidden();
  await widget(page, `${line("groups-21")}/selected`).click();
  await widget(page, `${line("groups-21")}/rename`).click();
  await widget(page, `${line("groups-21")}/name`).fill("Legal history");
  await widget(page, `${CONNECT}/filter`).fill("");
  await widget(page, `${line("groups-22")}/selected`).click();
  await expect(widget(page, `${CONNECT}/connect`)).toHaveText("Connect 2 libraries");
  await tellZotero("remove groups/22");
  await widget(page, `${CONNECT}/connect`).click();
  await expect(widget(page, `${CONNECT}/results`)).toContainText("1 of 2 libraries are connected");
  await expect(widget(page, `${CONNECT}/results`)).toContainText("Nothing was created");
  await widget(page, `${CONNECT}/back`).click();
  await expect(widget(page, `${CONNECT}/present`)).toContainText("Legal history");
  await expect(widget(page, line("groups-21"))).toHaveCount(0);

  // Another one by hand
  await widget(page, `${CONNECT}/by-hand`).click();
  await widget(page, `${CONNECT}/address`).fill("https://www.zotero.org/groups/23/reading");
  await widget(page, `${CONNECT}/name`).fill("Readings");
  await widget(page, `${CONNECT}/key-source`).click();
  await page.getByText("No key: the library is public, and can only be read", { exact: true }).last().click();
  await widget(page, `${CONNECT}/connect`).click();
  await expect(widget(page, `${CONNECT}/problem`)).toContainText("Zotero refuses the access");
  await widget(page, `${CONNECT}/key-source`).click();
  await page.getByText("My key (ann)", { exact: true }).last().click();
  await widget(page, `${CONNECT}/connect`).click();
  await expect(widget(page, `${OWN}/readings`)).toBeVisible();
  await expect(row(page, "Living Law")).toBeVisible();

  // The window for sharing says whose key it is, and removing the key names the libraries
  await choose(page, LIBRARY, "access_admin-share");
  const window = `${ADMIN}/access_admin-access/window/share`;
  await expect(widget(page, `${window}/notice`)).toContainText("with the owner's key for Zotero");
  await widget(page, `${window}/close`).click();
  await choose(page, "application/toolbar/user", "preferences-keys");
  const keys = "application/toolbar/user/preferences-keys/window";
  const remove = "services/remove-zotero.key";
  await widget(page, `${keys}/${remove}`).click();
  await expect(widget(page, "application/dialog/message")).toContainText("Legal history, Readings");
  await widget(page, "application/dialog/ok").click();
  await widget(page, `${keys}/close`).click();
  await expect(widget(page, STATUS)).toHaveText("Zotero: there is a problem");
  await expect(row(page, "Living Law")).toBeVisible();
});

/**
 * What a user does in the second window
 *
 * @param {import("@playwright/test").Page} popup
 * @returns {Promise<void>}
 */
async function saveAtZotero(popup) {
  const closed = popup.waitForEvent("close");
  await popup.locator("#save").click();
  await closed;
}

test("an administrator registers the server, and a user gets a key without copying it", async ({ page, browser }) => {
  await login(page, "admin");
  await choose(page, ADMIN, "zotero");
  const window = `${ADMIN}/zotero/window`;
  await expect(widget(page, `${window}/callback`)).toHaveValue(/^http:\/\/127\.0\.0\.1:\d+\/zotero\/callback$/);
  await widget(page, `${window}/client-key`).fill("client-key");
  await widget(page, `${window}/client-secret`).fill("wrong");
  await widget(page, `${window}/try`).click();
  await expect(widget(page, `${window}/problem`)).toContainText("does not accept the secret");
  await widget(page, `${window}/client-secret`).fill("client-secret");
  let popup = page.waitForEvent("popup");
  await widget(page, `${window}/try`).click();
  await saveAtZotero(await popup);
  await expect(widget(page, `${window}/result`)).toContainText("It works. Zotero has answered with the user ann, number 1.");
  await expect(widget(page, `${window}/client-secret`)).toHaveAttribute("placeholder", "Stored");
  await widget(page, `${window}/close`).click();

  const users = "/api/v1/plugins/access_admin/users";
  const { id } = await (await expectSuccess(admin.post(users, { data: { username: "yan", password: PASSWORD, name: "Yan" } }))).json();
  await expectSuccess(admin.put(`${users}/${id}`, { data: { name: "Yan", is_admin: false, is_active: true, may_create: true } }));
  const yan = await (await browser.newContext()).newPage();
  await login(yan, "yan");
  await choose(yan, NEW, "zotero");
  await expect(widget(yan, `${CONNECT}/get-key`)).toBeVisible();

  // The user changes their mind, and comes back
  popup = yan.waitForEvent("popup");
  await widget(yan, `${CONNECT}/get-key`).click();
  await (await popup).locator("#save").waitFor();
  await expect(widget(yan, `${CONNECT}/waiting`)).toContainText("Zotero is open in another window");
  await widget(yan, `${CONNECT}/stop`).click();
  await expect(widget(yan, `${CONNECT}/get-key`)).toBeVisible();
  popup = yan.waitForEvent("popup");
  await widget(yan, `${CONNECT}/get-key`).click();
  await saveAtZotero(await popup);
  await expect(widget(yan, `${CONNECT}/libraries/groups-7`)).toContainText("Private group");
  await expect(widget(yan, `${CONNECT}/username`)).toHaveText("Your key (ann)");
  await widget(yan, `${CONNECT}/change-key`).click();
  await widget(yan, `${CONNECT}/have-key`).click();
  await expect(widget(yan, `${CONNECT}/key`)).toBeVisible();
  await yan.context().close();

  // Zan signs in with Zotero, and connects the account once
  await expectSuccess(admin.post(users, { data: { username: "zan", password: PASSWORD, name: "Zan" } }));
  const zan = await (await browser.newContext()).newPage();
  const way = "application/login/ways/zotero";
  await zan.goto("/#login");
  await widget(zan, way).click();
  await zan.locator("#save").click();
  await expect(widget(zan, "application/login/arrival")).toContainText("Zotero says that you are ann");
  await widget(zan, "application/login/back").click();
  await expect(widget(zan, way)).toBeVisible();
  await widget(zan, way).click();
  await zan.locator("#save").click();
  await expect(widget(zan, "application/login/submit")).toHaveText("Log in and connect");
  await enterCredentials(zan, "zan", "wrong");
  await expect(widget(zan, "application/login/message")).toBeVisible();
  await enterCredentials(zan, "zan", PASSWORD);
  await expect(widget(zan, "application/window")).toBeVisible();
  await logout(zan);
  await widget(zan, way).click();
  await zan.locator("#save").click();
  await expect(widget(zan, "application/toolbar/user")).toContainText("Zan");

  // The own menu disconnects it again, and connects it without a password
  await choose(zan, "application/toolbar/user", "zotero");
  const account = "application/toolbar/user/zotero/window";
  await expect(widget(zan, `${account}/connected`)).toContainText("your account ann at Zotero");
  await widget(zan, `${account}/disconnect`).click();
  await widget(zan, "application/dialog/ok").click();
  popup = zan.waitForEvent("popup");
  await widget(zan, `${account}/connect`).click();
  await saveAtZotero(await popup);
  await expect(widget(zan, `${account}/disconnect`)).toBeVisible();
  await expectSuccess(zan.request.post("/api/v1/plugins/zotero/own-account/disconnect", { data: {} }));
  await zan.context().close();

  // Without the registration, users copy their keys
  await choose(page, ADMIN, "zotero");
  await widget(page, `${window}/remove`).click();
  await widget(page, "application/dialog/ok").click();
  await expect(widget(page, `${window}/client-key`)).toHaveValue("");
});

test("a new user creates an account with Zotero, and an administrator approves it", async ({ page, browser }) => {
  await login(page, "admin");
  const address = new URL(page.url()).origin;
  const data = { address, client_key: "client-key", client_secret: "client-secret", sign_in: "after_approval" };
  await expectSuccess(admin.put("/api/v1/plugins/zotero/registration", { data }));
  const newcomer = await (await browser.newContext()).newPage();
  const way = "application/login/ways/zotero";
  await newcomer.goto("/#login");
  await widget(newcomer, way).click();
  await newcomer.locator("#save").click();
  await widget(newcomer, "application/login/create").click();
  const form = "application/login/new-account";
  await expect(widget(newcomer, `${form}/username`)).toHaveValue("ann");
  await widget(newcomer, `${form}/username`).fill("admin");
  await widget(newcomer, `${form}/submit`).click();
  await expect(widget(newcomer, `${form}/message`)).toContainText("another user name");
  await widget(newcomer, `${form}/username`).fill("newton");
  await widget(newcomer, `${form}/name`).fill("Isaac Newton");
  await widget(newcomer, `${form}/submit`).click();
  await expect(widget(newcomer, "application/login/waiting")).toBeVisible();
  await widget(newcomer, "application/login/to-login").click();

  await widget(page, "application/toolbar/admin").click();
  const access = "application/toolbar/admin/access_admin-access";
  await expect(widget(page, access)).toContainText("(1 waiting)");
  await widget(page, access).click();
  const list = `${access}/window/users`;
  await widget(page, `${access}/window`).getByText("Users", { exact: true }).click();
  await widget(page, `${list}/list`).getByText("Waiting: Isaac Newton (newton)").click();
  await widget(page, `${list}/details/approve`).click();
  await expect(widget(page, `${list}/list`)).not.toContainText("Waiting");
  await page.keyboard.press("Escape");

  await widget(newcomer, way).click();
  await newcomer.locator("#save").click();
  await expect(widget(newcomer, "application/toolbar/user")).toContainText("Isaac Newton");

  // Without a password, there is no old one to enter
  await choose(newcomer, "application/toolbar/user", "preferences");
  const settings = "application/toolbar/user/preferences/window";
  await widget(newcomer, settings).getByText("Password", { exact: true }).click();
  await expect(widget(newcomer, `${settings}/tabs/password/save`)).toHaveText("Set password");
  await expect(widget(newcomer, `${settings}/tabs/password/old`)).toBeHidden();
  await newcomer.reload();

  // The user sets one to disconnect the account
  await choose(newcomer, "application/toolbar/user", "zotero");
  const account = "application/toolbar/user/zotero/window";
  await widget(newcomer, `${account}/disconnect`).click();
  await widget(newcomer, "application/dialog/input").fill(PASSWORD);
  await widget(newcomer, "application/dialog/ok").click();
  await expect(widget(newcomer, `${account}/connect`)).toBeVisible();
  await newcomer.context().close();
  await expectSuccess(admin.delete("/api/v1/plugins/zotero/registration"));
});
