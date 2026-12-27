/* global DOMParser */
/**
 * Shows the README of a plugin. Links open a new tab of the browser, except those to the README of another plugin.
 *
 * @ignore(DOMParser)
 */
@qx.decorator.Class({
  events: {
    /** The user follows a link to the README of another plugin. The data are its ID */
    openPlugin: "qx.event.type.Data"
  }
})
class ReadmeView extends qx.ui.embed.Html {
  /** The grey fits the light and the dark theme. The rules are part of the content, so they also apply in a detached window */
  static STYLE = `
    .bibliograph-readme { max-width: 46rem; line-height: 1.5; overflow-wrap: break-word; }
    .bibliograph-readme > :first-child { margin-top: 0; }
    .bibliograph-readme h1, .bibliograph-readme h2, .bibliograph-readme h3 { margin: 1.25em 0 0.5em; line-height: 1.25; }
    .bibliograph-readme h1 { font-size: 1.5em; }
    .bibliograph-readme h2 { font-size: 1.25em; }
    .bibliograph-readme h3 { font-size: 1.1em; }
    .bibliograph-readme p, .bibliograph-readme ul, .bibliograph-readme ol { margin: 0.75em 0; }
    .bibliograph-readme ul, .bibliograph-readme ol { padding-left: 1.75em; }
    .bibliograph-readme ul { list-style: disc; }
    .bibliograph-readme ol { list-style: decimal; }
    .bibliograph-readme li { margin: 0.25em 0; }
    .bibliograph-readme a { color: inherit; text-decoration: underline; }
    .bibliograph-readme code { font-family: monospace; }
    .bibliograph-readme pre { overflow-x: auto; padding: 0.75em; border: 1px solid #8886; border-radius: 6px; }
    .bibliograph-readme table { border-collapse: collapse; }
    .bibliograph-readme th, .bibliograph-readme td { padding: 0.3em 0.6em; border: 1px solid #8886; text-align: left; vertical-align: top; }
  `;

  constructor() {
    super();
    this.set({ overflowY: "auto", overflowX: "hidden", textColor: "text" });
    this.addListener("click", event => {
      const id = event.getOriginalTarget()?.closest?.("a[data-plugin]")?.dataset.plugin;
      if (id) {
        event.preventDefault();
        this.fireDataEvent("openPlugin", id);
      }
    });
  }

  /**
   * @param {string} content HTML that the server has made from the README
   */
  showContent(content) {
    const { body } = new DOMParser().parseFromString(content, "text/html");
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
    this.setHtml(`<style>${ReadmeView.STYLE}</style><div class="bibliograph-readme">${body.innerHTML}</div>`);
    this.getContentElement().scrollToY(0);
  }
}
