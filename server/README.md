# Server core

The FastAPI application in `bibliograph/`:

| Module | Content |
| --- | --- |
| `app.py`, `routes.py`, `core.py` | Application, routes of the core, and the object that holds all parts |
| `runtime/` | Annotations, manifests, and starting and stopping of plugins |
| `plugin_api.py` | Everything that plugins may import |
| `library_api.py` | Models of items, folders and names, and the interfaces that plugins share for them. The core does not use it |
| `access.py` | Users, sessions, groups, projects and rights |
| `database.py`, `schema.py`, `libraries.py` | SQLite files, migrations, and one file per library |
| `events.py`, `jobs.py` | Events for plugins and clients, background jobs |
| `secret_store.py`, `settings_store.py`, `config.py` | Encrypted secrets, settings in the database, settings from the environment |
| `copying.py` | Archives of the data directory, for the commands `backup` and `restore` |
| `testing.py` | Applications for tests |

It has to run as a single process, because events are passed on in memory. See [Contributing](../docs/development/contributing.md) for commands and settings.
