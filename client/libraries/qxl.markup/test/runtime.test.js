const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { after, afterEach, before, beforeEach, describe, test } = require("node:test");
const { LIBRARY, copyDemo, openDemo, startCompiler } = require("./support");

/** Values that differ from the initial ones */
const VALUES = {
  name: "Ann",
  email: "ann@example.org",
  password: "",
  role: "editor",
  expires: null,
  active: true,
  notes: "Hi",
  rows: 20,
  language: "German",
  theme: "dark",
  groups: ["a", "b"],
  stars: 4
};

for (const target of ["source", "build"]) {
  describe(`target ${target}`, { timeout: 180_000 }, () => {
    let directory, demo, page;

    /**
     * @param {string} id
     * @returns {import("playwright").Locator}
     */
    const widget = id => page.locator(`[data-qx-object-id="application/${id}"]`);

    /**
     * Opens the dialog. The result will be in `window.result`
     *
     * @param {Record<string, unknown>} values
     * @returns {Promise<void>}
     */
    const edit = async values => {
      await page.evaluate(initial => {
        window.result = "open";
        window.dialog = qx.core.Init.getApplication().openDialog();
        window.dialog.edit(initial).then(result => (window.result = result));
      }, values);
      await widget("dialog/name").waitFor();
    };

    /** @returns {Promise<unknown>} */
    const result = async () => {
      await page.waitForFunction(() => window.result !== "open" && window.dialog.isDisposed());
      await widget("dialog/window").waitFor({ state: "detached" });
      return page.evaluate(() => window.result);
    };

    /**
     * Finds a label. qooxdoo keeps a copy of the last one, to measure texts
     *
     * @param {string} text
     * @returns {import("playwright").Locator}
     */
    const label = text => page.getByText(text, { exact: true }).last();

    /**
     * Builds markup from a text
     *
     * @param {string} markup
     * @returns {Promise<string>} class of the outermost widget, or the message of the error
     */
    const build = markup =>
      page.evaluate(text => {
        const owner = new qx.core.Object();
        try {
          return new qxl.markup.Builder(owner).build(text.replace(/^<[\w:]+/, `$& xmlns:qx="https://qooxdoo.org/ns/markup"`)).classname;
        } catch (error) {
          return error.message;
        }
      }, markup);

    before(async () => {
      directory = copyDemo();
      const compiler = startCompiler(directory, "--target", target);
      assert.equal(await compiler.done, 0, compiler.output());
      assert.doesNotMatch(compiler.output(), /warning: /);
      demo = await openDemo(directory, target);
      page = demo.page;
    });

    after(async () => {
      await demo?.close();
      fs.rmSync(directory, { recursive: true });
    });

    beforeEach(() => {
      demo.errors.length = 0;
    });

    // Otherwise a test that has failed would make the next ones fail too
    afterEach(() => page.evaluate(() => window.dialog?.isDisposed() || window.dialog?.cancel()));

    test("values of all kinds of fields go in and out", async () => {
      await edit(VALUES);
      await widget("dialog/save").click();
      assert.deepEqual(await result(), VALUES);
      assert.deepEqual(demo.errors, []);
    });

    test("initial values come from the markup", async () => {
      await edit({});
      const values = await page.evaluate(() => window.dialog.getValues());
      assert.deepEqual(values, { ...VALUES, name: "", email: "", role: "viewer", active: false, notes: "", rows: 150, language: null, theme: "light", groups: [], stars: 3 });
      await widget("dialog/cancel").click();
      assert.equal(await result(), null);
    });

    test("required fields and checks keep the dialog open", async () => {
      await edit({ name: "", email: "" });
      const valid = () => page.evaluate(() => ["name", "email", "password"].map(name => window.dialog.getField(name).getValid()));
      await widget("dialog/save").click();
      assert.deepEqual(await valid(), [false, false, true]);
      await widget("dialog/name").fill("Bob");
      await widget("dialog/email").fill("bob");
      await widget("dialog/password").fill("short");
      await widget("dialog/save").click();
      assert.deepEqual(await valid(), [true, false, false]);
      assert.equal(await page.evaluate(() => String(window.dialog.getField("password").getInvalidMessage())), "At least 8 characters");
      await widget("dialog/reset").click();
      await widget("dialog/email").fill("bob@example.org");
      // Enter submits
      await widget("dialog/email").press("Enter");
      const { name, email, password } = await result();
      assert.deepEqual({ name, email, password }, { name: "Bob", email: "bob@example.org", password: "" });
      assert.deepEqual(demo.errors, []);
    });

    test("an error in a check is not lost", async () => {
      await edit(VALUES);
      await page.evaluate(() => {
        window.dialog.getForm().getValidationManager().setValidator(() => {
          throw new Error("Bug");
        });
      });
      await widget("dialog/save").click();
      await page.waitForTimeout(50);
      assert.deepEqual(demo.errors, ["Bug"]);
      await widget("dialog/cancel").click();
      await result();
    });

    test("Escape and the button of the window cancel", async () => {
      await edit(VALUES);
      await page.keyboard.press("Escape");
      assert.equal(await result(), null);
      await edit(VALUES);
      await page.evaluate(() => window.dialog.getWidget().close());
      assert.equal(await result(), null);
    });

    test("the first field has the focus", async () => {
      await edit(VALUES);
      await page.waitForFunction(() => document.activeElement?.getAttribute("data-qx-object-id") === "application/dialog/name");
      await page.keyboard.press("Escape");
      await result();
    });

    test("events call methods, and labels are hidden with their fields", async () => {
      await edit(VALUES);
      assert.equal(await label("Expires").isVisible(), false);
      await page.evaluate(() => window.dialog.setValues({ role: "guest" }));
      await label("Expires").waitFor();
      await widget("dialog/expires").waitFor();
      await widget("dialog/cancel").click();
      await result();
    });

    test("a dialog can be kept and opened again", async () => {
      const results = await page.evaluate(async () => {
        const dialog = new markupdemo.UserDialog().set({ autoDispose: false });
        const list = [];
        for (const name of ["Ann", "Bob"]) {
          const promise = dialog.edit({ name, email: "a@example.org" });
          dialog.submit();
          list.push((await promise).name);
        }
        const open = dialog.edit();
        dialog.dispose();
        return [...list, await open, dialog.getWidget()];
      });
      assert.deepEqual(results, ["Ann", "Bob", null, null]);
      assert.deepEqual(demo.errors, []);
    });

    test("a form can be part of a page", async () => {
      await page.evaluate(() => {
        window.found = [];
        qx.core.Init.getApplication().form.addListener("search", event => window.found.push(event.getData()));
      });
      await widget("search/search").click();
      await widget("search/text").fill("qooxdoo");
      await widget("search/search").click();
      await page.waitForFunction(() => window.found.length);
      assert.deepEqual(await page.evaluate(() => window.found), ["qooxdoo"]);
    });

    test("texts are translated, also while the dialog is open", async () => {
      await edit(VALUES);
      await page.evaluate(() => qx.locale.Manager.getInstance().setLocale("de"));
      await label("Benutzer bearbeiten").waitFor();
      await label("Passwort zurücksetzen").waitFor();
      assert.equal(await widget("search/text").getAttribute("placeholder"), "Suchtext");
      await page.evaluate(() => qx.locale.Manager.getInstance().setLocale("en"));
      await label("Reset password").waitFor();
      await page.keyboard.press("Escape");
      await result();
    });

    test("a class that is not compiled can use the text of an XML file", async () => {
      const xml = fs.readFileSync(path.join(LIBRARY, "demo/source/class/markupdemo/UserDialog.xml"), "utf8");
      const values = await page.evaluate(async markup => {
        qxl.markup.Builder.register("https://example.org/ns/demo", "rating", markupdemo.Rating);
        class Uncompiled extends qxl.markup.Dialog {
          static markup = markup;
          showExpiry() {}
          checkPassword() {}
          resetPassword() {}
        }
        const dialog = new Uncompiled();
        const promise = dialog.edit({ name: "Ann", email: "ann@example.org" });
        dialog.submit();
        return promise;
      }, xml);
      assert.equal(values.name, "Ann");
      assert.equal(values.stars, 3);
    });

    test("layout: groups of properties, spacing and flex", async () => {
      const layout = await page.evaluate(() => {
        const { form } = qx.core.Init.getApplication();
        const hbox = form.getWidget();
        return [hbox.getPaddingLeft(), hbox.getLayout().getSpacing(), form.getField("text").getLayoutProperties().flex];
      });
      assert.deepEqual(layout, [10, 5, 1]);
      assert.equal(await build(`<qx:window resizable="false" contentPadding="1 2"/>`), "qxl.markup.element.Window");
    });

    test("mistakes are reported with the place", async () => {
      const mistakes = {
        "<qx:window><qx:buton/></qx:window>": /^Markup: qx:window > qx:buton: unknown element/,
        "<qx:toString/>": /unknown element/,
        [`<qx:fields><qx:textfield id="n" requird="true"/></qx:fields>`]: /qx:fields > qx:textfield "n": unknown property "requird"/,
        [`<qx:button on.execute="sav"/>`]: /no method "sav"/,
        [`<qx:button on.exec="toString"/>`]: /unknown event "exec"/,
        [`<qx:window width="wide"/>`]: /"width" must be a number/,
        [`<qx:window modal="yes"/>`]: /"modal" must be "true" or "false"/,
        [`<qx:vbox><qx:label name="a"/></qx:vbox>`]: /not a field/,
        [`<qx:vbox><qx:textfield name="a"/><qx:textfield name="a"/></qx:vbox>`]: /two fields/,
        [`<qx:vbox><qx:textfield name="a" validate="b"/></qx:vbox>`]: /no method "b"/,
        [`<qx:vbox><qx:textfield fieldLabel="A"/></qx:vbox>`]: /only possible directly in "fields"/,
        "<qx:textfield>Text</qx:textfield>": /cannot contain text/,
        "<qx:window><qx:label></qx:window>": /^Markup: /
      };
      for (const [markup, message] of Object.entries(mistakes)) {
        assert.match(await build(markup), message);
      }
    });

    test("markup.json and the class Elements are the same", async () => {
      const { namespace, elements } = JSON.parse(fs.readFileSync(path.join(LIBRARY, "markup.json"), "utf8"));
      const expected = Object.fromEntries(Object.entries(elements).map(([name, each]) => [name, each.class]));
      const known = await page.evaluate(() => ({
        namespace: qxl.markup.Elements.NAMESPACE,
        elements: Object.fromEntries(Object.entries(qxl.markup.Elements.getAll()).map(([name, each]) => [name, each.classname]))
      }));
      assert.deepEqual(known, { namespace, elements: expected });
    });
  });
}
