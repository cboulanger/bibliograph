/* global Blob */
/**
 * Calls the routes of the server by their operation IDs, such as `core.login`. Paths and methods come from the API
 * description that the server generates, so no other code contains URLs.
 *
 * @ignore(URLSearchParams)
 * @ignore(Blob)
 *
 * @typedef {{method: string, path: string, parameters: Array<{name: string, in: string}>}} Operation
 */
@qx.decorator.Class({ name: "bibliograph.io.Server" })
class Server {
  /** @type {Promise<Map<string, Operation>>|null} */
  #operations = null;

  #fetch;
  #onSecretRequired;
  #onSessionEnded;

  /**
   * @param {object} [options]
   * @param {typeof fetch} [options.fetch] for tests
   * @param {(details: Record<string, unknown>) => Promise<boolean>} [options.onSecretRequired] asks for a secret and
   *   returns whether the request should be repeated
   * @param {() => void} [options.onSessionEnded] called when the server does not know the session any more
   */
  constructor({ fetch, onSecretRequired, onSessionEnded } = {}) {
    this.#fetch = fetch ?? ((...args) => window.fetch(...args));
    this.#onSecretRequired = onSecretRequired ?? (async () => false);
    this.#onSessionEnded = onSessionEnded ?? (() => {});
  }

  /**
   * Forgets the API description. Call it when plugins on the server were started or stopped.
   */
  refresh() {
    this.#operations = null;
  }

  /**
   * Calls a route.
   *
   * @param {string} operationId
   * @param {Record<string, unknown>} [parameters] parameters in the path and the query, and `body`. A body that is a file or
   *   another `Blob` is sent as it is, everything else as JSON
   * @param {{signal?: AbortSignal}} [options]
   * @returns {Promise<unknown>} the answer, null if it is empty
   * @throws {bibliograph.io.ServerError}
   */
  async call(operationId, parameters = {}, { signal } = {}) {
    const operation = await this.#operation(operationId);
    const { url, options } = Server.#request(operationId, operation, parameters);
    try {
      return await this.#send(url, { ...options, signal });
    } catch (error) {
      if (error.code === "secret_required" && (await this.#onSecretRequired(error.details))) {
        return this.#send(url, { ...options, signal });
      }
      if (error.code === "not_logged_in") {
        this.#onSessionEnded();
      }
      throw error;
    }
  }

  /**
   * The address of a route with the method GET, for a link that the browser opens itself, for example to a file.
   *
   * @param {string} operationId
   * @param {Record<string, unknown>} [parameters] parameters in the path and the query
   * @returns {Promise<string>}
   */
  async address(operationId, parameters = {}) {
    const operation = await this.#operation(operationId);
    if (operation.method !== "GET") {
      throw new TypeError(`"${operationId}" cannot be opened as a link`);
    }
    return Server.#request(operationId, operation, parameters).url;
  }

  /**
   * @param {string} operationId
   * @returns {Promise<Operation>}
   */
  async #operation(operationId) {
    const known = this.#operations;
    const operation = (await (known ?? this.#load())).get(operationId);
    if (operation) {
      return operation;
    }
    if (known) {
      // The plugin may have started since then
      this.refresh();
      return this.#operation(operationId);
    }
    throw new Error(`The server has no operation "${operationId}"`);
  }

  /**
   * @returns {Promise<Map<string, Operation>>}
   */
  #load() {
    const loading = (async () => {
      const { paths } = await this.#send("/api/v1/openapi.json", {});
      const operations = new Map();
      for (const [path, methods] of Object.entries(paths)) {
        for (const [method, operation] of Object.entries(methods)) {
          const parameters = operation.parameters ?? [];
          operations.set(operation.operationId, { method: method.toUpperCase(), path, parameters });
        }
      }
      return operations;
    })();
    this.#operations = loading;
    loading.catch(() => {
      if (this.#operations === loading) {
        this.#operations = null;
      }
    });
    return loading;
  }

  /**
   * @param {string} url
   * @param {RequestInit} options
   * @returns {Promise<unknown>}
   */
  async #send(url, options) {
    let response;
    try {
      response = await this.#fetch(url, options);
    } catch (error) {
      if (options.signal?.aborted) {
        throw error;
      }
      throw new bibliograph.io.ServerError(0, "unreachable", "The server cannot be reached");
    }
    const text = await response.text();
    const isJson = (response.headers.get("content-type") ?? "").includes("json");
    const content = isJson && text ? JSON.parse(text) : null;
    if (response.ok) {
      return isJson ? content : text || null;
    }
    // The job queue and the check of parameters put the error into `detail`
    const details = typeof content?.detail === "object" && !Array.isArray(content.detail) ? content.detail : content;
    const message = details?.message ?? `The server has answered with the error ${response.status}`;
    throw new bibliograph.io.ServerError(response.status, details?.code ?? "error", message, details ?? {});
  }

  /**
   * @param {string} operationId
   * @param {Operation} operation
   * @param {Record<string, unknown>} values
   * @returns {{url: string, options: RequestInit}}
   */
  static #request(operationId, { method, path, parameters }, values) {
    const query = new URLSearchParams();
    let url = path;
    for (const [name, value] of Object.entries(values)) {
      if (name === "body") {
        continue;
      }
      const parameter = parameters.find(candidate => candidate.name === name);
      if (parameter?.in === "path") {
        url = url.replace(`{${name}}`, () => encodeURIComponent(value));
      } else if (parameter?.in === "query") {
        [value].flat().forEach(item => query.append(name, item));
      } else {
        throw new TypeError(`"${operationId}" has no parameter "${name}"`);
      }
    }
    if (url.includes("{")) {
      throw new TypeError(`"${operationId}" needs a value for ${url.slice(url.indexOf("{"), url.indexOf("}") + 1)}`);
    }
    const options = { method, headers: {} };
    const { body } = values;
    if (body instanceof Blob) {
      options.headers["Content-Type"] = body.type || "application/octet-stream";
      options.body = body;
    } else if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return { url: query.size ? `${url}?${query}` : url, options };
  }
}
