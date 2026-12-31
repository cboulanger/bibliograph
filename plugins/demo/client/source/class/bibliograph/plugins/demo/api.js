/**
 * What the plugin offers to extensions of other plugins, see `[extensions]` in their manifests. How to write a chapter is described in
 * `docs/development/plugin-development.md`, "Chapters of the tour".
 *
 * **Object IDs** that others may use: `application/toolbar/end/demo`, the button "Tour", with `card`, see
 * {@link bibliograph.plugins.demo.Card}, and `window`, see {@link bibliograph.plugins.demo.ChaptersWindow}.
 *
 * @typedef {{left: number, top: number, width: number, height: number}} Area a part of the page, in pixels from its left upper
 *   corner
 * @typedef {{project: string, library: string, second: string}} Examples IDs of the project and the libraries of the tour, which
 *   belong to the user alone. The chapters take place in `library`; `second` has some of the same items
 * @typedef {Array<string|Area|null>} Target object IDs of widgets, or areas. The last one that is visible is marked, so a button
 *   can be followed by the entry of its menu
 *
 * @typedef {object} Chapter
 * @property {string} id ID of the plugin, or starts with it and a hyphen
 * @property {number} order the chapters of the plugins in this repository have 10, 20, 30 …
 * @property {number} [version] increase it when the chapter shows something new. Users who have completed an older version see
 *   that. 1 by default
 * @property {string} title
 * @property {string} description a few words
 * @property {string[]} [examples] keys of items in the example library that the chapter changes. They get their original content
 *   back before it starts
 * @property {(examples: Examples) => unknown} [prepare] opens what the first step needs. The example library is open already
 * @property {Step[]} steps
 *
 * @typedef {object} Step
 * @property {string} task what the user should do, in one sentence
 * @property {string} [hint] how, or why
 * @property {Target|((examples: Examples) => Target)} target where the user should do it
 * @property {qx.core.Object|{appears: string}|((examples: Examples) => boolean)} done
 *   when it is done: an object whose property `value` becomes true, see `condition()` of the context, or the object ID of a
 *   widget that becomes visible. A function is called several times each second. If the task is done from the start, the user
 *   sees the result at once
 * @property {(examples: Examples) => unknown} show does it for the user
 * @property {string} result what the user sees now, and what it is good for
 * @property {Target|((examples: Examples) => Target)} [look] what the result is about. The card is then beside it
 * @property {(examples: Examples) => unknown} [prepare] opens what this step needs, if the user has skipped the one before, comes
 *   back later or has opened something else. Without it, the last one before applies
 * @property {() => string|null|Promise<string|null>} [unavailable] why the step is not possible at present, for example because
 *   a service does not answer
 */
@qx.define.Class({ type: "static" })
class api {
  /** `chapters`: the parts of the tour, see `Chapter` above */
  static points = bibliograph.declare.points("demo", ["chapters"]);

  /**
   * - `open()`: shows the list of chapters
   * - `start(id)`: starts a chapter, or continues it where the user has stopped
   * - `quit()`: ends the tour. Everything stays as it is
   */
  static actions = bibliograph.declare.actions("demo", { open: {}, start: {}, quit: {} });

  /**
   * @param {string} id object ID of a widget
   * @returns {boolean} whether it can be seen, also in another browser window
   */
  static isVisible(id) {
    return bibliograph.plugins.demo.Places.find([id]) !== null;
  }

  /**
   * Clicks a button for the user, as soon as it can be clicked. What it belongs to may still be loading
   *
   * @param {string} id object ID of the button
   * @returns {Promise<void>}
   * @throws {Error} if that takes too long
   */
  static async click(id) {
    const { api } = bibliograph.plugins.demo;
    const deadline = Date.now() + api.CLICK_TIME;
    while (!api.isVisible(id) || !qx.core.Id.getQxObject(id).isEnabled()) {
      if (Date.now() > deadline) {
        throw new Error(qx.locale.Manager.tr("This takes too long. Perhaps a service does not answer.").toString());
      }
      await new Promise(resolve => window.setTimeout(resolve, 50));
    }
    qx.core.Id.getQxObject(id).execute();
  }

  /** Milliseconds */
  static CLICK_TIME = 15_000;
}
