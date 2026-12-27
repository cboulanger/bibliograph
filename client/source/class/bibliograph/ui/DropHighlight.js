/**
 * Highlights the widget on which the user can drop what is dragged, for all widgets that are `droppable`. It has the state
 * `dragover` meanwhile, for its appearance, and an outline, because most appearances do not know this state.
 *
 * Also shows beside the pointer what the drop does, see {@link bibliograph.api.showDropAction}.
 */
@qx.decorator.Class()
class DropHighlight extends qx.core.Object {
  /** The state for the appearance of the widget */
  static STATE = "dragover";

  /** @type {string|null} what the listeners of the present event have told */
  static #told = null;

  /** @type {qx.ui.core.Widget|null} the highlighted widget */
  #target = null;

  /** @type {string|null} the outline that the widget had before */
  #outline = null;

  /** @type {string|null} what the target does, whatever keys are pressed */
  #action = null;

  /** @type {string|null} the action that qooxdoo derives from the keys, null where nothing can be dropped */
  #detected = null;

  /**
   * @param {qx.ui.root.Abstract} root The events of all widgets in it arrive here after their own listeners
   */
  constructor(root) {
    super();
    root.addListener("dragover", event => this.#enter(event));
    root.addListener("dragchange", event => this.#change(event));
    ["dragleave", "drop", "dragend"].forEach(type => root.addListener(type, () => this.#leave()));
  }

  /**
   * @param {"copy"|"move"|"alias"} action
   */
  static showAction(action) {
    DropHighlight.#told = action;
  }

  /**
   * @param {qx.event.type.Drag} event
   */
  #enter(event) {
    const action = DropHighlight.#told;
    DropHighlight.#told = null;
    this.#leave();
    if (event.getDefaultPrevented()) {
      return;
    }
    this.#action = action;
    this.#target = event.getTarget();
    this.#target.addState(DropHighlight.STATE);
    const element = this.#target.getContentElement();
    this.#outline = element.getStyle("outline") ?? null;
    const color = qx.theme.manager.Color.getInstance().resolve("focus");
    // Inside, because what surrounds the widget can cut off the rest
    element.setStyles({ outline: `2px solid ${color}`, outlineOffset: "-2px" });
    // Without a change of the action, there is no other event
    this.#showAction();
  }

  /**
   * The keys or the target have changed. The dragged widget has updated the pointer just before.
   *
   * @param {qx.event.type.Drag} event
   */
  #change(event) {
    this.#detected = event.getCurrentAction();
    this.#showAction();
  }

  /** Ends the highlight */
  #leave() {
    const target = this.#target;
    this.#target = null;
    this.#action = null;
    if (target && !target.isDisposed()) {
      target.removeState(DropHighlight.STATE);
      target.getContentElement().setStyles({ outline: this.#outline, outlineOffset: null });
    }
  }

  /** Updates the picture beside the pointer */
  #showAction() {
    const action = this.#detected && (this.#action ?? this.#detected);
    qx.ui.core.DragDropCursor.getInstance().setAction(action);
  }
}
