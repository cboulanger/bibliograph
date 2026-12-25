/**
 * The elements in the namespace `qx`. They are also listed in `markup.json`, from which the compile step takes them; a test
 * compares the two.
 */
qx.Class.define("qxl.markup.Elements", {
  type: "static",

  statics: {
    /** Address of the namespace, as in `markup.json` */
    NAMESPACE: "https://qooxdoo.org/ns/markup",

    /**
     * @return {Map<String, Class>} the class of each element
     */
    getAll() {
      return {
        window: qxl.markup.element.Window,
        vbox: qxl.markup.element.VBox,
        hbox: qxl.markup.element.HBox,
        fields: qxl.markup.element.Fields,
        buttons: qxl.markup.element.Buttons,
        groupbox: qxl.markup.element.GroupBox,
        tabview: qx.ui.tabview.TabView,
        tab: qxl.markup.element.Tab,
        scroll: qx.ui.container.Scroll,
        spacer: qx.ui.core.Spacer,
        label: qx.ui.basic.Label,
        image: qx.ui.basic.Image,
        button: qx.ui.form.Button,
        togglebutton: qx.ui.form.ToggleButton,
        textfield: qx.ui.form.TextField,
        password: qx.ui.form.PasswordField,
        textarea: qx.ui.form.TextArea,
        checkbox: qx.ui.form.CheckBox,
        spinner: qx.ui.form.Spinner,
        slider: qx.ui.form.Slider,
        datefield: qx.ui.form.DateField,
        selectbox: qx.ui.form.SelectBox,
        combobox: qx.ui.form.ComboBox,
        list: qx.ui.form.List,
        radiogroup: qx.ui.form.RadioButtonGroup
      };
    }
  }
});
