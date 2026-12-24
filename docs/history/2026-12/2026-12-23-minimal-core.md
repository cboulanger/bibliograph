# Minimal core

Phase 2 of the [modernization spec](https://github.com/cboulanger/bibliograph/issues/336). The runtime follows the [review of PDF-TEI-Editor's plugin system](https://github.com/cboulanger/bibliograph/issues/335). How to use it: [Plugin development](../../development/plugin-development.md).

## What was built

- **Server:** plugin runtime with annotations, login and sessions, projects and groups, one SQLite file per library, events for the client, jobs, encrypted secrets.
- **Client:** login form, window with four extension points, state store, plugin runtime, loader for extensions, server calls by operation ID, dialogs.
- **Sample:** a plugin with an extension. Both can be switched off while users are logged in, and deleted.

## Decisions

- **Access is decided in one place.** `Access.require()` answers whether a user may use a library. Routes about a library cannot be declared without a permission for it.
- **Observers cannot change the state.** The spec left this open. It is one check in `Store.set`, so it can be relaxed.
- **Plugins run only after login.** Therefore they never have to deal with a missing user.
- **Jobs** use [fastapi-jobqueue](https://github.com/cboulanger/fastapi-jobqueue), as PDF-TEI-Editor does.
- **Sessions** are cookies with `HttpOnly` and `SameSite=Strict`. In addition, the server refuses changing requests from other sites.
- **One server process.** Events and the switching of plugins happen in memory, so several worker processes would not see each other's.
- **`client/compile.js`** collects the libraries of the plugins. It is the only addition to the normal compiler setup.

## Differences from the spec

| Spec | Now | Reason |
| --- | --- | --- |
| Methods on declared objects, such as `action.call()` | `context.call(action)` | The runtime knows who calls, and can check dependencies |
| One state object | One bindable object for each key | Plugins bring their own keys |
| Extensions have a method `start` | They have a constructor and annotations | Same model as compiled plugins |
| Object IDs start with `app/` | `application/` | qooxdoo sets this name |
| Any plugin ID | Lower-case letters, digits and `_` | It is also a Python module and a qooxdoo namespace |

## Not included

- A user interface for users, projects and libraries comes with the plugin `access_admin`. Until then there are commands, see [Contributing](../../development/contributing.md#users-and-libraries).
- The first library that a user can reach is opened. Choosing another one needs a plugin that calls `openLibrary`.
- The file `authorities.db` follows with the plugins that need it.
