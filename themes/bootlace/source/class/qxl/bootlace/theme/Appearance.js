/**
 * The look of all widgets. Colors, fonts and decorations are names, so both versions share this class.
 *
 * Images have margins and never paddings: qooxdoo moves an image by its padding when the theme changes.
 *
 * Besides the appearances of qooxdoo there is `primary-button`, for the main action of a form.
 *
 * @usefont(BootstrapIcons)
 */
qx.Theme.define("qxl.bootlace.theme.Appearance", {
  appearances: {
    /*
    ---------------------------------------------------------------------------
      CORE
    ---------------------------------------------------------------------------
    */

    widget: {},

    label: {
      style(states) {
        return { textColor: states.disabled ? "text-disabled" : undefined };
      }
    },

    image: {
      style(states) {
        return { opacity: !states.replacement && states.disabled ? 0.45 : undefined };
      }
    },

    atom: {},
    "atom/label": "label",
    "atom/icon": "image",

    root: {
      style() {
        return {
          backgroundColor: "background-application",
          textColor: "text",
          font: "default",
          blockerColor: "overlay",
          blockerOpacity: 0.4
        };
      }
    },

    popup: {
      style() {
        return { decorator: "popup", backgroundColor: "background-pane", padding: 4 };
      }
    },

    tooltip: {
      style() {
        return {
          decorator: "tooltip",
          backgroundColor: "tooltip",
          textColor: "tooltip-text",
          font: "small",
          padding: [4, 8],
          offset: [12, 6, 6, 6]
        };
      }
    },

    "tooltip/atom": "atom",

    "tooltip-error": {
      include: "tooltip",
      style() {
        return {
          backgroundColor: "invalid-background",
          textColor: "text-on-invalid",
          showTimeout: 100,
          hideTimeout: 10000
        };
      }
    },

    "tooltip-error/atom": "atom",

    iframe: {
      style() {
        return { decorator: "main" };
      }
    },

    "move-frame": {
      style() {
        return { decorator: "drag-frame" };
      }
    },

    "resize-frame": "move-frame",

    "dragdrop-cursor": {
      style(states) {
        let icon = "slash-circle";
        if (states.copy) {
          icon = "plus-circle-fill";
        } else if (states.move) {
          icon = "arrow-right-circle-fill";
        } else if (states.alias) {
          icon = "link-45deg";
        }
        return {
          source: `@BootstrapIcons/${icon}/16`,
          textColor: states.copy || states.move || states.alias ? "checked" : "invalid",
          position: "right-top",
          offset: [2, 16, 2, 6]
        };
      }
    },

    /*
    ---------------------------------------------------------------------------
      BUTTONS
    ---------------------------------------------------------------------------
    */

    "button-frame": {
      alias: "atom",
      style(states) {
        let decorator = "button";
        if (states.disabled) {
          decorator += "-disabled";
        } else if (states.pressed) {
          decorator += "-pressed";
        } else if (states.checked) {
          decorator += "-checked";
        } else if (states.invalid) {
          decorator += "-invalid";
        } else if (states.focused) {
          decorator += "-focused";
        } else if (states.hovered) {
          decorator += "-hovered";
        }
        return {
          decorator,
          textColor: states.disabled ? "text-disabled" : "text",
          padding: [5, 12],
          gap: 6,
          cursor: states.disabled ? undefined : "pointer"
        };
      }
    },

    "button-frame/label": {
      style() {
        // The color is that of the button
        return { textColor: undefined };
      }
    },

    button: {
      alias: "button-frame",
      include: "button-frame",
      style() {
        return { center: true };
      }
    },

    "primary-button": {
      alias: "button-frame",
      style(states) {
        let decorator = "primary-button";
        if (states.disabled) {
          decorator += "-disabled";
        } else if (states.pressed) {
          decorator += "-pressed";
        } else if (states.focused) {
          decorator += "-focused";
        } else if (states.hovered) {
          decorator += "-hovered";
        }
        return {
          decorator,
          textColor: states.disabled ? "text-disabled-on-primary" : "text-on-primary",
          padding: [5, 12],
          gap: 6,
          center: true,
          cursor: states.disabled ? undefined : "pointer"
        };
      }
    },

    // Without a frame, for parts of other widgets
    "flat-button": {
      alias: "button-frame",
      style(states) {
        let decorator = "flat-button";
        if (!states.disabled) {
          if (states.pressed) {
            decorator += "-pressed";
          } else if (states.checked) {
            decorator += "-checked";
          } else if (states.focused) {
            decorator += "-focused";
          } else if (states.hovered) {
            decorator += "-hovered";
          }
        }
        return {
          decorator,
          textColor: states.disabled ? "text-disabled" : "text",
          padding: 3,
          center: true,
          cursor: states.disabled ? undefined : "pointer"
        };
      }
    },

    "toggle-button": "button",

    "hover-button": {
      alias: "button",
      include: "flat-button",
      style() {
        return { padding: [5, 12] };
      }
    },

    menubutton: {
      alias: "button",
      include: "button",
      style() {
        return { icon: "@BootstrapIcons/chevron-down/12", iconPosition: "right" };
      }
    },

    splitbutton: {},

    "splitbutton/button": {
      alias: "button",
      include: "button",
      style(states, base) {
        return { decorator: `${base.decorator}-left` };
      }
    },

    "splitbutton/arrow": {
      alias: "button",
      include: "button",
      style(states, base) {
        return {
          decorator: `${base.decorator}-right`,
          icon: "@BootstrapIcons/chevron-down/12",
          padding: [5, 7],
          marginLeft: -1
        };
      }
    },

    /*
    ---------------------------------------------------------------------------
      FIELDS
    ---------------------------------------------------------------------------
    */

    // Has no padding, for widgets whose content reaches to the border
    framebox: {
      style(states) {
        let decorator = "field";
        if (states.disabled) {
          decorator += "-disabled";
        } else if (states.invalid) {
          decorator += states.focused ? "-invalid-focused" : "-invalid";
        } else if (states.focused) {
          decorator += "-focused";
        } else if (states.hovered && !states.readonly) {
          decorator += "-hovered";
        }
        return { decorator, textColor: states.disabled ? "text-disabled" : "text" };
      }
    },

    textfield: {
      include: "framebox",
      style(states) {
        const style = { padding: [6, 8] };
        if (states.showingPlaceholder) {
          style.textColor = "text-placeholder";
        }
        return style;
      }
    },

    textarea: "textfield",

    "form-renderer-label": {
      include: "label",
      style() {
        return { paddingTop: 5 };
      }
    },

    checkbox: {
      alias: "atom",
      style(states) {
        let icon = "square";
        if (states.checked) {
          icon = "check-square-fill";
        } else if (states.undetermined) {
          icon = "dash-square-fill";
        }
        return {
          icon: `@BootstrapIcons/${icon}/14`,
          gap: 8,
          cursor: states.disabled ? undefined : "pointer"
        };
      }
    },

    "checkbox/icon": {
      style(states) {
        let textColor = "border-input-hovered";
        if (states.disabled) {
          textColor = "text-disabled";
        } else if (states.invalid) {
          textColor = "invalid";
        } else if (states.checked || states.undetermined || states.hovered || states.focused) {
          textColor = "checked";
        }
        return { textColor, decorator: states.focused ? "check-focused" : undefined };
      }
    },

    "checkbox/label": {
      include: "label",
      style(states) {
        return { textColor: states.disabled ? "text-disabled" : states.invalid ? "invalid" : undefined };
      }
    },

    radiobutton: {
      alias: "checkbox",
      include: "checkbox",
      style(states) {
        return { icon: `@BootstrapIcons/${states.checked ? "record-circle-fill" : "circle"}/14` };
      }
    },

    "radiobutton/icon": {
      include: "checkbox/icon",
      style(states) {
        return { decorator: states.focused ? "radio-focused" : undefined };
      }
    },

    spinner: {
      include: "framebox",
      style() {
        return { padding: 1 };
      }
    },

    "spinner/textfield": {
      style(states) {
        return { padding: [5, 7], textColor: states.disabled ? "text-disabled" : "text" };
      }
    },

    "spinner/upbutton": {
      alias: "flat-button",
      include: "flat-button",
      style() {
        return { icon: "@BootstrapIcons/chevron-up/10", padding: [0, 5], width: 22 };
      }
    },

    "spinner/downbutton": {
      alias: "flat-button",
      include: "flat-button",
      style() {
        return { icon: "@BootstrapIcons/chevron-down/10", padding: [0, 5], width: 22 };
      }
    },

    selectbox: {
      alias: "atom",
      include: "framebox",
      style(states) {
        return { padding: [6, 8], cursor: states.disabled ? undefined : "pointer" };
      }
    },

    "selectbox/atom": "atom",
    "selectbox/popup": "popup",

    "selectbox/list": {
      alias: "list",
      style() {
        return { decorator: undefined };
      }
    },

    "selectbox/arrow": {
      include: "image",
      style(states) {
        return {
          source: "@BootstrapIcons/chevron-down/12",
          textColor: states.disabled ? "text-disabled" : "text-muted",
          marginLeft: 6
        };
      }
    },

    "selectbox-arrow-button": "widget",

    "checked-selectbox": "selectbox",

    "checked-selectbox/allNone": {
      alias: "button",
      include: "button",
      style() {
        return { padding: [2, 8], margin: 4 };
      }
    },

    "checked-selectbox/tag": "tag",

    tag: {
      alias: "atom",
      style(states) {
        return {
          decorator: "tag",
          font: "small",
          textColor: states.disabled ? "text-disabled" : "text",
          padding: [0, 8]
        };
      }
    },

    combobox: {
      include: "framebox",
      style() {
        return { padding: 1 };
      }
    },

    "combobox/button": {
      alias: "flat-button",
      include: "flat-button",
      style(states) {
        return {
          icon: "@BootstrapIcons/chevron-down/12",
          textColor: states.disabled ? "text-disabled" : "text-muted",
          padding: [0, 6]
        };
      }
    },

    "combobox/popup": "popup",
    "combobox/list": "selectbox/list",

    "combobox/textfield": {
      style(states) {
        return {
          padding: [5, 7],
          textColor: states.disabled ? "text-disabled" : states.showingPlaceholder ? "text-placeholder" : "text"
        };
      }
    },

    datefield: "combobox",

    "datefield/button": {
      alias: "combobox/button",
      include: "combobox/button",
      style() {
        return { icon: "@BootstrapIcons/calendar3/13" };
      }
    },

    "datefield/textfield": "combobox/textfield",

    "datefield/list": {
      alias: "datechooser",
      include: "datechooser",
      style() {
        return { decorator: undefined };
      }
    },

    /*
    ---------------------------------------------------------------------------
      LISTS AND TREES
    ---------------------------------------------------------------------------
    */

    list: {
      alias: "scrollarea",
      include: "framebox",
      style() {
        return { padding: 2 };
      }
    },

    listitem: {
      alias: "atom",
      style(states) {
        const selected = states.selected && !states.readonly;
        let decorator = "item";
        if (states.dragover) {
          decorator += "-dragover";
        } else if (selected) {
          decorator += states.lead ? "-selected-lead" : "-selected";
        } else if (states.lead) {
          decorator += "-lead";
        } else if (states.hovered && !states.disabled) {
          decorator += "-hovered";
        }
        return {
          decorator,
          textColor: states.disabled ? "text-disabled" : selected ? "text-selected" : "text",
          padding: [4, 7],
          gap: 6,
          opacity: states.drag ? 0.5 : undefined
        };
      }
    },

    tree: {
      alias: "list",
      include: "list",
      style() {
        return { contentPadding: 4 };
      }
    },

    "tree-folder": {
      style(states) {
        let decorator = "item";
        if (states.dragover) {
          decorator += "-dragover";
        } else if (states.selected) {
          decorator += "-selected";
        } else if (states.hovered && !states.disabled) {
          decorator += "-hovered";
        }
        return {
          decorator,
          textColor: states.disabled ? "text-disabled" : states.selected ? "text-selected" : "text",
          padding: [4, 7, 4, 3],
          icon: "@BootstrapIcons/folder/14",
          iconOpened: "@BootstrapIcons/folder2-open/14",
          opacity: states.drag ? 0.5 : undefined
        };
      }
    },

    "tree-folder/open": {
      include: "image",
      style(states) {
        return {
          source: `@BootstrapIcons/chevron-${states.opened ? "down" : "right"}/12`,
          textColor: states.selected ? "text-selected" : "text-muted",
          cursor: "pointer"
        };
      }
    },

    "tree-folder/icon": {
      include: "image",
      style(states) {
        return { margin: [0, 6, 0, 5], textColor: states.selected ? "text-selected" : "text-muted" };
      }
    },

    "tree-folder/label": {},

    "tree-file": {
      alias: "tree-folder",
      include: "tree-folder",
      style() {
        return { icon: "@BootstrapIcons/file-earmark/14" };
      }
    },

    /*
    ---------------------------------------------------------------------------
      MENUS
    ---------------------------------------------------------------------------
    */

    menu: {
      style(states) {
        const style = {
          decorator: "popup",
          backgroundColor: "background-pane",
          padding: 4,
          spacingX: 8,
          spacingY: 0,
          iconColumnWidth: 16,
          arrowColumnWidth: 10,
          placementModeY: states.submenu || states.contextmenu ? "best-fit" : "keep-align"
        };
        if (states.submenu) {
          style.position = "right-top";
          style.offset = [-5, 0];
        } else if (states.contextmenu) {
          style.offset = 4;
        } else {
          style.offset = [2, 0];
        }
        return style;
      }
    },

    "menu/slidebar": "menu-slidebar",
    "menu-slidebar": "widget",

    "menu-slidebar-button": {
      style(states) {
        return {
          decorator: states.hovered ? "item-hovered" : "item",
          textColor: "text-muted",
          padding: 4,
          center: true
        };
      }
    },

    "menu-slidebar/button-backward": {
      include: "menu-slidebar-button",
      style() {
        return { icon: "@BootstrapIcons/chevron-up/12" };
      }
    },

    "menu-slidebar/button-forward": {
      include: "menu-slidebar-button",
      style() {
        return { icon: "@BootstrapIcons/chevron-down/12" };
      }
    },

    "menu-separator": {
      style() {
        return { height: 0, decorator: "border-top", margin: [4, 0] };
      }
    },

    // For a label above a group of entries
    "menu-heading": {
      style() {
        return { font: "small", textColor: "text-muted", padding: [5, 8, 3] };
      }
    },

    "menu-button": {
      alias: "atom",
      style(states) {
        return {
          decorator: states.selected && !states.disabled ? "item-hovered" : "item",
          textColor: states.disabled ? "text-disabled" : "text",
          padding: [5, 8],
          cursor: states.disabled ? undefined : "pointer"
        };
      }
    },

    "menu-button/icon": {
      include: "image",
      style() {
        return { alignY: "middle" };
      }
    },

    "menu-button/label": {
      style() {
        return { alignY: "middle" };
      }
    },

    "menu-button/shortcut": {
      style(states) {
        return {
          alignY: "middle",
          marginLeft: 14,
          font: "small",
          textColor: states.disabled ? "text-disabled" : "text-muted"
        };
      }
    },

    "menu-button/arrow": {
      include: "image",
      style() {
        return { source: "@BootstrapIcons/chevron-right/10", alignY: "middle" };
      }
    },

    "menu-checkbox": {
      alias: "menu-button",
      include: "menu-button",
      style(states) {
        return { icon: states.checked ? "@BootstrapIcons/check-lg/14" : undefined };
      }
    },

    "menu-radiobutton": {
      alias: "menu-button",
      include: "menu-button",
      style(states) {
        return { icon: states.checked ? "@BootstrapIcons/dot/16" : undefined };
      }
    },

    menubar: {
      style() {
        return { decorator: "border-bottom", backgroundColor: "background", padding: 3 };
      }
    },

    "menubar-button": {
      alias: "atom",
      style(states) {
        let decorator = "flat-button";
        if (!states.disabled && (states.pressed || states.hovered)) {
          decorator += states.pressed ? "-pressed" : "-hovered";
        }
        return {
          decorator,
          textColor: states.disabled ? "text-disabled" : "text",
          padding: [2, 8],
          cursor: states.disabled ? undefined : "pointer"
        };
      }
    },

    /*
    ---------------------------------------------------------------------------
      TOOL BAR
    ---------------------------------------------------------------------------
    */

    toolbar: {
      style() {
        return { decorator: "border-bottom", backgroundColor: "background", padding: 4 };
      }
    },

    "toolbar/part": {
      style() {
        return { marginRight: 4 };
      }
    },

    "toolbar/part/container": {
      style() {
        return { padding: 0 };
      }
    },

    "toolbar/part/handle": {
      style() {
        return { decorator: "border-left", margin: [5, 4] };
      }
    },

    "toolbar-separator": {
      style() {
        return { decorator: "border-left", margin: [5, 4] };
      }
    },

    "toolbar-button": {
      alias: "atom",
      include: "flat-button",
      style() {
        return { padding: [5, 9], marginRight: 1, gap: 6, center: false };
      }
    },

    "toolbar-button/label": {},

    "toolbar-menubutton": {
      alias: "toolbar-button",
      include: "toolbar-button",
      style() {
        return { showArrow: true };
      }
    },

    "toolbar-menubutton/arrow": {
      include: "image",
      style(states) {
        return {
          source: "@BootstrapIcons/chevron-down/10",
          textColor: states.disabled ? "text-disabled" : "text-muted",
          marginLeft: 2
        };
      }
    },

    "toolbar-splitbutton": {
      style() {
        return { marginRight: 1 };
      }
    },

    "toolbar-splitbutton/button": {
      alias: "toolbar-button",
      include: "toolbar-button",
      style() {
        return { icon: undefined, marginRight: 0 };
      }
    },

    "toolbar-splitbutton/arrow": {
      alias: "toolbar-button",
      include: "toolbar-button",
      style() {
        return { icon: "@BootstrapIcons/chevron-down/10", padding: [4, 4], marginRight: 0 };
      }
    },

    /*
    ---------------------------------------------------------------------------
      SCROLLING
    ---------------------------------------------------------------------------
    */

    scrollbar: {},
    "scrollbar/slider": {},

    "scrollbar/slider/knob": {
      style(states) {
        return {
          decorator: !states.disabled && (states.hovered || states.pressed) ? "scroll-knob-hovered" : "scroll-knob",
          width: 8,
          height: 8,
          marginLeft: states.horizontal ? 0 : 2,
          marginTop: states.horizontal ? 2 : 0,
          minHeight: states.horizontal ? undefined : 28,
          minWidth: states.horizontal ? 28 : undefined
        };
      }
    },

    // The knob and the wheel are enough
    "scrollbar/button": {
      style() {
        return { width: 0, height: 0, margin: 2, padding: 0 };
      }
    },

    "scrollbar/button-begin": "scrollbar/button",
    "scrollbar/button-end": "scrollbar/button",

    scrollarea: "widget",
    "scrollarea/corner": {},
    "scrollarea/pane": "widget",
    "scrollarea/scrollbar-x": "scrollbar",
    "scrollarea/scrollbar-y": "scrollbar",

    slidebar: {},
    "slidebar/scrollpane": {},
    "slidebar/content": {},

    "slidebar/button-forward": {
      alias: "flat-button",
      include: "flat-button",
      style(states) {
        return { icon: `@BootstrapIcons/chevron-${states.vertical ? "down" : "right"}/12`, padding: [3, 5] };
      }
    },

    "slidebar/button-backward": {
      alias: "flat-button",
      include: "flat-button",
      style(states) {
        return { icon: `@BootstrapIcons/chevron-${states.vertical ? "up" : "left"}/12`, padding: [3, 5] };
      }
    },

    slider: {
      include: "framebox",
      style() {
        return { padding: 1 };
      }
    },

    "slider/knob": {
      style(states) {
        return {
          decorator: states.disabled ? "slider-knob-disabled" : "slider-knob",
          width: 16,
          height: 16,
          cursor: states.disabled ? undefined : "pointer"
        };
      }
    },

    progressbar: {
      style() {
        return { decorator: "progressbar", width: 200, height: 10 };
      }
    },

    "progressbar/progress": {
      style(states) {
        return { decorator: states.disabled ? "progressbar-progress-disabled" : "progressbar-progress" };
      }
    },

    /*
    ---------------------------------------------------------------------------
      TABLE
    ---------------------------------------------------------------------------
    */

    table: {
      style(states) {
        return {
          decorator: "main",
          backgroundColor: "background",
          rowHeight: 28,
          headerCellHeight: 30,
          opacity: states.disabled ? 0.6 : undefined
        };
      }
    },

    "table/statusbar": {
      style() {
        return { decorator: "border-top", font: "small", textColor: "text-muted", padding: [3, 8] };
      }
    },

    "table/column-button": {
      alias: "atom",
      style() {
        return {
          decorator: "border-bottom",
          backgroundColor: "background-header",
          textColor: "text-muted",
          icon: "@BootstrapIcons/three-dots-vertical/13",
          padding: [0, 5],
          cursor: "pointer"
        };
      }
    },

    "table-column-reset-button": {
      alias: "menu-button",
      include: "menu-button",
      style() {
        return { icon: "@BootstrapIcons/arrow-counterclockwise/14" };
      }
    },

    "table-scroller": "widget",
    "table-scroller/scrollbar-x": "scrollbar",
    "table-scroller/scrollbar-y": "scrollbar",

    "table-scroller/header": {
      style() {
        return { decorator: "border-bottom", backgroundColor: "background-header" };
      }
    },

    "table-scroller/pane": {},

    "table-scroller/focus-indicator": {
      style() {
        return { decorator: "table-scroller-focus-indicator" };
      }
    },

    "table-scroller/resize-line": {
      style() {
        return { backgroundColor: "focus", width: 2 };
      }
    },

    "table-header-cell": {
      alias: "atom",
      style(states) {
        let sortIcon;
        if (states.sorted) {
          sortIcon = `@BootstrapIcons/chevron-${states.sortedAscending ? "up" : "down"}/10`;
        }
        return {
          decorator: states.hovered ? "table-header-cell-hovered" : "table-header-cell",
          font: "bold",
          textColor: "text-muted",
          minWidth: 13,
          padding: [0, 6],
          cursor: states.disabled ? undefined : "pointer",
          sortIcon
        };
      }
    },

    "table-header-cell/label": {
      style() {
        return { alignY: "middle" };
      }
    },

    "table-header-cell/icon": {
      include: "atom/icon",
      style() {
        return { marginRight: 5 };
      }
    },

    "table-header-cell/sort-icon": {
      style() {
        return { alignY: "middle", alignX: "right", marginLeft: 4 };
      }
    },

    "table-editor-textfield": {
      include: "textfield",
      style() {
        return { decorator: undefined, padding: [0, 5], backgroundColor: "background" };
      }
    },

    "table-editor-selectbox": {
      alias: "selectbox",
      include: "selectbox",
      style() {
        return { padding: [0, 5], backgroundColor: "background" };
      }
    },

    "table-editor-combobox": {
      alias: "combobox",
      include: "combobox",
      style() {
        return { decorator: undefined, backgroundColor: "background" };
      }
    },

    "progressive-table-header": {
      style() {
        return { decorator: "border-bottom", backgroundColor: "background-header" };
      }
    },

    "progressive-table-header-cell": {
      style() {
        return { decorator: "border-right", font: "bold", padding: [5, 6] };
      }
    },

    /*
    ---------------------------------------------------------------------------
      CONTAINERS
    ---------------------------------------------------------------------------
    */

    resizer: {
      style() {
        return { decorator: "main" };
      }
    },

    splitpane: {},

    "splitpane/splitter": {
      style() {
        return { backgroundColor: "background-hovered" };
      }
    },

    "splitpane/splitter/knob": {
      style(states) {
        return {
          source: `@BootstrapIcons/${states.horizontal ? "grip-vertical" : "grip-horizontal"}/10`,
          textColor: "text-muted"
        };
      }
    },

    "splitpane/slider": {
      style() {
        return { backgroundColor: "focus", opacity: 0.4 };
      }
    },

    groupbox: {},

    "groupbox/legend": {
      alias: "atom",
      style(states) {
        return {
          font: "bold",
          textColor: states.invalid ? "invalid" : undefined,
          padding: [0, 2]
        };
      }
    },

    "groupbox/frame": {
      style() {
        return { decorator: "box", padding: 12, marginTop: 26 };
      }
    },

    "check-groupbox": "groupbox",

    "check-groupbox/legend": {
      alias: "checkbox",
      include: "checkbox",
      style() {
        return { font: "bold", padding: [0, 2] };
      }
    },

    "radio-groupbox": "groupbox",

    "radio-groupbox/legend": {
      alias: "radiobutton",
      include: "radiobutton",
      style() {
        return { font: "bold", padding: [0, 2] };
      }
    },

    window: {
      style(states) {
        return {
          decorator: states.maximized ? "window-maximized" : states.active ? "window-active" : "window",
          backgroundColor: "background-pane",
          contentPadding: 12
        };
      }
    },

    "window-resize-frame": "resize-frame",
    "window/pane": {},

    "window/captionbar": {
      style() {
        return { decorator: "window-caption", padding: [6, 6, 6, 12], minHeight: 36 };
      }
    },

    "window/icon": {
      style() {
        return { alignY: "middle", marginRight: 6 };
      }
    },

    "window/title": {
      style(states) {
        return {
          alignY: "middle",
          font: "bold",
          textColor: states.active ? "text" : "text-muted",
          cursor: "default",
          marginRight: 12
        };
      }
    },

    "window/minimize-button": {
      alias: "flat-button",
      include: "flat-button",
      style() {
        return { icon: "@BootstrapIcons/dash-lg/14", alignY: "middle" };
      }
    },

    "window/restore-button": {
      alias: "flat-button",
      include: "flat-button",
      style() {
        return { icon: "@BootstrapIcons/fullscreen-exit/13", alignY: "middle" };
      }
    },

    "window/maximize-button": {
      alias: "flat-button",
      include: "flat-button",
      style() {
        return { icon: "@BootstrapIcons/fullscreen/13", alignY: "middle" };
      }
    },

    "window/detach-button": {
      alias: "flat-button",
      include: "flat-button",
      style() {
        return { icon: "@BootstrapIcons/box-arrow-up-right/13", alignY: "middle" };
      }
    },

    "window/close-button": {
      alias: "flat-button",
      include: "flat-button",
      style() {
        return { icon: "@BootstrapIcons/x-lg/14", alignY: "middle" };
      }
    },

    "window/statusbar": {
      style() {
        return { decorator: "border-top", padding: [5, 12] };
      }
    },

    "window/statusbar-text": {
      include: "label",
      style() {
        return { font: "small", textColor: "text-muted" };
      }
    },

    tabview: {},

    "tabview/bar": {
      alias: "slidebar",
      style(states) {
        let decorator = "border-right";
        if (states.barTop) {
          decorator = "border-bottom";
        } else if (states.barBottom) {
          decorator = "border-top";
        } else if (states.barRight) {
          decorator = "border-left";
        }
        return { decorator };
      }
    },

    "tabview/bar/button-forward": "slidebar/button-forward",
    "tabview/bar/button-backward": "slidebar/button-backward",

    "tabview/pane": {
      style() {
        return { padding: 10 };
      }
    },

    "tabview-page": "widget",

    "tabview-page/button": {
      alias: "atom",
      style(states) {
        let decorator = "tab-top";
        if (states.barBottom) {
          decorator = "tab-bottom";
        } else if (states.barLeft) {
          decorator = "tab-left";
        } else if (states.barRight) {
          decorator = "tab-right";
        }
        if (states.checked) {
          decorator += "-checked";
        } else if (states.hovered && !states.disabled) {
          decorator += "-hovered";
        }
        let textColor = "text-muted";
        if (states.disabled) {
          textColor = "text-disabled";
        } else if (states.checked) {
          textColor = "checked";
        } else if (states.hovered) {
          textColor = "text";
        }
        return {
          decorator,
          textColor,
          padding: states.barLeft || states.barRight ? [6, 12] : [6, 14],
          cursor: states.disabled ? undefined : "pointer"
        };
      }
    },

    "tabview-page/button/label": {},
    "tabview-page/button/icon": "image",

    "tabview-page/button/close-button": {
      alias: "flat-button",
      include: "flat-button",
      style() {
        return { icon: "@BootstrapIcons/x/14", padding: 0 };
      }
    },

    /*
    ---------------------------------------------------------------------------
      DATES
    ---------------------------------------------------------------------------
    */

    datechooser: {
      style() {
        return { decorator: "box", backgroundColor: "background-pane", padding: 6, minWidth: 260 };
      }
    },

    "datechooser/navigation-bar": {
      style(states) {
        return {
          textColor: states.disabled ? "text-disabled" : states.invalid ? "invalid" : undefined,
          padding: [0, 0, 6, 0]
        };
      }
    },

    "datechooser/last-year-button-tooltip": "tooltip",
    "datechooser/last-month-button-tooltip": "tooltip",
    "datechooser/next-year-button-tooltip": "tooltip",
    "datechooser/next-month-button-tooltip": "tooltip",
    "datechooser/last-year-button": "datechooser/button",
    "datechooser/last-month-button": "datechooser/button",
    "datechooser/next-year-button": "datechooser/button",
    "datechooser/next-month-button": "datechooser/button",
    "datechooser/button/icon": {},

    "datechooser/button": {
      include: "flat-button",
      style(states) {
        let icon = "chevron-double-left";
        if (states.lastMonth) {
          icon = "chevron-left";
        } else if (states.nextMonth) {
          icon = "chevron-right";
        } else if (states.nextYear) {
          icon = "chevron-double-right";
        }
        return { icon: `@BootstrapIcons/${icon}/12`, showFeatures: "icon", padding: [3, 5] };
      }
    },

    "datechooser/month-year-label": {
      style() {
        return { font: "bold", textAlign: "center", alignY: "middle" };
      }
    },

    "datechooser/date-pane": {},

    "datechooser/weekday": {
      style(states) {
        return {
          font: "small",
          textAlign: "center",
          textColor: states.disabled ? "text-disabled" : "text-muted",
          padding: [2, 1]
        };
      }
    },

    "datechooser/day": {
      style(states) {
        let decorator = "datechooser-day";
        let textColor = states.disabled || states.otherMonth ? "text-disabled" : undefined;
        if (states.selected) {
          decorator = states.disabled ? "datechooser-selected-disabled" : "datechooser-selected";
          textColor = states.disabled ? "text-disabled-on-primary" : "text-on-primary";
        } else if (states.today) {
          decorator = "datechooser-today";
        }
        return {
          decorator,
          textColor,
          textAlign: "center",
          padding: [2, 2],
          cursor: states.disabled ? undefined : "pointer"
        };
      }
    },

    "datechooser/week": {
      style() {
        return { font: "small", textAlign: "center", textColor: "text-disabled", padding: [4, 2] };
      }
    },

    /*
    ---------------------------------------------------------------------------
      COLORS
    ---------------------------------------------------------------------------
    */

    colorpopup: {
      alias: "popup",
      include: "popup",
      style() {
        return { padding: 8 };
      }
    },

    "colorpopup/field": {
      style() {
        return { decorator: "main", margin: 2, width: 16, height: 16 };
      }
    },

    "colorpopup/selector-button": "button",
    "colorpopup/auto-button": "button",
    "colorpopup/preview-pane": "groupbox",

    "colorpopup/current-preview": {
      style() {
        return { decorator: "main", height: 20, padding: 4, marginLeft: 4, allowGrowX: true };
      }
    },

    "colorpopup/selected-preview": {
      style() {
        return { decorator: "main", height: 20, padding: 4, marginRight: 4, allowGrowX: true };
      }
    },

    "colorpopup/colorselector-okbutton": "primary-button",
    "colorpopup/colorselector-cancelbutton": "button",

    colorselector: "widget",
    "colorselector/control-bar": "widget",
    "colorselector/control-pane": "widget",
    "colorselector/visual-pane": "groupbox",
    "colorselector/preset-grid": "widget",

    "colorselector/colorbucket": {
      style() {
        return { decorator: "main", width: 16, height: 16 };
      }
    },

    "colorselector/preset-field-set": "groupbox",
    "colorselector/input-field-set": "groupbox",
    "colorselector/preview-field-set": "groupbox",
    "colorselector/hex-field-composite": "widget",
    "colorselector/hex-field": "textfield",
    "colorselector/rgb-spinner-composite": "widget",
    "colorselector/rgb-spinner-red": "spinner",
    "colorselector/rgb-spinner-green": "spinner",
    "colorselector/rgb-spinner-blue": "spinner",
    "colorselector/hsb-spinner-composite": "widget",
    "colorselector/hsb-spinner-hue": "spinner",
    "colorselector/hsb-spinner-saturation": "spinner",
    "colorselector/hsb-spinner-brightness": "spinner",

    "colorselector/preview-content-old": {
      style() {
        return { decorator: "main", width: 50, height: 25 };
      }
    },

    "colorselector/preview-content-new": {
      style() {
        return { decorator: "main", width: 50, height: 25 };
      }
    },

    "colorselector/hue-saturation-field": {
      style() {
        return { decorator: "main", margin: 5 };
      }
    },

    "colorselector/brightness-field": {
      style() {
        return { decorator: "main", margin: [5, 7] };
      }
    },

    "colorselector/hue-saturation-pane": "widget",
    "colorselector/hue-saturation-handle": "widget",
    "colorselector/brightness-pane": "widget",
    "colorselector/brightness-handle": "widget",

    /*
    ---------------------------------------------------------------------------
      APPLICATION
    ---------------------------------------------------------------------------
    */

    "app-header": {
      style() {
        return { decorator: "border-bottom", backgroundColor: "background", font: "headline", padding: [8, 12] };
      }
    },

    "app-header-label": {
      style() {
        return { paddingTop: 5 };
      }
    },

    "app-splitpane": {
      alias: "splitpane",
      style() {
        return { padding: 0 };
      }
    }
  }
});
