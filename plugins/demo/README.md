# Guided tour

Leads through Bibliograph with small tasks in the real application. A card beside the right place says what to do, and explains the result. The plugin is switched off by default.

## For users

After the first login, a window offers the tour. Those who decline and have no library yet can look around in the example library. Later, "Tour" in the toolbar opens the list of chapters. The button also shows how many you have completed.

- **Do what the card says.** It notices when the task is done, no matter how you did it. "Show me" does it for you, and "Skip" goes on to the next task.
- **Quit at any time** with the cross in the card. Everything stays as it is, and you can go on working with it. Bibliograph remembers for your account where you have stopped, also on other computers.
- **If you have opened something else** in the meantime, "Take me there" leads back to the task.
- **Repeat a chapter** as often as you like. "Forget my progress" starts from the beginning.

## The example library

Each user who starts the tour gets a project of their own, "Examples", with two libraries. "Living law" has about 50 publications on the sociology of law, with folders, relations, a note, a PDF file and some duplicates. "Seminar reader" contains some of them again. Nobody else sees these libraries, so you can change, delete and try out whatever you like.

"Reset the example library" deletes both, with everything that you have added, and creates them again.

## The chapters

The chapters belong to other plugins. If one of them is switched off, its chapter is missing.

| Chapter | Plugin |
| --- | --- |
| Find your way | [folders](../folders/README.md) |
| Search | [search](../search/README.md) |
| Cite | [citations](../citations/README.md) |
| Get items from databases | [crossref](../crossref/README.md) |
| Names and authority files | [gnd](../gnd/README.md) |
| Relations and citations | [citation_links](../citation_links/README.md) |
| Merge duplicates | [duplicates](../duplicates/README.md) |
| Read a PDF | [pdf_viewer](../pdf_viewer/README.md) |

"Get items from databases" and "Names and authority files" ask services in the internet, Crossref and the German National Library. If they do not answer, skip these tasks.

## For administrators

Switch the plugin on in the plugin manager, or start the server with `BIBLIOGRAPH_ENABLED_PLUGINS=demo`. All users are then welcomed once with the offer to take the tour. If you switch it off again, the example libraries stay. Delete them like other libraries if you do not need them. The libraries of a user who is deleted are deleted too.

For a public demo, add [guest_login](../guest_login/README.md), which gives visitors temporary accounts.
