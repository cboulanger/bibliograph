/* global Blob */
/**
 * Unit tests of {@link bibliograph.io.Server}
 *
 * @ignore(Blob)
 */
@qx.decorator.Class({ name: "bibliograph.test.io.Server" })
class ServerTest extends qx.dev.unit.TestCase {
  /** @type {Array<[number, unknown]>} answers of the simulated server, after the API description */
  #answers = [];

  /** Creates a client for a simulated server with three routes */
  setUp() {
    this.requests = [];
    this.asked = [];
    this.ended = 0;
    const parameters = [
      { name: "library", in: "path" },
      { name: "tag", in: "query" }
    ];
    const paths = {
      "/items/{library}": { get: { operationId: "test.list", parameters }, post: { operationId: "test.add", parameters } }
    };
    this.server = new bibliograph.io.Server({
      fetch: async (url, { method, headers, body }) => {
        if (url.endsWith("openapi.json")) {
          return ServerTest.#response(200, { paths });
        }
        this.sent = { type: headers["Content-Type"], body };
        this.requests.push([method, url, body].filter(Boolean).join(" "));
        return ServerTest.#response(...this.#answers.shift());
      },
      onSecretRequired: async ({ service }) => this.asked.push(service) === 1,
      onSessionEnded: () => this.ended++
    });
  }

  async "test requests"() {
    this.#answers = [[200, [1]], [204, null], [200, []]];
    this.assertArrayEquals([1], await this.server.call("test.list", { library: "a/b $&", tag: "x&y" }));
    this.assertNull(await this.server.call("test.add", { library: "a", body: { text: "ä" } }));
    await this.server.call("test.list", { library: "a", tag: ["x", "y"] });
    this.assertArrayEquals(
      ["GET /items/a%2Fb%20%24%26?tag=x%26y", "POST /items/a {\"text\":\"ä\"}", "GET /items/a?tag=x&tag=y"],
      this.requests
    );
  }

  async "test files and addresses"() {
    this.#answers = [[200, null], [200, null]];
    const file = new Blob(["%PDF"], { type: "application/pdf" });
    await this.server.call("test.add", { library: "a", body: file });
    this.assertEquals("application/pdf", this.sent.type);
    this.assertIdentical(file, this.sent.body);
    await this.server.call("test.add", { library: "a", body: new Blob(["?"]) });
    this.assertEquals("application/octet-stream", this.sent.type);
    this.assertEquals("/items/a%2Fb?tag=x", await this.server.address("test.list", { library: "a/b", tag: "x" }));
    let problem = null;
    await this.server.address("test.add", { library: "a" }).catch(error => (problem = error));
    this.assertMatch(problem.message, /cannot be opened as a link/);
  }

  async "test mistakes in calls"() {
    this.assertMatch((await this.failingCall("test.unknown")).message, /no operation "test.unknown"/);
    this.assertMatch((await this.failingCall("test.list")).message, /needs a value for {library}/);
    this.assertMatch((await this.failingCall("test.list", { library: "a", typo: 1 })).message, /no parameter "typo"/);
    this.assertEquals(0, this.requests.length);
  }

  async "test errors"() {
    this.#answers = [
      [404, { code: "not_found", message: "Nothing here" }],
      [409, { detail: { code: "jobqueue.x", message: "Busy" } }],
      [500, null],
      [401, { code: "not_logged_in", message: "Please log in" }]
    ];
    const errors = [];
    for (let i = 0; i < 4; i++) {
      const { status, code, message } = await this.failingCall("test.list", { library: "a" });
      errors.push(`${status} ${code} ${message}`);
    }
    this.assertArrayEquals(
      [
        "404 not_found Nothing here",
        "409 jobqueue.x Busy",
        "500 error The server has answered with the error 500",
        "401 not_logged_in Please log in"
      ],
      errors
    );
    this.assertEquals(1, this.ended);
  }

  async "test asks for a missing secret once and repeats the request"() {
    const missing = [428, { code: "secret_required", message: "Missing", service: "x" }];
    this.#answers = [missing, [200, "ok"]];
    this.assertEquals("ok", await this.server.call("test.list", { library: "a" }));
    this.#answers = [missing];
    this.assertEquals(428, (await this.failingCall("test.list", { library: "a" })).status);
    this.assertEquals(3, this.requests.length);
  }

  /**
   * Makes a call that has to fail
   *
   * @param {string} operation
   * @param {Record<string, unknown>} [parameters]
   * @returns {Promise<Error>}
   */
  async failingCall(operation, parameters) {
    try {
      await this.server.call(operation, parameters);
    } catch (error) {
      return error;
    }
    throw new Error("The call did not fail");
  }

  /**
   * @param {number} status
   * @param {unknown} content
   * @returns {Partial<Response>}
   */
  static #response(status, content) {
    return {
      ok: status < 400,
      status,
      headers: new Map([["content-type", content === null ? "" : "application/json"]]),
      text: async () => (content === null ? "" : JSON.stringify(content))
    };
  }
}
