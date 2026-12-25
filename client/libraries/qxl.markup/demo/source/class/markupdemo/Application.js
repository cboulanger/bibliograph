/**
 * Shows the examples. The tests use it too.
 */
qx.Class.define("markupdemo.Application", {
  extend: qx.application.Standalone,

  members: {
    /** The form in the page */
    form: null,

    /** @override */
    main() {
      super.main();
      qx.log.appender.Native;
      this.form = new markupdemo.SearchForm();
      this.addOwnedQxObject(this.form, "search");
      this.getRoot().add(this.form.getWidget(), { top: 0, left: 0, right: 0 });

      const button = new qx.ui.form.Button("Edit user");
      button.addListener("execute", async () => {
        const values = await this.openDialog().edit({ name: "Ann", email: "ann@example.org", role: "editor", active: true });
        this.info(JSON.stringify(values));
      });
      this.getRoot().add(button, { top: 60, left: 10 });
    },

    /**
     * @return {markupdemo.UserDialog}
     */
    openDialog() {
      const dialog = new markupdemo.UserDialog();
      this.addOwnedQxObject(dialog, "dialog");
      return dialog;
    }
  }
});
