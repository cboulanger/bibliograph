/** Unit tests of what is remembered of each chapter */
@qx.define.Class()
class Progress extends qx.dev.unit.TestCase {
  /** Two chapters */
  setUp() {
    this.first = { id: "first", steps: [{}, {}, {}] };
    this.second = { id: "second", version: 2, steps: [{}] };
  }

  "test a chapter continues where the user has stopped"() {
    const { Progress } = bibliograph.plugins.demo;
    this.assertJsonEquals({ state: "open", step: 0 }, Progress.of({}, this.first));
    this.assertJsonEquals({ state: "stopped", step: 2 }, Progress.of(Progress.entry(this.first, 2, false), this.first));
    this.assertJsonEquals({ state: "completed", step: 0 }, Progress.of(Progress.entry(this.first, 2, true), this.first));
    // It has fewer steps now
    this.assertJsonEquals({ state: "open", step: 0 }, Progress.of(Progress.entry(this.first, 3, false), this.first));
  }

  "test a new version is offered again"() {
    const { Progress } = bibliograph.plugins.demo;
    const values = Progress.entry({ id: "second" }, 0, true);
    this.assertEquals("new", Progress.of(values, this.second).state);
    const stopped = Progress.entry({ id: "second" }, 1, false);
    this.assertEquals("open", Progress.of(stopped, this.second).state);
  }

  "test the next chapter is one that is not completed"() {
    const { Progress } = bibliograph.plugins.demo;
    const chapters = [this.first, this.second];
    this.assertEquals("first", Progress.next(chapters, {}).id);
    this.assertEquals("second", Progress.next(chapters, {}, "first").id);
    this.assertEquals("first", Progress.next(chapters, {}, "second").id);
    const values = { ...Progress.entry(this.first, 0, true), ...Progress.entry(this.second, 0, true) };
    this.assertNull(Progress.next(chapters, values));
  }
}
