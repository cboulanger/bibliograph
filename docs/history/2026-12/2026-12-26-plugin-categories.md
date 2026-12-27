# Categories and README files of plugins

The plugin manager showed 19 plugins in one alphabetical list, with one sentence about each. At Christian's request, the list has collapsible groups now, and each plugin has a README that the plugin manager links. How to use it: [Manifest](../../development/plugin-development.md#manifest) and [README](../../development/plugin-development.md#readme).

## Decisions

- **The categories are a fixed list of the core,** not free text in the manifest. So they have an order and translated labels, and a typing mistake does not create a new group.
- **A category is optional in the manifest.** Plugins of others work without one and are in the group "Other plugins". A test requires it for our own.
- **All groups are open at first.** What is closed stays closed until the page is loaded again. The program does not remember it longer.
- **The selected plugin stays selected when its group is closed,** with its details, so that nothing that somebody is entering gets lost. The arrow keys skip headers and closed groups. Headers are reached with the tab key.
- **The server shows the README as a page** (until 2026-12-27, see [Plugin manager with a switch and tabs](2026-12-27-plugin-manager-tabs.md)), instead of a link to GitHub. So it fits the installed version, works without the internet, and also exists for plugins from elsewhere. Only administrators can read it.
- **The address ends with `README.md`,** so relative links between plugins work both there and on GitHub.
- **HTML in a README is shown as text,** and the page may load nothing and run no scripts. `markdown-it-py` turns the file into HTML.
- **The READMEs are in English only.** The names and descriptions of plugins are too.
- **Plugins that are switched off are grey** (added on 2026-12-27, at Christian's request, like the search). A plugin that is switched on but cannot run is not grey: it has a "!" after its name.
- **The search field filters the list while typing,** by name and description. The client has the descriptions already. All words must occur, in any order. A search opens all groups, and afterwards they are as before. The selected plugin stays selected with its details, also if the search does not find it.
- **The grouped list belongs to `access_admin`** as long as no other plugin needs it.
