# Language models, shared with PDF-TEI-Editor

The plugins `inference` and `text_import`. The [specification](https://claude.ai/artifact/XYMA7m4PNE9L9fNLYRX1No) was approved on 2026-12-27 with its four recommendations.

## What is shared

| Part | Where |
| --- | --- |
| Library `inference-kit`: base class of providers, rate limits, counting, rules for access, reading of JSON | `packages/inference-kit` in [pte-plugins](https://github.com/mpilhlt/pte-plugins/pull/145) |
| Connectors for Anthropic, Google, KISSKI and own endpoints | The packages of the same plugins there |
| Interface, settings, keys, storage of the usage | Not shared. Each application has its own |

PDF-TEI-Editor keeps its plugin system and [uses the library too](https://github.com/mpilhlt/pdf-tei-editor/pull/1304). A package has one entry point for each application. Installed packages with a connector are found by themselves.

## Approved decisions

- **The library is in `pte-plugins`,** because it changes together with the connectors at first.
- **PDF-TEI-Editor switches before the connectors do,** so that nothing exists twice.
- **The first function is the import of references** from text or a PDF.
- **Content goes to a provider only if an administrator allows it for the library.** It is off at first.

## Decisions while building

- **`Inference` gives a model, not a provider.** Other plugins see only the name of the model and the methods `ask` and `ask_for_list`. Keys, limits and counting stay in one place.
- **The permission also applies to text that the user pastes,** although it is no content of the library yet. It is the simpler rule, and the menu entry is missing without it.
- **There is no fallback if the chosen model cannot be used any more.** The user gets a message, because another model can cost something or belong to another provider.
- **Services with the key for everybody and for one user are two secrets.** The secret store has one scope for each service.
- **Removing an endpoint deletes all keys for it.** A new one with the same name could have another address and would receive the old keys. The core got `secrets.forget()` for this.
- **Errors of providers are passed on without their cause,** because the job queue logs causes, and their texts can contain addresses and keys.
- **LLamore is not used.** It always installs PyMuPDF (AGPL). The instructions for the model are new, and the answer is JSON in the words of Zotero's fields.
- **Text of a PDF comes from `pypdf`** (BSD licence). The PDF itself is sent only if it has no text, so all models can read most PDFs, and less is sent.
- **Texts are sent in parts of 1,500 letters, four at a time.** With parts of 2,500 letters, the slowest models reached the limit of three minutes. The beginning of the next part is sent along, so that a reference on the boundary is complete.
- **DOI, ISBN and addresses must be in the text.** Otherwise they are removed, and also if the model gives the same one to several references. A small model did that in the trial.
- **The text is not a parameter of the job,** because the job queue would store it. The references that were found are in its result, like those of other jobs.

## Trial

Five footnotes with seven references, on 2026-12-27, with the models of KISSKI that were available. This is one small sample and no measure of quality.

| Models | Found | Time |
| --- | --- | --- |
| 11 models, such as `gemma-4-31b-it`, `glm-5.3` and `mistral-large-4` | All 7 | 4 to 98 seconds |
| `llama-3.1-8b` and `qwen3-30b-a3b` | 8, so one too many | 5 to 7 seconds |
| `qwen3.5-397b` | No answer | More than 100 seconds |

Not tried: Anthropic and Google with their real services from Bibliograph, and PDFs that are scans with a real model.

## Not included

- `mpcdf-llm`, which needs a session for each user.
- GROBID as another reader of references.
- Names of own endpoints are translated, but the title of their page is in English, because connectors have only one label.
