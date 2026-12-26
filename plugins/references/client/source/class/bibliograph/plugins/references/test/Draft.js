/** Unit tests of {@link bibliograph.plugins.references.Draft} */
@qx.decorator.Class({ name: "bibliograph.plugins.references.test.Draft" })
class DraftTest extends qx.dev.unit.TestCase {
  /** Creates a server that somebody else uses too */
  setUp() {
    const item = { key: "A", version: 1, type: "book", fields: { title: "Old", date: "1999" }, pids: {}, creators: [], tags: [] };
    this.stored = item;
    this.questions = [];
    this.answer = "mine";
    this.draft = new bibliograph.plugins.references.Draft({
      item,
      send: async ({ version, fields = {} }) => {
        await null;
        if (fields.title === "bad") {
          return { status: "invalid", current: null, message: "This is bad" };
        }
        if (version !== this.stored.version) {
          return { status: "conflict", current: this.stored, message: "" };
        }
        this.elsewhere(fields);
        return { status: "saved", current: this.stored, message: "" };
      },
      choose: async (...question) => {
        this.questions.push(question);
        return this.answer;
      }
    });
  }

  /**
   * Changes the stored item
   *
   * @param {Record<string, string>} fields
   */
  elsewhere(fields) {
    this.stored = { ...this.stored, version: this.stored.version + 1, fields: { ...this.stored.fields, ...fields } };
  }

  async "test changes of different fields are combined"() {
    this.elsewhere({ date: "2000" });
    await this.draft.change({ "field:title": { from: "Old", to: "New" } });
    this.assertJsonEquals({ title: "New", date: "2000" }, this.stored.fields);
    this.assertEquals(0, this.questions.length);
    this.assertIdentical(this.stored, this.draft.item);
  }

  async "test the user decides about changes of the same field"() {
    this.elsewhere({ title: "Theirs" });
    await this.draft.change({ "field:title": { from: "Old", to: "Mine" } });
    this.assertJsonEquals([["field:title", "Mine", "Theirs"]], this.questions);
    this.assertEquals("Mine", this.stored.fields.title);

    this.elsewhere({ title: "Theirs again" });
    this.answer = "theirs";
    await this.draft.change({ "field:title": { from: "Mine", to: "Mine again" } });
    this.assertEquals("Theirs again", this.stored.fields.title);
    this.assertEquals("Theirs again", this.draft.item.fields.title);
  }

  async "test a change that was loaded while the user was typing"() {
    this.elsewhere({ title: "Theirs" });
    this.assertTrue(this.draft.update(this.stored));
    this.assertFalse(this.draft.update({ ...this.stored, version: 1 }), "An older state was accepted");
    await this.draft.change({ "field:title": { from: "Old", to: "Mine" } });
    this.assertEquals(1, this.questions.length);
  }

  "test another name for an identifier, which does not change the version"() {
    const named = { ...this.stored, names: { publisher: "New name" } };
    this.assertTrue(this.draft.update(named));
    this.assertIdentical(named, this.draft.item);
  }

  async "test the same change by both is no conflict"() {
    this.elsewhere({ title: "Same" });
    await this.draft.change({ "field:title": { from: "Old", to: "Same" } });
    this.assertEquals(0, this.questions.length);
  }

  async "test changes are saved one after the other"() {
    const first = this.draft.change({ "field:title": { from: "Old", to: "bad" } });
    const second = this.draft.change({ "field:date": { from: "1999", to: "2001" } });
    const error = await first.catch(reason => reason);
    this.assertEquals("This is bad", error.message);
    await second;
    this.assertJsonEquals({ title: "Old", date: "2001" }, this.stored.fields);
  }

  "test the difference of two states"() {
    const before = { ...this.stored, pids: { publisher: ["urn:x:1"] } };
    const after = { ...this.stored, type: "map", fields: { title: "Old", edition: "2" }, pids: {} };
    this.assertJsonEquals(
      {
        type: { from: "book", to: "map" },
        "field:date": { from: "1999", to: "" },
        "field:edition": { from: "", to: "2" },
        "pid:publisher": { from: ["urn:x:1"], to: [] }
      },
      bibliograph.plugins.references.Draft.difference(before, after)
    );
  }
}
