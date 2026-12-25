# Windows that can leave the main window

Windows have a button "open in new window". The mixin `qx.ui.window.MDetachable` provides it. It is in the fork of qooxdoo ([pull request 7](https://github.com/cboulanger/qooxdoo/pull/7)) and uses the native windows from [pull request 5](https://github.com/cboulanger/qooxdoo/pull/5). The application is not loaded again: only the elements of the page are in the other browser window.

## Decisions

- **A mixin instead of a window class in qooxdoo.** The first version was a subclass of `qx.ui.window.Window`. With the mixin, a window does not have to change its superclass, and qooxdoo gets no second window widget. The mixin cannot be included in `qx.ui.window.Window` itself, because the methods of a class take precedence over those of its mixins.
- **One class for Bibliograph:** `bibliograph.Window` includes the mixin, and all windows with the button are of this class or extend it. Behavior that all windows share has one place this way.
- **Which windows:** administration, settings, libraries, results from all libraries, other services, authority files, backups and citations. Messages, questions and the small windows of `qxl.markup`, such as the synchronization with Zotero, do not have the button, because they wait for an answer.
- **Closing the browser window brings the content back** instead of closing it. An application cannot prevent that the user closes a browser window, so nothing is lost this way.
- **Modal windows stay modal.** The caller of the window for authority files, for example, waits for an answer for the present item, so the user must not go to another one meanwhile. This can be relaxed for single windows, such as the citations, by making them not modal.
- **Questions follow the user.** `bibliograph.ui.Dialogs` remembers in which browser window the last click or key was. If that window is closed while a question is open, the question moves to the main window, because other questions wait for its end.
- **The clipboard** belongs to the browser window with the focus, so the citations use that of their own window.

## Limits

Tested in Chromium and Firefox, not in Safari. In Firefox, qooxdoo passed no keys such as arrows and Escape to listeners for `keypress`, in any window, so they did not work in menus and dialogs. This is [fixed in the fork](https://github.com/cboulanger/qooxdoo/pull/13). Styles that browser extensions add to the page are not copied to the other browser window. The limits of native windows are in the [documentation of the fork](https://github.com/cboulanger/qooxdoo/blob/integration/docs/desktop/widget/nativewindow.md).
