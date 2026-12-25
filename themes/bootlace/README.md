# Bootlace

A theme for qooxdoo 8 in the style of [Shoelace](https://shoelace.style) and [Bootstrap](https://getbootstrap.com), in a light and a dark version. It is a qooxdoo library of its own and knows nothing about Bibliograph.

## Use

Add the directory to `libraries` in `compile.json` and set the theme:

```json
{ "libraries": [".", "../themes/bootlace"], "applications": [{ "theme": "qxl.bootlace.Light" }] }
```

To offer both versions, start this in `main()`, before the first widget. It follows the setting of the operating system until something else is chosen:

```js
qxl.bootlace.ColorScheme.getInstance().setChoice("system"); // or "light", "dark"
```

## Parts

| Class in `qxl.bootlace` | Content |
| --- | --- |
| `Light`, `Dark` | The two versions. They differ only in their colors |
| `ColorScheme` | Switches between them |
| `theme.ColorLight`, `theme.ColorDark` | The colors, with the same names |
| `theme.Appearance`, `theme.Decoration`, `theme.Font` | Shared by both |
| `theme.Icon` | [Bootstrap Icons](https://icons.getbootstrap.com) in place of Tango |

## Rules for widgets

- **Colors** are always names, such as `text-muted`, `border`, `background-pane`, `link` or `invalid`. A value like `red` or `#eee` is wrong in one of the versions.
- **The main button** of a form has the appearance `primary-button`.
- **A heading in a menu** is a label with the appearance `menu-heading`.
- **Icons** can be used by name, `@BootstrapIcons/trash/16`, and take the color of the text. The usual names of Tango work too, for example `icon/16/actions/list-add.png`, if they are listed in `theme.Icon`.

## Limits

- Changing the theme while tables are visible needs a qooxdoo in which `qx.ui.table.Table` follows its row height. The [fork](https://github.com/cboulanger/qooxdoo) has this.
- The virtual lists and trees, which qooxdoo 8 has moved to packages, have no appearance here.

The icons are from Bootstrap Icons 1.13.2, MIT, see [the license](source/resource/qxl/bootlace/bootstrap-icons.LICENSE.txt).
