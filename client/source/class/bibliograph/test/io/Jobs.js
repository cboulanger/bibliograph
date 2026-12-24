/** Unit tests of {@link bibliograph.io.Jobs} */
@qx.decorator.Class({ name: "bibliograph.test.io.Jobs" })
class JobsTest extends qx.dev.unit.TestCase {
  /** Creates jobs whose present state is in `this.job` */
  setUp() {
    this.job = { seq: 1, status: "active", progress: { value: 0 } };
    this.jobs = new bibliograph.io.Jobs(async () => this.job);
  }

  async "test progress and result"() {
    const values = [];
    const result = this.jobs.wait("a", { onProgress: ({ value }) => values.push(value) });
    this.jobs.update({ job_id: "a", seq: 3, status: "active", progress: { value: 50 } });
    this.jobs.update({ job_id: "b", seq: 4, status: "done", result: "other" });
    // The answer about the beginning arrives late and does not count
    await Promise.resolve();
    this.jobs.update({ job_id: "a", seq: 5, status: "done", result: "own" });
    this.assertEquals("own", await result);
    this.assertArrayEquals([50], values);
  }

  async "test a job that has ended before"() {
    this.job = { seq: 5, status: "done", result: 1 };
    this.assertEquals(1, await this.jobs.wait("a"));
  }

  async "test missed events"() {
    const result = this.jobs.wait("a");
    await new Promise(resolve => setTimeout(resolve));
    this.job = { seq: 5, status: "done", result: 1 };
    this.jobs.askAgain();
    this.assertEquals(1, await result);
  }

  async "test failure"() {
    this.job = { seq: 5, status: "error", error: { message: "No space" } };
    let message = "";
    await this.jobs.wait("a").catch(error => (message = error.message));
    this.assertEquals("No space", message);
  }
}
