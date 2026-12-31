/**
 * The context of plugins and extensions in the qooxdoo application.
 */
@qx.define.Class()
class Context extends bibliograph.runtime.Context {
  /** @type {bibliograph.Application} */
  #application;

  /**
   * @param {bibliograph.Application} application
   * @param {bibliograph.runtime.Manager} manager
   * @param {bibliograph.runtime.Manager.Definition} definition
   * @param {bibliograph.runtime.Scope} scope
   */
  constructor(application, manager, definition, scope) {
    super(manager, definition, scope);
    this.#application = application;
  }

  /** @returns {bibliograph.ui.Dialogs} messages and questions */
  get dialogs() {
    return this.#application.getDialogs();
  }

  /** @returns {boolean} whether the plugin runs for a visitor without an account, who can only read */
  get isVisitor() {
    return this.get(bibliograph.api.state.visitor);
  }

  /**
   * Calls a route of the plugin on the server, or a route of the core if the name starts with `core.`. If the route needs a
   * secret that is missing, the user is asked for it and the call is repeated.
   *
   * @param {string} operation name of the annotated method in the server plugin
   * @param {Record<string, unknown>} [parameters] parameters in the path and the query, and `body`
   * @param {{signal?: AbortSignal}} [options]
   * @returns {Promise<unknown>} the answer
   * @throws {bibliograph.io.ServerError}
   */
  request(operation, parameters = {}, options = {}) {
    return this.#application.getServer().call(this.#operationId(operation), parameters, options);
  }

  /**
   * The address of a route with the method GET, for a link that the browser opens itself. The route belongs to the plugin, or to
   * the core if the name starts with `core.`.
   *
   * @param {string} operation name of the annotated method in the server plugin
   * @param {Record<string, unknown>} [parameters] parameters in the path and the query
   * @returns {Promise<string>}
   */
  address(operation, parameters = {}) {
    return this.#application.getServer().address(this.#operationId(operation), parameters);
  }

  /**
   * @param {string} operation see {@link #request}
   * @returns {string} the ID in the description of the API
   */
  #operationId(operation) {
    return operation.startsWith("core.") ? operation : `${bibliograph.runtime.Context.owner(this.id)}.${operation}`;
  }

  /**
   * Waits for a job that a route of the plugin has started.
   *
   * @param {string} id
   * @param {(progress: {value: number|null, done: number|null, total: number|null}) => void} [onProgress] `value` is in
   *   percent, or null if it is unknown
   * @returns {Promise<unknown>} the result of the job
   * @throws {Error} if the job fails, or if the plugin stops
   */
  waitForJob(id, onProgress) {
    return this.#application.getJobs().wait(id, { signal: this.signal, onProgress });
  }

  /**
   * Keeps a property of a widget in line with a state key.
   *
   * @param {bibliograph.runtime.Declaration} key
   * @param {qx.core.Object} target
   * @param {string} property
   * @param {{converter?: (value: unknown) => unknown}} [options] as in `qx.core.Object#bind`
   */
  bind(key, target, property, options) {
    const source = this.#application.getStateValue(this.check(key));
    const binding = source.bind("value", target, property, options);
    this.onStop(() => {
      if (!target.isDisposed()) {
        source.removeBinding(binding);
      }
    });
  }

  /**
   * Shows the widgets that other plugins contribute to an extension point of this one. A contribution has the entries `id`,
   * `widget` and `order`, as those to the parts of the window.
   *
   * @param {bibliograph.runtime.Declaration} point
   * @param {qx.ui.core.Widget} owner object that owns the widgets, and so becomes part of their object IDs
   * @param {object} [options]
   * @param {qx.ui.core.Widget} [options.container] widget they are added to, by default the owner
   * @param {qx.ui.core.Widget} [options.frame] widget that is visible only while there are contributions, for example the
   *   button of a menu
   */
  fill(point, owner, options) {
    const slot = new bibliograph.ui.Slot(owner, options);
    this.watch(point, contributions => slot.show(contributions));
  }

  /**
   * Fills the menu of a button in the toolbar with what plugins contribute to an extension point of this one, and with
   * entries of this plugin. A contribution has the entries `id`, `widget` (a `qx.ui.menu.Button`), `order`, and `section`, if
   * the menu has sections. Lines and headings follow the visibility of the entries, and the button is there only while it has
   * visible ones. Administrators see beside each entry which plugin it comes from.
   *
   * @param {bibliograph.runtime.Declaration} point
   * @param {bibliograph.SplitButton|qx.ui.toolbar.MenuButton} button
   * @param {object} [options]
   * @param {Array<{id: string, label?: string}>} [options.sections] in the order of display
   * @returns {{setOwn: (entries: Array<{id: string, widget: qx.ui.menu.Button, order?: number, section?: string,
   *   source?: string}>) => void}} replaces the entries of this plugin. `source` is the plugin that an entry comes from, if it is
   *   another one
   */
  fillMenu(point, button, { sections } = {}) {
    const menu = button.getMenu();
    // A menu is no child of its button. Without this, the next login has the same object IDs twice
    this.onStop(() => menu.isDisposed() || menu.destroy());
    const slot = new bibliograph.ui.MenuSlot(button, menu, {
      sections,
      showsSources: () => this.#application.isAdmin(),
      onChange: entries => {
        button.setVisibility(entries.length ? "visible" : "excluded");
        if (button instanceof bibliograph.SplitButton) {
          button.setEntries(entries);
        }
      }
    });
    this.watch(point, contributions => slot.show(contributions));
    return { setOwn: entries => slot.setOwn(entries.map(entry => ({ ...entry, plugin: this.id }))) };
  }

  /**
   * Creates a command for buttons and menu entries. It is enabled only if the user has the right, and shows errors in a
   * dialog.
   *
   * @param {object} options
   * @param {() => unknown} options.execute may be asynchronous
   * @param {string} [options.label]
   * @param {string} [options.icon]
   * @param {string} [options.shortcut] for example `Ctrl+S`
   * @param {"visit"|"view"|"edit"|"manage"} [options.right] right to the open library that the user needs. "visit" is
   *   enough for what also works in public libraries
   * @param {boolean} [options.admin] whether the user has to be an administrator
   * @param {{keys: bibliograph.runtime.Declaration[], test: (values: Record<string, unknown>) => boolean}} [options.when]
   *   further condition: receives the values of the state keys whenever one of them changes
   * @returns {qx.ui.command.Command}
   */
  command({ execute, label, icon, shortcut, right, admin, when }) {
    const command = new qx.ui.command.Command(shortcut);
    command.set({ label: label ?? null, icon: icon ?? null });
    command.addListener("execute", async () => {
      try {
        await execute();
      } catch (error) {
        if (!this.signal.aborted) {
          this.#application.report(this.id, error);
          await this.dialogs.alert(error.message);
        }
      }
    });

    const { state } = bibliograph.api;
    const rights = ["visit", "view", "edit", "manage"];
    let [allowed, possible] = [false, !when];
    const update = () => command.setEnabled(allowed && possible);
    this.#observe("command", [state.user, state.right], values => {
      allowed =
        (!admin || Boolean(values.user?.is_admin)) && (!right || rights.indexOf(values.right) >= rights.indexOf(right));
      update();
    });
    if (when) {
      const condition = this.condition(when.keys, when.test);
      const follow = () => {
        possible = condition.getValue();
        update();
      };
      condition.addListener("changeValue", follow);
      follow();
    }
    this.onStop(() => command.dispose());
    return command;
  }

  /**
   * Follows whether something is the case, for example to know when the user has done what was suggested.
   *
   * @param {bibliograph.runtime.Declaration[]} keys
   * @param {(values: Record<string, unknown>) => boolean} test receives the values of the state keys whenever one of them
   *   changes. An error counts as false
   * @returns {bibliograph.StateValue} its property `value` is true or false. Listeners cannot change the state
   */
  condition(keys, test) {
    const condition = new bibliograph.StateValue();
    condition.setValue(false);
    keys.forEach(key => this.check(key));
    this.#observe("condition", keys, values => {
      let result = false;
      try {
        result = Boolean(test(values));
      } finally {
        condition.setValue(result);
      }
    });
    this.onStop(() => condition.dispose());
    return condition;
  }

  /**
   * @param {string} label
   * @param {bibliograph.runtime.Declaration[]} from
   * @param {(values: Record<string, unknown>) => void} run
   */
  #observe(label, from, run) {
    this.onStop(this.#application.getStore().observe({ label: `${this.id} ${label}`, from, run }));
  }

  /**
   * Adds translations, for extensions. Compiled plugins have `.po` files instead.
   *
   * @param {Record<string, Record<string, string>>} translations by language, then by English text
   */
  addTranslations(translations) {
    for (const [language, messages] of Object.entries(translations)) {
      qx.locale.Manager.getInstance().addTranslation(language, messages);
    }
  }

  /**
   * Translates a text, for extensions. Compiled plugins use `this.tr()`.
   *
   * @param {string} message English text, with placeholders `%1`, `%2` …
   * @param {...string} args values of the placeholders
   * @returns {qx.locale.LocalizedString}
   */
  tr(message, ...args) {
    return qx.locale.Manager.getInstance().translate(message, args);
  }
}
