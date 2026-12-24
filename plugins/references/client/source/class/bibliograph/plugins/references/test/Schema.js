/** Unit tests of {@link bibliograph.plugins.references.Schema} */
@qx.decorator.Class({ name: "bibliograph.plugins.references.test.Schema" })
class SchemaTest extends qx.dev.unit.TestCase {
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
      pids: { bookTitle: "urn:x:1" },
      creators: [{ role: "editor", family: "E" }]
    };
    const { Schema } = bibliograph.plugins.references;
    const article = Schema.convert(schema, item, "article");
    this.assertJsonEquals({ title: "A", publicationTitle: "B" }, article.item.fields);
    this.assertJsonEquals({ publicationTitle: "urn:x:1" }, article.item.pids);
    this.assertJsonEquals([{ role: "author", family: "E" }], article.item.creators);
    this.assertArrayEquals(["pages"], article.lost);
    this.assertArrayEquals(["title", "bookTitle", "pages", "creators"], Schema.convert(schema, item, "note").lost);
  }
}
