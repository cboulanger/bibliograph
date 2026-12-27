/** Unit tests of {@link bibliograph.plugins.preferences.Columns} */
@qx.decorator.Class()
class Columns extends qx.dev.unit.TestCase {
  /** Fixed columns keep pixels, the others share what remains */
  "test widths after a change"() {
    const { Columns } = bibliograph.plugins.preferences;
    const pixels = new Map([[0, 100], [1, 500], [2, 80]]);
    this.assertArrayEquals(["100*", "500*", 80], Columns.measure(["1*", "2*", 60], pixels));
  }

  /** A hidden column would be tiny beside the others otherwise */
  "test hidden columns keep their proportion"() {
    const { Columns } = bibliograph.plugins.preferences;
    const pixels = new Map([[0, 200], [2, 400]]);
    this.assertArrayEquals(["200*", "400*", "400*", 110], Columns.measure(["1*", "2*", "2*", 110], pixels));
  }

  /** The table may have changed since the user has arranged it */
  "test stored columns are combined with those of the table"() {
    const { Columns } = bibliograph.plugins.preferences;
    const columns = [
      { id: "title", visible: true, width: "2*" },
      { id: "year", visible: true, width: 60 },
      { id: "new", visible: false, width: 110 }
    ];
    const stored = [
      { id: "year", visible: false, width: 70 },
      { id: "gone", visible: true, width: 10 },
      { id: "title", visible: true, width: "300*" }
    ];
    const expected = [
      { id: "year", visible: false, width: 70 },
      { id: "title", visible: true, width: "300*" },
      { id: "new", visible: false, width: 110 }
    ];
    this.assertEquals(JSON.stringify(expected), JSON.stringify(Columns.combine(stored, columns)));
  }

  /** Other values than expected change nothing */
  "test wrong values are ignored"() {
    const { Columns } = bibliograph.plugins.preferences;
    const columns = [{ id: "title", visible: true, width: "2*" }];
    const check = stored => this.assertEquals(JSON.stringify(columns), JSON.stringify(Columns.combine(stored, columns)));
    check("title");
    check([null, 3, { id: "title", visible: "no", width: "-1*" }]);
    check([{ id: "title", visible: false, width: "2*" }]);
  }
}
