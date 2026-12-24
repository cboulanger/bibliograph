/**
 * A dialog from an XML file whose outermost element is `window`. See {@link qxl.markup.Form} for the property `markup`.
 *
 * <pre class="javascript">
 * const values = await new myapp.UserDialog().edit({ name: "Ann" }); // null if the user cancels
 * </pre>
 *
 * The markup calls the methods `submit` and `cancel`. Enter in a line of text submits too, Escape cancels.
 */
qx.Class.define("qxl.markup.Dialog", {
  extend: qxl.markup.Form,

  construct() {
    super();
    const widget = this.getWidget();
    if (!(widget instanceof qx.ui.window.Window)) {
      throw new Error(`${this.classname}: the outermost element of a dialog has to be a window`);
    }
    widget.addListener("close", this.cancel, this);
    widget.addListener("appear", this._onAppear, this);
    widget.addListener("keypress", this._onKeyPress, this);
    qx.core.Init.getApplication().getRoot().add(widget);
  },

  properties: {
    /** Whether the dialog is disposed when it was closed. Otherwise it can be opened again, and has to be disposed by its user */
    autoDispose: { check: "Boolean", init: true }
  },

  members: {
    __resolve: null,

    /**
     * Opens the dialog
     *
     * @param values {Map?} initial values of the fields by name
     * @return {Promise<var|null>} what the user has entered, see {@link #getValues}, or null if the user cancels
     */
    edit(values = {}) {
      if (this.__resolve) {
        throw new Error(`${this.classname}: the dialog is already open`);
      }
      this.setValues(values);
      this.getWidget().open();
      return new qx.Promise(resolve => {
        this.__resolve = resolve;
      });
    },

    /**
     * Closes the dialog with the values as result, if they are valid
     *
     * @return {Promise<void>}
     */
    async submit() {
      let isValid = false;
      try {
        isValid = await this.validate();
      } catch (error) {
        // Nobody waits for the result of an event handler, so a bug in a check would stay unnoticed
        window.setTimeout(() => {
          throw error;
        });
      }
      if (isValid && !this.isDisposed()) {
        this.close(this.getValues());
      }
    },

    /** Closes the dialog without a result */
    cancel() {
      this.close(null);
    },

    /**
     * Closes the dialog with any result
     *
     * @param result {var} what {@link #edit} returns
     */
    close(result) {
      const resolve = this.__resolve;
      if (!resolve) {
        return;
      }
      this.__resolve = null;
      this.getWidget().close();
      if (this.getAutoDispose()) {
        // The next dialog can have the same object ID
        this.getQxOwner()?.removeOwnedQxObject(this);
        // The event that has closed the dialog is still being handled
        qx.event.Timer.once(this.dispose, this, 0);
      }
      resolve(result);
    },

    /**
     * Centers the window and sets the focus to the first field
     */
    _onAppear() {
      this.getWidget().center();
      const fields = Object.values(this.getForm().getItems());
      fields.find(field => field.isVisible() && field.isEnabled())?.focus();
    },

    /**
     * @param event {qx.event.type.KeySequence}
     */
    _onKeyPress(event) {
      const key = event.getKeyIdentifier();
      const target = event.getTarget();
      if (key === "Escape") {
        this.cancel();
      } else if (key === "Enter" && target instanceof qx.ui.form.TextField) {
        this.submit();
      }
    }
  },

  destruct() {
    this.__resolve?.(null);
    this.__resolve = null;
  }
});
