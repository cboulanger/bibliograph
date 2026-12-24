/**
 * Helpers for the tests: they compile a copy of the demo and open it in Chromium.
 */
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { chromium } = require("playwright");

const LIBRARY = path.join(__dirname, "..");
const QX = path.join(path.dirname(require.resolve("@qooxdoo/framework/package.json")), "bin", "deploy", "qx");

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".svg": "image/svg+xml" };

/**
 * Copies the demo, so that tests can change files and do not disturb each other.
 *
 * @returns {string} its directory. It is below that of the library, because modules are searched in the directories above
 */
function copyDemo() {
  const parent = path.join(LIBRARY, "compiled");
  fs.mkdirSync(parent, { recursive: true });
  const directory = fs.mkdtempSync(path.join(parent, "test-"));
  const isSource = name => !["compiled", "markup"].includes(path.basename(name));
  fs.cpSync(path.join(LIBRARY, "demo"), directory, { recursive: true, filter: isSource });
  const config = path.join(directory, "compile.json");
  const content = JSON.parse(fs.readFileSync(config, "utf8"));
  content.libraries = [".", LIBRARY];
  fs.writeFileSync(config, JSON.stringify(content));
  return directory;
}

/**
 * Starts the qooxdoo compiler
 *
 * @param {string} directory
 * @param {...string} parameters
 * @returns {{process: import("node:child_process").ChildProcess, output: () => string, done: Promise<number>}}
 */
function startCompiler(directory, ...parameters) {
  const process = spawn(QX, ["compile", ...parameters], { cwd: directory, stdio: ["ignore", "pipe", "pipe"] });
  let output = "";
  process.stdout.on("data", data => (output += data));
  process.stderr.on("data", data => (output += data));
  return { process, output: () => output, done: new Promise(resolve => process.on("close", resolve)) };
}

/**
 * Opens a compiled demo in the browser
 *
 * @param {string} directory
 * @param {"source"|"build"} target
 * @returns {Promise<{page: import("playwright").Page, errors: string[], close: () => Promise<void>}>}
 */
async function openDemo(directory, target) {
  const browser = await chromium.launch();
  // The source target refers to files of the libraries, which are outside the directory of the demo
  const root = path.parse(directory).root;
  const start = path.relative(root, path.join(directory, "compiled", target, "markupdemo", "index.html"));
  const server = http.createServer((request, response) => {
    const file = path.join(root, decodeURIComponent(new URL(request.url, "http://localhost").pathname));
    fs.readFile(file, (error, content) => {
      response.writeHead(error ? 404 : 200, { "Content-Type": TYPES[path.extname(file)] ?? "application/octet-stream" });
      response.end(content);
    });
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const page = await browser.newPage({ viewport: { width: 700, height: 600 }, locale: "en" });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const close = async () => {
    await browser.close();
    server.closeAllConnections();
    server.close();
  };
  await page.goto(`http://127.0.0.1:${server.address().port}/${start.split(path.sep).map(encodeURIComponent).join("/")}`);
  try {
    await page.waitForFunction(() => window.qx?.core?.Init?.getApplication?.()?.form, null, { timeout: 20_000 });
  } catch (error) {
    await close();
    throw new Error(`The demo does not start: ${errors.join("\n") || error.message}`);
  }
  return { page, errors, close };
}

module.exports = { LIBRARY, copyDemo, startCompiler, openDemo };
