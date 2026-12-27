/**
 * The client side: a page in the window "Query the graph" for questions in natural language.
 */
@qx.decorator.Class()
class Plugin extends bibliograph.Plugin {
  /**
   * @returns {Array<{id: string, widget: qx.ui.tabview.Page}>}
   */
  @bibliograph.annotation.contributes(bibliograph.plugins.graph.api.points.queryPages)
  pages() {
    this.page = new bibliograph.plugins.graph_questions.QuestionPage();
    this.page.addListener("ask", event => this.ask(event.getData()));
    return [{ id: "graph_questions", widget: this.page }];
  }

  /**
   * Without the permission, users see nothing of this
   *
   * @param {{allowed: boolean}} state
   */
  @bibliograph.annotation.observe(bibliograph.plugins.inference.api.state.allowed)
  offer({ allowed }) {
    this.page.getButton().setVisibility(allowed ? "visible" : "excluded");
  }

  /**
   * Translates a question and shows the results. If the query is wrong, the model can correct it once
   *
   * @param {string} text
   * @returns {Promise<void>}
   */
  async ask(text) {
    try {
      let { query, remark } = await this.#translate({ text });
      try {
        await this.context.call(bibliograph.plugins.graph.api.actions.ask, query);
      } catch (error) {
        if (error.code !== "invalid") {
          throw error;
        }
        ({ query, remark } = await this.#translate({ text, query, problem: error.message.slice(0, 5000) }));
        await this.context.call(bibliograph.plugins.graph.api.actions.ask, query);
      }
      const hint = this.tr("Language models make mistakes. The tab “SPARQL” shows the query.");
      const sentence = remark && !/[.!?]$/.test(remark) ? `${remark}.` : remark;
      this.page.showMessage([sentence, hint].filter(Boolean).join(" "));
    } catch (error) {
      if (!this.context.signal.aborted) {
        this.page.showMessage(error.message, { isError: true });
      }
    }
  }

  /**
   * @param {{text: string, query?: string, problem?: string}} question with the first attempt, if it has failed
   * @returns {Promise<{query: string, remark: string}>}
   */
  async #translate(question) {
    this.page.showMessage(this.tr("Translating …"), { isWorking: true });
    const library = this.context.get(bibliograph.api.state.library);
    const { job, model } = await this.context.request("ask", { library, body: question });
    this.page.showMessage(this.tr("%1 is translating the question …", model), { isWorking: true });
    return this.context.waitForJob(job);
  }
}
