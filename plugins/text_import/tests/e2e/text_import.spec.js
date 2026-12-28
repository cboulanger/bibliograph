import { expect, test } from "@playwright/test";
import { addItems, chooseAlternative, EDITOR, login, openAlternatives, openLibrary, widget } from "../../../../tests/e2e/helpers.js";
import { startService } from "../../../inference/tests/e2e/service.js";

const IMPORT = "application/toolbar/references-import";

const WINDOW = `${IMPORT}/text_import/window`;
const TEXT = "Ehrlich, Eugen, Grundlegung der Soziologie des Rechts, 1913; Luhmann, Das Recht der Gesellschaft, 1993.";
const REFERENCES = [
  { type: "book", title: "Grundlegung der Soziologie des Rechts", date: "1913", creators: [{ family: "Ehrlich", given: "Eugen" }] },
  { type: "book", title: "Das Recht der Gesellschaft", date: "1993", creators: [{ family: "Luhmann" }] }
];

/**
 * @param {string} text without parentheses
 * @returns {Buffer} a PDF with one page
 */
function makePdf(text) {
  const content = `BT /F1 10 Tf 20 700 Td (${text}) Tj ET`;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
  ];
  let file = "%PDF-1.4\n";
  const offsets = objects.map((object, index) => {
    const offset = file.length;
    file += `${index + 1} 0 obj\n${object}\nendobj\n`;
    return `${String(offset).padStart(10, "0")} 00000 n \n`;
  });
  const table = `xref\n0 6\n0000000000 65535 f \n${offsets.join("")}`;
  return Buffer.from(`${file}${table}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${file.length}\n%%EOF\n`);
}

test("import references from a text into a library that allows it", async ({ page, browser }) => {
  const service = await startService(text => (text.includes("Ehrlich") ? JSON.stringify(REFERENCES) : "[]"));
  try {
    await login(page, "admin");
    const change = async (method, path, data) => {
      const response = await page.request[method](`/api/v1/plugins/${path}`, { data });
      expect(response.status(), await response.text()).toBe(204);
    };
    await change("post", "inference/services/endpoints", { values: { name: "Reader", address: service.address } });
    await change("put", "inference/default", { model: "endpoint-reader/small" });

    const context = await browser.newContext();
    const ann = await context.newPage();
    await login(ann, "ann");
    await openLibrary(ann, "books");
    await openAlternatives(ann, IMPORT);
    await expect(widget(ann, `${IMPORT}/sources`)).toBeVisible();
    await expect(widget(ann, `${IMPORT}/text_import`)).toBeHidden();
    await ann.keyboard.press("Escape");

    await change("put", "access_admin/library-settings/books/inference", { allowed: true });
    await chooseAlternative(ann, IMPORT, "text_import");
    await widget(ann, `${WINDOW}/text`).fill(TEXT);
    await widget(ann, `${WINDOW}/read`).click();
    await expect(widget(ann, `${WINDOW}/message`)).toContainText("2 references were found");
    await widget(ann, `${WINDOW}/table`).getByText("Das Recht der Gesellschaft").click();
    await widget(ann, `${WINDOW}/import`).click();
    await expect(widget(ann, `${WINDOW}/message`)).toContainText("1 references were added");
    const found = await ann.request.get("/api/v1/plugins/references/libraries/books/items?limit=500");
    const titles = (await found.json()).items.map(({ title }) => title);
    expect(titles).toContain("Grundlegung der Soziologie des Rechts");
    expect(titles).not.toContain("Das Recht der Gesellschaft");

    const choosing = ann.waitForEvent("filechooser");
    await widget(ann, `${WINDOW}/choose`).click();
    await (await choosing).setFiles({ name: "text.pdf", mimeType: "application/pdf", buffer: makePdf(TEXT) });
    await widget(ann, `${WINDOW}/pages`).fill("2");
    await widget(ann, `${WINDOW}/read`).click();
    await expect(widget(ann, `${WINDOW}/message`)).toContainText("only 1 pages");
    await widget(ann, `${WINDOW}/pages`).fill("1");
    await widget(ann, `${WINDOW}/read`).click();
    await expect(widget(ann, `${WINDOW}/message`)).toContainText("2 references were found");
    await ann.evaluate(id => window.qx.core.Id.getQxObject(id).close(), WINDOW);

    // The model is also a service for the references of an item
    await addItems(ann, "books", [{ key: "READBYMODEL", type: "book", fields: { title: "Read by a model" } }]);
    await ann.evaluate(async key => {
      const manager = window.qx.core.Init.getApplication().getManager();
      await manager.call(window.bibliograph.plugins.references.api.actions.select, [key]);
    }, "READBYMODEL");
    await widget(ann, `${EDITOR}/toolbar/citation_links-citing`).click();
    const button = `${EDITOR}/citation_links-citing/reference_extraction/button`;
    const attaching = ann.waitForEvent("filechooser");
    await widget(ann, button).click();
    await widget(ann, `${button}/text_import`).click();
    await (await attaching).setFiles({ name: "cited.pdf", mimeType: "application/pdf", buffer: makePdf(`${TEXT} `.repeat(4)) });
    const table = widget(ann, `${EDITOR}/citation_links-citing/table`);
    await expect(table.getByText("Das Recht der Gesellschaft")).toBeVisible();
    await expect(table.getByText("Grundlegung der Soziologie des Rechts")).toBeVisible();
    await context.close();
  } finally {
    await service.stop();
  }
});
