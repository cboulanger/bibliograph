/**
 * What the core offers to plugins and extensions. They may use this class, {@link bibliograph.annotation},
 * {@link bibliograph.declare}, {@link bibliograph.Plugin} and their {@link bibliograph.Context}, and nothing else of the
 * core. Incompatible changes increase `PLUGIN_API_VERSION` on the server.
 *
 * **Object IDs** that belong to this interface: `application/toolbar`, `application/toolbar/user`,
 * `application/toolbar/admin`, `application/toolbar/library`, `application/toolbar/end`, `application/sidebar`,
 * `application/workspace` and `application/statusbar`, which own the contributions to the points `toolbar`, `userMenu`,
 * `adminMenu`, `libraryMenu`, `toolbarEnd`, `sidebar`, `workspace` and `statusbar`. The entry to log out is
 * `application/toolbar/user/logout`.
 */
@qx.define.Class({ type: "static" })
class api {
  /**
   * Steps of the start.
   *
   * - `setup`: create objects. Other plugins that this one requires have done so already
   * - `ready`: all plugins have finished `setup`, and all contributions are in place
   */
  static phases = bibliograph.declare.phases(["setup", "ready"]);

  /** ID in the state `projects` of the libraries that belong to the user. It is shown like a project, but is none */
  static OWN = "own";

  /** The same for those that others have shared with the user */
  static SHARED = "shared";

  /** The same for those that only administrators can open */
  static ADMINISTRATION = "administration";

  /**
   * State of the core.
   *
   * - `user`: `{id, username, name, is_admin, may_create}`, or null before login, and for visitors without an account
   * - `visitor`: whether somebody without an account reads public libraries. Then, only the plugins that the server allows for
   *   this run, and nothing can be stored
   * - `publicAccess`: what everybody can read, as `{title, text, imprint, privacy, offers_login, libraries, plugins}`, or null.
   *   `libraries` are those that do not belong to the user anyway, `plugins` the IDs of those that work for them
   * - `loginWanted`: whether to show the login page, even if there are public libraries
   * - `libraries`: the libraries the user can reach, as `{id, name, right, owner, is_shared}`, also the public ones with the right
   *   "visit". `owner` is `{username, name}` or null, `is_shared` whether single users can reach it too
   * - `projects`: the projects of the user, as `{id, name, libraries}` with the IDs of the libraries. A library can be in
   *   several projects, and a project can have none. Libraries that the user reaches in another way are in groups that look
   *   the same: {@link #OWN}, {@link #SHARED}, {@link #ADMINISTRATION}, and `public` for the public ones
   * - `loginMessage`: what administrators want to tell everybody on the login page, as plain text
   * - `guestNotice`: what visitors without an account should know, by language, or null if they cannot come in
   * - `loginWays`: other sites at which users can log in, as `{id, name}`, only before login
   * - `arrival`: `{site, username, problem, new_users, is_waiting}` if the user has come back from another site without a session, otherwise null. The
   *   account there is not connected with one here yet, or `problem` tells why the login has failed.
   *   `new_users` is "refused", "after_approval" or "at_once". `is_waiting`: an administrator has to approve the new account
   * - `library`: ID of the open library, or null
   * - `right`: what the user may do with the open library: "visit", "view", "edit", "manage" or null. "visit" is
   *   for public libraries of others: only plugins in `publicAccess` get answers of the server about them
   */
  static state = bibliograph.declare.state("core", {
    user: { check: "Object", nullable: true },
    visitor: { check: "Boolean", init: false },
    publicAccess: { check: "Object", nullable: true },
    loginWanted: { check: "Boolean", init: false },
    libraries: { check: "Array", init: [] },
    projects: { check: "Array", init: [] },
    loginMessage: { check: "String", init: "" },
    guestNotice: { check: "Object", nullable: true },
    loginWays: { check: "Array", init: [] },
    arrival: { check: "Object", nullable: true },
    library: { check: "String", nullable: true },
    right: { check: ["visit", "view", "edit", "manage"], nullable: true }
  });

  /**
   * Parts of the window.
   *
   * - `toolbar`: buttons for actions that most users need every day. Everything else is an entry in the menu of one of these
   *   buttons, see the extension points of the plugins that add them. Sections: `add` for ways to get new items, `output` for
   *   what leaves the library, `more` for menus with several actions
   * - `userMenu`: entries of the menu with the name of the user, for what concerns this user. Sections: `user` for what
   *   belongs to the user, `account` for settings, `session`, which has the entry to log out
   * - `adminMenu`: entries of the menu "Admin", for configuration and maintenance of the whole application. Only
   *   administrators see it. Sections: `access` for users and rights, `system`, `data`
   * - `libraryMenu`: entries of the menu "Library", for what concerns the open library, whose name is above them. It is also the
   *   context menu of the libraries in the sidebar: a right click opens the library first. No sections
   * - `newLibraryMenu`: entries of the menu "+" beside "My libraries", one for each type of library that users can create. Only
   *   users with `may_create` see it. An entry asks for what it needs, creates the library on the server, where
   *   `access.require_creator()` checks the right, and opens it with the action `openNewLibrary`
   * - `toolbarEnd`: widgets in the toolbar, before the menus "Admin" and of the user
   * - `sidebar`: panels at the left edge
   * - `workspace`: pages. They have tabs only if there are several
   * - `statusbar`: short information at the lower edge
   * - `address`: no part of the window, but what the address of the page can tell about it, so that a link shows the same again.
   *   A contribution has the entries `id`, `order`, `part`, a {@link bibliograph.AddressPart} with the present value, and
   *   `open(value, {signal, values})`, which shows this value, and ends when the next part can follow. `value` is null if the
   *   link does not name this part, `values` has all parts of the link by their IDs, and the `signal` fires when the user opens
   *   another link. An error has a message for the user. Links come from strangers, so `open` may only show something, and
   *   never change data. The parts are opened by `order`: 10 for the project, 20 for the library, 30 for the folder, 40 for
   *   other lists, 50 for the search, 60 for the item, 70 for the page of the editor. The server part of the plugin describes
   *   each part with `AddressParts`. Without a plugin that writes the address, nothing happens
   *
   * All parts except the toolbar are invisible while they are empty. A contribution to a part of the window is an object with these entries:
   *
   * - `id`: becomes the object ID below the part. It is the ID of the plugin, or starts with it and a hyphen
   * - `widget`: the widget; for `workspace` a `qx.ui.tabview.Page`, for menus a `qx.ui.menu.Button`. It is destroyed when
   *   the plugin stops
   * - `section`: only for the toolbar and menus with sections, where it is required
   * - `order`: a number, 0 by default; smaller ones come first, in menus within their section
   *
   * An entry of a menu that the user cannot use at all should be excluded. A section without visible entries has no heading,
   * and a menu without visible entries does not appear.
   */
  static points = bibliograph.declare.points("core", [
    "toolbar",
    "userMenu",
    "adminMenu",
    "libraryMenu",
    "newLibraryMenu",
    "toolbarEnd",
    "sidebar",
    "workspace",
    "statusbar",
    "address"
  ]);

  /**
   * Actions of the core.
   *
   * - `login({username, password})`, with `connect: true` to connect the account with the one in `arrival`, or `login({external: id})`
   *   to log in at another site, one of `loginWays`, `login({account: {username, name, email}})` for a new one for `arrival`, or `login({guest: true})` for a new user without an account; without an argument, it reads the current session again
   * - `logout()`
   * - `forgetArrival()`: the user does not want to connect the account in `arrival`
   * - `openLogin(message)`: shows the login page to a visitor, with a text that tells why, if there is one
   * - `leaveLogin()`: returns to the public libraries
   * - `openLibrary(id)`
   * - `openNewLibrary(id)`: opens a library that the user has just created, which is not in the state yet
   * - `setColorScheme(choice)`: "light", "dark", or "system" to follow the operating system. The browser remembers it
   */
  static actions = bibliograph.declare.actions("core", {
    login: {},
    logout: {},
    forgetArrival: {},
    openLogin: {},
    leaveLogin: {},
    openLibrary: {},
    openNewLibrary: {},
    setColorScheme: {}
  });

  /**
   * Events of the core.
   *
   * - `connected`: events of the server arrive from now on. Those sent before are lost, so reload what depends on them
   * - `jobChanged`: `{job}`, a job of the user was submitted, reports progress or has ended
   * - `pluginsChanged`: an administrator has switched plugins on or off
   */
  static events = bibliograph.declare.events("core", {
    connected: { server: "core.connected" },
    jobChanged: { server: "core.job_changed" },
    pluginsChanged: { server: "core.plugins_changed" }
  });

  /**
   * The text in the language of the interface, for texts that plugins describe on the server.
   *
   * @param {Record<string, string>} texts by language
   * @returns {string} the English text if there is no other, or an empty string
   */
  static localize(texts) {
    return texts[qx.locale.Manager.getInstance().getLanguage()] ?? texts.en ?? "";
  }

  /**
   * The name of a library that tells it from all others: with its projects if another one has the same name.
   *
   * @param {{libraries: Array<{id: string, name: string}>, projects: Array<{name: string, libraries: string[]}>}} state of the core
   * @param {string} id
   * @param {string} name
   * @returns {string}
   */
  static nameOfLibrary({ libraries, projects }, id, name) {
    if (libraries.filter(library => library.name === name).length < 2) {
      return name;
    }
    const names = projects.filter(project => project.libraries.includes(id)).map(project => project.name);
    return names.length ? `${name} (${names.join(", ")})` : name;
  }

  /**
   * Tells the user what a drop would do here. Call it in the listener for `dragover` of a widget that always does the same,
   * whatever keys are pressed. Otherwise, the pointer shows the action that qooxdoo derives from the keys.
   *
   * The core highlights a widget under the pointer that accepts the drop, so its listener for `dragover` only has to call
   * `preventDefault()` if nothing can be dropped, or if nothing would change.
   *
   * @param {"copy"|"move"|"alias"} action
   */
  static showDropAction(action) {
    bibliograph.ui.DropHighlight.showAction(action);
  }

  /**
   * Takes a parameter out of the part of the page's address after the `#`, for links that a plugin follows once. All others stay.
   *
   * @param {string} name
   * @returns {string|null} the value as it is written there, empty if there is only the name, or null if there is none
   */
  static takeFromAddress(name) {
    const { hash, pathname, search } = window.location;
    const all = hash.slice(1).split("&");
    const found = all.find(each => each === name || each.startsWith(`${name}=`));
    if (found === undefined) {
      return null;
    }
    const rest = all.filter(each => each !== found).join("&");
    window.history.replaceState(window.history.state, "", pathname + search + (rest ? `#${rest}` : ""));
    return found.slice(name.length + 1);
  }

  /**
   * HTML for plain text from the server, for labels with `rich`. Addresses that start with `https://` become links, which
   * open in a new tab.
   *
   * @param {string} text
   * @returns {string}
   */
  static toHtml(text) {
    const { escape } = qx.bom.String;
    const convert = word => {
      if (!word.startsWith("https://") || word === "https://") {
        return escape(word);
      }
      // The end of a sentence does not belong to the address
      const end = [...word].findLastIndex(letter => !".,;:!?)".includes(letter)) + 1;
      const address = escape(word.slice(0, end));
      return `<a href="${address}" target="_blank" rel="noopener noreferrer" style="color: inherit">${address}</a>${escape(word.slice(end))}`;
    };
    return text.split("\n").map(line => line.split(" ").map(convert).join(" ")).join("<br>");
  }
}
