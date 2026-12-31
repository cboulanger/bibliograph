/**
 * The way of a user through one chapter. It knows what comes next, and nothing about how this looks.
 *
 * Phases:
 *
 * - `opening`: what the step needs is being opened
 * - `task`: the user should do something
 * - `done`: it is done, and the result can be explained
 * - `failed`: something is not possible, see `getProblem()`
 * - `end`: all steps are done
 *
 * The event `change` tells that the phase or the step has changed.
 */
@qx.define.Class({ events: { change: "qx.event.type.Event" } })
class Walk extends qx.core.Object {
  /** @type {bibliograph.plugins.demo.api.Chapter} */
  #chapter;

  #open;
  #isVisible;

  /** @type {bibliograph.plugins.demo.api.Examples|null} */
  #examples = null;

  #step = 0;

  /** @type {"opening"|"task"|"done"|"failed"|"end"} */
  #phase = "opening";

  #problem = "";

  /** Counts what the user has started, because something older can end later */
  #runs = 0;

  /** @type {() => void} stops following the condition of the step */
  #unfollow = () => {};

  /**
   * @param {object} options
   * @param {bibliograph.plugins.demo.api.Chapter} options.chapter
   * @param {(restored: string[]) => Promise<bibliograph.plugins.demo.api.Examples>} options.open opens the example library, after
   *   giving these items their original content back
   * @param {(id: string) => boolean} options.isVisible whether the widget with this object ID can be seen
   */
  constructor({ chapter, open, isVisible }) {
    super();
    this.#chapter = chapter;
    this.#open = open;
    this.#isVisible = isVisible;
  }

  /** @returns {bibliograph.plugins.demo.api.Chapter} */
  getChapter() {
    return this.#chapter;
  }

  /** @returns {"opening"|"task"|"done"|"failed"|"end"} */
  getPhase() {
    return this.#phase;
  }

  /** @returns {number} index of the present step */
  getIndex() {
    return this.#step;
  }

  /** @returns {bibliograph.plugins.demo.api.Step} */
  getStep() {
    return this.#chapter.steps[this.#step];
  }

  /** @returns {string} why it does not go on, in the phase `failed` */
  getProblem() {
    return this.#problem;
  }

  /**
   * What is to be marked, or what the result is about
   *
   * @returns {bibliograph.plugins.demo.api.Target}
   */
  getTarget() {
    const { target, look } = this.getStep();
    const wanted = this.#phase === "task" ? target : look;
    if (!wanted || !this.#examples || !["task", "done"].includes(this.#phase)) {
      return [];
    }
    return typeof wanted === "function" ? wanted(this.#examples) : wanted;
  }

  /**
   * Opens what a step needs, and shows its task
   *
   * @param {number} [index]
   * @returns {Promise<void>}
   */
  start(index = 0) {
    this.#step = Math.min(Math.max(index, 0), this.#chapter.steps.length - 1);
    return this.#enter(async () => {
      this.#examples = await this.#open(this.#step === 0 ? this.#chapter.examples ?? [] : []);
      await this.#prepare();
    });
  }

  /**
   * Returns to the place of the present task, after the user has opened something else, or after a failure
   *
   * @returns {Promise<void>}
   */
  goThere() {
    return this.#enter(async () => {
      this.#examples = await this.#open([]);
      await this.#prepare();
    });
  }

  /**
   * Goes on to the next step, or to the end. After a step that was skipped, the next one opens what it needs
   *
   * @returns {Promise<void>}
   */
  async next() {
    const wasSkipped = this.#phase !== "done";
    if (this.#step + 1 >= this.#chapter.steps.length) {
      this.#runs++;
      this.#set("end");
      return;
    }
    this.#step++;
    await this.#enter(() => (wasSkipped ? this.getStep().prepare?.(this.#examples) : undefined));
  }

  /**
   * Does for the user what the task says
   *
   * @returns {Promise<void>}
   */
  async show() {
    const run = this.#runs;
    try {
      await this.getStep().show(this.#examples);
    } catch (error) {
      if (run === this.#runs && this.#phase === "task") {
        this.#fail(error);
      }
    }
  }

  /** Looks whether the task is done, if nothing tells that. Call it regularly */
  check() {
    const { done } = this.getStep();
    if (this.#phase !== "task") {
      return;
    }
    if (typeof done === "function" ? done(this.#examples) : done.appears && this.#isVisible(done.appears)) {
      this.#set("done");
    }
  }

  /** Ends without any further change */
  stop() {
    this.#runs++;
    this.#unfollow();
  }

  /** @returns {unknown} the result of the last `prepare` up to the present step */
  #prepare() {
    const steps = this.#chapter.steps.slice(0, this.#step + 1);
    const prepare = steps.findLast(step => step.prepare)?.prepare ?? this.#chapter.prepare;
    return prepare?.(this.#examples);
  }

  /**
   * @param {() => unknown} open
   * @returns {Promise<void>}
   */
  async #enter(open) {
    const run = ++this.#runs;
    this.#set("opening");
    try {
      await open();
      const reason = await this.getStep().unavailable?.();
      if (run !== this.#runs) {
        return;
      }
      if (reason) {
        throw new Error(String(reason));
      }
      this.#set("task");
      this.#follow();
    } catch (error) {
      if (run === this.#runs) {
        this.#fail(error);
      }
    }
  }

  /** Waits until the task is done. Perhaps it is already */
  #follow() {
    const { done } = this.getStep();
    if (typeof done === "function" || done.appears) {
      this.check();
      return;
    }
    const look = () => done.getValue() === true && this.#phase === "task" && this.#set("done");
    const id = done.addListener("changeValue", look);
    this.#unfollow = () => {
      this.#unfollow = () => {};
      if (!done.isDisposed()) {
        done.removeListenerById(id);
      }
    };
    look();
  }

  /**
   * @param {Error} error
   */
  #fail(error) {
    this.#problem = error.message;
    this.#set("failed");
  }

  /**
   * @param {"opening"|"task"|"done"|"failed"|"end"} phase
   */
  #set(phase) {
    this.#phase = phase;
    if (phase !== "task") {
      this.#unfollow();
    }
    this.fireEvent("change");
  }

  destruct() {
    this.stop();
  }
}
