/**
 * The value of one state key as a qooxdoo property, so that widgets can bind to it. Only the store changes it.
 */
@qx.decorator.Class({ name: "bibliograph.StateValue" })
class StateValue extends qx.core.Object {
  /** The current value */
  @qx.decorator.Property({ init: null, nullable: true, event: "changeValue" })
  accessor value;

  /**
   * Whether a value has the type that a state key declares. Values are never converted.
   *
   * @param {bibliograph.runtime.Declaration} key
   * @param {unknown} value
   * @returns {boolean}
   */
  static matches({ options: { check, init, nullable } }, value) {
    if (value === null || value === undefined) {
      return value === null && (Boolean(nullable) || init === undefined || init === null);
    }
    return qx.core.check.CheckFactory.getInstance().getCheck(check).matches(value);
  }
}
