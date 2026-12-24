/**
 * Generates XML schemas from what the compiler knows about the widget classes.
 *
 * @typedef {import("./generate").Vocabulary} Vocabulary
 * @typedef {Record<string, any>} ClassMeta description of a class by the compiler, see `compiled/meta`
 * @typedef {{type: string, description: string}} Attribute
 */

const TYPES = {
  Boolean: "qx:boolean",
  Integer: "xs:integer",
  PositiveInteger: "xs:nonNegativeInteger",
  Number: "xs:decimal",
  Float: "xs:decimal",
  PositiveNumber: "xs:decimal",
  String: "xs:string",
  Color: "xs:string",
  Font: "xs:string",
  Decorator: "xs:string"
};

/** Attributes that are no properties */
const COMMON = `
  <xs:simpleType name="boolean">
    <xs:restriction base="xs:string"><xs:enumeration value="true"/><xs:enumeration value="false"/></xs:restriction>
  </xs:simpleType>
  <xs:simpleType name="integers"><xs:list itemType="xs:integer"/></xs:simpleType>
  <xs:simpleType name="booleans"><xs:list itemType="qx:boolean"/></xs:simpleType>
  <xs:element name="widget" abstract="true"/>
  <xs:element name="option">
    <xs:annotation><xs:documentation>An entry of a list, or a radio button. The text is what the user sees</xs:documentation></xs:annotation>
    <xs:complexType><xs:simpleContent><xs:extension base="xs:string">
      <xs:attribute name="value" type="xs:string">${describe("Value of the field when this option is selected. By default the text")}</xs:attribute>
    </xs:extension></xs:simpleContent></xs:complexType>
  </xs:element>
  <xs:attributeGroup name="common">
    <xs:attribute name="id" type="xs:ID">${describe("Object ID, below that of the form or dialog")}</xs:attribute>
    <xs:attribute name="name" type="xs:NCName">${describe("Makes the widget a field: its name in the values of the form")}</xs:attribute>
    <xs:attribute name="fieldLabel" type="xs:string">${describe("Text beside the widget, only directly in 'fields'")}</xs:attribute>
    <xs:attribute name="validate" type="xs:NCName">${describe("Check of the field: number, email, string, url, color, or a method of the class")}</xs:attribute>
    <xs:attribute name="layout.flex" type="xs:nonNegativeInteger">${describe("How much of the free space the widget gets")}</xs:attribute>
    <xs:attribute name="layout.width" type="xs:string">${describe("Width in the layout of the parent, for example 50%")}</xs:attribute>
    <xs:attribute name="layout.height" type="xs:string">${describe("Height in the layout of the parent, for example 50%")}</xs:attribute>
  </xs:attributeGroup>`;

/**
 * Reads the classes. Every class is described by what it adds to its superclass.
 */
class Classes {
  /** @type {Map<string, {superClass: string|undefined, attributes: Map<string, Attribute>, all: Set<string>}>} */
  #known = new Map();

  #getMeta;

  /**
   * @param {(name: string) => ClassMeta|undefined} getMeta
   */
  constructor(getMeta) {
    this.#getMeta = getMeta;
  }

  /**
   * @param {string} name
   * @returns {{superClass: string|undefined, attributes: Map<string, Attribute>, all: Set<string>}} `all` includes the names
   *   of inherited attributes
   */
  get(name) {
    if (!this.#known.has(name)) {
      const meta = this.#getMeta(name);
      if (!meta) {
        throw new Error(`There is no class ${name}`);
      }
      const superClass = meta.superClass && this.#getMeta(meta.superClass) ? meta.superClass : undefined;
      const all = new Set(superClass ? this.get(superClass).all : []);
      const attributes = new Map();
      for (const [key, attribute] of this.#ownAttributes(meta)) {
        if (!all.has(key)) {
          attributes.set(key, attribute);
          all.add(key);
        }
      }
      this.#known.set(name, { superClass, attributes, all });
    }
    return this.#known.get(name);
  }

  /**
   * @param {string} name
   * @returns {string[]} the class and its superclasses, as far as they have attributes
   */
  hierarchy(name) {
    const { superClass, attributes } = this.get(name);
    return [...(attributes.size ? [name] : []), ...(superClass ? this.hierarchy(superClass) : [])];
  }

  /** @returns {string[]} all classes that were asked for, with their superclasses */
  names() {
    return [...this.#known.keys()].filter(name => this.#known.get(name).attributes.size).sort();
  }

  /**
   * @param {ClassMeta} meta
   * @returns {Generator<[string, Attribute]>}
   */
  *#ownAttributes(meta) {
    const properties = meta.properties ?? {};
    for (const [name, property] of Object.entries(properties).sort()) {
      const type = property.refine ? null : this.#type(meta, name, property, properties);
      if (type && !/^[_$]/.test(name)) {
        yield [name, { type, description: firstSentence(property.jsdoc) }];
      }
    }
    for (const [name, event] of Object.entries(meta.events ?? {}).sort()) {
      yield [`on.${name}`, { type: "xs:NCName", description: firstSentence(event.jsdoc) }];
    }
    // The compiler copies the properties of mixins into the class, but not their events
    for (const mixin of meta.mixins ?? []) {
      const mixinMeta = this.#getMeta(mixin);
      if (mixinMeta) {
        yield* this.#ownAttributes(mixinMeta);
      }
    }
  }

  /**
   * @param {ClassMeta} meta
   * @param {string} name
   * @param {ClassMeta} property
   * @param {Record<string, ClassMeta>} properties
   * @returns {string|null} type in the schema, or the definition of one. Null if the property cannot be set in markup
   */
  #type(meta, name, { check }, properties) {
    if (Array.isArray(check)) {
      const values = check.map(value => `<xs:enumeration value="${escape(value)}"/>`).join("");
      return `<xs:simpleType><xs:restriction base="xs:string">${values}</xs:restriction></xs:simpleType>`;
    }
    if (name === "value" && meta.interfaces?.includes("qx.ui.form.INumberForm")) {
      return "xs:decimal";
    }
    if (check !== undefined) {
      return TYPES[check] ?? null;
    }
    // The compiler does not say which properties are groups, such as padding and resizable
    const member = properties[`${name}Top`] ?? (/^allowStretch[XY]$/.test(name) ? { check: "Boolean" } : null);
    if (member) {
      return member.check === "Boolean" ? "qx:booleans" : "qx:integers";
    }
    return "xs:string";
  }
}

/**
 * @param {Vocabulary[]} vocabularies
 * @param {(name: string) => ClassMeta|undefined} getMeta
 * @returns {Array<{namespace: string, file: string, content: string}>} one schema for each vocabulary
 */
function createSchemas(vocabularies, getMeta) {
  const classes = new Classes(getMeta);
  const main = vocabularies.find(({ prefix }) => prefix === "qx");
  // The attributes of all classes are in the first schema, so that the others can share them
  const bodies = vocabularies.map(vocabulary => createElements(vocabulary, classes));
  const groups = classes.names().map(name => createGroup(name, classes.get(name).attributes));
  return vocabularies.map((vocabulary, index) => {
    const isMain = vocabulary === main;
    const head = isMain ? COMMON + groups.join("") : `\n  <xs:import namespace="${escape(main.namespace)}" schemaLocation="qx.xsd"/>`;
    return {
      namespace: vocabulary.namespace,
      file: `${vocabulary.prefix}.xsd`,
      content: `<?xml version="1.0" encoding="UTF-8"?>
<!-- Generated by qxl.markup, do not edit -->
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:qx="${escape(main.namespace)}" targetNamespace="${escape(vocabulary.namespace)}"
    ${isMain ? "" : `xmlns:own="${escape(vocabulary.namespace)}" `}elementFormDefault="qualified">${head}${bodies[index]}
</xs:schema>
`
    };
  });
}

/**
 * @param {Vocabulary} vocabulary
 * @param {Classes} classes
 * @returns {string}
 */
function createElements({ prefix, elements }, classes) {
  const own = prefix === "qx" ? "qx" : "own";
  // Elements that a certain parent lists are only possible there
  const listed = new Set(Object.values(elements).flatMap(({ content }) => (Array.isArray(content) ? content : [])));
  const reference = name => `<xs:element ref="${name}" minOccurs="0" maxOccurs="unbounded"/>`;
  return Object.entries(elements)
    .map(([name, { class: className, content }]) => {
      const attributes = ["qx:common", ...classes.hierarchy(className).map(each => `qx:${each}`)]
        .map(group => `\n      <xs:attributeGroup ref="${group}"/>`)
        .join("");
      let type = attributes;
      if (content === "text") {
        type = `<xs:simpleContent><xs:extension base="xs:string">${attributes}</xs:extension></xs:simpleContent>`;
      } else if (content !== "none") {
        const children = {
          widgets: () => reference("qx:widget"),
          options: () => reference("qx:option")
        }[content] ?? (() => content.map(each => reference(`${own}:${each}`)).join(""));
        type = `<xs:choice minOccurs="0" maxOccurs="unbounded">${children()}</xs:choice>${attributes}`;
      }
      const group = listed.has(name) ? "" : ` substitutionGroup="qx:widget"`;
      return `
  <xs:element name="${name}"${group}>
    ${describe(className)}
    <xs:complexType>${type}</xs:complexType>
  </xs:element>`;
    })
    .join("");
}

/**
 * @param {string} name
 * @param {Map<string, Attribute>} attributes
 * @returns {string}
 */
function createGroup(name, attributes) {
  const lines = [...attributes].map(([key, { type, description }]) => {
    const annotation = description ? describe(description) : "";
    return type.startsWith("<") ?
        `\n    <xs:attribute name="${key}">${annotation}${type}</xs:attribute>` :
        `\n    <xs:attribute name="${key}" type="${type}">${annotation}</xs:attribute>`;
  });
  return `\n  <xs:attributeGroup name="${name}">${lines.join("")}\n  </xs:attributeGroup>`;
}

/**
 * @param {ClassMeta|undefined} jsdoc
 * @returns {string} plain text
 */
function firstSentence(jsdoc) {
  const text = (jsdoc?.["@description"]?.[0]?.body ?? "")
    .replace(/<[^<>]*>/g, "")
    .replace(/\{@link\s([^{}]*)\}/g, "$1")
    .trim();
  const end = text.search(/\.\s|\n\n/);
  const sentence = (end < 0 ? text : text.slice(0, end)).split(/\s+/).join(" ");
  return /^(overridden)?$/i.test(sentence) ? "" : sentence;
}

/**
 * @param {string} text
 * @returns {string}
 */
function describe(text) {
  return `<xs:annotation><xs:documentation>${escape(text)}</xs:documentation></xs:annotation>`;
}

/**
 * @param {string} text
 * @returns {string}
 */
function escape(text) {
  return String(text).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

module.exports = { createSchemas, escape };
