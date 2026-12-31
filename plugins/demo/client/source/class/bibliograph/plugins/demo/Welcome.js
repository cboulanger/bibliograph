/* global qxl */
/**
 * What users see when they log in for the first time: `edit()` returns null if they do not want the tour now. The widgets are in
 * `Welcome.xml`.
 */
@qx.define.Class()
class Welcome extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.demo.markup.Welcome;
}
