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

  "test uses another container, and hides the frame while there is nothing to show"() {
    const owner = new qx.ui.toolbar.MenuButton("Menu", null, new qx.ui.menu.Menu());
    const slot = new bibliograph.ui.Slot(owner, { container: owner.getMenu(), frame: owner });
    const entry = { id: "a", plugin: "a", widget: new qx.ui.menu.Button("A") };

    slot.show([]);
    this.assertEquals("excluded", owner.getVisibility());
    slot.show([entry]);
    this.assertEquals("visible", owner.getVisibility());
    this.assertIdentical(entry.widget, owner.getQxObject("a"));
    this.assertIdentical(owner.getMenu(), entry.widget.getLayoutParent());
    slot.show([]);
    this.assertEquals("excluded", owner.getVisibility());
    owner.getMenu().dispose();
    owner.dispose();
  }
}
