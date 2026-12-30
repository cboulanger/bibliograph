/** Unit tests of {@link bibliograph.plugins.references.Schema} */
@qx.define.Class()
class Schema extends qx.dev.unit.TestCase {
  "test another type keeps what it can"() {
    const field = (base = null, names = null) => ({ kind: "text", base, names });
    const schema = {
      types: {
        chapter: { fields: ["title", "bookTitle", "pages"], creators: ["author", "editor"] },
        article: { fields: ["title", "publicationTitle"], creators: ["author"] },
        note: { fields: ["note"], creators: [] }
      },
      fields: {
        title: field(),
        bookTitle: field("publicationTitle", "journal"),
        publicationTitle: field(null, "journal"),
        pages: field(),
        note: field()
      }
    };
    const item = {
      type: "chapter",
      fields: { title: "A", bookTitle: "B", pages: "1" },
      pids: { bookTitle: ["urn:x:1"] },
      creators: [{ role: "editor", family: "E" }]
    };
    const { Schema } = bibliograph.plugins.references;
    const article = Schema.convert(schema, item, "article");
    this.assertJsonEquals({ title: "A", publicationTitle: "B" }, article.item.fields);
    this.assertJsonEquals({ publicationTitle: ["urn:x:1"] }, article.item.pids);
    this.assertJsonEquals([{ role: "author", family: "E" }], article.item.creators);
    this.assertArrayEquals(["pages"], article.lost);
    this.assertArrayEquals(["title", "bookTitle", "pages", "creators"], Schema.convert(schema, item, "note").lost);
  }

  "test describes an item in one line"() {
    const { Schema } = bibliograph.plugins.references;
    const schema = { fields: { caseName: { base: "title" }, dateDecided: { base: "date" }, title: { base: null } } };
    const creators = [
      { role: "author", family: "Smith", given: "Jane" },
      { role: "editor", family: "Not shown", given: "" },
      { role: "author", family: "Court", given: "", name: "Supreme Court" }
    ];
    const item = { fields: { caseName: "A v. B", dateDecided: "May 1999" }, creators };
    this.assertEquals("Smith, Jane/Supreme Court (1999): A v. B", Schema.describe(schema, item));
    this.assertEquals("Only a title", Schema.describe(schema, { fields: { title: "Only a title" }, creators: [] }));
    this.assertEquals("", Schema.describe(schema, { fields: {}, creators: [] }));
  }

  "test knows the fields that need more space"() {
    const { Schema } = bibliograph.plugins.references;
    const schema = { fields: { bookTitle: { base: "publicationTitle" }, place: { names: "place" }, volume: { base: null }, title: {}, archive: { names: "organization" }, language: { names: "language" } } };
    const wide = ["title", "bookTitle", "place", "archive", "language", "volume", "unknown"].filter(name => Schema.isWide(schema, name));
    this.assertArrayEquals(["title", "bookTitle", "archive"], wide);
  }
}
