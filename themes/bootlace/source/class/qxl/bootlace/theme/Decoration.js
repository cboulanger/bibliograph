/**
 * Borders, corners and shadows. All colors are names, so both versions share this class.
 *
 * The mark of the focus is drawn inside the widget, because containers cut off what is outside.
 *
 * @asset(qxl/bootlace/boolean-true.svg)
 * @asset(qxl/bootlace/boolean-false.svg)
 */
qx.Theme.define("qxl.bootlace.theme.Decoration", {
  aliases: {
    decoration: "qx/decoration/Simple",
    // Cells of tables can show only images, no icons of a font. The colors of these fit both versions
    "decoration/table/boolean-true.png": "qxl/bootlace/boolean-true.svg",
    "decoration/table/boolean-false.png": "qxl/bootlace/boolean-false.svg"
  },

  decorations: {
    // Lines and boxes
    main: { style: { width: 1, color: "border" } },
    "border-top": { style: { widthTop: 1, colorTop: "border" } },
    "border-right": { style: { widthRight: 1, colorRight: "border" } },
    "border-bottom": { style: { widthBottom: 1, colorBottom: "border" } },
    "border-left": { style: { widthLeft: 1, colorLeft: "border" } },
    "separator-horizontal": { include: "border-left" },
    "separator-vertical": { include: "border-top" },
    box: { style: { width: 1, color: "border", radius: 6 } },
    "drag-frame": { style: { width: 2, color: "focus", radius: 6 } },

    // Raised parts
    popup: {
      style: {
        width: 1,
        color: "border",
        radius: 6,
        shadowVerticalLength: 4,
        shadowBlurRadius: 14,
        shadowColor: "shadow"
      }
    },
    tooltip: { style: { radius: 4, shadowVerticalLength: 2, shadowBlurRadius: 6, shadowColor: "shadow" } },
    window: {
      style: {
        width: 1,
        color: "border",
        radius: 8,
        shadowVerticalLength: 6,
        shadowBlurRadius: 20,
        shadowColor: "shadow"
      }
    },
    "window-active": {
      include: "window",
      style: { shadowVerticalLength: 12, shadowBlurRadius: 36, shadowColor: "shadow-strong" }
    },
    "window-maximized": { style: {} },
    "window-caption": { include: "border-bottom" },

    // Fields
    field: {
      style: { width: 1, color: "border-input", radius: 4, backgroundColor: "background" }
    },
    "field-hovered": { include: "field", style: { color: "border-input-hovered" } },
    "field-focused": {
      include: "field",
      style: { color: "focus", inset: true, shadowLength: 0, shadowSpreadRadius: 1, shadowColor: "focus" }
    },
    "field-invalid": { include: "field", style: { color: "invalid" } },
    "field-invalid-focused": {
      include: "field-focused",
      style: { color: "invalid", shadowColor: "invalid" }
    },
    "field-disabled": { include: "field", style: { color: "border", backgroundColor: "background-disabled" } },

    // Buttons
    button: {
      style: {
        width: 1,
        color: "border-input",
        radius: 4,
        backgroundColor: "background",
        transitionProperty: ["background-color", "border-color"],
        transitionDuration: "0.1s"
      }
    },
    "button-hovered": {
      include: "button",
      style: { backgroundColor: "background-hovered", color: "border-input-hovered" }
    },
    "button-pressed": {
      include: "button",
      style: { backgroundColor: "background-pressed", color: "border-input-hovered" }
    },
    "button-checked": {
      include: "button",
      style: { backgroundColor: "background-selected", color: "focus" }
    },
    "button-focused": {
      include: "button",
      style: { color: "focus", inset: true, shadowLength: 0, shadowSpreadRadius: 1, shadowColor: "focus" }
    },
    "button-invalid": { include: "button", style: { color: "invalid" } },
    "button-disabled": {
      include: "button",
      style: { backgroundColor: "background-disabled", color: "border" }
    },

    // The two halves of a split button
    "button-left": { include: "button", style: { radius: [4, 0, 0, 4] } },
    "button-hovered-left": { include: "button-hovered", style: { radius: [4, 0, 0, 4] } },
    "button-pressed-left": { include: "button-pressed", style: { radius: [4, 0, 0, 4] } },
    "button-checked-left": { include: "button-checked", style: { radius: [4, 0, 0, 4] } },
    "button-focused-left": { include: "button-focused", style: { radius: [4, 0, 0, 4] } },
    "button-invalid-left": { include: "button-invalid", style: { radius: [4, 0, 0, 4] } },
    "button-disabled-left": { include: "button-disabled", style: { radius: [4, 0, 0, 4] } },
    "button-right": { include: "button", style: { radius: [0, 4, 4, 0] } },
    "button-hovered-right": { include: "button-hovered", style: { radius: [0, 4, 4, 0] } },
    "button-pressed-right": { include: "button-pressed", style: { radius: [0, 4, 4, 0] } },
    "button-checked-right": { include: "button-checked", style: { radius: [0, 4, 4, 0] } },
    "button-focused-right": { include: "button-focused", style: { radius: [0, 4, 4, 0] } },
    "button-invalid-right": { include: "button-invalid", style: { radius: [0, 4, 4, 0] } },
    "button-disabled-right": { include: "button-disabled", style: { radius: [0, 4, 4, 0] } },

    // The main action of a form
    "primary-button": { include: "button", style: { backgroundColor: "primary", color: "primary" } },
    "primary-button-hovered": {
      include: "primary-button",
      style: { backgroundColor: "primary-hovered", color: "primary-hovered" }
    },
    "primary-button-pressed": {
      include: "primary-button",
      style: { backgroundColor: "primary-pressed", color: "primary-pressed" }
    },
    "primary-button-focused": {
      include: "primary-button",
      style: { inset: true, shadowLength: 0, shadowSpreadRadius: 2, shadowColor: "background-selected" }
    },
    "primary-button-disabled": {
      include: "primary-button",
      style: { backgroundColor: "primary-disabled", color: "primary-disabled" }
    },

    // Buttons without a frame: in tool bars, menu bars and captions
    "flat-button": {
      style: {
        width: 1,
        color: "transparent",
        radius: 4,
        transitionProperty: ["background-color"],
        transitionDuration: "0.1s"
      }
    },
    "flat-button-hovered": { include: "flat-button", style: { backgroundColor: "background-hovered" } },
    "flat-button-pressed": { include: "flat-button", style: { backgroundColor: "background-pressed" } },
    "flat-button-checked": { include: "flat-button", style: { backgroundColor: "background-selected" } },
    "flat-button-focused": { include: "flat-button", style: { color: "focus" } },
    tag: { style: { width: 1, color: "border", radius: 10, backgroundColor: "background-hovered" } },

    // Entries of lists, trees and menus
    item: { style: { width: 1, color: "transparent", radius: 4 } },
    "item-hovered": { include: "item", style: { backgroundColor: "background-hovered" } },
    "item-selected": { include: "item", style: { backgroundColor: "background-selected" } },
    "item-lead": { include: "item", style: { color: "focus" } },
    "item-selected-lead": { include: "item-selected", style: { color: "focus" } },
    "item-dragover": { include: "item", style: { color: "focus", backgroundColor: "background-hovered" } },

    // The mark of the focus around check boxes and radio buttons
    "check-focused": { style: { radius: 3, shadowLength: 0, shadowSpreadRadius: 2, shadowColor: "background-selected-hovered" } },
    "radio-focused": { style: { radius: 8, shadowLength: 0, shadowSpreadRadius: 2, shadowColor: "background-selected-hovered" } },

    // Scroll bars, sliders and progress
    "scroll-knob": { style: { radius: 4, backgroundColor: "scrollbar-knob" } },
    "scroll-knob-hovered": { style: { radius: 4, backgroundColor: "scrollbar-knob-hovered" } },
    "slider-knob": { style: { radius: 8, backgroundColor: "primary" } },
    "slider-knob-disabled": { style: { radius: 8, backgroundColor: "primary-disabled" } },
    progressbar: { style: { radius: 4, backgroundColor: "background-pressed" } },
    "progressbar-progress": { style: { radius: 4, backgroundColor: "primary" } },
    "progressbar-progress-disabled": { style: { radius: 4, backgroundColor: "primary-disabled" } },

    // Tabs
    "tab-top": { style: { widthBottom: 2, colorBottom: "transparent" } },
    "tab-top-hovered": { style: { widthBottom: 2, colorBottom: "border-input" } },
    "tab-top-checked": { style: { widthBottom: 2, colorBottom: "checked" } },
    "tab-bottom": { style: { widthTop: 2, colorTop: "transparent" } },
    "tab-bottom-hovered": { style: { widthTop: 2, colorTop: "border-input" } },
    "tab-bottom-checked": { style: { widthTop: 2, colorTop: "checked" } },
    "tab-left": { style: { widthRight: 2, colorRight: "transparent" } },
    "tab-left-hovered": { style: { widthRight: 2, colorRight: "border-input" } },
    "tab-left-checked": { style: { widthRight: 2, colorRight: "checked" } },
    "tab-right": { style: { widthLeft: 2, colorLeft: "transparent" } },
    "tab-right-hovered": { style: { widthLeft: 2, colorLeft: "border-input" } },
    "tab-right-checked": { style: { widthLeft: 2, colorLeft: "checked" } },

    // Tables. The mark of the focused cell has the same name in all themes of qooxdoo
    "table-scroller-focus-indicator": { style: { width: 1, color: "focus" } },
    "table-header-cell": { include: "border-right" },
    "table-header-cell-hovered": { include: "border-right", style: { backgroundColor: "background-hovered" } },

    // Days
    "datechooser-day": { style: { width: 1, color: "transparent", radius: 4 } },
    "datechooser-today": { include: "datechooser-day", style: { color: "focus" } },
    "datechooser-selected": { include: "datechooser-day", style: { backgroundColor: "primary", color: "primary" } },
    "datechooser-selected-disabled": {
      include: "datechooser-day",
      style: { backgroundColor: "primary-disabled", color: "primary-disabled" }
    }
  }
});
