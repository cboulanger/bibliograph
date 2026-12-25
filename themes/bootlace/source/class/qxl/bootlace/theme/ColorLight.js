/**
 * Colors of the light version. {@link qxl.bootlace.theme.ColorDark} has the same names.
 * All values are literal: a reference to `background` would mean the system color of CSS.
 */
qx.Theme.define("qxl.bootlace.theme.ColorLight", {
  colors: {
    // Areas. The application is the ground on which panes lie; popups, menus and windows are raised
    "background-application": "#f5f6f8",
    background: "#ffffff",
    "background-pane": "#ffffff",
    "background-header": "#f8f9fa",
    "background-disabled": "#f1f3f5",
    overlay: "#0f1720",

    // States of rows, menu entries and buttons without a frame
    "background-hovered": "#eef1f4",
    "background-pressed": "#e1e6eb",
    "background-selected": "#dbe9ff",
    "background-selected-hovered": "#c9deff",

    // Text
    text: "#212529",
    "text-muted": "#59636e",
    "text-disabled": "#949ca5",
    "text-placeholder": "#6b747e",
    "text-selected": "#0a2f6b",
    link: "#0a58ca",

    // Borders
    border: "#dcdfe4",
    "border-input": "#c2c8d0",
    "border-input-hovered": "#98a1ab",
    focus: "#2f7bf6",

    // Buttons and other parts in the main color
    primary: "#0b63e5",
    "primary-hovered": "#0a56c7",
    "primary-pressed": "#084aac",
    "primary-disabled": "#a9c8f7",
    "text-on-primary": "#ffffff",
    "text-disabled-on-primary": "#ffffff",
    checked: "#0b63e5",

    // Errors
    invalid: "#c42b38",
    "invalid-background": "#c42b38",
    "text-on-invalid": "#ffffff",

    // Tooltips
    tooltip: "#2b3035",
    "tooltip-text": "#ffffff",

    // Shadows
    shadow: "rgba(15, 23, 32, 0.14)",
    "shadow-strong": "rgba(15, 23, 32, 0.24)",

    // Scroll bars
    "scrollbar-knob": "#c5cad1",
    "scrollbar-knob-hovered": "#98a1ab",

    // qooxdoo's table reads these names
    "table-header-cell": "#f8f9fa",
    "table-row-background-focused-selected": "#c9deff",
    "table-row-background-focused": "#eef1f4",
    "table-row-background-selected": "#dbe9ff",
    "table-row-background-even": "#ffffff",
    "table-row-background-odd": "#ffffff",
    "table-row-selected": "#0a2f6b",
    "table-row": "#212529",
    "table-row-line": "#eceef1",
    "table-column-line": "transparent",

    // qooxdoo's progressive widgets read these names
    "progressive-table-header": "#f8f9fa",
    "progressive-table-row-background-even": "#ffffff",
    "progressive-table-row-background-odd": "#f8f9fa",
    "progressive-progressbar-background": "#e1e6eb",
    "progressive-progressbar-indicator-done": "#0b63e5",
    "progressive-progressbar-indicator-undone": "#e1e6eb",
    "progressive-progressbar-percent-background": "#ffffff",
    "progressive-progressbar-percent-text": "#212529"
  }
});
