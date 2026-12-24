# qxl.markup

Write dialogs and forms for qooxdoo 8 as XML files. The library builds normal widgets from them. It needs no change of qooxdoo, uses no web components and has no templates: whatever depends on data stays in JavaScript.

`UserDialog.xml` contains the widgets:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<qx:window xmlns:qx="https://qooxdoo.org/ns/markup" caption="Edit user" width="420">
  <qx:fields>
    <qx:textfield name="name" fieldLabel="Name" required="true"/>
    <qx:textfield name="email" fieldLabel="E-mail" validate="email"/>
    <qx:selectbox id="role" name="role" fieldLabel="Role">
      <qx:option value="viewer">Viewer</qx:option>
      <qx:option value="editor">Editor</qx:option>
    </qx:selectbox>
  </qx:fields>
  <qx:buttons>
    <qx:button on.execute="cancel">Cancel</qx:button>
    <qx:button on.execute="submit">Save</qx:button>
  </qx:buttons>
</qx:window>
```

`UserDialog.js` beside it contains the behavior:

```javascript
qx.Class.define("myapp.UserDialog", {
  extend: qxl.markup.Dialog,
  statics: { markup: myapp.markup.UserDialog } // generated from UserDialog.xml
});
```

```javascript
const values = await new myapp.UserDialog().edit({ name: "Ann", role: "editor" }); // null if the user cancels
```

The [demo](demo/source/class/markupdemo) has a dialog with all kinds of fields and a form that is part of a page. Run `qx serve` in `demo/` to see it.

## Setup

1. Add the directory of this library to `libraries` in `compile.json`.
2. Install what the compile step needs: `npm install --save-dev @xmldom/xmldom xmllint-wasm`. Otherwise the compiler does it, in `qx_packages/`.

That is all. The library hooks into `qx compile`, `qx serve` and `qx test`, also with `--watch`:

1. Before compiling, each XML file under the class directories whose namespace is known becomes a class: `myapp/ui/UserDialog.xml` becomes `myapp.ui.markup.UserDialog`. The files are in directories `markup`, each with a `.gitignore`, so they are not committed. If you delete an XML file, its class is deleted too.
2. After compiling, the XML files are checked against a schema. If there are mistakes, they are shown with file and line, and the command fails.

## Markup

| Markup | Meaning |
| --- | --- |
| Element, such as `<qx:textfield>` | A widget |
| Attribute, such as `width="420"` | The qooxdoo property of the same name, if its value is a text, a number, true or false, or one of a list |
| `padding="4 0"` | A group of properties, with spaces between the values |
| `id` | Object ID, below that of the dialog or form: `this.getQxObject("role")` |
| `name` | Makes the widget a field: its key in the values |
| `fieldLabel` | Label beside the field, directly in `fields`. It is hidden when the field is |
| `validate` | `number`, `email`, `string`, `url`, `color`, or a method of the class. It is not called for empty fields |
| `on.execute="submit"` | Calls the method `submit` of the class when the event `execute` is fired. Building the widgets and setting them up calls nothing |
| `layout.flex`, `layout.width`, `layout.height` | Layout properties in the parent |

| Elements | Content |
| --- | --- |
| `window`, `vbox`, `hbox`, `groupbox`, `scroll` | Other widgets. `scroll` takes one |
| `fields` | One row for each widget, with labels on the left |
| `buttons` | A row aligned to the right. `<qx:spacer layout.flex="1"/>` moves what is before it to the left |
| `tabview` | `tab`, which contains widgets |
| `label`, `button`, `togglebutton`, `checkbox` | Text |
| `selectbox`, `combobox`, `list`, `radiogroup` | `option`. Without a `value`, its text is the value |
| `textfield`, `password`, `textarea`, `spinner`, `slider`, `datefield`, `image`, `spacer` | Nothing |

**Translation:** the texts of elements and the attributes `label`, `caption`, `legend`, `placeholder`, `toolTipText`, `invalidMessage`, `requiredInvalidMessage` and `fieldLabel` are translated. The compiler finds them like texts in `tr()`. Line breaks count as single spaces.

## Classes

**`qxl.markup.Form`** is for forms in a page. Add `form.getWidget()` to a container.

- `getValues()` and `setValues(values)`: a text, number, `Date`, true or false. For lists it is the value of the selected option, or an array if the list has `selectionMode="multi"` or `"additive"`
- `validate()`: a promise with true or false. The fields show what is wrong
- `getField(name)`, `getForm()`: the widget of a field, and the `qx.ui.form.Form`

**`qxl.markup.Dialog`** extends it and needs a `window`.

- `edit(values)` opens the dialog and returns a promise with the values, or null
- `submit()` checks the fields and closes the dialog with the values, `cancel()` closes it without. `close(result)` closes it with any result
- Enter in a line of text submits, Escape cancels
- The dialog is disposed when it was closed. With `autoDispose` set to false you can open it again, and have to dispose it yourself

**What depends on data** belongs in the constructor:

```javascript
construct(roles) {
  super();
  roles.forEach(({ id, title }) => this.getQxObject("role").add(new qx.ui.form.ListItem(title, null, id)));
}
```

**ES6 classes** work too, with `static markup = …`. With a compiler that supports decorators, add `@qx.decorator.Class`.

**Code that is not compiled** uses the text of an XML file:

```javascript
const markup = await (await fetch(url)).text();
class UserDialog extends qxl.markup.Dialog {
  static markup = markup;
}
```

Nothing checks the file then, except the browser when the widgets are built. Register elements of your own with `qxl.markup.Builder.register(namespace, name, class)`.

## Widgets of your own

Put a file `markup.json` beside the `Manifest.json` of your application or library:

```json
{
  "namespace": "https://example.org/ns/demo",
  "prefix": "demo",
  "elements": {
    "rating": { "class": "markupdemo.Rating", "content": "none" }
  }
}
```

Then `<demo:rating maximum="5"/>` can be used wherever a widget is possible, in all libraries of the application. `prefix` is only the name of the schema file. The constructor of the class has to work without arguments. `content` is `"none"`, `"text"`, `"widgets"`, `"options"`, or a list of elements, which are then possible only there.

## Schemas and editors

The compiler writes the schemas to `compiled/markup/`: `qx.xsd`, one more for each `markup.json`, and `catalog.xml`, which connects them with their namespaces. They are generated from the widget classes, so they always fit the installed version of qooxdoo. They contain the descriptions of the properties.

Editors that know XML schemas can complete elements and attributes with them. For the extension "XML" by Red Hat in Visual Studio Code, set `"xml.catalogs": ["compiled/markup/catalog.xml"]`. This has not been tried yet.

## Limits

- Properties that need objects, such as `toolTip` or `dateFormat`, are set in JavaScript.
- The names of methods are checked if the class with the behavior has the same name as the XML file and is in the same directory. Otherwise a wrong name is noticed when the widgets are built.
- An XML file with a syntax error keeps its last class until it is corrected, but the command fails.

## Changing the library

`npm test` compiles the demo and tests it in Chromium. It needs `playwright` and `@qooxdoo/framework` in a directory `node_modules` here or above. The library uses `qx.Class.define`, because the official qooxdoo 8 beta has no decorators.

| File | Content |
| --- | --- |
| `markup.json`, `source/class/qxl/markup/Elements.js` | The elements. Both have to contain the same |
| `source/class/` | What runs in the browser |
| `compile.js` | Connects `tool/` with the compiler |
| `tool/generate.js`, `tool/schema.js`, `tool/check.js` | Classes from XML files, schemas from classes, and the checks |

The address of the namespace is preliminary, it should be agreed with the developers of qooxdoo. It is in `markup.json`, `Elements.js` and the XML files.
