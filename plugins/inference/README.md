# Language models

Connects Bibliograph with language models, which other plugins use, such as [References from text](../text_import/README.md) and [Questions to the graph](../graph_questions/README.md). By itself, it sends nothing.

Providers are [Anthropic](https://platform.claude.com), [Google](https://aistudio.google.com), [KISSKI](https://kisski.gwdg.de), and servers of your own that speak the format of OpenAI, such as Ollama or vLLM.

## Setting it up

These steps are for administrators:

1. Store a key for everybody: choose "Plugins" in the menu "Admin", then "Language models". Without it, users need a key of their own. You can also switch off providers there.
2. Choose the default: open "Settings" in your own menu, then "Language models". Select a model and press "Default for all users".
3. Allow it for libraries: choose "Libraries" in the menu "Admin", then the library, and switch on "Language models may be used for this library". It is off at first, because content is sent to the provider.

"Language models" in the menu "Admin" shows how much everybody has used. There you also add servers of your own.

## Choosing a model

Open "Settings" in your menu, then "Language models". The list has the models that you can use. Your choice applies only to you.

If you store a key of your own under "API keys" in your menu, it is used instead of the key for everybody.

## Who may use which model

| Key | Users | Administrators |
| --- | --- | --- |
| Their own | All models of this provider | All models of this provider |
| For everybody | The default, models that cost nothing, and those listed under "For all users" | All |

"Only these models" and "Not these models" limit the key for everybody further, also for administrators. Each line is a part of a name, such as `flash`.

## Good to know

- Requests and tokens are counted by user and model for two years. What was sent and answered is not stored here.
- A new model can take ten minutes to appear in the list. "Save and check" in the settings of the plugin asks the providers at once.
- If you remove a server of your own, all keys for it are deleted.
