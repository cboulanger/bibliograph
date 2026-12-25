/**
 * Colors of the dark version. {@link qxl.bootlace.theme.ColorLight} has the same names.
 * All values are literal: a reference to `background` would mean the system color of CSS.
 */
qx.Theme.define("qxl.bootlace.theme.ColorDark", {
  colors: {
    // Areas. The application is the ground on which panes lie; popups, menus and windows are raised
    "background-application": "#15171b",
    background: "#1d2025",
    "background-pane": "#262a31",
    "background-header": "#23272d",
    "background-disabled": "#24282e",
    overlay: "#000000",

    // States of rows, menu entries and buttons without a frame
    "background-hovered": "#323843",
    "background-pressed": "#3f4653",
    "background-selected": "#1f3b66",
    "background-selected-hovered": "#274a80",

    // Text
    text: "#e3e6ea",
    "text-muted": "#a4acb7",
    "text-disabled": "#707884",
    "text-placeholder": "#8b939e",
    "text-selected": "#e6efff",
    link: "#7db0ff",

    // Borders
    border: "#363b44",
    "border-input": "#4a515c",
    "border-input-hovered": "#6a7380",
    focus: "#5b9bff",

    // Buttons and other parts in the main color
    primary: "#2f6fdd",
    "primary-hovered": "#2862c8",
    "primary-pressed": "#2156b3",
    "primary-disabled": "#2b4675",
    "text-on-primary": "#ffffff",
    "text-disabled-on-primary": "#8fa3c2",
    checked: "#5b9bff",

    // Errors
    invalid: "#ff8089",
    "invalid-background": "#b3303c",
    "text-on-invalid": "#ffffff",

    // Tooltips
    tooltip: "#e3e6ea",
    "tooltip-text": "#1d2025",

    // Shadows
    shadow: "rgba(0, 0, 0, 0.5)",
    "shadow-strong": "rgba(0, 0, 0, 0.65)",

    // Scroll bars
    "scrollbar-knob": "#4a515c",
    "scrollbar-knob-hovered": "#6a7380",

    // qooxdoo's table reads these names
    "table-header-cell": "#23272d",
    "table-row-background-focused-selected": "#274a80",
    "table-row-background-focused": "#323843",
    "table-row-background-selected": "#1f3b66",
    "table-row-background-even": "#1d2025",
    "table-row-background-odd": "#1d2025",
    "table-row-selected": "#e6efff",
    "table-row": "#e3e6ea",
    "table-row-line": "#2a2e35",
    "table-column-line": "transparent",

    // qooxdoo's progressive widgets read these names
    "progressive-table-header": "#23272d",
    "progressive-table-row-background-even": "#1d2025",
    "progressive-table-row-background-odd": "#23272d",
    "progressive-progressbar-background": "#3f4653",
    "progressive-progressbar-indicator-done": "#2f6fdd",
    "progressive-progressbar-indicator-undone": "#3f4653",
    "progressive-progressbar-percent-background": "#1d2025",
    "progressive-progressbar-percent-text": "#e3e6ea"
  }
});
