# Contributing

## Setup

You need [uv](https://docs.astral.sh/uv/) and the Node.js version in [.nvmrc](../../.nvmrc).

```bash
npm run setup                                         # server, tools and client
npx playwright install chromium                       # browser for the end-to-end tests
```

`npm run setup` also installs the hook that checks commit messages, and builds the qooxdoo compiler, which takes about two minutes.

### Text recognition

The plugin `ocr` needs the programs `tesseract` and `ghostscript`, for example `apt install tesseract-ocr tesseract-ocr-deu ghostscript`. Without them, the plugin does not start, `test_real_recognition` is left out, and its end-to-end tests fail.

### qooxdoo

The client uses the [fork of qooxdoo](https://github.com/cboulanger/qooxdoo), whose compiler supports [ES6 classes with decorators](https://github.com/cboulanger/qooxdoo/blob/integration/docs/core/es6_classes.md). It is a Git submodule in `client/qooxdoo`, so the client is always built with the commit recorded in this repository. Run `git submodule update --init` after cloning, for this and the [libraries](#libraries-of-the-client). When that commit changes, for example after `git pull`, run:

```bash
git submodule update --init
npm --prefix client install
npm --prefix client run build:qooxdoo
```

To use another commit, check it out in `client/qooxdoo`, run the last two commands, and commit `client/qooxdoo` together with `client/package-lock.json`.

#### Branches of the fork

Each change to qooxdoo stays separate, so that it can become a pull request of its own to the original, and all of them are tested together:

| Branch | Content |
| --- | --- |
| `branch_8_0_beta` | A copy of the original's branch. Never commit or merge changes here; update it with "Sync fork" on GitHub |
| `topic/<name>` | One change, started from `branch_8_0_beta`. |
| `integration` | The original with all topics merged. Bibliograph uses commits of this branch only |

- **New change:** start a `topic/` branch from `branch_8_0_beta` and open a pull request to `integration`. Merge it with a merge commit, never squashed, and keep the topic branch.
- **Correction:** commit it to the topic branch, then merge that into `integration` again. Never merge `integration` or another topic into a topic branch.
- **News from the original:** sync `branch_8_0_beta`, then merge it into `integration`.
- **Pull request to the original:** open it from the topic branch to `branch_8_0_beta` of `qooxdoo/qooxdoo`, as a draft if it is not finished. It can be open while the topic is already in `integration`, and shows every later commit of the topic branch by itself. `integration` does not: merge the topic branch again after each correction, also when a reviewer pushed it.
- **Conflict with the original:** merge `branch_8_0_beta` into the topic branch, then the topic branch into `integration`. Do not rebase a topic branch, because `integration` already contains its commits.
- **The original merged a topic:** sync `branch_8_0_beta`, merge it into `integration`, and stop using the topic branch.
- **Tests:** a push to a `topic/` branch starts none. The pull request does, or start the workflow "Run tests" for the branch by hand.
- Never force-push `integration`, because Bibliograph is pinned to its commits.

## Development

Run these in two terminals and open <http://localhost:8000>:

```bash
npm run watch       # compiles the client on every change
npm run start:dev   # the server with automatic reload; serves the client's source target
```

Start the server after the first compilation has finished, since it looks for the client only at startup. After that, reload the page to get what was compiled since; the browser asks for changes of every file.

### Users and libraries

Administrators create users, projects and libraries in the menu "Admin" of the application. The first administrator needs a command, and there are commands for the rest too:

```bash
cd server
uv run python -m bibliograph add-user ann --admin       # asks for a password
uv run python -m bibliograph add-project Test
uv run python -m bibliograph add-member Test ann --role manager
uv run python -m bibliograph add-library Test books --name Books
```

The data is in `data/`. These environment variables change the defaults:

| Variable | Meaning |
| --- | --- |
| `BIBLIOGRAPH_DATA_DIR` | Directory of the databases, on a local disk |
| `BIBLIOGRAPH_CLIENT_DIR` | Compiled client |
| `BIBLIOGRAPH_PLUGIN_DIRS` | Directories with plugins, separated like `PATH` |
| `BIBLIOGRAPH_ENABLED_PLUGINS` | IDs of plugins that are on although their manifest leaves them off, for example `sample` |
| `BIBLIOGRAPH_ADMIN_PASSWORD` | Creates the user `admin` if there are no users |
| `BIBLIOGRAPH_SECRETS_KEY` | Key that encrypts stored secrets. Without it, a key file is used |
| `BIBLIOGRAPH_SECRETS_KEY_FILE` | Place of the key file, which is created if it does not exist. By default, it is in the data directory |
| `BIBLIOGRAPH_SECURE_COOKIES` | Set it to `1` behind HTTPS |

### Client

The client is a standard qooxdoo project, except that `client/compile.js` adds the clients of all [plugins](plugin-development.md). In `client/`, all commands of the qooxdoo compiler work as documented, for example `npx qx pkg list`. `qx compile` and `qx test` need `--force`, because `qxl.logpane`, a dependency of the test runner, does not yet declare support for qooxdoo 8. The npm scripts set it.

### Library packages

Code that more than one plugin may use always goes into a library package, not into one of the plugins. `libraries/` contains Python packages that are developed here but do not depend on Bibliograph. `uv sync` installs them from there:

- [library-archive](../../libraries/library-archive/README.md): one file with a whole library, which Zotero can import too.
- [zotero-replica](../../libraries/zotero-replica/README.md): a local copy of a Zotero library with synchronization.
- [zotero-storage](../../libraries/zotero-storage/README.md): files of attachments in the formats of Zotero, in a directory, on a WebDAV server or in S3. `zotero-replica` uses it too. `zotero_storage.testing` starts servers for tests.
- [reference-matching](../../libraries/reference-matching/README.md): recognizes the same publication by identifier, or by title, year and first author, and finds duplicates.
- [sru-marc](../../libraries/sru-marc/README.md): searches in library catalogues and authority files with SRU, and reads records in MARC 21 and UNIMARC. `sru_marc.testing` builds answers for tests.
- [tei-references](../../libraries/tei-references/README.md): reads references from TEI, as GROBID returns them.

A new package needs a `README.md`, tests in `tests/`, a path in `[tool.uv.sources]` and in `mypy_path` of [pyproject.toml](../../pyproject.toml), and an entry in this list. It takes and returns plain data, and gets functions from the application for requests and settings.

Two kinds of shared code belong elsewhere:

- What [PDF-TEI-Editor](https://github.com/mpilhlt/pdf-tei-editor) can use too goes into a package in [pte-plugins](https://github.com/mpilhlt/pte-plugins), like `inference-kit` and `ocr-kit`.
- What works on types of the plugin API, such as `adapt`, goes into the plugin API.

`zotero_replica.testing.FakeZotero` is a server that behaves like Zotero's web API, for tests of the library and of the plugin.

#### Libraries of the client

Two qooxdoo libraries that do not depend on Bibliograph have repositories of their own and are Git submodules:

| Directory | Repository | Content |
| --- | --- | --- |
| `client/libraries/qxl.markup` | [qxl.markup](https://github.com/cboulanger/qxl.markup) | Dialogs and forms from XML files. The compiler generates a class from each of these files, in a directory `markup` that Git ignores |
| `themes/bootlace` | [qxl.theme-bootlace](https://github.com/cboulanger/qxl.theme-bootlace) | The theme |

`client/libraries/qxl.md-editor` is a library for qooxdoo too, but a normal directory, because it has no repository of its own yet. It is an editor for Markdown and knows nothing about Bibliograph, see its [README](../../client/libraries/qxl.md-editor/README.md).

Change the submodules in their repository, or in the submodule on a branch of its own. After the change is merged there, commit the new state of the submodule here. After `git pull`, `git submodule update --init` checks out the recorded commits.

## Checks

| Command | What it does |
| --- | --- |
| `npm run lint` | ruff and mypy for the server, `qx lint` for the client and those of the plugins |
| `npm run test:server` | pytest, in `server/` and `plugins/` |
| `npm run test:client` | `qx test`: qooxdoo unit tests in the namespace `bibliograph.test`, run by [qxl.testtapper](https://github.com/qooxdoo/qxl.testtapper) in Chromium. |
| `npm run build` | The build target of the client. The end-to-end tests need it |
| `npm run test:e2e` | Playwright tests against the server with the compiled client |
| `npm test` | All tests; run `npm run build` first |

`uv run ruff check --fix` and `uv run ruff format` fix most findings.

## Branches

| Branch | Content |
| --- | --- |
| `devel` | Development. All changes land here first |
| `main` | What servers get. Only `devel` is merged into it |
| `beta` | Previews of the next version, once there are any, see [Releases](ci-cd-pipeline.md#releases) |

### Changes

Start a branch from `devel`, and open a pull request to `devel`. `main` is the default branch on GitHub, so name the target:

```bash
git fetch origin && git switch -c feat/my-change origin/devel
gh pr create --base devel
```

Merge it when all checks have passed, squashed or with a merge commit. No server is updated by this.

### From `devel` to `main`

Each merge into `main` publishes a new [container image](ci-cd-pipeline.md#container-image), and once [releases](ci-cd-pipeline.md#releases) are on, a new version. So collect changes on `devel`, and merge when they are worth an update:

```bash
gh pr create --base main --head devel --title "chore: merge devel into main"
```

- The checks `test`, `Conventional Commits` and `Only devel into main` have to pass. For this pull request, `test` also includes the container image.
- Merge with a **merge commit**, never squashed. Otherwise semantic-release does not see the single commits, and the next pull request has conflicts.
- Keep the branch `devel`.
- Urgent corrections take the same way.
- `Fixes #123` closes an issue when the commit reaches `main`.

## Commit messages

Commit messages and pull request titles follow [Conventional Commits](https://www.conventionalcommits.org):

```text
<type>[(scope)][!]: <description>

[body]

[footer]
```

Types are `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore` and `revert`. Once releases are on, they decide the next version:

| Commit | Version |
| --- | --- |
| `fix:`, `perf:` | patch |
| `feat:` | minor |
| `!` after the type, or a footer `BREAKING CHANGE:` | major |
| all others | no release |

- Use the present tense: "add search", not "added search".
- Explain in the body why the change was made. The diff shows what changed.
- Refer to issues in the footer, for example `Fixes #142`.
- When you squash a pull request, its title becomes the commit message.
