/* global DOMParser */
/**
 * Builds qooxdoo widgets from markup. Applications normally use {@link qxl.markup.Form} or {@link qxl.markup.Dialog}.
 *
 * @ignore(DOMParser)
 */
qx.Class.define("qxl.markup.Builder", {
  extend: qx.core.Object,

  /**
   * @param owner {qx.core.Object} its methods handle the events and check the fields, and the widgets with an `id` become its
   *   owned objects
   */
  construct(owner) {
    super();
    this.__owner = owner;
    this.__form = new qx.ui.form.Form();
    this.__fields = {};
    this.__listeners = [];
  },

  statics: {
    /** Attributes whose text is translated. The compile step has the same list, see `tool/markup.js` */
    TEXTS: ["label", "caption", "legend", "placeholder", "toolTipText", "invalidMessage", "requiredInvalidMessage"],

    /** Checks from {@link qx.util.Validate} that need no parameters */
    VALIDATORS: ["number", "email", "string", "url", "color"],

    /** Classes of registered elements, by `{namespace}element` */
    __registered: {},

    /**
     * Registers an element for markup that is not compiled. The compiler finds elements in `markup.json` instead.
     *
     * @param namespace {String} address of the namespace
     * @param name {String} name of the element
     * @param clazz {Class} class of the widget. Its constructor must work without arguments
     */
    register(namespace, name, clazz) {
      this.__registered[`{${namespace}}${name}`] = clazz;
    },

    /**
     * @param namespace {String?} address of the namespace
     * @param name {String} name of the element
     * @return {Class|undefined} class of the widget
     */
    __find(namespace, name) {
      if (namespace === qxl.markup.Elements.NAMESPACE) {
        const elements = qxl.markup.Elements.getAll();
        return Object.hasOwn(elements, name) ? elements[name] : undefined;
      }
      return this.__registered[`{${namespace}}${name}`];
    }
  },

  members: {
    __owner: null,
    __form: null,
    __fields: null,
    __elements: null,
    __listeners: null,

    /**
     * @return {qx.ui.form.Form} the form that contains all fields
     */
    getForm() {
      return this.__form;
    },

    /**
     * @return {Map<String, qx.ui.core.Widget>} the fields by name, in the order of the markup
     */
    getFields() {
      return this.__fields;
    },

    /**
     * Builds the widgets
     *
     * @param markup {Class|String} the class that was generated from an XML file, or the text of such a file
     * @return {qx.ui.core.Widget} the outermost widget
     */
    build(markup) {
      const compiled = typeof markup !== "string";
      this.__elements = compiled ? markup.elements() : {};
      const doc = new DOMParser().parseFromString((compiled ? markup.XML : markup).trim(), "text/xml");
      const error = doc.querySelector("parsererror");
      if (error) {
        throw new Error(`Markup: ${error.textContent.split("\n").slice(0, 3).join(" ").trim()}`);
      }
      const widget = this.__build(doc.documentElement);
      // Only now, so that setting up the widgets calls no method
      this.__listeners.forEach(add => add());
      this.__listeners = [];
      return widget;
    },

    /**
     * @param element {Element}
     * @return {qx.ui.core.Widget}
     */
    __build(element) {
      const WidgetClass =
        this.__elements[`{${element.namespaceURI}}${element.localName}`] ??
        qxl.markup.Builder.__find(element.namespaceURI, element.localName);
      if (!WidgetClass) {
        this.__fail(element, `unknown element "${element.nodeName}"`);
      }
      const widget = new WidgetClass();
      const attributes = Array.from(element.attributes).filter(({ name }) => !/^(xmlns|xsi:|xml:)/.test(name));
      // The value has to fit the other properties, for example the maximum
      const isValue = ({ name }) => name === "value";
      for (const { name, value } of [...attributes.filter(a => !isValue(a)), ...attributes.filter(isValue)]) {
        if (name === "id") {
          this.__owner.addOwnedQxObject(widget, value);
        } else if (name.startsWith("on.")) {
          this.__listen(element, widget, name.slice(3), value);
        } else if (!["name", "fieldLabel", "validate"].includes(name) && !name.startsWith("layout.")) {
          this.__setProperty(element, widget, name, value);
        }
      }
      this.__addContent(element, widget);
      this.__addField(element, widget);
      return widget;
    },

    /**
     * Adds the text or the children of an element
     *
     * @param element {Element}
     * @param widget {qx.ui.core.Widget}
     */
    __addContent(element, widget) {
      if (!element.children.length) {
        const text = this.__text(element);
        if (text) {
          const property = ["label", "value"].find(name => qx.Class.hasProperty(widget.constructor, name));
          if (!property) {
            this.__fail(element, "cannot contain text");
          }
          widget.set(property, this.__translate(text));
        }
        return;
      }
      if (typeof widget.add !== "function") {
        this.__fail(element, "cannot contain other elements");
      }
      for (const child of element.children) {
        if (child.localName === "option" && child.namespaceURI === qxl.markup.Elements.NAMESPACE) {
          widget.add(this.__createOption(child, widget));
          continue;
        }
        const content = this.__build(child);
        const label = child.getAttribute("fieldLabel");
        const layout = {};
        for (const { name, value } of child.attributes) {
          if (name.startsWith("layout.")) {
            layout[name.slice("layout.".length)] = value === "" || isNaN(value) ? value : Number(value);
          }
        }
        if (widget instanceof qxl.markup.element.Fields) {
          widget.addRow(content, label ? this.__translate(label) : null, layout.flex);
        } else if (label) {
          this.__fail(child, `"fieldLabel" is only possible directly in "fields"`);
        } else if (Object.keys(layout).length) {
          widget.add(content, layout);
        } else {
          widget.add(content);
        }
      }
    },

    /**
     * @param element {Element}
     * @param parent {qx.ui.core.Widget}
     * @return {qx.ui.core.Widget} an entry of a list, or a radio button
     */
    __createOption(element, parent) {
      const label = this.__translate(this.__text(element));
      const value = element.getAttribute("value") ?? this.__text(element);
      if (parent instanceof qx.ui.form.RadioButtonGroup) {
        return new qx.ui.form.RadioButton(label).set({ model: value });
      }
      return new qx.ui.form.ListItem(label, null, value);
    },

    /**
     * Adds a widget to the form if the element has a `name`
     *
     * @param element {Element}
     * @param widget {qx.ui.core.Widget}
     */
    __addField(element, widget) {
      const name = element.getAttribute("name");
      const check = element.getAttribute("validate");
      if (!name) {
        if (check) {
          this.__fail(element, `"validate" needs a "name"`);
        }
        return;
      }
      if (this.__fields[name]) {
        this.__fail(element, `there are two fields with the name "${name}"`);
      }
      if (!qx.Class.hasInterface(widget.constructor, qx.ui.form.IForm)) {
        this.__fail(element, `"${element.nodeName}" is not a field and cannot have a name`);
      }
      this.__fields[name] = widget;
      const label = element.getAttribute("fieldLabel");
      const validator = check ? this.__createValidator(element, check) : null;
      this.__form.add(widget, label ? this.__translate(label) : name, validator, name, this.__owner);
    },

    /**
     * @param element {Element}
     * @param name {String} a check of qooxdoo or a method of the owner
     * @return {Function|qx.ui.form.validation.AsyncValidator}
     */
    __createValidator(element, name) {
      const isMethod = typeof this.__owner[name] === "function";
      if (!isMethod && !qxl.markup.Builder.VALIDATORS.includes(name)) {
        this.__fail(element, `there is no method "${name}" to validate the field`);
      }
      const check = isMethod ? this.__owner[name].bind(this.__owner) : qx.util.Validate[name]();
      return (value, field) => {
        // qooxdoo leaves the check of required fields to their validator
        if (value === null || value === undefined || value === "") {
          if (field.getRequired()) {
            const message = field.getRequiredInvalidMessage() || this.__form.getValidationManager().getRequiredFieldMessage();
            throw new qx.core.ValidationError("Validation Error", message);
          }
          return undefined;
        }
        return check(value, field);
      };
    },

    /**
     * @param element {Element}
     * @param widget {qx.ui.core.Widget}
     * @param event {String}
     * @param method {String} name of a method of the owner
     */
    __listen(element, widget, event, method) {
      if (typeof this.__owner[method] !== "function") {
        this.__fail(element, `there is no method "${method}" for the event "${event}"`);
      }
      if (!qx.Class.supportsEvent(widget.constructor, event)) {
        this.__fail(element, `unknown event "${event}"`);
      }
      this.__listeners.push(() => widget.addListener(event, this.__owner[method], this.__owner));
    },

    /**
     * @param element {Element}
     * @param widget {qx.ui.core.Widget}
     * @param name {String} name of the property
     * @param text {String} value of the attribute
     */
    __setProperty(element, widget, name, text) {
      const property = qx.Class.getByProperty(widget.constructor, name);
      if (!property) {
        this.__fail(element, `unknown property "${name}"`);
      }
      // For groups such as padding, getPropertyDefinition() of qooxdoo 8.0.0-beta.3 throws an error
      if (property instanceof qx.core.property.GroupProperty) {
        widget.set(name, text.trim().split(/\s+/).map(value => this.__convertPart(element, name, value)));
      } else {
        widget.set(name, this.__convert(element, widget, name, text));
      }
    },

    /**
     * Converts one of the values for a group of properties
     *
     * @param element {Element}
     * @param name {String}
     * @param text {String}
     * @return {Boolean|Number}
     */
    __convertPart(element, name, text) {
      if (["true", "false"].includes(text)) {
        return text === "true";
      }
      if (text === "" || isNaN(text)) {
        this.__fail(element, `"${name}" must consist of numbers, or of "true" and "false"`);
      }
      return Number(text);
    },

    /**
     * Converts the text of an attribute to the type of the property
     *
     * @param element {Element}
     * @param widget {qx.ui.core.Widget}
     * @param name {String}
     * @param text {String}
     * @return {Boolean|Number|String}
     */
    __convert(element, widget, name, text) {
      const { check } = qx.Class.getPropertyDefinition(widget.constructor, name);
      const isNumber =
        /^(Positive)?(Integer|Number)$|^Float$/.test(check) ||
        (name === "value" && qx.Class.hasInterface(widget.constructor, qx.ui.form.INumberForm));
      if (isNumber) {
        if (text.trim() === "" || isNaN(text)) {
          this.__fail(element, `"${name}" must be a number, not "${text}"`);
        }
        return Number(text);
      }
      if (check === "Boolean") {
        if (!["true", "false"].includes(text)) {
          this.__fail(element, `"${name}" must be "true" or "false", not "${text}"`);
        }
        return text === "true";
      }
      return qxl.markup.Builder.TEXTS.includes(name) ? this.__translate(text) : text;
    },

    /**
     * @param element {Element}
     * @return {String} its text, with single spaces instead of line breaks
     */
    __text(element) {
      return element.textContent.trim().split(/\s+/).join(" ");
    },

    /**
     * Translates a text that the compile step has registered. The compiler warns if `tr()` is called with a variable
     *
     * @param text {String}
     * @return {qx.locale.LocalizedString|String}
     */
    __translate(text) {
      return qx.locale.Manager.getInstance().translate(text, []);
    },

    /**
     * @param element {Element} where the mistake is
     * @param message {String}
     */
    __fail(element, message) {
      const path = [];
      for (let each = element; each?.nodeType === 1; each = each.parentNode) {
        const name = each.getAttribute("id") ?? each.getAttribute("name");
        path.unshift(name ? `${each.nodeName} "${name}"` : each.nodeName);
      }
      throw new Error(`Markup: ${path.join(" > ")}: ${message}`);
    }
  },

  destruct() {
    this._disposeObjects("__form");
    this.__owner = null;
    this.__fields = null;
    this.__elements = null;
    this.__listeners = null;
  }
});
