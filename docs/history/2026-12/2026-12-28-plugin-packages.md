# Python and Node packages of plugins

At Christian's request, plugins name the packages that they use, and the plugin manager shows them in the tab "System". This prepares the installation of plugins from other repositories, which comes later. How to use it: [Manifest](../../development/plugin-development.md#manifest).

## How PDF-TEI-Editor does it

- **Python:** the packages are the `dependencies` in the `pyproject.toml` of the plugin, so they are in its wheel. Before an installation they are compared with the environment. Missing ones prevent the installation, or, if the operator allows it, `uv` installs them into the directory of the plugin. Packages that are there already keep their version.
- **Node:** there is nothing for it. A plugin contains the JavaScript files that it needs.

## Decisions

- **The packages are in `plugin.toml`,** with the same notation as in `pyproject.toml` and `package.json`. A plugin of Bibliograph is a directory and not a wheel, so an installer can read everything from one file without building something.
- **The server compares the Python packages at every start of a plugin,** with the same rules as PDF-TEI-Editor. Without them, the plugin does not start, and the message names what is missing. Before, there was only the error of the first import.
- **Node packages are information.** The server never needs them, and the client contains their files. A test compares the versions with the README beside the files.
- **`pyproject.toml` still lists all packages,** because `uv sync` installs them. A test checks that both agree, and another one that the code of a plugin imports nothing that it does not name. It found that `citations` used `lxml` without saying so.
- **Packages that only add something are not named.** The connectors for language models are optional for `inference`, so they stay in `pyproject.toml` only.
- **Both lists are folded** when a plugin is selected. The header has the number of packages, and of those that are missing or have the wrong version. Plugins without packages have no list.

## For the installation later

- `sru-marc`, `zotero-replica` and `inference-kit` are not on PyPI. An installer must not look for them there, because somebody else could register the names.
- Optional parts of a package, such as `zotero-replica[s3]`, are not compared, neither here nor in PDF-TEI-Editor.
