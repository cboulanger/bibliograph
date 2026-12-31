/**
 * What a user has done of each chapter, as it is kept in the plugin `preferences`.
 *
 * @typedef {{version: number, step: number, completed: boolean}} Entry `step` is the index of the step at which the user has
 *   stopped
 */
@qx.define.Class({ type: "static" })
class Progress {
  /** Beginning of the IDs of the values. The ID of the chapter follows */
  static PREFIX = "demo.chapter.";

  /** ID of the value that tells whether the user has seen the welcome window */
  static WELCOME = "demo.welcome";

  /**
   * @param {Record<string, unknown>} values of `preferences`
   * @param {bibliograph.plugins.demo.api.Chapter} chapter
   * @returns {{state: "completed"|"new"|"stopped"|"open", step: number}} "new": the user has completed an older version
   */
  static of(values, { id, version = 1, steps }) {
    const entry = values[bibliograph.plugins.demo.Progress.PREFIX + id];
    const isPresent = entry?.version === version;
    if (entry?.completed) {
      return { state: isPresent ? "completed" : "new", step: 0 };
    }
    return isPresent && entry.step > 0 && entry.step < steps.length ? { state: "stopped", step: entry.step } : { state: "open", step: 0 };
  }

  /**
   * The value for a chapter
   *
   * @param {bibliograph.plugins.demo.api.Chapter} chapter
   * @param {number} step
   * @param {boolean} completed
   * @returns {Record<string, Entry>}
   */
  static entry({ id, version = 1 }, step, completed) {
    return { [bibliograph.plugins.demo.Progress.PREFIX + id]: { version, step, completed } };
  }

  /**
   * The chapter that comes after another one: the next one that the user has not completed, also before it
   *
   * @param {bibliograph.plugins.demo.api.Chapter[]} chapters
   * @param {Record<string, unknown>} values
   * @param {string} [id] without it, the first one that is not completed
   * @returns {bibliograph.plugins.demo.api.Chapter|null}
   */
  static next(chapters, values, id) {
    const { Progress } = bibliograph.plugins.demo;
    const index = chapters.findIndex(chapter => chapter.id === id);
    const others = [...chapters.slice(index + 1), ...chapters.slice(0, Math.max(index, 0))];
    return others.find(chapter => Progress.of(values, chapter).state !== "completed") ?? null;
  }
}
