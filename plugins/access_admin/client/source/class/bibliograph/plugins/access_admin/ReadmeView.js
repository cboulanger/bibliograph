/* global qxl */
/**
 * Shows the README of a plugin. Links open a new tab of the browser, except those to the README of another plugin.
 */
@qx.decorator.Class({
  events: {
    /** The user follows a link to the README of another plugin. The data are its ID */
    openPlugin: "qx.event.type.Data"
  }
})
class ReadmeView extends qxl.mdeditor.Page {
  constructor() {
    super();
    this.addListener("openLink", event => {
      const { plugin } = event.getData().dataset;
      if (plugin) {
        event.preventDefault();
        this.fireDataEvent("openPlugin", plugin);
      }
    });
  }

  /**
   * @override
   * @param {Element} body
   */
  _prepare(body) {
    body.querySelectorAll("a").forEach(link => {
      const plugin = /^\.\.\/([a-z0-9_]+)\/README\.md$/.exec(link.getAttribute("href") ?? "")?.[1];
      if (plugin) {
        link.dataset.plugin = plugin;
        link.setAttribute("href", "#");
      } else {
        link.target = "_blank";
        link.rel = "noopener noreferrer";
      }
    });
  }
}
