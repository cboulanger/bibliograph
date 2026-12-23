/**
 * The server has refused a request, or cannot be reached.
 */
@qx.decorator.Class({ name: "bibliograph.io.ServerError" })
class ServerError extends qx.type.BaseError {
  /**
   * @param {number} status HTTP status, 0 if there was no answer
   * @param {string} code condition that code can react to, for example `not_found`
   * @param {string} message text for the user
   * @param {Record<string, unknown>} [details] all entries of the answer
   */
  constructor(status, code, message, details = {}) {
    super(message);
    this.message = message;
    this.status = status;
    this.code = code;
    this.details = details;
  }
}
