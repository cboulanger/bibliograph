/**
 * A form from an XML file, as a part of a page. A subclass names the markup in its static property `markup`: the class that
 * the compiler generates from the file, or the text of the file. Its methods handle events and check fields, and widgets
 * with an `id` are its owned objects.
 */
qx.Class.define("qxl.markup.Form", {
  extend: qx.core.Object,
  include: qx.locale.MTranslation,

  construct() {
    super();
    const markup = this.__findMarkup();
    this.__builder = new qxl.markup.Builder(this);
    this.__widget = this.__builder.build(markup);
  },

  members: {
    __builder: null,
    __widget: null,

    /**
     * @return {qx.ui.core.Widget} the outermost widget, to be added to a container
     */
    getWidget() {
      return this.__widget;
    },

    /**
     * @return {qx.ui.form.Form} the fields and their checks
     */
    getForm() {
      return this.__builder.getForm();
    },

    /**
     * @param name {String} name of the field in the markup
     * @return {qx.ui.core.Widget|null}
     */
    getField(name) {
      return this.__builder.getFields()[name] ?? null;
    },

    /**
     * @return {Map} the value of each field: text, number, date, true or false, for lists the value of the selected option,
     *   and an array for lists with several selected options. Without a value it is null, but "" for text fields
     */
    getValues() {
      const values = {};
      for (const [name, field] of Object.entries(this.__builder.getFields())) {
        if (field.getModelSelection) {
          const selected = field.getModelSelection().toArray();
          values[name] = this.__isMultiple(field) ? [...selected] : selected[0] ?? null;
        } else {
          values[name] = field.getValue() ?? (field instanceof qx.ui.form.AbstractField ? "" : null);
        }
      }
      return values;
    },

    /**
     * @param values {Map} new values by name. Other fields stay as they are, and names without a field are ignored
     */
    setValues(values) {
      for (const [name, field] of Object.entries(this.__builder.getFields())) {
        if (!(name in values)) {
          continue;
        }
        const value = values[name];
        if (!field.getModelSelection) {
          field.setValue(value);
        } else if (this.__isMultiple(field)) {
          field.setModelSelection(value ?? []);
        } else if (value === null || value === undefined) {
          field.resetSelection();
        } else {
          field.setModelSelection([value]);
        }
      }
    },

    /**
     * Checks all fields and marks those with mistakes
     *
     * @return {Promise<Boolean>} whether all are valid
     */
    validate() {
      const manager = this.getForm().getValidationManager();
      return new qx.Promise(resolve => {
        manager.addListenerOnce("complete", () => resolve(manager.getValid()));
        manager.validate();
      });
    },

    /**
     * @param field {qx.ui.core.Widget}
     * @return {Boolean} whether several options can be selected
     */
    __isMultiple(field) {
      return field instanceof qx.ui.form.List && ["multi", "additive"].includes(field.getSelectionMode());
    },

    /**
     * @return {Class|String} the markup of this class or of the nearest superclass that has one
     */
    __findMarkup() {
      for (let clazz = this.constructor; clazz; clazz = Object.getPrototypeOf(clazz.prototype)?.constructor) {
        if (Object.hasOwn(clazz, "markup") && clazz.markup) {
          return clazz.markup;
        }
        if (clazz === qxl.markup.Form) {
          break;
        }
      }
      throw new Error(`${this.classname}: the static property "markup" is missing`);
    }
  },

  destruct() {
    this.getQxOwner()?.removeOwnedQxObject(this);
    if (this.__widget && !this.__widget.isDisposed()) {
      this.__widget.destroy();
    }
    this.__widget = null;
    this._disposeObjects("__builder");
  }
});
