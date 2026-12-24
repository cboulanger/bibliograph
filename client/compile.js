/* global qx, module, require */
const fs = require("fs");
const path = require("path");

const PLUGINS = path.join(__dirname, "..", "plugins");

/** Libraries that belong to this repository but not to Bibliograph */
const LIBRARIES = [path.join("libraries", "qxl.markup")];

/**
 * Adds the client libraries of all plugins to `compile.json`: every directory `plugins/<id>/client` with a `Manifest.json`.
 * Therefore a plugin can be added or deleted without changing anything else.
 */
qx.Class.define("bibliograph.compile.CompilerApi", {
  extend: qx.tool.compiler.cli.api.CompilerApi,

  members: {
    /** @override */
    async load() {
      // This file is not compiled, so `super` is not available
      await this.base(arguments);
      const config = this.getConfiguration();
      const ids = (fs.existsSync(PLUGINS) ? fs.readdirSync(PLUGINS) : [])
        .filter(id => fs.existsSync(path.join(PLUGINS, id, "client", "Manifest.json")))
        .sort();

      config.libraries = [".", ...LIBRARIES, ...ids.map(id => path.relative(process.cwd(), path.join(PLUGINS, id, "client")))];
      const [application, tests] = config.applications;
      // Nothing refers to the classes of a plugin, so they have to be included by name
      ids.forEach(id => {
        application.include.push(`bibliograph.plugins.${id}.*`);
        application.exclude.push(`bibliograph.plugins.${id}.test.*`);
        tests.include.push(`bibliograph.plugins.${id}.*`);
      });
      return config;
    }
  }
});

module.exports = { CompilerApi: bibliograph.compile.CompilerApi };
