/** Unit tests of {@link bibliograph.Application} */
@qx.decorator.Class({ name: "bibliograph.test.Application" })
class ApplicationTest extends qx.dev.unit.TestCase {
  "test title is created from its object ID"() {
    const app = new bibliograph.Application();
    const title = app.getQxObject("title");
    this.assertInstance(title, qx.ui.basic.Label);
    this.assertEquals("Bibliograph", title.getValue());
    title.dispose();
  }
}
