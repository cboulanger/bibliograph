/**
 * What the plugin offers to extensions and to plugins that require it.
 *
 * **Object IDs** that others may use: `application/toolbar/references-import/import_export`; `application/toolbar/import_export`,
 * the button "Export", with `import_export-<format>`, and `import_export-all` with `<format>`;
 * `application/workspace/references/list/toolbar/menu/import_export` with `<format>-selection` and `<format>-shown`; and
 * `application/workspace/references/list/toolbar/status/import_export`, which shows the progress.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * - `formats`: formats for import and export, as `{id, label, extensions, can_read, plugin}`. Those without `can_read` are only for export
   * - `progress`: text about the import that is under way, or an empty string
   */
  static state = bibliograph.declare.state("import_export", {
    formats: { check: "Array", init: Object.freeze([]) },
    progress: { check: "String", init: "" }
  });

  /**
   * `exportMenu`: entries of the menu "Export" in the toolbar, as in `points.importMenu` of `references`, with the `section`
   * `selected` for the selected items or `all` for all in the table. File formats need none: the server knows them
   */
  static points = bibliograph.declare.points("import_export", ["exportMenu"]);

  /**
   * - `import({name, text, format, folder, new_folder})`: adds the items of a file to the open library. Only `name` and
   *   `text` are needed. Returns `{library, imported, folder, problems, more_problems}` when all are stored
   * - `export({format, items, query})`: returns `{name, media_type, text, total}`. Without `items`, all that fit the `query`
   */
  static actions = bibliograph.declare.actions("import_export", { import: {}, export: {} });
}
