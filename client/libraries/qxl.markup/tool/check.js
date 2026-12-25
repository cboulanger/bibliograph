/**
 * Checks XML files with markup: against the schemas, and whether the methods they name exist.
 */
const fs = require("fs");
const path = require("path");
const { createSchemas, escape } = require("./schema");

/** Checks from `qx.util.Validate`, as in the class `qxl.markup.Builder` */
const VALIDATORS = ["number", "email", "string", "url", "color"];

/**
 * @param {object} options
 * @param {import("./generate").Library[]} options.libraries
 * @param {import("./generate").MarkupFile[]} options.files
 * @param {(name: string) => Record<string, any>|undefined} options.getMeta what the compiler knows about a class
 * @param {string} options.directory where the schemas are written, for editors
 * @param {typeof import("xmllint-wasm")} options.xmllint
 * @returns {Promise<string[]>} the mistakes, with file and line
 */
async function check({ libraries, files, getMeta, directory, xmllint }) {
  const schemas = createSchemas(
    libraries.flatMap(({ vocabulary }) => vocabulary ?? []),
    getMeta
  );
  write(directory, schemas);
  if (!files.length) {
    return [];
  }

  const imports = schemas.map(({ namespace, file }) => `<xs:import namespace="${escape(namespace)}" schemaLocation="${file}"/>`);
  const { errors } = await xmllint.validateXML({
    // Numbers instead of names, because paths can contain anything
    xml: files.map(({ text }, index) => ({ fileName: `file${index}.xml`, contents: text })),
    schema: { fileName: "all.xsd", contents: `<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">${imports.join("")}</xs:schema>` },
    preload: schemas.map(({ file, content }) => ({ fileName: file, contents: content }))
  });
  const problems = errors.map(({ rawMessage, message, loc }) => {
    const index = /^file(\d+)\.xml$/.exec(loc?.fileName ?? "")?.[1];
    return index ? `${files[index].path}:${loc.lineNumber}: ${clean(message, schemas)}` : rawMessage;
  });
  return [...problems, ...files.flatMap(file => checkNames(file, getMeta))];
}

/**
 * @param {string} message of the validator
 * @param {Array<{namespace: string, file: string}>} schemas
 * @returns {string} the message with prefixes instead of the long addresses
 */
function clean(message, schemas) {
  return schemas
    .reduce((text, { namespace, file }) => text.replaceAll(`{${namespace}}`, `${path.basename(file, ".xsd")}:`), message)
    .replace("Schemas validity error : ", "")
    .trim();
}

/**
 * @param {import("./generate").MarkupFile} file
 * @param {(name: string) => Record<string, any>|undefined} getMeta
 * @returns {string[]}
 */
function checkNames({ path: file, className, document }, getMeta) {
  const problems = [];
  const methods = getMeta(className) ? findMethods(className, getMeta) : null;
  const names = new Set();
  for (const element of document.getElementsByTagName("*")) {
    const report = message => problems.push(`${file}:${element.lineNumber}: Element '${element.nodeName}': ${message}`);
    for (const { name, value } of element.attributes) {
      const isValidator = name === "validate";
      if ((isValidator && !VALIDATORS.includes(value)) || name.startsWith("on.")) {
        if (methods && !methods.has(value)) {
          report(`The class ${className} has no method '${value}' for '${name}'.`);
        }
      }
      if (name === "name") {
        if (names.has(value)) {
          report(`There are two fields with the name '${value}'.`);
        }
        names.add(value);
      }
    }
    const parent = element.parentNode;
    if (element.hasAttribute("fieldLabel") && parent.localName !== "fields") {
      report("The attribute 'fieldLabel' is only possible directly in 'fields'.");
    }
    if (element.hasAttribute("validate") && !element.hasAttribute("name")) {
      report("The attribute 'validate' needs a 'name'.");
    }
  }
  return problems;
}

/**
 * @param {string} className
 * @param {(name: string) => Record<string, any>|undefined} getMeta
 * @returns {Set<string>|null} its methods with those of superclasses and mixins, or null if a superclass is not known
 */
function findMethods(className, getMeta) {
  const meta = getMeta(className);
  if (!meta) {
    return null;
  }
  const methods = new Set(Object.keys(meta.members ?? {}));
  for (const parent of [...(meta.mixins ?? []), ...(meta.superClass && meta.superClass !== "Object" ? [meta.superClass] : [])]) {
    const inherited = findMethods(parent, getMeta);
    if (!inherited) {
      return null;
    }
    inherited.forEach(name => methods.add(name));
  }
  return methods;
}

/**
 * @param {string} directory
 * @param {Array<{namespace: string, file: string, content: string}>} schemas
 */
function write(directory, schemas) {
  fs.mkdirSync(directory, { recursive: true });
  schemas.forEach(({ file, content }) => fs.writeFileSync(path.join(directory, file), content));
  const entries = schemas.map(({ namespace, file }) => `\n  <uri name="${escape(namespace)}" uri="${file}"/>`);
  fs.writeFileSync(
    path.join(directory, "catalog.xml"),
    `<?xml version="1.0" encoding="UTF-8"?>\n<catalog xmlns="urn:oasis:names:tc:entity:xmlns:xml:catalog">${entries.join("")}\n</catalog>\n`
  );
}

module.exports = { check };
