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

  "test both dates are shown if two users have entered different ones"() {
    const { Period } = bibliograph.plugins.relations;
    const ends = ["1995", "1996"].map(object => ({ predicate: Period.END, kind: "text", object, datatype: "", language: "" }));
    this.assertEquals("1995 / 1996", Period.text(ends, Period.END));
    this.assertEquals("", Period.text(ends, Period.START));
  }
}
