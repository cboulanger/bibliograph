/* global qx, module, require */
const path = require("path");
const { findLibraries, generate } = require("./tool/generate");
const { check } = require("./tool/check");

/**
 * Hooks into `qx compile`, and into the commands based on it, such as `qx test`:
 *
 * - Before compiling, every XML file with markup becomes a class. With `--watch`, this is repeated when such a file changes.
 * - Afterwards, when the compiler knows all classes, the schemas are generated and the files are checked. If there are
 *   mistakes, the command fails.
 */
qx.Class.define("qxl.markup.compile.LibraryApi", {
  extend: qx.tool.compiler.cli.api.LibraryApi,

  members: {
    /** @override */
    async load() {
      // This file is not compiled, so `super` is not available
      await this.base(arguments);
      // The compiler calls this method when it knows the command
      const command = this.getCompilerApi().getCommand();
      if (command instanceof qx.tool.compiler.cli.commands.Compile) {
        this.__attach(command);
      }
      return this.getConfiguration();
    },

    /**
     * @param command {qx.tool.compiler.cli.commands.Compile}
     */
    __attach(command) {
      const xmldom = this.require("@xmldom/xmldom");
      const xmllint = this.require("xmllint-wasm");
      const libraries = findLibraries(this.getCompilerApi().getConfiguration().libraries);
      const Console = qx.tool.compiler.Console;
      const run = () => {
        const result = generate(libraries, xmldom);
        result.problems.forEach(problem => Console.error(problem));
        return result;
      };
      let result = run();

      command.addListener("making", event => {
        const compiler = event.getData().getAnalyzer().getCompiler();
        if (compiler.getWatch() && !this.__watchers) {
          this.__watch(libraries, () => {
            result = run();
          });
        }
      });

      command.addListener("made", async event => {
        const maker = event.getData();
        const compiler = maker.getAnalyzer().getCompiler();
        const problems = await check({
          libraries,
          files: result.files,
          getMeta: name => compiler.getMetaDb().getMetaData(name),
          directory: path.resolve(compiler.getMetaDir(), "..", "markup"),
          xmllint
        });
        problems.forEach(problem => Console.error(problem));
        if (problems.length || result.problems.length) {
          maker.setSuccess(false);
        }
      });
    },

    /**
     * Calls a function when an XML file has changed
     *
     * @param libraries {Array<Map>}
     * @param callback {Function}
     */
    __watch(libraries, callback) {
      let timer = null;
      this.__watchers = libraries.map(({ classDirectory }) =>
        require("fs").watch(classDirectory, { recursive: true }, (_, filename) => {
          if (filename?.endsWith(".xml")) {
            clearTimeout(timer);
            timer = setTimeout(callback, 100);
          }
        })
      );
    }
  }
});

module.exports = { LibraryApi: qxl.markup.compile.LibraryApi };
