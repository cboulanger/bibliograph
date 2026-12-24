/**
 * Base class of compiled plugins. Their name is `bibliograph.plugins.<id>.Plugin`.
 *
 * Its methods take part in the application through {@link bibliograph.annotation}. The static field `state` contains the
 * state keys that the plugin owns.
 */
@qx.decorator.Class({ name: "bibliograph.Plugin", type: "abstract", include: [qx.locale.MTranslation] })
class Plugin extends qx.core.Object {
  /**
   * @param {bibliograph.Context} context
   */
  constructor(context) {
    super();
    this.context = context;
  }
}
