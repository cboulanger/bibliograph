/** Unit tests of the way through a chapter */
@qx.define.Class()
class Walk extends qx.dev.unit.TestCase {
  /** Notes what the walk asks for */
  setUp() {
    this.log = [];
    this.visible = new Set();
    this.examples = { project: "p", library: "l", second: "s" };
  }

  /**
   * @param {Partial<bibliograph.plugins.demo.api.Step>[]} steps
   * @param {Partial<bibliograph.plugins.demo.api.Chapter>} [chapter]
   * @returns {bibliograph.plugins.demo.Walk}
   */
  create(steps, chapter = {}) {
    const note = text => () => this.log.push(text);
    const complete = steps.map((step, index) => ({ target: [], done: () => false, show: note(`show ${index}`), ...step }));
    this.walk = new bibliograph.plugins.demo.Walk({
      chapter: { id: "test", steps: complete, ...chapter },
      open: async keys => {
        this.log.push(`open ${keys}`);
        return this.examples;
      },
      isVisible: id => this.visible.has(id)
    });
    return this.walk;
  }

  /** Ends the walk of the test */
  tearDown() {
    this.walk?.dispose();
  }

  /**
   * @param {string} expected phase and index of the step
   */
  assertAt(expected) {
    this.assertEquals(expected, `${this.walk.getPhase()} ${this.walk.getIndex()}`);
  }

  /** Each kind of condition */
  async "test the task is done when its condition is fulfilled"() {
    const value = new bibliograph.StateValue();
    value.setValue(false);
    let isDone = false;
    const walk = this.create([{ done: value }, { done: { appears: "a/b" } }, { done: () => isDone }]);
    await walk.start();
    this.assertAt("task 0");
    value.setValue(true);
    this.assertAt("done 0");
    value.setValue(false);
    this.assertAt("done 0");
    await walk.next();
    walk.check();
    this.assertAt("task 1");
    this.visible.add("a/b");
    walk.check();
    this.assertAt("done 1");
    await walk.next();
    isDone = true;
    walk.check();
    this.assertAt("done 2");
    await walk.next();
    this.assertAt("end 2");
    value.dispose();
  }

  /** The user has left out what the next step builds on */
  async "test a step prepares itself only after a skipped one"() {
    const prepare = () => this.log.push("prepare 1");
    const steps = [{ done: () => true }, { prepare }];
    await this.create(steps).start();
    this.assertAt("done 0");
    await this.walk.next();
    this.assertEquals("open ", this.log.join());
    this.walk.dispose();
    this.log = [];
    await this.create([{}, { prepare }]).start();
    await this.walk.next();
    this.assertEquals("open ,prepare 1", this.log.join());
  }

  /** Someone returns to the chapter, or has opened something else */
  async "test the last preparation before a step applies"() {
    const steps = [{}, { prepare: () => this.log.push("prepare 1") }, {}];
    const options = { examples: ["A"], prepare: () => this.log.push("prepare") };
    await this.create(steps, options).start(2);
    this.assertAt("task 2");
    this.assertEquals("open ,prepare 1", this.log.join());
    this.walk.dispose();
    this.log = [];
    await this.create(steps, options).start();
    this.assertEquals("open A,prepare", this.log.join());
  }

  /** The user can try again or skip the step */
  async "test failures have a reason"() {
    let reason = "No answer";
    const show = () => {
      throw new Error("Not now");
    };
    await this.create([{ unavailable: () => reason, show }]).start();
    this.assertAt("failed 0");
    this.assertEquals("No answer", this.walk.getProblem());
    reason = null;
    await this.walk.goThere();
    this.assertAt("task 0");
    await this.walk.show();
    this.assertAt("failed 0");
    this.assertEquals("Not now", this.walk.getProblem());
    await this.walk.next();
    this.assertAt("end 0");
  }

  /** The user is faster than the server */
  async "test an older answer changes nothing"() {
    let answer;
    const slow = new Promise(resolve => {
      answer = resolve;
    });
    const walk = this.create([{ prepare: () => slow }, {}]);
    const start = walk.start();
    await Promise.resolve();
    await walk.next();
    this.assertAt("task 1");
    answer();
    await start;
    this.assertAt("task 1");
  }

  /** What is marked, and what the result is about */
  async "test the target depends on the phase"() {
    let isDone = false;
    const walk = this.create([{ target: ({ library }) => [`tree/${library}`], look: ["result"], done: () => isDone }]);
    this.assertEquals("", walk.getTarget().join());
    await walk.start();
    this.assertEquals("tree/l", walk.getTarget().join());
    isDone = true;
    walk.check();
    this.assertEquals("result", walk.getTarget().join());
  }
}
