# Plugin manager with a switch and tabs

At Christian's request, the plugin manager shows each plugin with a header (name and switch) and the tabs "System", "Settings" and "Info", similar to PDF-TEI-Editor. It continues [Categories and README files of plugins](2026-12-26-plugin-categories.md). How dependencies work: [Manifest](../../development/plugin-development.md#manifest).

## Decisions

- **Dependents are off, but not switched off for good.** The server already stopped plugins whose dependency was switched off, and still remembers that they are on. So one click brings everything back, as in PDF-TEI-Editor. What is new: the plugin manager shows them as off, with the reason, and asks before it switches.
- **Off and broken are different.** A plugin that waits for one that is switched off is grey, with a dash. If it waits for one that is missing or has an error, its switch stays on, and it has a "!".
- **Switching on includes what is needed,** after a question. The route `PUT /plugins/{plugin}` has the parameter `with_needed` for it. Without it, the plugin waits, as before.
- **What a required plugin needs is required too.** Before, switching off such a plugin would have stopped the required one.
- **The manifest has the field `repository`,** the address of the source code. Only `https://` is accepted, because the plugin manager makes a link of it.
- **The README is part of the window** instead of a page of its own. The server turns it into HTML without scripts and images. A link to the README of another plugin selects that plugin.
- **The buttons are in the footer of the tab "Settings":** "Save", "Save and check" if the plugin can check its settings, and "Reset all". The last one fills in all defaults, which apply after saving. Passwords, keys and lists stay, because their loss cannot be undone in the form. The other forms (General, libraries) keep their buttons below the fields.
- **The footer is missing if there is nothing to save,** because lists store each change at once.
- **The tab stays** when another plugin is selected, and what somebody is entering stays when the plugin is switched.
- **The switch belongs to `access_admin`** as long as no other plugin needs it. It extends the check box of qooxdoo, so forms and the keyboard work the same way, and is a switch for screen readers. It takes its colors from the theme, but is not a part of the theme.
