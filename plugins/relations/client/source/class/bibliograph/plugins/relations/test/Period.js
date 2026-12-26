/** Unit tests of {@link bibliograph.plugins.relations.Period} */
@qx.decorator.Class()
class Period extends qx.dev.unit.TestCase {
  "test dates"() {
    const { Period } = bibliograph.plugins.relations;
    const type = text => Period.parse(text)?.datatype.split(/[#/]/).at(-1) ?? null;
    const expected = {
      1990: "gYear",
      " 1990-05 ": "gYearMonth",
      "2000-02-29": "date",
      "1990?": "EDTF",
      "1750~": "EDTF",
      "175X": "EDTF",
      "1990-05-XX": "EDTF",
      "1990-13": null,
      "1990-02-30": null,
      "1990-5": null,
      "around 1990": null,
      90: null
    };
    this.assertJsonEquals(expected, Object.fromEntries(Object.keys(expected).map(text => [text, type(text)])));
    this.assertEquals("1990-05", Period.parse(" 1990-05 ").object);
  }

  "test only what the user changes gets another value"() {
    const { Period } = bibliograph.plugins.relations;
    const page = { predicate: "x:page", kind: "text", object: "12", datatype: "", language: "" };
    const [start, ...ends] = ["1990", "1995", "1996"].map((object, index) => ({
      predicate: index ? Period.END : Period.START,
      kind: "text",
      object,
      datatype: "x:year",
      language: ""
    }));
    const before = [page, start, ...ends];
    this.assertEquals("1995 / 1996", Period.text(before, Period.END));
    this.assertJsonEquals(before, Period.change(before, "1990", "1995 / 1996"));
    this.assertJsonEquals([page, start], Period.change(before, "1990", ""));
    this.assertEquals("1997", Period.text(Period.change(before, "1990", "1997"), Period.END));
    this.assertNull(Period.change(before, "1990", "some day"));
  }
}
