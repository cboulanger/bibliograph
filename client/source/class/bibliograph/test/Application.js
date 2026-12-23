/** Unit tests of {@link bibliograph.Application} */
qx.Class.define("bibliograph.test.Application", {
  extend: qx.dev.unit.TestCase,

  members: {
    "test title is created from its object ID"() {
      const app = new bibliograph.Application();
      const title = app.getQxObject("title");
      this.assertInstance(title, qx.ui.basic.Label);
      this.assertEquals("Bibliograph", title.getValue());
      title.dispose();
    }
  }
});
