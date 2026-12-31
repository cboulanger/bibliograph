# CLAUDE.md

Guidance for code assistants working in this repository. Bibliograph 4 is a new application: a small core on both sides, with almost everything else in plugins. The [modernization spec](https://github.com/cboulanger/bibliograph/issues/336) describes the target.

## General rules

- Be concise. Leave out motivational or congratulatory language.
- If you think there might be a problem with the user's idea, push back and suggest alternatives.
- Version 3 (branch `legacy_v3`) is a reference for features only. Take no code from it, and add nothing for compatibility with it.
- The core gets no feature that a plugin could provide. If a feature needs something new from the core, add an extension point.
- **Specs and history documents** go in monthly folders, `docs/history/YYYY-MM/YYYY-MM-DD-<topic>.md`. Do not commit implementation plans.

## Documentation

- [Contributing](docs/development/contributing.md): setup, commands, branches, commit messages
- [Plugin development](docs/development/plugin-development.md): manifest, annotations, state, extensions, object IDs, rules. Read it before you write or change a plugin or the runtime
- [Manual](docs/user-manual/index.md): the pages for users, which the plugin `manual` shows
- [History](docs/history/README.md): what was built in each phase, and why. Read the decisions before you change a design, and add yours
- [Deployment](docs/administration/deployment.md): installation on a server with Podman or Docker, for administrators. Read it before you change `Dockerfile` or `deploy/`
- [CI/CD pipeline](docs/development/ci-cd-pipeline.md): workflows, and how to switch on releases. Read it before you change a workflow

If the documentation does not match the code, or you learn something that is missing there, update it.

## Directories

- `client/`: the qooxdoo application, a standard qooxdoo project with its own `package.json`, `Manifest.json` and `compile.json`
- `client/qooxdoo/`: Git submodule with the [fork of qooxdoo](https://github.com/cboulanger/qooxdoo), pinned to a commit. Change it only in the fork, with one `topic/` branch for each change, see [Branches of the fork](docs/development/contributing.md#branches-of-the-fork)
- `client/libraries/qxl.markup/`: Git submodule with [qxl.markup](https://github.com/cboulanger/qxl.markup), which builds dialogs and forms from XML files. It knows nothing about Bibliograph, see its [README](client/libraries/qxl.markup/README.md)
- `client/libraries/qxl.md-editor/`: a qooxdoo library with an editor for Markdown. It knows nothing about Bibliograph, see its [README](client/libraries/qxl.md-editor/README.md)
- `libraries/library-archive/`: a Python package of its own that reads and writes one file with a whole library. It knows nothing about Bibliograph, see its [README](libraries/library-archive/README.md)
- `libraries/reference-matching/`: a Python package of its own that recognizes the same publication in different references, see its [README](libraries/reference-matching/README.md)
- `libraries/sru-marc/`: a Python package of its own for searches with SRU and records in MARC 21, used by plugins that connect library catalogues and authority files, see its [README](libraries/sru-marc/README.md)
- `libraries/tei-references/`: a Python package of its own that reads references from TEI, see its [README](libraries/tei-references/README.md)
- `libraries/zotero-replica/`: a Python package of its own that keeps a synchronized copy of a Zotero library. It knows nothing about Bibliograph, see its [README](libraries/zotero-replica/README.md)
- `libraries/zotero-storage/`: a Python package of its own that keeps the files of attachments in the formats of Zotero, see its [README](libraries/zotero-storage/README.md)
- `server/`: the FastAPI application (`server/bibliograph`) and its tests (`server/tests`)
- `themes/bootlace/`: Git submodule with [qxl.theme-bootlace](https://github.com/cboulanger/qxl.theme-bootlace), the theme in a light and a dark version, see its [README](themes/bootlace/README.md)
- `plugins/<id>/`: one directory per feature, with `server/`, `client/` and `extensions/`
- `deploy/`: templates and scripts for installing Bibliograph on a server, tested by `tests/deploy/test.sh`. They have to work with Podman, the primary engine, and with Docker
- `scripts/migration/`: scripts that administrators run once, such as the import of a database of Bibliograph 3, see [Import from Bibliograph 3](docs/history/2026-12/2026-12-29-import-bibliograph3.md). It is the only place that knows the data of version 3
- `tests/e2e/`: end-to-end tests of the core
- `tests/plugins/`: plugins that exist only for tests, such as `simulated_remote`, a system like Zotero in memory

## Rules

- Run Python with `uv run python` and JavaScript with `node`. Run the qooxdoo compiler through the npm scripts in `client/package.json`.
- **Use the normal qooxdoo compiler setup.** Configure the client in `compile.json` and `Manifest.json`, and add qooxdoo libraries with `npx qx pkg install` in `client/` (commit `qx-lock.json`). Write no build scripts of your own. The exceptions are `client/compile.js`, which adds the clients of the plugins, and `compile.js` in `qxl.markup`, which turns XML files into classes and checks them.
- **Never make up APIs.** Read the class or module before you use a method. qooxdoo 8 differs from version 7; its source is in `client/qooxdoo/source/class`.
- **Isolation:** the core refers to no plugin, and plugins use only the plugin API and their dependencies. `server/tests/test_isolation.py` checks it.
- **Shared code:** always put code that more than one plugin may use into a library package in `libraries/`, and never copy it or import it from another plugin. A package knows nothing about Bibliograph, and has its own README and tests. For the exceptions, see [Library packages](docs/development/contributing.md#library-packages).
- **Packages:** a plugin names the Python and npm packages that it uses in `[packages]` of its `plugin.toml`, and Python packages also in `pyproject.toml`, see [Manifest](docs/development/plugin-development.md#manifest). `server/tests/test_packages.py` checks it.
- **Content of libraries:** read and write items and folders only through `LibraryStore`, state versions, and handle conflicts, see [Content of libraries](docs/development/plugin-development.md#content-of-libraries). Test with the kinds `local` and `remote`.
- **Settings:** describe them on the server, with `PluginSettings` for the installation and `LibrarySettings` for single libraries. The client shows a form, also for lists of entries, so write none, see [Server](docs/development/plugin-development.md#server). Keys and passwords go only into the secret store.
- **Language models:** use them only through `Inference` of the plugin API, in a job, and never store an answer that the user has not seen. Providers are packages shared with PDF-TEI-Editor, see [Server](docs/development/plugin-development.md#server).
- **Zotero:** never test with a real library of a user. Use `FakeZotero` from `zotero_replica.testing`; if Zotero behaves differently, correct it there first.
- **Table, editor and folders:** other plugins use them only through the state, actions and drag types in the class `api` of `references` and `folders`, see [Working with table, editor and folders](docs/development/plugin-development.md#working-with-table-editor-and-folders).
- **Notes and attachments:** what shows or edits them is a contribution to `points.viewers` of `references`, see [Notes and attachments](docs/development/plugin-development.md#notes-and-attachments). Show HTML of notes only cleaned and without scripts.
- **Dialogs and forms:** write new ones that are built by hand as XML files, see [Dialogs and forms](docs/development/plugin-development.md#dialogs-and-forms). Tables, trees and whatever depends on data stay in JavaScript.
- **ES6 classes:** write client classes as ES6 classes with the decorators of `qx.define`, see `client/qooxdoo/docs/core/es6_classes.md`. Give no `name`: the class has the name of its file, and the full name follows from the path. Mixins, interfaces and themes use `qx.Mixin.define` etc. `qxl.markup` uses `qx.Class.define`, so that it works with the official qooxdoo too.
- **Interface as a tree of qooxdoo objects:** write a class for each pane or window, and create its parts with `@qx.define.Object()`, so that the object IDs follow the hierarchy that the user sees, see [Object IDs](docs/development/plugin-development.md#object-ids). Where a function belongs: [Where things belong](docs/development/plugin-development.md#where-things-belong).
- **Colors and icons:** use the names of the theme, never a value such as `red` or `#eee`, which is wrong in the light or the dark version. See [Look](docs/development/plugin-development.md#look).
- **Object IDs:** interface parts that others may use have a qooxdoo object ID. Tests find widgets by ID, through `qx.core.Id.getQxObject("application/…")` or the attribute `data-qx-object-id`, never by text or CSS class.
- **No object rest in client classes:** `const { a, ...rest } = b` compiles to a global variable, and two such files break each other.
- **JSDoc:** every function has a JSDoc header with specific types, not `Object`.
- **Manual:** if a change alters what users or administrators see, update the `README.md` of the plugin, or its directory `docs`, and the pages in `docs/user-manual` and `docs/administration` that mention it, see [Manual](docs/development/plugin-development.md#manual).
- **Python types:** mypy runs in strict mode. Do not use `Any` when the type is known, or `dict` and `tuple` without parameters.
- **Python strings:** write long strings as one literal, not as adjacent literals.
- **Untrusted input:** never compile input from requests or files into a regular expression, and never search such data with a pattern that can match the same characters in several ways, such as `\s+[^>]*`.
- **Tests:** add or update tests with every change, and run those for the changed part before you push. After pushing, follow the checks of the pull request until they finish.
- **Temporary debug output** contains `DEBUG`, so that it can be found and removed.
- **Markdown:** table cells have spaces around their content, and code blocks name their language.
- **Secrets:** never read or print `.env` files or other credentials. Load them into the environment of a command instead.

## Commits and releases

- Commit messages and pull request titles follow [Conventional Commits](docs/development/contributing.md#commit-messages). A hook and CI check this.
- **Branches:** start from `origin/devel`, not from the default branch `main`, and open the pull request to `devel`, always with an explicit base. Never push or merge anything else into `main`: only `devel` goes there, through a pull request that is merged as a merge commit after all tests pass. Each merge into `main` publishes a new image for servers, so do it only when the user asks for it, never as part of a feature. See [Branches](docs/development/contributing.md#branches).
- Close issues through the commit message (`Fixes #123`), not by hand. GitHub closes them when the commit reaches `main`.
- **Releases are switched off.** When they are on, semantic-release sets the version. Never edit the `version` in `package.json` or `CHANGELOG.md`, and never create `v*` tags, except for the baseline tag described in the pipeline document.
