/**
 * The Bibliograph client. Shows only the application name until the core is implemented.
 *
 * Written with qx.Class.define because the compiler of qooxdoo 8.0.0-beta.3 rejects
 * files that contain only an ES6 class.
 *
 * The object ID of the application is `application`, which is fixed by qx.core.Id.
 *
 * @asset(bibliograph/*)
 */
qx.Class.define("bibliograph.Application", {
  extend: qx.application.Standalone,

  members: {
    /** @override */
    main() {
      super.main();
      if (qx.core.Environment.get("qx.debug")) {
        qx.log.appender.Native;
      }
      this.getRoot().add(this.getQxObject("title"), { left: 20, top: 20 });
    },

    /** @override */
    _createQxObjectImpl(id) {
      switch (id) {
        case "title":
          return new qx.ui.basic.Label("Bibliograph");
      }
      return super._createQxObjectImpl(id);
    }
  }
});
