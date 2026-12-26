/**
 * The base class of all windows, except for messages, questions and small forms. The caption bar has a button that moves the content to a browser
 * window of its own, see `qx.ui.window.MDetachable`.
 */
@qx.decorator.Class({ include: [qx.ui.window.MDetachable] })
class Window extends qx.ui.window.Window {}
