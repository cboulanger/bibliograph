/** Unit tests of {@link bibliograph.ui.Slot} */
@qx.decorator.Class({ name: "bibliograph.test.ui.Slot" })
class SlotTest extends qx.dev.unit.TestCase {
  "test shows contributions in order and gives them IDs"() {
    const owner = new qx.ui.container.Composite(new qx.ui.layout.HBox());
    const slot = new bibliograph.ui.Slot(owner);
    const [a, b, c] = ["a", "b-x", "c"].map(id => ({ id, plugin: id[0], widget: new qx.ui.basic.Label(id) }));
    const shown = () => owner.getChildren().map(child => child.getValue()).join();

    slot.show([a, c]);
    slot.show([a, b, c]);
    this.assertEquals("a,b-x,c", shown());
    this.assertIdentical(b.widget, owner.getQxObject("b-x"));

    slot.show([b, c]);
    this.assertEquals("b-x,c", shown());
    this.assertFalse(owner.hasOwnedQxObject("a"));
    this.assertException(() => slot.show([b, c, { id: "other", plugin: "a/extension.js", widget: new qx.ui.basic.Label() }]));
    owner.dispose();
  }
}
