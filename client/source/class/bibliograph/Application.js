/**
 * The Bibliograph client. Shows only the application name until the core is implemented.
 *
 * The object ID of the application is `application`, which is fixed by qx.core.Id.
 *
 * @asset(bibliograph/*)
 */
@qx.decorator.Class({ name: "bibliograph.Application" })
class Application extends qx.application.Standalone {
  /** @override */
  main() {
    super.main();
    if (qx.core.Environment.get("qx.debug")) {
      qx.log.appender.Native;
    }
    this.getRoot().add(this.getQxObject("title"), { left: 20, top: 20 });
  }

  /**
   * The application name
   *
   * @returns {qx.ui.basic.Label}
   */
  @qx.decorator.Object()
  title() {
    return new qx.ui.basic.Label("Bibliograph");
  }
}
