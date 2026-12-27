# Questions to the graph

Lets you ask the [knowledge graph](../graph/README.md) in your own words. A language model translates the question into SPARQL.

## What you can do

1. Choose "Query the graph" in the menu with the name of the library.
2. Enter a question on the page "In your own words", in any language that your model knows, such as "Who has cited works by Max Weber since 2000?".
3. Press "Ask" or Ctrl+Enter. The results appear below.
4. Compare the sentence beside the button with what you meant: it says how the model has understood the question. The page "SPARQL" has the query, and you can change it and run it again.

If the page is missing, an administrator has not allowed language models for the open library, see [Language models](../inference/README.md).

## Good to know

- Only the question goes to the provider of your language model, together with a description of the graph. Titles, names and results stay in Bibliograph. You choose the model in "Settings".
- The query can only read, and finds only what you may see.
- Language models make mistakes. A result can be incomplete or answer another question, so look at the query if it matters.
- The graph knows only what somebody has entered. "Who cites …" finds only citations that are entered as [relations](../relations/README.md).
- Names are compared by words. Persons that are linked with an authority file are found more reliably.
- If the query is wrong, the model hears the message and can correct it once.
