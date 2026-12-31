# Sample

An example for developers: short notes for each library, with a page of its own and a number in the status bar. The plugin is switched off by default, and its directory can be deleted.

It uses every part of the plugin system once, and the tests try them with it. Read it together with [Plugin development](https://github.com/cboulanger/bibliograph/blob/main/docs/development/plugin-development.md):

| File | Shows |
| --- | --- |
| `plugin.toml` | The manifest |
| `server/__init__.py` | Routes, events, a job, tables, settings and a key |
| `client/` | State, actions, contributions to the interface, and a dialog from an XML file |
| `extensions/counter.js` | Client code that is not compiled |
| `extensions/tour.js` | A chapter of the guided tour, loaded only while the plugin `demo` runs |
| `tests/` | Tests of the server, and end to end |
