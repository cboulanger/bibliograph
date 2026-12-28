/** Unit tests of {@link bibliograph.SplitButton} */
@qx.decorator.Class()
class SplitButton extends qx.dev.unit.TestCase {
  /** @type {bibliograph.SplitButton} */
  #button;

  /** @type {string[]} the entries that were executed */
  #executed;

  setUp() {
    this.#button = new bibliograph.SplitButton("Do", "@BootstrapIcons/plus-lg/16");
    this.#executed = [];
  }

  tearDown() {
    this.#button.getMenu().dispose();
    this.#button.dispose();
  }

  "test a click does what the first entry does"() {
    const [first, second] = ["First", "Second"].map(label => this.#entry(label));
    this.assertEquals("false,false", this.#possible());
    this.#button.setEntries([first, second]);
    this.#button.execute();
    this.assertEquals("First", this.#executed.join());
    this.assertEquals("Do: First", this.#button.getChildControl("button").getToolTipText());

    first.setEnabled(false);
    this.assertEquals("false,true", this.#possible());
    second.setEnabled(false);
    this.assertEquals("false,false", this.#possible());

    this.#button.setEntries([second]);
    first.setEnabled(true);
    this.assertEquals("false,false", this.#possible());
    second.setEnabled(true);
    this.assertEquals("true,true", this.#possible());
    [first, second].forEach(entry => entry.dispose());
  }

  "test a click can do something else"() {
    const command = new qx.ui.command.Command();
    command.addListener("execute", () => this.#executed.push("command"));
    this.#button.setMainCommand(command);
    this.#button.execute();
    this.assertEquals("command", this.#executed.join());
    this.assertEquals("true,false", this.#possible());
    command.setLabel("Other");
    this.assertEquals("Do: Other", this.#button.getChildControl("button").getToolTipText());
    command.setEnabled(false);
    this.assertEquals("false,false", this.#possible());
    command.dispose();
  }

  /**
   * @param {string} label
   * @returns {qx.ui.menu.Button}
   */
  #entry(label) {
    const entry = new qx.ui.menu.Button(label);
    entry.addListener("execute", () => this.#executed.push(label));
    return entry;
  }

  /** @returns {string} whether the button and the arrow can be used */
  #possible() {
    return ["button", "arrow"].map(id => this.#button.getChildControl(id).getEnabled()).join();
  }
}
