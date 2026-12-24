/**
 * An example of a form in a page. The widgets are in `SearchForm.xml`.
 */
qx.Class.define("markupdemo.SearchForm", {
  extend: qxl.markup.Form,

  statics: {
    markup: markupdemo.markup.SearchForm
  },

  events: {
    /** Data is the text */
    search: "qx.event.type.Data"
  },

  members: {
    /** Checks the text and starts the search */
    async search() {
      if (await this.validate()) {
        this.fireDataEvent("search", this.getValues().text);
      }
    }
  }
});
