/**
 * What the plugin offers to extensions and to plugins that require it. Plugins use the models on the server, see `Inference` in
 * `server/bibliograph/inference_api.py`.
 *
 * **Object IDs** that others may use: `application/toolbar/user/preferences/window/tabs/inference` with the choice of a model, see
 * {@link bibliograph.plugins.inference.Models}, and `application/toolbar/admin/inference/window` with the pages `usage` and
 * `services`.
 */
@qx.decorator.Class({ type: "static" })
class api {
  /**
   * - `allowed`: whether language models may be used for the open library. Offer functions that need them only then
   * - `revision`: changes when other models can be there
   */
  static state = bibliograph.declare.state("inference", {
    allowed: { check: "Boolean", init: false },
    revision: { check: "Integer", init: 0 }
  });

  /** `refresh()`: other models can be there, or other libraries be allowed */
  static actions = bibliograph.declare.actions("inference", { refresh: {} });

  /** `changed`: an administrator has changed the models or for which libraries they may be used */
  static events = bibliograph.declare.events("inference", { changed: { server: "inference.changed" } });
}
