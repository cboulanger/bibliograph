"use strict";
/* The page with the instructions. It writes the file that tells Word the address of this server. */

/**
 * An ID for the add-in of this server. Word distinguishes add-ins by it, and it has to stay the same.
 * @param {string} address
 * @returns {Promise<string>} A UUID made from the address
 */
async function idOf(address) {
  const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(address))).slice(0, 16);
  bytes[6] = (bytes[6] & 0x0f) | 0x80;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const digits = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return [[0, 8], [8, 12], [12, 16], [16, 20], [20, 32]].map(([from, to]) => digits.slice(from, to)).join("-");
}

/**
 * Save the file for Word: `manifest.xml` with this address in the place of what is in braces. Raise the version there only if
 * that file changes. Word then may not find the add-in until it has started again.
 */
async function download() {
  const base = new URL(".", location.href).href;
  const values = { base, host: location.host, id: await idOf(base) };
  const template = await (await fetch("manifest.xml")).text();
  const escaped = (/** @type {string} */ text) => text.replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");
  const manifest = Object.entries(values).reduce((text, [name, value]) => text.replaceAll(`{${name}}`, () => escaped(value)), template);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([manifest], { type: "application/xml" }));
  link.download = `bibliograph-${location.hostname}.xml`;
  link.click();
  URL.revokeObjectURL(link.href);
}

const language = navigator.language.startsWith("de") ? "de" : "en";
document.documentElement.lang = language;
for (const part of document.querySelectorAll("main")) {
  part.hidden = part.lang !== language;
}
for (const button of document.querySelectorAll(".download")) {
  button.addEventListener("click", download);
  button.disabled = !isSecureContext;
}
for (const warning of document.querySelectorAll(".https")) {
  warning.hidden = location.protocol === "https:";
}
