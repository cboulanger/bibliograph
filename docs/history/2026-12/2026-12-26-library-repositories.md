# Bootlace and qxl.markup as repositories of their own

The theme and the markup library are published as [qxl.theme-bootlace](https://github.com/cboulanger/qxl.theme-bootlace) and [qxl.markup](https://github.com/cboulanger/qxl.markup), each with a GitHub page: the widget browser of qooxdoo with Bootlace, and a description of the markup with its demo.

## Decisions

- **The new repositories are the only source.** Bibliograph includes them as submodules at their former paths. Mirrors were rejected, because two places would accept changes, and `qx pkg`, because every change would need a release first.
- **The history was split** out of this repository with `git subtree split`.
- **Both build with the official `@qooxdoo/framework` beta**, not with the fork, so that they work for others. `ColorScheme` is therefore defined with `qx.Class.define`: the official compiler has no decorators.
- **The fix for the row height of tables is a patch in the theme** that an application switches on, `qxl.bootlace.patch.Table`. Loading it always would add the table classes to every application. Bibliograph does not need it.
- **The widget browser is not copied or forked.** The build fetches a fixed commit and replaces one call, `setShow`, which qooxdoo 8 no longer has.
- **Bootlace got appearances for `TreeVirtual`**, without which the widget browser's tree page fails. The virtual lists and trees still have none.
