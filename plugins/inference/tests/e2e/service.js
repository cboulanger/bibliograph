import { createServer } from "node:http";

/**
 * Starts a service on this computer that speaks the format of OpenAI, as Ollama does.
 *
 * @param {(text: string) => string} answer what the model answers to a text
 * @returns {Promise<{address: string, stop: () => Promise<void>}>}
 */
export async function startService(answer) {
  const server = createServer(async (request, response) => {
    let body = "";
    for await (const part of request) {
      body += part;
    }
    const reply = request.url.endsWith("/models") ?
      { data: [{ id: "small" }, { id: "large" }] } :
      {
        choices: [{ message: { content: answer(JSON.parse(body).messages.at(-1).content) } }],
        usage: { prompt_tokens: 12, completion_tokens: 3, total_tokens: 15 }
      };
    response.setHeader("Content-Type", "application/json");
    response.end(JSON.stringify(reply));
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  return {
    address: `http://127.0.0.1:${server.address().port}/v1`,
    stop: () => new Promise(resolve => server.close(resolve))
  };
}
