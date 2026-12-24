/**
 * Waits for the end of jobs on the server. Events tell about their progress. Whoever waits also asks once at the beginning
 * and after each interruption of the events, because some may have been missed.
 *
 * @typedef {{seq: number, status: string, progress: {value: number|null, done: number|null, total: number|null},
 *   result: unknown, error: {message: string}|null}} Job
 */
@qx.decorator.Class({ name: "bibliograph.io.Jobs" })
class Jobs {
  /** @type {Set<{id: string, update: (job: Job) => void, ask: () => Promise<void>}>} */
  #waiting = new Set();

  #load;

  /**
   * @param {(id: string) => Promise<Job>} load asks the server for the present state of a job
   */
  constructor(load) {
    this.#load = load;
  }

  /**
   * Waits until a job has ended.
   *
   * @param {string} id
   * @param {object} [options]
   * @param {AbortSignal} [options.signal] ends the waiting, but not the job
   * @param {(progress: Job["progress"]) => void} [options.onProgress]
   * @returns {Promise<unknown>} the result
   * @throws {Error} if the job failed or was cancelled
   */
  wait(id, { signal, onProgress } = {}) {
    let entry;
    const result = new Promise((resolve, reject) => {
      let latest = -1;
      const update = job => {
        if (job.seq <= latest) {
          return;
        }
        latest = job.seq;
        if (job.status === "done") {
          resolve(job.result);
        } else if (["error", "cancelled", "expired"].includes(job.status)) {
          reject(new Error(job.error?.message ?? qx.locale.Manager.tr("The job was cancelled").toString()));
        } else {
          onProgress?.(job.progress);
        }
      };
      const ask = async () => {
        try {
          update(await this.#load(id));
        } catch (error) {
          reject(error);
        }
      };
      entry = { id, update, ask };
      signal?.addEventListener("abort", () => reject(signal.reason));
    });
    this.#waiting.add(entry);
    entry.ask();
    return result.finally(() => this.#waiting.delete(entry));
  }

  /**
   * Handles an event of the server
   *
   * @param {Job & {job_id: string}} job
   */
  update(job) {
    [...this.#waiting].filter(({ id }) => id === job.job_id).forEach(entry => entry.update(job));
  }

  /** Asks the server about all jobs that somebody waits for */
  askAgain() {
    this.#waiting.forEach(({ ask }) => ask());
  }
}
