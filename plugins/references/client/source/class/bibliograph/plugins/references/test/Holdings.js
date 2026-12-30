/** Unit tests of {@link bibliograph.plugins.references.Holdings} */
@qx.define.Class()
class Holdings extends qx.dev.unit.TestCase {
  /** @returns {typeof bibliograph.plugins.references.Holdings} */
  get #tested() {
    return bibliograph.plugins.references.Holdings;
  }

  "test entries become statements and entries again"() {
    const { HELD_BY } = this.#tested;
    const cites = { predicate: "x:cites", kind: "item", object: "A", datatype: "", language: "", id: "", subject: "", qualifiers: [] };
    const holdings = [
      { name: "K10plus", pid: "http://example.org/k", callNumber: "A 1", statement: null },
      { name: "Attic", pid: null, callNumber: "", statement: null },
      { name: "", pid: null, callNumber: "", statement: null }
    ];
    const statements = this.#tested.write([cites], holdings);
    this.assertArrayEquals(["x:cites", HELD_BY, HELD_BY], statements.map(({ predicate }) => predicate));
    this.assertArrayEquals(["iri", "text"], statements.slice(1).map(({ kind }) => kind));
    const read = this.#tested.read(statements).map(({ name, pid, callNumber }) => [name, pid, callNumber]);
    this.assertEquals(JSON.stringify([["K10plus", "http://example.org/k", "A 1"], ["Attic", null, ""]]), JSON.stringify(read));
    this.assertEquals(JSON.stringify([cites]), JSON.stringify(this.#tested.write(statements, [])));
  }

  "test what users have added to a statement stays"() {
    const { HELD_BY } = this.#tested;
    const note = { predicate: "x:note", kind: "text", object: "Lent", datatype: "", language: "" };
    const stored = { predicate: HELD_BY, kind: "iri", object: "x:k", datatype: "", language: "", id: "urn:uuid:1", subject: "", qualifiers: [note] };
    const [holding] = this.#tested.read([stored]);
    this.assertEquals("x:k", holding.name);
    const [changed] = this.#tested.write([stored], [{ ...holding, callNumber: "B 2" }]);
    this.assertEquals("urn:uuid:1", changed.id);
    this.assertArrayEquals(["B 2", "Lent"], changed.qualifiers.map(({ object }) => object));
  }
}
