# Client core

The qooxdoo v8 application, a standard qooxdoo project. Classes in `source/class/bibliograph/`:

| Class | Content |
| --- | --- |
| `Application`, `CorePlugin`, `ui/` | Login, window, dialogs, and the state and actions of the core |
| `api`, `annotation`, `declare`, `Plugin`, `Context` | Everything that plugins may use |
| `runtime/` | State store, and starting and stopping of plugins. Does not depend on the interface |
| `io/` | Calls of the server by operation ID, and its events |

[libraries/qxl.markup](libraries/qxl.markup/README.md) builds dialogs and forms from XML files. It does not depend on Bibliograph.

The look comes from the library [bootlace](../themes/bootlace/README.md).

`compile.js` adds the clients of all plugins. See [Contributing](../docs/development/contributing.md) and [Plugin development](../docs/development/plugin-development.md).
