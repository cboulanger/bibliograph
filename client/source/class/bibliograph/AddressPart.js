/**
 * A part of what the user sees, such as the open folder, as a short text for the address of the page. A plugin contributes it to
 * `bibliograph.api.points.address`, and binds it to its state:
 *
 * <pre class='javascript'>
 * this.context.bind(state.query, part, "value", { converter: ({ folder }) => folder ?? null });
 * </pre>
 */
@qx.define.Class()
class AddressPart extends qx.core.Object {
  /** Null or an empty text if there is nothing to tell */
  @qx.define.Property({ init: null, nullable: true, check: "String", event: "changeValue" })
  accessor value;
}
