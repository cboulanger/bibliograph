/* global AbortController */
/**
 * Unit tests of the address and its parts
 *
 * @ignore(AbortController)
 */
@qx.define.Class()
class UrlState extends qx.dev.unit.TestCase {
  /** Creates parts that note what is opened */
  setUp() {
    this.opened = [];
    this.reported = [];
    this.values = {};
  }

  /**
   * @param {string[]} ids of the contributions
   * @param {Record<string, {needs?: string[], enabled?: boolean, open?: Function}>} [options]
   * @returns {bibliograph.plugins.url_state.Parts}
   */
  create(ids, options = {}) {
    const contributions = ids.map(id => {
      const part = (this.values[id] = new bibliograph.AddressPart());
      const open = (value, { signal }) => {
        this.opened.push(`${id}:${value}`);
        return options[id]?.open?.(signal);
      };
      return { id, part, open };
    });
    const known = [...new Set(ids)].filter(id => id !== "unknown");
    const descriptions = known.map(id => ({ id, needs: options[id]?.needs ?? [], enabled: options[id]?.enabled ?? true }));
    return new bibliograph.plugins.url_state.Parts(contributions, descriptions, message => this.reported.push(message));
  }

  /** Values can contain the characters that separate them */
  "test addresses lead back to the same values"() {
    const { Address } = bibliograph.plugins.url_state;
    const values = new Map([["library", "books"], ["search", "a&b=c #50% größe+1"]]);
    const hash = Address.replace("", new Set(), values);
    this.assertJsonEquals([...values], [...Address.parse(hash)]);
    this.assertEquals("", Address.replace(hash, new Set(["library", "search"]), new Map()));
  }

  /** Others follow them, such as the manual */
  "test other parameters stay as they are"() {
    const { Address } = bibliograph.plugins.url_state;
    const hash = Address.replace("#manual=a/b.md:c%20d&item=A&x", new Set(["item", "library"]), new Map([["library", "books"]]));
    this.assertEquals("#library=books&manual=a/b.md:c%20d&x", hash);
  }

  /** Users can enter anything */
  "test invalid addresses"() {
    const { Address } = bibliograph.plugins.url_state;
    this.assertJsonEquals([["b", "1=2"]], [...Address.parse("#a=%&b=1=2&c=&&d")]);
    this.assertEquals(0, Address.parse("").size);
  }

  /** A folder without its library would be ambiguous */
  "test values that need others"() {
    const parts = this.create(["library", "item", "page", "off"], { item: { needs: ["library"] }, page: { needs: ["item"] }, off: { enabled: false } });
    Object.entries(this.values).forEach(([id, part]) => part.setValue(`${id}1`));
    this.assertJsonEquals([["library", "library1"], ["item", "item1"], ["page", "page1"]], [...parts.getValues()]);
    this.values.item.setValue(null);
    this.assertJsonEquals([["library", "library1"]], [...parts.getValues()]);
    this.assertTrue(parts.getIds().has("off"));
    this.assertFalse(parts.concerns(new Map([["off", "1"]])));
  }

  /** A mistake in one plugin does not affect the others */
  "test contributions with mistakes"() {
    const parts = this.create(["a", "unknown", "a"]);
    this.assertJsonEquals(["a"], [...parts.getIds()]);
    this.assertEquals(2, this.reported.length);
  }

  /** Parts that need one that has failed are left out */
  async "test opening a link"() {
    const fail = async () => {
      throw new Error("No access");
    };
    const parts = this.create(["project", "library", "item", "page"], { library: { open: fail }, item: { needs: ["library"] }, page: { needs: ["item"] } });
    const problems = await parts.open(new Map([["library", "x"], ["item", "A"], ["page", "notes"]]), new AbortController().signal);
    this.assertJsonEquals(["project:null", "library:x"], this.opened);
    this.assertJsonEquals(["No access"], problems);
  }

  /** The second one counts */
  async "test another link ends the first one"() {
    const controller = new AbortController();
    const parts = this.create(["library", "item"], {
      library: {
        open: async () => {
          controller.abort();
          throw new Error("Aborted");
        }
      }
    });
    this.assertJsonEquals([], await parts.open(new Map([["library", "x"]]), controller.signal));
    this.assertJsonEquals(["library:x"], this.opened);
  }
}
