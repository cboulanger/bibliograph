/**
 * Questions about the types and fields of a library, as the server describes them in `info.schema`.
 *
 * @typedef {object} SchemaData
 * @property {Record<string, {fields: string[], creators: string[]}>} types
 * @property {Record<string, {kind: "text"|"long"|"date"|"url", names: string|null, base: string|null}>} fields
 * @property {Record<string, Record<"types"|"fields"|"creators", Record<string, string>>>} labels by language
 */
@qx.decorator.Class({ name: "bibliograph.plugins.references.Schema", type: "static" })
class Schema {
  /**
   * The name of a type, field or role in the language of the user
   *
   * @param {SchemaData} schema
   * @param {"types"|"fields"|"creators"} kind
   * @param {string} name
   * @returns {string}
   */
  static label(schema, kind, name) {
    const language = qx.locale.Manager.getInstance().getLanguage();
    return schema.labels[language]?.[kind][name] ?? schema.labels.en[kind][name] ?? name;
  }

  /**
   * Types with their labels, sorted by label
   *
   * @param {SchemaData} schema
   * @returns {Array<{type: string, label: string}>}
   */
  static types(schema) {
    return Object.keys(schema.types)
      .map(type => ({ type, label: Schema.label(schema, "types", type) }))
      .sort((a, b) => a.label.localeCompare(b.label));
  }

  /**
   * An item in one line, for example "Smith, Jane/Doe, John (1990): Title". Linked persons have the name of their entry
   *
   * @param {SchemaData} schema
   * @param {{type: string, fields: Record<string, string>, creators: Array<{role: string, family: string, given: string, name?: string}>}} item
   * @returns {string}
   */
  static describe(schema, item) {
    const value = base => {
      const name = Object.keys(item.fields).find(field => field === base || schema.fields[field]?.base === base);
      return name ? item.fields[name] : "";
    };
    // Editors only if there are no authors, and so on
    const [first] = item.creators;
    const persons = item.creators
      .filter(({ role }) => role === first.role)
      .map(({ family, given, name }) => name || [family, given].filter(Boolean).join(", "))
      .filter(Boolean)
      .join("/");
    const [year] = value("date").match(/[0-9]{4}/) ?? [];
    const start = [persons, year && `(${year})`].filter(Boolean).join(" ");
    return [start, value("title")].filter(Boolean).join(": ");
  }

  /**
   * Whether a field needs the whole width of the form
   *
   * @param {SchemaData} schema
   * @param {string} name
   * @returns {boolean}
   */
  static isWide(schema, name) {
    const { kind, names, base } = schema.fields[name] ?? {};
    return kind === "url" || ["title", "publicationTitle"].includes(base ?? name) || Boolean(names && names !== "place");
  }

  /**
   * What has to change so that an item gets another type. Fields with the same general meaning keep their values.
   *
   * @param {SchemaData} schema
   * @param {{type: string, fields: Record<string, string>, pids: Record<string, string[]>, creators: Array<{role: string}>}} item
   * @param {string} type
   * @returns {{item: Record<string, unknown>, lost: string[]}} the new content, and the fields that the type does not have
   */
  static convert(schema, item, type) {
    const { fields: allowed, creators: roles } = schema.types[type];
    const general = name => schema.fields[name]?.base ?? name;
    const fields = {};
    const pids = {};
    const lost = [];
    // Those with the same name first, because they fit best
    const names = Object.keys(item.fields).sort((a, b) => Number(allowed.includes(b)) - Number(allowed.includes(a)));
    for (const name of names) {
      const target = allowed.includes(name) ? name : allowed.find(other => general(other) === general(name));
      if (!target || target in fields) {
        lost.push(name);
        continue;
      }
      fields[target] = item.fields[name];
      if (item.pids[name]?.length && schema.fields[target].names) {
        pids[target] = item.pids[name];
      }
    }
    if (!roles.length && item.creators.length) {
      lost.push("creators");
    }
    const creators = roles.length ?
      item.creators.map(creator => ({ ...creator, role: roles.includes(creator.role) ? creator.role : roles[0] })) :
      [];
    return { item: { ...item, type, fields, pids, creators }, lost };
  }
}
