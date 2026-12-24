# Connections

Phase 5 of the [modernization spec](https://github.com/cboulanger/bibliograph/issues/336). How to use it: [Plugin development](../../development/plugin-development.md).

## Groundwork

- **`context.web()`** sends all requests to other services. Four plugins need the same limits, repetitions and error messages, and plugins cannot import each other.
- **`PluginSettings`** describes the settings of a plugin for the whole installation on the server, and `access_admin` shows a form for them. So plugins that have only a server side can be configured, and none of them needs a form of its own.
- **The window "Administration" has a page "Plugins":** switching on and off, errors, settings, and the keys for the whole installation. Every user finds their own keys under "Settings".
- **The client never receives a stored key.** It only shows whether there is one.
- **`context.directory`** is a place for files of a plugin. The spec names `authorities.db` as the third file of the core. It is a file of the plugin `authorities` now, because the core gets nothing that only one plugin needs.
- **Plugins may call routes of the core** with `context.request("core.…")`. The rights are checked on the server as before.
