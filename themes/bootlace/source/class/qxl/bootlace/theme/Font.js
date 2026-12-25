/**
 * The fonts of the operating system. The default font has no line height, because it would replace that of table rows.
 */
qx.Theme.define("qxl.bootlace.theme.Font", {
  fonts: {
    default: {
      size: 14,
      family: ["system-ui", "-apple-system", "Segoe UI", "Roboto", "Noto Sans", "Liberation Sans", "Arial", "sans-serif"]
    },

    bold: {
      include: "default",
      bold: true
    },

    small: {
      include: "default",
      size: 12
    },

    headline: {
      include: "default",
      size: 22,
      bold: true
    },

    monospace: {
      size: 13,
      lineHeight: 1.4,
      family: ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "Liberation Mono", "monospace"]
    }
  }
});
