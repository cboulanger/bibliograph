/**
 * The client side: the button "Tour", the chapters of all plugins, and the way through them.
 */
@qx.define.Class()
class Plugin extends bibliograph.Plugin {
  /** Milliseconds between two looks at where the target is */
  static INTERVAL = 150;

  /** Milliseconds until a target that cannot be seen counts as missing. After a click, much is still being loaded */
  static PATIENCE = 1500;

  /** Milliseconds until the message after quitting disappears */
  static MESSAGE_TIME = 8000;

  /** Milliseconds until the example library has to be open */
  static OPENING_TIME = 20_000;

  /** @type {bibliograph.plugins.demo.api.Chapter[]} */
  #chapters = [];

  /** @type {bibliograph.plugins.demo.Walk|null} */
  #walk = null;

  /** @type {number} when the target was visible last */
  #seen = 0;

  /** @type {"visible"|"missing"|"elsewhere"} what is known about the target */
  #target = "visible";

  /** @type {number|undefined} */
  #timer;

  /** @type {number|undefined} */
  #message;

  /** @type {Promise<unknown>} the last change of the progress. Two at the same time could overtake each other */
  #saving = Promise.resolve();

  /**
   * @returns {Array<{id: string, widget: qx.ui.toolbar.Button, order: number}>}
   */
  @bibliograph.annotation.contributes(bibliograph.api.points.toolbarEnd)
  createButton() {
    const { actions } = bibliograph.plugins.demo.api;
    const open = this.context.command({ label: this.tr("Tour"), icon: "@BootstrapIcons/flag/16", execute: () => this.context.call(actions.open) });
    this.button = new qx.ui.toolbar.Button(null, null, open);
    this.window = new bibliograph.plugins.demo.ChaptersWindow();
    const card = new bibliograph.plugins.demo.Card();
    this.guide = new bibliograph.plugins.demo.Guide(card);
    this.button.addOwnedQxObject(card, "card");
    this.button.addOwnedQxObject(this.window, "window");
    this.window.addListener("start", event => this.#attempt(() => this.context.call(actions.start, event.getData())));
    this.window.addListener("forget", () => this.#attempt(() => this.forget()));
    this.window.addListener("reset", () => this.#attempt(() => this.reset()));
    card.addListener("quit", () => this.#attempt(() => this.context.call(actions.quit)));
    card.addListener("choose", event => this.#attempt(() => this.#choose(event.getData())));
    this.context.onStop(() => {
      this.#leave();
      window.clearTimeout(this.#message);
      this.window.destroy();
      this.guide.dispose();
    });
    return [{ id: "demo", widget: this.button, order: 5 }];
  }

  /** Shows the chapters of other plugins, which may come and go */
  @bibliograph.annotation.phase(bibliograph.api.phases.ready)
  watchChapters() {
    this.context.watch(bibliograph.plugins.demo.api.points.chapters, chapters => {
      this.#chapters = chapters;
      if (this.#walk && !chapters.includes(this.#walk.getChapter())) {
        this.#leave();
        this.guide.hide();
      }
      this.#showProgress();
    });
    const update = () => {
      this.#showProgress();
      this.#showCard();
    };
    qx.locale.Manager.getInstance().addListener("changeLocale", update);
    this.context.onStop(() => qx.locale.Manager.getInstance().removeListener("changeLocale", update));
  }

  /** The user has done something, perhaps in another window */
  @bibliograph.annotation.observe(bibliograph.plugins.preferences.api.state.values)
  updateProgress() {
    this.#showProgress();
  }

  /**
   * Offers the tour to users who have not seen the offer yet
   *
   * @param {{loaded: boolean}} state
   * @returns {Promise<void>|undefined}
   */
  @bibliograph.annotation.observe(bibliograph.plugins.preferences.api.state.loaded)
  welcome({ loaded }) {
    if (!loaded || this.#values()[bibliograph.plugins.demo.Progress.WELCOME]) {
      return undefined;
    }
    // Observers cannot change the state
    return Promise.resolve().then(() => this.#welcome());
  }

  /** Shows the list of chapters */
  @bibliograph.annotation.handles(bibliograph.plugins.demo.api.actions.open)
  open() {
    if (!this.#walk) {
      this.guide.hide(); // The message after quitting
    }
    this.#showProgress();
    if (this.window.isDetached()) {
      this.window.attach();
    }
    this.window.open();
  }

  /**
   * @param {string} id
   * @returns {Promise<void>}
   */
  @bibliograph.annotation.handles(bibliograph.plugins.demo.api.actions.start)
  async start(id) {
    const chapter = this.#chapters.find(each => each.id === id);
    if (!chapter) {
      throw new Error(this.tr("This chapter is not available").toString());
    }
    const { step } = bibliograph.plugins.demo.Progress.of(this.#values(), chapter);
    this.window.close();
    this.#leave();
    window.clearTimeout(this.#message);
    this.#walk = new bibliograph.plugins.demo.Walk({
      chapter,
      open: keys => this.#openExamples(keys),
      isVisible: each => bibliograph.plugins.demo.Places.find([each]) !== null
    });
    this.#walk.addListener("change", () => this.#onChange());
    this.#timer = window.setInterval(() => this.#follow(), Plugin.INTERVAL);
    await this.#walk.start(step);
  }

  /** Ends the tour. What the user has opened or changed stays */
  @bibliograph.annotation.handles(bibliograph.plugins.demo.api.actions.quit)
  quit() {
    const wasWalking = Boolean(this.#walk);
    this.#leave();
    window.clearTimeout(this.#message);
    this.guide.hide();
    if (wasWalking) {
      this.#card().showContent({ text: this.tr("Everything stays as it is. “Tour” takes you back to where you were.") });
      this.guide.show(bibliograph.plugins.demo.Places.find(["application/toolbar/end/demo"]), false);
      this.#message = window.setTimeout(() => this.guide.hide(), Plugin.MESSAGE_TIME);
    }
  }

  /**
   * Lets the user begin again with all chapters
   *
   * @returns {Promise<void>}
   */
  async forget() {
    const { PREFIX } = bibliograph.plugins.demo.Progress;
    const known = Object.keys(this.#values()).filter(id => id.startsWith(PREFIX));
    await this.#save(Object.fromEntries(known.map(id => [id, null])));
  }

  /**
   * Replaces the example libraries, after a question
   *
   * @returns {Promise<void>}
   */
  async reset() {
    const question = this.tr("Delete the example library with everything that you have changed in it, and create it again?");
    if (await this.context.dialogs.confirm(question)) {
      await this.#show(await this.context.request("reset_libraries"));
      await this.context.dialogs.alert(this.tr("The example library is as it was at first."));
    }
  }

  /** @returns {Promise<void>} */
  async #welcome() {
    const dialog = new bibliograph.plugins.demo.Welcome();
    this.button.addOwnedQxObject(dialog, "welcome");
    const stop = () => dialog.cancel();
    this.context.signal.addEventListener("abort", stop);
    const wants = await dialog.edit({});
    this.context.signal.removeEventListener("abort", stop);
    if (this.context.signal.aborted) {
      return;
    }
    await this.#save({ [bibliograph.plugins.demo.Progress.WELCOME]: true });
    const chapter = bibliograph.plugins.demo.Progress.next(this.#chapters, this.#values());
    if (wants && chapter) {
      await this.context.call(bibliograph.plugins.demo.api.actions.start, chapter.id);
    } else if (!this.context.get(bibliograph.api.state.libraries).length) {
      // Otherwise there would be nothing to look at, for example for guests
      await this.#attempt(() => this.#openExamples([]));
    }
  }

  /**
   * Opens the example library of the user. It is created before the first chapter
   *
   * @param {string[]} keys of items that get their original content back
   * @returns {Promise<bibliograph.plugins.demo.api.Examples>}
   */
  async #openExamples(keys) {
    this.#closeWindows();
    const examples = await this.context.request("open_libraries");
    if (keys.length) {
      await this.context.request("restore_items", { body: { keys } });
    }
    await this.#show(examples);
    return examples;
  }

  /**
   * @param {bibliograph.plugins.demo.api.Examples} examples
   * @returns {Promise<void>} ends when the library can be used
   */
  async #show(examples) {
    const { state, actions } = bibliograph.api;
    if (!this.context.get(state.libraries).some(({ id }) => id === examples.library)) {
      await this.context.call(actions.login); // Reads the libraries again
    }
    await this.context.call(bibliograph.plugins.folders.api.actions.openProject, examples.project);
    if (this.context.get(state.library) !== examples.library) {
      await this.context.call(actions.openLibrary, examples.library);
    }
    const { info } = bibliograph.plugins.references.api.state;
    const deadline = Date.now() + Plugin.OPENING_TIME;
    while (!this.context.get(info) && !this.context.signal.aborted) {
      if (Date.now() > deadline) {
        throw new Error(this.tr("The example library could not be opened.").toString());
      }
      await new Promise(resolve => window.setTimeout(resolve, 50));
    }
  }

  /** Closes windows that could cover the place of the next task, for example one that the last chapter has opened */
  #closeWindows() {
    const root = qx.core.Init.getApplication().getRoot();
    root.getWindows().filter(each => each.isVisible()).forEach(each => each.close());
  }

  /** The walk has come to another phase */
  #onChange() {
    const phase = this.#walk.getPhase();
    const { Progress } = bibliograph.plugins.demo;
    if (["task", "end"].includes(phase)) {
      const chapter = this.#walk.getChapter();
      const wasCompleted = Progress.of(this.#values(), chapter).state === "completed";
      if (phase === "end" || !wasCompleted) {
        // Nobody wants a dialog because of this
        this.#save(Progress.entry(chapter, this.#walk.getIndex(), phase === "end")).catch(error => this.error(`demo: ${error.message}`));
      }
    }
    this.#seen = Date.now();
    this.#target = "visible";
    if (phase === "task") {
      this.guide.release();
    }
    this.#showCard();
    this.#follow();
  }

  /** Puts the card beside the target, and notices if this is not visible any more */
  #follow() {
    const walk = this.#walk;
    if (!walk) {
      return;
    }
    walk.check();
    if (walk !== this.#walk) {
      return;
    }
    const phase = walk.getPhase();
    const found = bibliograph.plugins.demo.Places.find(walk.getTarget());
    const area = found === "elsewhere" ? null : found;
    if (phase === "task") {
      this.#seen = found ? Date.now() : this.#seen;
      const isMissing = !found && Date.now() - this.#seen > Plugin.PATIENCE;
      const target = found === "elsewhere" ? "elsewhere" : isMissing ? "missing" : "visible";
      if (target !== this.#target) {
        this.#target = target;
        this.#showCard();
      }
    }
    this.guide.show(area, phase === "task");
  }

  /** Shows what the walk has come to */
  #showCard() {
    const walk = this.#walk;
    if (!walk) {
      return;
    }
    const chapter = walk.getChapter();
    const { task, hint, result } = walk.getStep();
    const { translate } = Plugin;
    const content = {
      chapter: translate(chapter.title),
      number: this.tr("%1 of %2", walk.getIndex() + 1, chapter.steps.length)
    };
    const skip = { id: "next", label: this.tr("Skip") };
    const parts = {
      opening: () => ({ text: this.tr("One moment …") }),
      task: () => ({
        title: translate(task),
        text: this.#target === "elsewhere" ? this.tr("This is in the other browser window.") : translate(hint),
        main: this.#target === "missing" ?
          { id: "goThere", label: this.tr("Take me there"), isPrimary: true } :
          { id: "show", label: this.tr("Show me") },
        other: skip
      }),
      done: () => ({ hasTick: true, text: translate(result), main: { id: "next", label: this.tr("Next"), isPrimary: true } }),
      failed: () => ({
        title: this.tr("This is not possible at the moment."),
        text: walk.getProblem(),
        main: { id: "goThere", label: this.tr("Try again") },
        other: skip
      }),
      end: () => this.#describeEnd(chapter)
    };
    this.#card().showContent({ ...content, ...parts[walk.getPhase()]() });
  }

  /**
   * @param {bibliograph.plugins.demo.api.Chapter} chapter
   * @returns {{number: string, hasTick: boolean, title: string, text: string, main: {id: string, label: string, isPrimary: boolean},
   *   other: {id: string, label: string}|null}}
   */
  #describeEnd(chapter) {
    // The progress is still being stored
    const values = { ...this.#values(), ...bibliograph.plugins.demo.Progress.entry(chapter, 0, true) };
    const next = bibliograph.plugins.demo.Progress.next(this.#chapters, values, chapter.id);
    const title = this.tr("“%1” is completed", Plugin.translate(chapter.title));
    const all = { id: "all", label: this.tr("All chapters") };
    if (!next) {
      const text = this.tr("You have completed the whole tour. The example library stays, so you can go on trying things.");
      return { number: "", hasTick: true, title, text, main: { ...all, isPrimary: true }, other: null };
    }
    const label = this.tr("Next: %1", Plugin.translate(next.title));
    return { number: "", hasTick: true, title, text: "", main: { id: "chapter", label, isPrimary: true }, other: all };
  }

  /**
   * The user has pressed a button of the card
   *
   * @param {"next"|"show"|"goThere"|"chapter"|"all"} choice
   * @returns {Promise<void>}
   */
  async #choose(choice) {
    const { actions } = bibliograph.plugins.demo.api;
    const walk = this.#walk;
    if (choice === "all") {
      this.#leave();
      this.guide.hide();
      this.#closeWindows();
      await this.context.call(actions.open);
    } else if (choice === "chapter") {
      const { Progress } = bibliograph.plugins.demo;
      await this.#saving.catch(() => {});
      const next = Progress.next(this.#chapters, this.#values(), walk.getChapter().id);
      await (next ? this.context.call(actions.start, next.id) : this.#choose("all"));
    } else {
      await walk?.[choice]();
    }
  }

  /** Ends the present walk */
  #leave() {
    window.clearInterval(this.#timer);
    this.#walk?.dispose();
    this.#walk = null;
  }

  /** Shows on the button and in the window what the user has done */
  #showProgress() {
    if (!this.button || this.button.isDisposed()) {
      return;
    }
    const { Progress } = bibliograph.plugins.demo;
    const values = this.#values();
    const next = Progress.next(this.#chapters, values);
    const chapters = this.#chapters.map(chapter => {
      const { state, step } = Progress.of(values, chapter);
      const descriptions = {
        stopped: () => this.tr("Stopped at step %1 of %2", step + 1, chapter.steps.length),
        new: () => this.tr("There is something new in this chapter")
      };
      const description = descriptions[state]?.() ?? Plugin.translate(chapter.description);
      return { id: chapter.id, title: Plugin.translate(chapter.title), description, state, isNext: chapter === next };
    });
    const completed = chapters.filter(({ state }) => state === "completed").length;
    this.button.set({
      label: this.tr("Tour %1/%2", completed, chapters.length),
      toolTipText: this.tr("Guided tour"),
      visibility: chapters.length ? "visible" : "excluded"
    });
    this.window.showChapters(chapters);
  }

  /** @returns {bibliograph.plugins.demo.Card} */
  #card() {
    return this.button.getQxObject("card");
  }

  /** @returns {Record<string, unknown>} what `preferences` knows about the user */
  #values() {
    return this.context.get(bibliograph.plugins.preferences.api.state.values);
  }

  /**
   * @param {Record<string, unknown>} values
   * @returns {Promise<void>}
   */
  #save(values) {
    const save = () => this.context.call(bibliograph.plugins.preferences.api.actions.set, values);
    const saving = this.#saving.then(save, save);
    this.#saving = saving;
    return saving;
  }

  /**
   * Shows errors in a dialog
   *
   * @param {() => unknown} run
   * @returns {Promise<void>}
   */
  async #attempt(run) {
    try {
      await run();
    } catch (error) {
      if (!this.context.signal.aborted) {
        await this.context.dialogs.alert(error.message);
      }
    }
  }

  /**
   * The text of a chapter in the present language. Chapters are created before the language of the user is known
   *
   * @param {string|qx.locale.LocalizedString|undefined} text
   * @returns {string}
   */
  static translate(text) {
    return String(text?.translate?.() ?? text ?? "");
  }
}
