import { expect, test } from "@playwright/test";
import { addItems, detachEditorPage, EDITOR, login, openLibrary, row, widget } from "../../../../tests/e2e/helpers.js";

const ATTACHMENTS = `${EDITOR}/attachments`;
const VIEW = `${ATTACHMENTS}/viewer/pdf_viewer`;

/**
 * A PDF file with an area in one color, and a text, on each page
 *
 * @param {string[]} colors red, green and blue from 0 to 1, for each page
 * @returns {Buffer}
 */
function createPdf(colors) {
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    `<< /Type /Pages /Count ${colors.length} /Kids [${colors.map((_, index) => `${4 + 2 * index} 0 R`).join(" ")}] >>`,
    // This font is not in the file, so it has to come from PDF.js
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
  ];
  colors.forEach((color, index) => {
    const content = `${color} rg 100 100 400 400 re f 0 g BT /F1 48 Tf 100 600 Td (Page ${index + 1}) Tj ET`;
    objects.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 3 0 R >> >> /Contents ${5 + 2 * index} 0 R >>`);
    objects.push(`<< /Length ${content.length} >>\nstream\n${content}\nendstream`);
  });
  let text = "%PDF-1.4\n";
  const offsets = objects.map((object, index) => {
    const offset = text.length;
    text += `${index + 1} 0 obj\n${object}\nendobj\n`;
    return offset;
  });
  const start = text.length;
  const entries = offsets.map(offset => `${String(offset).padStart(10, "0")} 00000 n \n`).join("");
  text += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${entries}trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${start}\n%%EOF\n`;
  return Buffer.from(text, "latin1");
}

/**
 * The colors that the picture of a page has in the middle of its area, and whether there is a text above it
 *
 * @param {import("@playwright/test").Locator} canvas
 * @returns {Promise<{color: number[], hasText: boolean}>}
 */
function look(canvas) {
  return canvas.evaluate(element => {
    const context = element.getContext("2d");
    const { width, height } = element;
    if (!width || element.style.display === "none") {
      return null;
    }
    const color = [...context.getImageData(Math.round(width / 2), Math.round(height * 0.6), 1, 1).data.slice(0, 3)];
    const line = context.getImageData(Math.round(width / 6), Math.round(height * 0.19), Math.round(width / 3), Math.round(height * 0.05)).data;
    return { color, hasText: line.some((value, index) => index % 4 === 0 && value < 100) };
  });
}

test("the pages of a PDF file, with zoom and in a window", async ({ page }) => {
  const errors = [];
  page.on("pageerror", error => errors.push(String(error)));
  await login(page, "ann");
  await addItems(page, "remote", [{ key: "PDFPDFPD", type: "book", fields: { title: "With a PDF file" } }]);
  const url = "/api/v1/plugins/references/libraries/remote/items/PDFPDFPD/files";
  const headers = { "Content-Type": "application/pdf" };
  await page.request.post(`${url}?name=Colors.PDF`, { data: createPdf(["1 0 0", "0 0 1"]), headers });
  await page.request.post(`${url}?name=damaged.pdf`, { data: Buffer.from("nothing"), headers });
  await openLibrary(page, "remote");
  await row(page, "With a PDF file").click();
  await widget(page, `${EDITOR}/toolbar/attachments`).click();
  await widget(page, `${ATTACHMENTS}/list/item-0`).click();

  const canvas = widget(page, `${VIEW}/canvas`).locator("canvas");
  await expect.poll(() => look(canvas)).toEqual({ color: [255, 0, 0], hasText: true });
  await expect(widget(page, `${VIEW}/toolbar/pages`)).toHaveText("/ 2");
  await widget(page, `${VIEW}/toolbar/next`).click();
  await expect.poll(() => look(canvas)).toEqual({ color: [0, 0, 255], hasText: true });
  await expect(widget(page, `${VIEW}/toolbar/page`)).toHaveValue("2");
  await widget(page, `${VIEW}/toolbar/page`).fill("1");
  await widget(page, `${VIEW}/toolbar/page`).press("Enter");
  await expect.poll(() => look(canvas)).toEqual({ color: [255, 0, 0], hasText: true });
  await page.keyboard.press("PageDown");
  await expect(widget(page, `${VIEW}/toolbar/page`)).toHaveValue("2");

  // Zoom with the button and the wheel, and moving the page
  const width = async () => (await canvas.boundingBox()).width;
  const before = await width();
  await widget(page, `${VIEW}/toolbar/zoom-in`).click();
  await expect.poll(async () => (await width()) / before).toBeCloseTo(1.25, 1);
  const place = await widget(page, `${VIEW}/canvas`).boundingBox();
  const [x, y] = [place.x + place.width / 2, place.y + place.height / 2];
  await page.mouse.move(x, y);
  await page.keyboard.down("Control");
  await page.mouse.wheel(0, -200);
  await page.keyboard.up("Control");
  await expect.poll(async () => (await width()) / before).toBeGreaterThan(1.7);
  const left = (await canvas.boundingBox()).x;
  await page.mouse.down();
  await page.mouse.move(x - 60, y, { steps: 3 });
  await page.mouse.up();
  expect((await canvas.boundingBox()).x).toBeCloseTo(left - 60, 0);
  await widget(page, `${VIEW}/toolbar/fit-page`).click();
  await expect.poll(async () => (await canvas.boundingBox()).height).toBeLessThan(place.height);

  const [popup] = await Promise.all([page.waitForEvent("popup"), widget(page, `${ATTACHMENTS}/viewer/toolbar/detach`).click()]);
  await expect(popup).toHaveTitle("Colors.PDF");
  const other = popup.locator('[data-qx-object-id$="/viewer/pdf_viewer/canvas"] canvas');
  await expect.poll(() => look(other)).toEqual({ color: [255, 0, 0], hasText: true });
  await popup.keyboard.press("PageDown");
  await expect.poll(() => look(other)).toEqual({ color: [0, 0, 255], hasText: true });
  await popup.close();

  // The whole page can move too, with the file that it shows
  await widget(page, `${ATTACHMENTS}/list/item-0`).click();
  await expect.poll(() => look(canvas)).toEqual({ color: [255, 0, 0], hasText: true });
  const attachments = await detachEditorPage(page, "attachments");
  const moved = widget(attachments, `${VIEW}/canvas`).locator("canvas");
  await expect.poll(() => look(moved)).toEqual({ color: [255, 0, 0], hasText: true });
  await attachments.keyboard.press("Escape");
  await widget(attachments, `${VIEW}/toolbar/next`).click();
  await expect.poll(() => look(moved)).toEqual({ color: [0, 0, 255], hasText: true });
  await attachments.close();
  await expect.poll(() => look(canvas)).toEqual({ color: [0, 0, 255], hasText: true });

  await widget(page, `${ATTACHMENTS}/list/item-1`).click();
  await expect(widget(page, `${VIEW}/message`)).toHaveText("This file is damaged, or no PDF file.");
  expect(errors).toEqual([]);
});
