/**
 * The style of notes. It follows the look of notes in Zotero: its fonts, sizes and distances. The rules are written for this plugin,
 * because Zotero's own style sheets have a licence (AGPL) that Bibliograph cannot take over. The colors are those of the theme.
 */
@qx.decorator.Class({ type: "static" })
class NoteStyle {
  /**
   * @returns {string} CSS with the colors of the present theme
   */
  static create() {
    const [text, muted, background, link, border, shade] = ["text", "text-muted", "background", "link", "border", "background-hovered"].map(name =>
      qx.theme.manager.Color.getInstance().resolve(name)
    );
    return `
      :root { font: 14px/1.4 -apple-system, BlinkMacSystemFont, "Segoe UI", "Helvetica Neue", Helvetica, Arial, sans-serif; }
      body { margin: 0; padding: 12px 20px; color: ${text}; background: ${background}; overflow-wrap: break-word; }
      body > :first-child, body > div:first-child > :first-child { margin-top: 0; }
      a { color: ${link}; }
      h1, h2, h3, h4, h5, h6 { line-height: 1.25; }
      ul, ol { padding-left: 2rem; }
      li { line-height: 1.5; }
      li > p, li > ol, li > ul { margin: 0; }
      blockquote { margin: 1.5em 0 1.5em 1em; padding-left: .75em; border-left: 3px solid lightblue; }
      pre { padding: .7rem 1rem; border-radius: 5px; background: ${shade}; font-size: .9em; white-space: pre-wrap; }
      code { font-size: .9em; }
      :not(pre) > code { padding: .2rem .4rem; border-radius: 5px; background: ${shade}; }
      pre > code { font-size: inherit; }
      hr { height: 2px; border: 0; background: ${border}; }
      sub, sup { position: relative; font-size: 75%; line-height: 0; vertical-align: baseline; }
      sub { bottom: -.25em; }
      sup { top: -.5em; }
      table { width: 100%; margin: 1em 0; border-collapse: collapse; }
      td, th { padding: 3px 5px; border: 1px solid ${border}; text-align: left; vertical-align: top; }
      td > :first-child, th > :first-child { margin-top: 0; }
      td > :last-child, th > :last-child { margin-bottom: 0; }
      img { max-width: 100%; height: auto; }
      img:not([src]) { color: ${muted}; }
      ${[1, 2, 3, 4, 5, 6, 7].map(level => `[data-indent="${level}"] { padding-left: ${level * 30}px; }`).join("\n      ")}
    `;
  }
}
