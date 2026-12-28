# Bibliograph 4.0

Bibliograph is an open source web application for the collaborative collection, editing and publishing of bibliographic data.

Version 4.0 is a complete reimplementation. **It is under development, and there is no release yet.** All planned functions of version 4.0 are there: several users can edit libraries, search, import, export and cite items, find new ones in other services, link names with authority files, and make backups.

- **Client:** [qooxdoo](https://qooxdoo.org) v8, written in ES6 classes
- **Server:** Python with [FastAPI](https://fastapi.tiangolo.com)
- **Architecture:** a small core on both sides, with almost all features in plugins

## Design documents

- [Modernization spec](https://github.com/cboulanger/bibliograph/issues/336)
- [Proposal: ES6 classes and decorators for qooxdoo v8](https://github.com/cboulanger/bibliograph/issues/333)
- [Study: XML markup for qooxdoo dialogs and forms](https://github.com/cboulanger/bibliograph/issues/334)
- [Review: plugin runtime of PDF-TEI-Editor, and a new design for Bibliograph](https://github.com/cboulanger/bibliograph/issues/335)

## Installation

With Podman or Docker, see [Installing Bibliograph on a server](docs/administration/deployment.md).

## Development

The [manual](docs/user-manual/index.md) explains how to use Bibliograph. The application shows it too, with the question mark in the toolbar.

See [Contributing](docs/development/contributing.md), [Plugin development](docs/development/plugin-development.md) and [CI/CD pipeline](docs/development/ci-cd-pipeline.md). There are no releases yet.

## Structure

| Directory | Content |
| --- | --- |
| `client/` | Core of the qooxdoo application |
| `themes/` | Theme of the client |
| `server/` | Core of the FastAPI server |
| `plugins/` | One directory per feature, with its server and client code |
| `deploy/` | Templates and scripts for installing it on a server |
| `tests/` | End-to-end tests of the core, and tests of the deployment |
| `docs/` | Documentation |

## Earlier versions

Version 3 is no longer developed. Its code and history are in the branch [`legacy_v3`](https://github.com/cboulanger/bibliograph/tree/legacy_v3), and version 2 is in [`legacy_v2`](https://github.com/cboulanger/bibliograph/tree/legacy_v2). This branch starts without their history.

## Credits

Bibliograph was created by Christian Boulanger. Many people helped with the earlier versions:

- Gerrit Oldenburg (Humboldt-Universität zu Berlin) supported and maintained the software at Humboldt-Universität.
- Serge Barysiuk assisted with UI generation and designed the application logo.
- Julika Rosenstock wrote the first end user documentation. Till Rathschlag and Anna Luetkefend expanded and translated it.
- [rad-pat](https://github.com/rad-pat) contributed code.
- The [Department of Law, Humboldt-Universität zu Berlin](http://www.rewi.hu-berlin.de) provided funding.

## Licence

[MIT](LICENSE)
