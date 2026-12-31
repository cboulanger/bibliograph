# Bibliograph

[![Tests](https://github.com/cboulanger/bibliograph/actions/workflows/pr-tests.yml/badge.svg?branch=main)](https://github.com/cboulanger/bibliograph/actions/workflows/pr-tests.yml?query=branch%3Amain)
[![Container image](https://github.com/cboulanger/bibliograph/actions/workflows/container.yml/badge.svg?branch=main)](https://github.com/cboulanger/bibliograph/actions/workflows/container.yml?query=branch%3Amain)

Bibliograph is an open source web application in which groups collect, edit, cite and publish bibliographic data together. Several users can work on the same libraries, take over items from library catalogues, databases, files and Zotero, link names with authority files, and record how publications are related.

**What it offers, with pictures: [cboulanger.github.io/bibliograph](https://cboulanger.github.io/bibliograph/).** The [manual](docs/user-manual/index.md) explains how to use it, and is part of the application too.

![The main window: projects, libraries and folders on the left, the list of items on the right, and the editor for the selected item below it](docs/user-manual/images/window.png)

Bibliograph is under development, and there is no release yet. Do not trust it with your only copy of your data.

## Quick Start

To try Bibliograph on your own computer, you need [Podman](https://podman.io) or [Docker](https://www.docker.com). With Docker, write `docker` instead of `podman`:

```bash
podman run -d --name bibliograph -p 127.0.0.1:8000:8000 \
  -v bibliograph-data:/data -v bibliograph-keys:/keys \
  ghcr.io/cboulanger/bibliograph:edge
podman exec -it bibliograph python -m bibliograph add-user ann --admin
```

The second command creates an administrator, and asks for a password with at least 8 characters. If it fails, the server is still starting: try again after some seconds. Then open <http://localhost:8000>, log in as `ann`, and create a project and a library in the menu "Admin".

- **Stop and start:** `podman stop bibliograph` and `podman start bibliograph`. The data stay.
- **Remove it with all data:** `podman rm -f bibliograph && podman volume rm bibliograph-data bibliograph-keys`

For a server, with HTTPS, updates and backups, see [Installing Bibliograph on a server](docs/administration/deployment.md).

## Architecture

A small core on both sides, with almost all features in [plugins](plugins/README.md):

- **Client:** [qooxdoo](https://qooxdoo.org) v8, written in ES6 classes
- **Server:** Python with [FastAPI](https://fastapi.tiangolo.com)

| Directory | Content |
| --- | --- |
| `client/` | Core of the qooxdoo application |
| `server/` | Core of the FastAPI server |
| `plugins/` | One directory per feature, with its server and client code |
| `libraries/` | Python packages that plugins share, and that do not depend on Bibliograph |
| `themes/` | Theme of the client |
| `deploy/` | Templates and scripts for installing it on a server |
| `scripts/` | Scripts that administrators run once, such as the import from version 3 |
| `tests/` | End-to-end tests of the core, and tests of the deployment |
| `docs/` | Documentation |

## Development

- [Contributing](docs/development/contributing.md): setup, commands, branches, commit messages
- [Plugin development](docs/development/plugin-development.md)
- [CI/CD pipeline](docs/development/ci-cd-pipeline.md)

Report mistakes and suggest functions in the [issues](https://github.com/cboulanger/bibliograph/issues).

## History

Version 4 is a complete reimplementation of Bibliograph. The [history](docs/history/README.md) has the design documents, the decisions behind each change, the code of versions 2 and 3, and the credits.

## Licence

[MIT](LICENSE)
