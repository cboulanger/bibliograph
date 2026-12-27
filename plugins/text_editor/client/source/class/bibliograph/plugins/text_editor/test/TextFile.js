/* global TextDecoder, TextEncoder */
/**
 * Unit tests of {@link bibliograph.plugins.text_editor.TextFile}
 *
 * @ignore(TextDecoder)
 * @ignore(TextEncoder)
 */
@qx.decorator.Class()
class TextFile extends qx.dev.unit.TestCase {
  /**
   * @param {string|number[]} content text in UTF-8, or bytes
   * @returns {ArrayBuffer}
   */
  bytes(content) {
    return (typeof content === "string" ? new TextEncoder().encode(content) : new Uint8Array(content)).buffer;
  }

  "test names of text files"() {
    const { TextFile } = bibliograph.plugins.text_editor;
    ["a.txt", "A.B.TXT", "notes.md", ".csv"].forEach(name => this.assertTrue(TextFile.isText(name), name));
    ["", "txt", "a.pdf", "a.txt.zip", "page.html", "a."].forEach(name => this.assertFalse(TextFile.isText(name), name));
  }

  "test what is read is written again without changes"() {
    const { TextFile } = bibliograph.plugins.text_editor;
    const texts = ["", "Größe €\n", "one\r\ntwo\r\n", "one\rtwo", "\ufeffone\r\ntwo", "\n\n one \t"];
    for (const text of texts) {
      const content = TextFile.decode(this.bytes(text));
      this.assertFalse(/[\r\ufeff]/.test(content.text), JSON.stringify(text));
      const written = TextFile.encode(content.text, content.format);
      this.assertArrayEquals([...new Uint8Array(this.bytes(text))], [...written], JSON.stringify(text));
    }
  }

  "test different ends of lines become those of most lines"() {
    const { TextFile } = bibliograph.plugins.text_editor;
    const { text, format } = TextFile.decode(this.bytes("a\r\nb\r\nc\nd"));
    this.assertEquals("a\nb\nc\nd", text);
    this.assertEquals("a\r\nb\r\nc\r\nd", new TextDecoder().decode(TextFile.encode(text, format)));
  }

  "test other encodings can only be read"() {
    const { TextFile } = bibliograph.plugins.text_editor;
    const files = { "Größe": [0x47, 0x72, 0xf6, 0xdf, 0x65], "ä\n": [0xff, 0xfe, 0xe4, 0, 0x0d, 0, 0x0a, 0], "ö": [0xfe, 0xff, 0, 0xf6] };
    for (const [text, bytes] of Object.entries(files)) {
      const content = TextFile.decode(this.bytes(bytes));
      this.assertEquals(text, content.text);
      this.assertNull(content.format);
    }
    this.assertNull(TextFile.decode(this.bytes([0x25, 0, 0x01])), "This is no text");
  }
}
