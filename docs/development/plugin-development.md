# Plugin development

The core contains only what all plugins need. Every feature is a plugin: a directory `plugins/<id>/` that can be switched off or deleted without any other change. Only the plugins with `required = true` are always there. The plugin [sample](../../plugins/sample) uses every part described here and is meant to be read next to this page.

| Path in `plugins/<id>/` | Content |
| --- | --- |
| `plugin.toml` | Manifest. The only file that is necessary |
| `README.md` | Explains the plugin to administrators and users, see [README](#readme) |
| `docs/` | Optional: pages for the manual, which replace the README there, see [Manual](#manual) |
| `server/__init__.py` | Class `Plugin` with the server side |
| `client/` | qooxdoo library with the client side, compiled together with the core |
| `extensions/*.js` | Client code that is not compiled, loaded when the application starts |
| `tests/` | pytest tests, and Playwright tests in `tests/e2e/` |

## Manifest

```toml
id = "sample"       # lower-case letters, digits and "_"; same as the directory
name = "Sample"
version = "1.0.0"
api = 1             # version of the plugin API
repository = "https://github.com/cboulanger/bibliograph/tree/main/plugins/sample"  # optional: address of the source code
category = "development"  # optional: the group in the plugin manager
enabled = false     # optional: off until an administrator switches it on
# required = true   # optional: the application does not work without it
# visitors = "on"   # optional: works without an account too, see "Visitors". "off": only if an administrator wants it

[dependencies]      # optional: IDs of other plugins
required = []       # have to run, and start earlier
late = []           # have to run, but may start later, so two plugins can depend on each other
optional = []       # start earlier if they are switched on

[packages]          # optional: packages of others that the plugin uses
python = ["pypdf>=6.0.0"]             # as in pyproject.toml
node = { "pdfjs-dist" = "6.5.438" }   # npm packages in the client, as in package.json

[extensions]        # optional: extensions that are loaded only while other plugins run
"tour.js" = ["demo"]
```

The ID is also the Python module `bibliograph_plugins.<id>` and the qooxdoo namespace `bibliograph.plugins.<id>`. If a plugin cannot start, it and those that need it are stopped, and the rest of the application continues.

**Dependencies are enforced** by the server. When a plugin is switched off, those that need it (`required` and `late`) stop first, also through others. They remember that they are on, so they return with it. The plugin manager shows them as off, names them before it switches, and offers to switch on what a plugin needs. A plugin that a required plugin needs cannot be switched off either.

**Packages:** a plugin names every Python package that its server code imports, except FastAPI and Pydantic, which the plugin API is made of. If one is missing or has the wrong version, the plugin does not start and says why. The server does not install packages yet, so add them to `pyproject.toml` too, with the same version. Packages from npm are only information, because the browser gets them with the client: name those whose files the client contains, with the version in the README beside the files. The plugin manager shows both in the tab "System", and `server/tests/test_packages.py` checks them.

The categories are listed in [manifest.py](../../server/bibliograph/runtime/manifest.py), and the plugin manager shows them in this order. Plugins without one are in the group "Other plugins", those with an unknown one do not start.

| Category | For plugins that |
| --- | --- |
| `library` | work with the content of libraries |
| `exchange` | bring content in or out: files, citations, synchronization |
| `services` | get data from services on the web |
| `interface` | concern the settings of the users and the look |
| `administration` | concern users, rights and maintenance |
| `development` | are examples and tools for developers |

If you add a category, add its label in the plugin `access_admin` too.

### README

Every plugin has a `README.md` in English, which the plugin manager shows in the tab "Info". It is written for administrators and users, not for developers: what the plugin does, where to find it in the interface, its settings, and what may surprise. The heading is the name in the manifest. HTML and images are not shown. Links go to the README of another plugin (`../search/README.md`) or to a complete address: the plugin manager selects that plugin, or opens a new tab of the browser. `server/tests/test_readmes.py` checks the category, the address of the source code, the heading and the links.

### Manual

The plugin [manual](../../plugins/manual/README.md) shows these files of the installed version, by the paths that they have in the repository:

| Files | Readers |
| --- | --- |
| `docs/user-manual/*.md` | Everybody |
| `docs/administration/*.md` | Administrators |
| `plugins/<id>/docs/**/*.md`, or `plugins/<id>/README.md` if there are none | Everybody if the plugin runs, except for the category `development`; administrators in any case |

- **What the pages are for:** `docs/user-manual` describes tasks that involve several plugins, such as getting items into a library. The details of one plugin are only in its own pages, and the others link to them.
- **Table of contents:** the headings in [index.md](../user-manual/index.md) are the groups, and the links in its lists are the pages. Its link to `plugins/README.md` stands for the pages of all plugins.
- **Pages of a plugin:** if one page is not enough, write several in its directory `docs`. The manual then shows these *instead of* the README, so they have to contain everything that users need. `docs/index.md` comes first, then the pages that its lists link to, then all others by name. Links to the README lead to the first page. The plugin manager still shows the README.
- **Links** are relative, so they work on GitHub too, also with the anchors of GitHub. The manual follows links to its own pages itself, and leads to GitHub at the installed commit for other files. A link to a plugin that is switched off is marked as such.
- **Images** are PNG, JPEG, GIF or WebP files in the directories of the manual, or in `images` or `docs` of a plugin. Images from elsewhere are not shown. Screenshots of `docs/user-manual/images` are taken by `npm run build && npx playwright test --config plugins/manual/tests/screenshots`, with a small library of its own. Repeat this when the interface has changed, and add new ones to `take.js` there.
- **Boxes** such as `> [!NOTE]` work as on GitHub. HTML is shown as text.
- **Translations** have the language in their name, such as `searching.de.md`, and are beside the original. Without one, the English page appears.

If a change alters what users see, change these pages too. `plugins/manual/tests/test_manual.py` checks all links, anchors and images, and that every page is in the table of contents.

On the server, `context.documentation` has the version of the application, the plugins with their pages, and `file(path)`. On the client, other plugins open a page with the action `open({ page, anchor })` of `manual`.

## Rules

- Methods take part because they are annotated. Their names have no meaning.
- Server code imports only `bibliograph.plugin_api` from the core. Client code uses only `bibliograph.api`, `bibliograph.annotation`, `bibliograph.declare`, `bibliograph.Plugin` and its context, and `bibliograph.Window`.
- Use another plugin only if it is a dependency, and only through its class `api` or the interfaces it provides.
- Code that more than one plugin may use goes into a library package, see [Library packages](contributing.md#library-packages). Never copy it, and never import it from another plugin.
- Tables start with the ID of the plugin.
- Contributed widgets have an object ID that is the plugin's ID or starts with it and a hyphen.

`server/tests/test_isolation.py` checks the references between core and plugins, and the CI job `isolation` runs all tests of the core without the optional plugins.

## Server

`Plugin` extends `bibliograph.plugin_api.Plugin`. These annotations are available:

| Annotation | The method |
| --- | --- |
| `@get(path, permission)`, `@post`, `@put`, `@patch`, `@delete` | is a route below `/api/v1/plugins/<id>`, with all features of FastAPI |
| `@on(EventClass)` | handles an event, after the request that caused it |
| `@provides(Interface)` | returns an implementation, which others find with `context.service(Interface)` |
| `@job(name)` | does the work of a background job, which `context.submit_job` starts |
| `@migration(File.APP or File.LIBRARY, version)` | creates or changes tables of the plugin |
| `@on_start` | runs when the plugin starts |

**Permissions:** a route is for users who are logged in, unless it names another `Permission`. `VIEW`, `EDIT` and `MANAGE` need the path parameter `{library}` and are checked before the method runs. A library that the user may not see is answered with 404.

**Visitors:** with the plugin [public_access](../../plugins/public_access/README.md), everybody can read libraries that were opened, without an account. The server decides what they can do, and hiding a button in the client is never enough. A plugin works for visitors if its `plugin.toml` has the line `visitors`, and those that it needs have it too. Administrators tick it in the settings of `public_access`.

- **Routes:** only those with `Permission.VISIT` answer visitors, with or without `{library}`. Such a route changes and stores nothing, and sends nothing to other systems. Add it to the list in [test_public_access.py](../../plugins/public_access/tests/test_public_access.py), which calls every route. Leave routes that only make sense for members at `VIEW`, for example if they synchronize.
- **User:** `CurrentUser` is `VISITOR` for all visitors together, with `is_visitor`. It has no ID for which you could store something.
- **Content:** read it only through `LibraryStore.open(library, user)`. For somebody who can only visit the library, it leaves out the trash and, unless they were released, notes and attachments. Data of your plugin that comes from them, such as text from PDF files, is your own task: `access.released(user, library)` returns what is released, or None for members.
- **Members** can open public libraries that are not theirs in the same way. `access.libraries(user)` leaves these out. State `public=True` if they matter, for example to describe items at the other end of a relation.
- **Not found or not logged in:** if a visitor asks for a library that is not public, `access.require()` raises `NotLoggedIn` (401), and the client shows the login page.
- **Client:** `this.context.isVisitor` says whether nobody is logged in. Use `right: "visit"` in `command()` for what visitors can do too, instead of `"view"`. Do not contribute what they cannot use, such as buttons for importing, and store no choices of theirs on the server. All plugins stop and start again when the user changes, so it is enough to ask once in `start` or in a contribution. Pages of the editor from plugins that do not work for visitors are hidden by `references`.
- **Limits:** every request of a visitor counts. Those with `POST` also count for a lower limit of their own, because they make the server work, for example to write a file.

**Permanent addresses:** a route with `at_root=True` has exactly its path, without `/api/v1/plugins/<id>`. Use this only for addresses that other systems store. Let it lead to a route that checks the rights, as [graph](../../plugins/graph/server/__init__.py) does, and add it to the lists in `test_every_route_has_a_permission` and in `test_public_access.py` if it is public. If another web site leads users to such an address, the cookie of the session does not arrive, because it is `SameSite=strict`. `SiteVisits` recognizes the browser, see "Visits to other web sites".

**Context:** `self.context` gives access to `libraries`, `database` (`app.db`), `settings`, `library_settings`, `secrets`, `access`, `web()`, `directory`, `emit()`, `services()`, `submit_job()`, `logger` and `on_stop()`. `directory` is for files of the plugin, also for a `Database` of its own.

**Events for the client:** subclasses of `LibraryEvent` reach everybody who can see the library. Subclasses of `ClientEvent` decide themselves who receives them. A browser receives them in the order in which they were emitted, but handlers on the server run at the same time, in no fixed order. Other events stay on the server.

**Secrets:** register a service with `context.secrets.register()`, then call `context.secrets.get()`. If the secret is missing, the client asks the user for it and repeats the request. If the service also works without a secret, use `find()`, which returns None. `delete()` removes the secret of a user, or that of the installation. If a service disappears for good, `forget()` also deletes the secrets of all users for it. `labels` and `description` are by language, with at least `en`, and `help_url` is the page where one gets a key. No client code is necessary: secrets with the scope `INSTALLATION` appear in the menu "Admin", "Plugins", and those of the users in the window "API keys" of the menu with their name.

**Settings for the installation:** return a `PluginSettings` from a method with `@provides(PluginSettings)`. It lists the fields with their labels in all languages, and administrators get a form for them in the menu "Admin", "Plugins". No client code is necessary. With `check`, the form has a button that tries the settings. `changed` is called after a change. Numbers can have a `minimum` and a `maximum`. The core has its own settings in `server/bibliograph/core_settings.py`, which appear in the menu "Admin", "General".

**Lists in the settings:** where administrators can add things of the same kind, such as servers, use a `SettingField` of the kind `list`. Its `entries` are an `EntryList`: the fields of an entry, and the `known` entries that the plugin brings along. The client shows a list with ticks and a dialog, stores each change at once, and offers "Undo". Example: [library_catalogs](../../plugins/library_catalogs/server/entries.py).

- `settings.entries("servers")` returns all entries with `id`, `values` and `enabled`. The ID never changes, so use it instead of the position. In `validate`, use `entries_of(field, value)`.
- For known entries, only whether they are switched on is stored, so changes in a new version arrive. Never give the ID of a known entry to another one.
- `EntryFunctions` help with an entry that is not stored yet. `look_up` completes it, for example by asking the server what it offers, and can give `options` to choose from. `try_out` shows a few results. Both return messages by language for what users can expect to go wrong, and may block.
- With `can_sort=True`, administrators decide about the order, with the mouse or with buttons. `settings.entries()` returns the entries in this order. New ones come last, or, as long as nobody has changed the order, where the plugin puts them. Without `add`, there is no button for new entries, and with `can_switch=False` there are no ticks. If the names of entries that the plugin brings along depend on the language, give them as `labels`. Example: [records](../../plugins/records/server/__init__.py).
- If the entries that the plugin brings along are known only while it runs, for example because a server names them, return them from `EntryFunctions.known`. It is called often, so store what the server has said. Example: [grobid](../../plugins/grobid/server/__init__.py).
- With `placeholders`, a trial lets users paste an example: the texts found in it are replaced in the field.
- Lists exist only for the settings of the installation.

**Settings of single libraries:** return a `LibrarySettings` from a method with `@provides(LibrarySettings)`. Its fields appear in the menu "Admin", "Libraries", for the kinds of libraries that you name, for example to connect a library with another system. No client code is necessary. `settings.of(library_id)` reads the values. With `for_managers=True`, the managers of a library can change them too, in the menu "Library" and in "My projects". `changed_by` of a `SettingField` makes single fields stricter: `owner` for what concerns the accounts of the owner, such as keys and what they give access to, and `administrators` for what concerns the server, such as directories. `storage_fields()` does this already.

```python
LibrarySettings(self.context.plugin_id, self.context.library_settings, FIELDS, kinds=["zotero"], validate=…, changed=…, check=…)
```

- A `SettingField` has one of the kinds `text`, `long`, `number`, `boolean`, `choice`, `secret` and `list`. A choice needs `options`. With `only_if={"storage": ["s3"]}`, the field appears only for this choice.
- Values of the kind `secret` go encrypted into the secret store, and the client learns only whether there is one. They exist only for libraries; keys for the whole installation belong into `context.secrets`.
- Addresses in `help` that start with `https://` become links that open in a new tab.
- `validate` receives the present values and the changes, and can refuse them. `changed` is called afterwards.
- Only what an administrator has changed is stored. All other settings follow the `default` of the present version, and the form has a button "Reset" for those that are stored.
- Settings and secrets are deleted with the library. If a plugin has other data of it, handle the event `LibraryDeleted`. With `forever=True`, nobody will want the library back, so delete copies such as snapshots too. If a plugin creates libraries for users, it emits `LibrariesChanged`, so that everybody sees them.

**Data of users:** if a plugin stores something for single users, it handles the event `UserDeleted` and deletes it, as [preferences](../../plugins/preferences/server/__init__.py) does. Administrators only lock users out, but `access.delete_user()` deletes temporary ones. Handlers run later, so a plugin with much data for each user also looks for the data of missing users when it starts, as [demo](../../plugins/demo/server/__init__.py) does.

**Login:** `LoginProvider` checks passwords that are kept elsewhere, as [ldap](../../plugins/ldap/server/__init__.py) does. `ExternalLogin` leads users to another web site that confirms who they are, as [zotero](../../plugins/zotero/server/sign_in.py) does. The plugin only delivers an `Identity`. The core decides whose account that is, lets users connect theirs with their password, creates accounts if `new_users()` allows it, and refuses administrators and users of a `LoginProvider`. Such accounts are normal ones without a password at first, and may have to wait for approval. `UserRegistered` tells plugins about them. Never connect accounts because of the same name or email address. `GuestLogin` lets visitors in without a password, each as a new user, and the login page then has a button for it. The plugin decides who may come in and how much they can send, and deletes the users later, see [guest_login](../../plugins/guest_login/server/__init__.py). Only one plugin can do this at a time. `PublicAccess` is something else: it lets everybody read without a user, see "Visitors". `RateLimit` counts what comes from one network. Never give more rights to users of a certain kind in the code of a plugin: what somebody may do follows only from projects, and from the owner of a library and those with whom it is shared.

**Visits to other web sites:** if a user has to agree to something at another site, such as with OAuth, use `SiteVisits` on the server. It keeps what belongs to a visit in memory, recognizes the browser that comes back, and returns the page that closes the second window. The plugin sends a client event in `changed`. In the client, `bibliograph.Visit` opens the window directly after the click, so that the browser allows it, and waits for the answer. [orcid](../../plugins/orcid/server/accounts.py) is the simplest example.

**Accounts elsewhere that are not for logging in:** store them with `access.connect(…, for_login=False)`, and delete them with `disconnect(…, for_login=False)`. Administrators and users of a `LoginProvider` can then have one too, because nobody gets into Bibliograph with it.

**Libraries that users create:** contribute an entry to the point `newLibraryMenu` of the core for a type of library of your plugin. On the server, call `access.require_creator(user)`, then `libraries.add_for(user, name, kind)`, which makes the ID from the name, and emit `LibrariesChanged`. If something fails afterwards, delete the library with `forever=True`. On the client, open the library with the action `openNewLibrary` of the core. [access_admin](../../plugins/access_admin/client/source/class/bibliograph/plugins/access_admin/Plugin.js) has the smallest example.

**Owners and sharing:** a library can have an owner and people with whom it is shared, besides projects. `access.libraries()` and `access.require()` consider all of them, so a plugin that asks for a right needs nothing else. `access.owner()` and `access.people()` tell who they are. The names of libraries are not unique: identify a library by its ID, and show it with `bibliograph.api.nameOfLibrary` where several can appear together.

**Services on the web:** send requests only through `context.web(label, address)`. It limits time and size, asks busy services again, and raises errors with a message for the user that contain no address, because the address can contain a key. The methods block. In tests, `app.core.web.answer_with(function)` takes the place of the real services. `web.get(Model, path, parameters)` reads JSON into a model, and `web.post()` does the same after sending a form; derive it from `Answer` and describe only what you use. Libraries often offer SRU with MARC 21: use the package [sru-marc](../../libraries/sru-marc/README.md) with `web.get_bytes`, as [library_catalogs](../../plugins/library_catalogs/server/sru.py) and [gnd](../../plugins/gnd/server/dnb.py) do.

**Language models:** a plugin that depends on `inference` gets the model of the user:

```python
model = self.context.service(Inference).model(user, library, "text_import")  # in the route
references = model.ask_for_list(INSTRUCTIONS, text)  # in a job
```

- `model()` checks whether an administrator allows it for the library, which model the user has chosen, and whether there is a key. Call it in the route, because the client can ask for a missing key only then. Users without the permission should not see the function: its state is `bibliograph.plugins.inference.api.state.allowed`.
- Handle the event `ModelsChanged` if the server part offers something only where language models are allowed.
- Answers take minutes, so ask in a job. Send long texts in parts, because providers end requests after some minutes.
- Do not trust the answer. Check what can be checked, as [reading.py](../../plugins/text_import/server/reading.py) does with identifiers, and let the user decide before something is stored.
- The providers come from packages in [pte-plugins](https://github.com/mpilhlt/pte-plugins), which PDF-TEI-Editor uses too, see the [README of `inference-kit`](https://github.com/mpilhlt/pte-plugins/tree/main/packages/inference-kit). To add one, write a connector there and add the package to `pyproject.toml`. Nothing in Bibliograph names a provider. All of these packages have the same commit in `pyproject.toml`; change them together.
- In tests, `inference_kit.testing.FakeService` is a server that answers what you want. Add it as a service of an administrator, see [test_text_import.py](../../plugins/text_import/tests/test_text_import.py). End-to-end tests use [service.js](../../plugins/inference/tests/e2e/service.js).

End-to-end tests reach no service either. The file `tests/web.json` of a plugin contains the answers, by address without parameters.

**Files of a library in another place:** if a plugin has fields for the place of files in its `LibrarySettings`, it takes them from `storage_fields()`, and `StorageSettings` reads them and opens the storage. Both `references` and `zotero` do this. Data that belongs to a library, but is not in its file, has to stay as long as a snapshot needs it: wait for the event `SnapshotsChanged`, and look into the snapshots with the service `LibrarySnapshots`. If nobody provides it, delete nothing.

**Restoring a library:** a plugin with tables in the file of a library gets older content when somebody restores a snapshot. All migrations run on it first. If something may not go back in time, provide a `RestoreStep`, as `references` does for versions. The event `LibraryRestored` tells that the content has changed; emit your own events for the clients then, because nobody else does.

**Names from authority files:** the interface `Authorities` is provided by the plugin `authorities`, and `references` shows its names. Other plugins get names from the items that `LibraryStore` returns and need not ask it. On the client, the editor of `references` lets users edit links through the contribution to `points.names`, which `authorities` makes. It is described in the class `api` of `references`.

**More authority files:** provide `AuthoritySources`, and `authorities` offers your files in its window, fetches the names of linked entries and stores them. Neither a route nor client code is necessary. Return the same `note` from `search()` and `fetch()`, and in `equivalents` only identifiers that the file itself names, in the form that the functions `gnd_pid`, `orcid_pid`, `ror_pid`, `geonames_pid`, `issn_pid` and `wikidata_pid` give them. `facts` has what the file says about the entry, for questions to the graph: use the predicates of [authority_facts.py](../../server/bibliograph/authority_facts.py) with `date_fact`, `text_fact` and `node_fact`, so that one query finds the entries of all files. Emit `NamesChanged` when the plugin starts, and `AuthoritySourceChanged` if a source may answer now although it did not before, for example after a change of a setting. `suggested_place` says where your file stands among the others until an administrator changes the order. [wikidata](../../plugins/wikidata/server/__init__.py) and [gnd](../../plugins/gnd/server/__init__.py) are examples.

**More kinds of relations:** provide `Vocabularies` with predicates and their labels, and the plugin `relations` offers them. `acronym` is the short name that users see beside each of them. Vocabularies only help users to choose and to read; statements with other predicates are valid too. Compare the terms with the published ontology. A term with `qualifies=True` says something about a relation, such as a page or a source, and appears under "Add detail"; with `is_date=True`, the client accepts only dates.

**Private statements:** some never leave Bibliograph, because a vocabulary marks the predicate with `is_private=True`, `Vocabularies.private_predicates()` names it, or an administrator has listed it in the settings of `relations`. If your plugin gives statements to anybody outside of the library, such as a file, a copy, another system or visitors, pass them through `context.private_predicates()` first: `public()` for statements, `hide()` for items. Ask each time, because the list can change. `test_private.py` of [relations](../../plugins/relations/tests/test_private.py) goes through all ways out; add yours there. `CREATED_BY` and `MODIFIED_BY` are private too, and nobody can enter them.

**Who has created and changed items:** the store notes the user for whom you open a library, so always pass the user who has started something to `LibraryStore.open()`, also in a job, and None only if nobody has. `LibraryContent.contributions()` returns the records. They are personal data: show them only to members of the library, and give them to nobody else. `context.describe_people()` returns the names.

- If your plugin knows an address on the web for a user, such as a profile, provide `PeopleDirectory`. The knowledge graph uses it as the address of the user.
- If it knows more about users, such as an identifier, provide `PeopleFacts`. It receives the addresses of users in the graph, and returns statements with a `subject`, without qualifiers. Only managers and administrators can query them. An address of an authority file leads to the same node as in items.
- If your plugin connects another system that knows who has worked there, set `created_by`, `modified_by` and `modified_by_at` of `RemoteItem`. A person is `<plugin>:<ID>`, with an ID that never changes. If `PeopleDirectory.describe()` returns a `user` for this person, both are shown as one. Leave out what your system says about uploads from Bibliograph, because the store knows better who it was.
- `PeopleDirectory` and `PeopleFacts` are called for each query, so keep what you need, and do not ask the web.

**Services with items to import:** provide `ItemSources`. The plugin `sources` then offers your services in its search and adds the results to a library. Return items with the general names of Zotero's fields, such as `publicationTitle`: `sources` replaces them by those of the type with the function `adapt`, and keeps the rest in `extra`. Add identifiers of persons and journals only if the service supplies them, never by comparing names. The functions `doi_of`, `isbn_of`, `issn_pid`, `orcid_pid` and `gnd_pid` recognize identifiers and write them in the one way that Bibliograph uses. `crossref` is an example.

**Databases with records:** if your service has an address for each record, its `ItemSource` can also set `has_records`, implement `record_address()` and `fetch()`, and state the address in `FoundItem.record`. The plugin `records` then finds the records of an item, links them with the statement `SAME_RECORD`, and compares them with the item. No client code is necessary. Use the address of your service itself, not that of a DOI, because the link shows where data comes from. `record_address()` gets addresses that users have entered, so accept nothing that could change a request.

- If your service can search for title and author separately, implement `find_work()` too. OpenAlex finds most books only in this way. A service such as Crossref that sorts by similarity returns the number of records as `total`, otherwise no record can be certain. Return everything that could fit; `records` compares it with the rules of [reference-matching](../../libraries/reference-matching/README.md).
- `suggested_place` says where your database stands among the others until an administrator changes the order. Put fast ones with good data first.
- `pace` is the time in seconds between two requests when many publications are looked up. Take what the terms of use of your service say.

**Looking up many publications:** use `RecordFinder`, which the plugin `records` provides if it is switched on, in a job. `databases()` returns those that the administrator has ticked, in their order. `find()` asks one of them and returns only records that could be the publication, at most one of them certain. It blocks until it is the turn of the request, because all users share the pace. Send only what `can_find()` accepts, and tell users before what is sent where. `find_all()` does this for many items, several at the same time, and passes the results to your `RecordKeeper`. The jobs of [records](../../plugins/records/server/linking.py) and `reference_extraction` use it.

**Services with citation data:** provide `CitationSources`, and the plugin `citation_data` offers your service in its window, compares the answers with the library and adds the relations. No client code is necessary. `find()` receives the identifiers of the publications in the form of `work_id`, and returns what they cite and what cites them, with the address of the evidence. `describe()` adds titles, and is called only for what is shown. Report a publication for which the service fails in `problems`, so that the others are found all the same. [opencitations](../../plugins/opencitations/server/__init__.py), [citations.py](../../plugins/wikidata/server/citations.py) of `wikidata` and [citations.py](../../plugins/openalex/server/citations.py) of `openalex` are examples.

**Services that find references in PDFs:** provide `ReferenceExtractors`, and the plugin `reference_extraction` offers your services in the menu "Extract references". No client code is necessary. `prepare()` is called while the user waits, and can refuse. `run()` then reads the file in a job, and calls `progress()` again and again, because this raises an error when the user has cancelled the job. Return the references as items with the general names of Zotero's fields, together with the printed text and the place, such as the number of the footnote. Leave `needs_text` as it is if your service cannot read images of text. Emit `ExtractorsChanged` if you offer other services than before. [simulated_extractor](../../tests/plugins/simulated_extractor/server/__init__.py) is a small example, and [grobid](../../plugins/grobid/server/__init__.py) and [text_import](../../plugins/text_import/server/extractor.py) are real ones. `WebService.send_file` sends a file to a service that needs minutes, and passes the error of `progress()` on. The package [tei-references](../../libraries/tei-references/README.md) reads references from TEI. Other plugins read what was found with `KeptReferences`.

### Content of libraries

Items, folders and names are described in [library_api.py](../../server/bibliograph/library_api.py), which is part of `bibliograph.plugin_api`. Do not read the tables of the plugin `references`; use its service:

```python
content = self.context.service(LibraryStore).open(library, user)
page = content.find(ItemQuery(sort=SortKey.TITLE))
[result] = content.save([ItemChange(key=item.key, version=item.version, fields={"title": "New"})])
```

- **Versions:** a change states the version it is based on, 0 for a new item. If somebody was faster, `status` is `conflict` and `current` contains the present state. Check the status of every result, because each object succeeds or fails on its own.
- **Parts:** what an `ItemChange` does not mention stays as it is. An empty text removes a field, null removes an identifier.
- **Notes and attachments** are items with a `parent`. `children()` returns them for many items at once. The field `note` is HTML, as in Zotero: use `note_text()` and `note_from_text()`, and never show it as HTML without cleaning it.
- **Names:** `fields` and `creators` contain names as printed. Use these for citations and exports. `ShownCreator.name` and `Item.names` contain the names that belong to the PIDs, for lists.
- **PIDs:** a name can have several, as an ordered list. The first one that has a name gives the name that is shown.
- **Fields** differ between types. Find the title, date and so on with `content.schema.field_for(type, "title")`.
- **Search:** `ItemQuery(search="author:smith year:1990-")` uses the language of the plugin `search`, see [language.py](../../plugins/search/server/language.py). `find_keys` returns the keys of everything that was found, without pages.
- **Trash:** items with `trashed` are left out, unless the query asks for them. To delete something at the wish of a user, change `trashed`; `delete` is final.
- **Events:** the store emits `LibraryChanged` after every change.
- **Files:** `can_add_files()` tells whether the library stores files. `add_file()` creates an attachment with a file, which belongs to an item or, with null as `parent`, stands on its own. `open_file()` gives access to one, and `replace_file()` changes its content. It needs the version that the change is based on, see `file_version()`, and raises `Conflict` if there is another one. With a key of your own, `add_file()` can be repeated in a job. In libraries of Bibliograph itself, the plugin `references` stores the files in the formats of Zotero, see [zotero-storage](../../libraries/zotero-storage/README.md). What is known about them is in the table `references_files`, not in the fields of the item, except for `filename`.
- **Identifiers:** if `content.schema.identifiers` is false, names cannot have PIDs. Leave them out then.
- **Statements** are triples of a knowledge graph, such as "this item cites that one", see `Statement`. A change contains all of them, like tags. Predicates and other addresses are full IRIs, never short forms. An object of the kind `item` is a key, or `library/key` for another library, and it can be missing or out of reach of the user. A page, a period or a source is a qualifier of the statement; the store then gives it an ID. `referring()` finds the items that point to others. If `content.schema.statements` is false, items cannot have statements. `write_ntriples` and `read_ntriples` turn them into lines of text and back, for systems that can only store text.
- **The other end of statements:** `LinkedItems` describes the items that statements lead to, and finds the statements that lead to an item, in all libraries that the user can open. `is_citation`, `cites` and `add_citation` recognize and add citations. Use them instead of comparing predicates.
- **Names and their links:** `new_pids()` returns the links that a name can get in addition to its own, and `copy_names()` copies the names that a library knows to another one.
- **Several libraries at once:** `UserLibraries` opens the libraries of a user when they are needed, and tells which items they may change. A `Place` names an item in one of them.
- **Comparing and changing copies:** `Candidate`, `parts_of()` and `rows_of()` compare items whose libraries have other types and fields. Note what an item was like in a `Former` before you change it, so that `restore_items()` can undo it. Every change is checked against the version that the user has seen. [duplicates](../../plugins/duplicates/server/merging.py) and [locations](../../plugins/locations/server/updating.py) are examples.
- **Items that only a plugin can determine,** such as duplicates: implement `ItemSet`, with an `id` and the method `keys()`, and return it from a method with `@provides(ItemSet)`. The query `ItemQuery(among="<id>")` then finds these items, and in the client the action `show({ among: "<id>" })` shows them in the table, where they can be sorted, searched and exported. `keys()` is called for each part of the table, so keep the result until `changes()` reports something new. If it depends on other libraries, use only those that the `user` can open. Libraries in Zotero without a copy do not support it. [duplicates](../../plugins/duplicates/server/overview.py) and [locations](../../plugins/locations/server/overview.py) are examples.
- **Citation styles and word processors:** `to_csl()` returns an item in CSL-JSON, with the names as printed.
- **The same publication:** `PublicationIndexes` recognizes publications among the items of a library, with the rules of [reference-matching](../../libraries/reference-matching/README.md). All plugins share one index for each library, which is read once after a start of the server and then follows the changes. `publication_of()` returns what is compared of an item. Do not use it for libraries whose `can_read_all()` is false, such as those in Zotero without a copy, because all their items would have to be fetched. [duplicates](../../plugins/duplicates/server/finding.py) is an example.
- **Work in the background** opens a library with `None` instead of a user.
- **Filling a new library:** `LibraryStore.fill()` writes folders, items, files and names into an empty library in one transaction, and keeps the keys and dates that they have. Everything is checked like a change by a user. It is only for whole libraries, everything else goes through `save()`. [importing.py](../../plugins/library_archive/server/importing.py) is an example.
- **Data of a plugin in archives:** if a plugin keeps something in the file of a library, provide an `ArchivePart`, so that archives contain it. `write()` returns the data as JSON, or null if there is nothing to keep, and `read()` checks them and writes them into a new library. Without it, users are told after the export that these data are missing. [search](../../plugins/search/server/__init__.py) is an example.
- The methods block, and can take long for libraries of other systems. Routes without `async` run in a thread already.

**File formats:** a plugin adds formats to import and export with the interface `FileFormats`. Existing ones are in [import_export](../../plugins/import_export/server). A format that can only be written has `can_read = False`, as those of [graph](../../plugins/graph/server/__init__.py).

**Addresses of items:** in a knowledge graph, an item has the address `<base address>/id/<library>/<key>`, which the plugin `graph` answers. If another system gives its items addresses of their own, provide `ItemAddresses`, as `zotero` does.

**The graph for queries** is a copy that [graph](../../plugins/graph/server/copies.py) calculates from the items. It follows the versions of the libraries, so nothing has to be announced. Statements and vocabularies of other plugins appear in it by themselves. Other ways to ask it are pages in its window: contribute to `points.queryPages` of `graph`, and call its action `ask` with a query, as [graph_questions](../../plugins/graph_questions/client/source/class/bibliograph/plugins/graph_questions/Plugin.js) does. Its form is described in the [README](../../plugins/graph/README.md) for users and in [describe.py](../../plugins/graph/server/describe.py).

**Libraries for administrators:** if a plugin needs a library for its own work, it can create one with `context.libraries.add(…, admin_only=True)`. Only administrators can open it, in the group "Administration" of the sidebar, and it cannot belong to a project. The plugin opens it with `LibraryStore.open(library, None)`. Store the ID that you get in the settings, and create the library again if an administrator has deleted it. `reference_extraction` does this.

**Libraries of other systems:** a plugin provides a `LibraryProvider` with a `kind`. Libraries with this kind (`python -m bibliograph add-library --kind …`) belong to it. It delivers changes since a version and accepts writes, the store does the rest. [simulated_remote](../../tests/plugins/simulated_remote/server/__init__.py) is a complete example. A provider can return a `LibraryContent` instead, which answers everything itself, so that the store keeps no copy. The plugin [zotero](../../plugins/zotero/server/__init__.py) does both. Statements stay in the copy, unless the library sets `keeps_statements`: then it receives them with each item and supplies them with its changes. If a write changes other items as well, say so with `changed_others`, and the store reads them again. `web_page()` can return the address of a page about the library, which users find in its window "Info". `label` is the name of the system, for this window and for administrators, who find it in the menu "New" of the window "Libraries", and `LibrarySettings` are the place for its address and key.

**Libraries with the key of their owner:** if the libraries of a provider use a secret of the user to whom they belong, never copy it into the settings of the library. Read it with `access.owner(library)` and `context.secrets.find()`, and connect again after the events `SecretChanged` and `UserDeleted` and in `owner_changed()` of the provider. `check_owner()` refuses a new owner whose key does not fit, `sharing_notice()` tells the owner in the window for sharing what others do with the key, and `used_by` of the `SecretService` names the libraries before the user removes it. Limit the settings that say which library the key opens to the owner, with `changed_by="owner"`. [zotero](../../plugins/zotero/server/connecting.py) does all of this.

## Client

`client/` is a qooxdoo library with a `Manifest.json`. `client/compile.js` of the core finds it, so it does not have to be registered. It contains two classes:

- `bibliograph.plugins.<id>.Plugin` extends `bibliograph.Plugin` and is started after login.
- `bibliograph.plugins.<id>.api` declares what others can use: `state`, `points`, `actions` and `events`, see `bibliograph.declare`.

**Names of classes:** write `@qx.define.Class()` without a `name`. The class has the name of its file, and the compiler takes the full name from the path: `class Plugin` in `source/class/bibliograph/plugins/sample/Plugin.js` is `bibliograph.plugins.sample.Plugin`. This also applies to unit tests. A field must not have the name of a property of the class or its superclasses, for example `label` in a subclass of a button. In the source version, creating such an object fails.

| Annotation | The method |
| --- | --- |
| `@phase(phase)` | runs in the phase `setup` or `ready` of the start |
| `@contributes(point)` | returns widgets or other objects for an extension point |
| `@observe(...keys)` | updates the interface when the state has changed |
| `@computed(key, sources)` | returns the value of a key that follows from others |
| `@loaded(key, sources)` | the same for values from the server; outdated answers are dropped |
| `@handles(action)` | carries out an action, and can change the state of the plugin with `set()` |
| `@on(event)` | handles an event of the client or the server |

**State:** a plugin lists the keys it owns in `static state`. Only actions change them, all changes of one action at once. Observers cannot change the state, so an update never starts another one. If one value follows from another, use `@computed` or `@loaded`.

**Server calls:** `context.request("list_notes", { library })` calls the method `list_notes` of the server plugin. Never write URLs. Routes of the core start with `core.`, for example `core.secrets`.

**Other helpers of the context:** `waitForJob()`, `get()`, `call()`, `emit()`, `collect()`, `watch()`, `fill()`, `bind()`, `command()`, `condition()`, `dialogs`, `signal` and `onStop()`. Everything added through the context or an annotation disappears when the plugin stops.

- `command({ label, execute, right, when })` creates a command that is enabled only if the user has the right to the open library. `when: { keys, test }` adds a condition: `test` receives the values of these state keys.
- `condition(keys, test)` follows whether something is the case. It returns an object whose property `value` is true or false. `test` works as in `command()`.
- `fill(point, owner, { container, frame })` shows the widgets that others contribute to an extension point of the plugin, and gives them object IDs below `owner`. For a menu, the `container` is the menu and the owner its button.
- `dialogs` has `alert()`, `confirm()`, `prompt()` and `choose()`. The last one shows a button for each answer, with the object ID `application/dialog/choice-<id>`.

**Limits of the compiler:** write the full name of a class of another library, `qxl.mdeditor.Text.toggleMark()`. After `const { Text } = qxl.mdeditor` the compiler does not see that the class is needed, and it can be missing in the application. Do not collect the rest of an object in a pattern (`const { a, ...rest } = b`). Babel then declares a global variable, and two such files break each other. Also avoid nested patterns with default values in declarations.

### Where things belong

The window follows version 3: a toolbar, the projects with their libraries and folders at the left, and at the right the table above the editor. Each pane has its own small toolbar at its lower edge. Put a function where its object is:

| What it concerns | Extension point |
| --- | --- |
| The selected items | `bibliograph.plugins.references.api.points.itemMenu`, the menu below the table, and context menu of the items. If users should find it easily, also `queryMenu` or `toolsMenu`, section `items`, with the same command |
| New objects | `bibliograph.plugins.references.api.points.newMenu`, the menu "New" |
| New items from elsewhere | `bibliograph.plugins.references.api.points.importMenu`, the menu "Import" |
| Another way to cite | `bibliograph.plugins.citations.api.points.citeMenu`, the menu "Cite" |
| Another way to export | a file format on the server, see [Import and export](../../plugins/import_export/README.md), otherwise `bibliograph.plugins.import_export.api.points.exportMenu`, the menu "Export" |
| Another way to search | `bibliograph.plugins.search.api.points.searchMenu`, the menu beside the search field |
| Questions to databases or to the knowledge graph | `bibliograph.plugins.references.api.points.queryMenu`, the menu "Query", section `items` or `all` |
| Other work with all libraries, or what is not needed every day | `bibliograph.plugins.references.api.points.toolsMenu`, the menu "Tools", section `all`. No plugin uses it at present, so the menu is hidden |
| Folders, or the whole library as a tree | `bibliograph.plugins.folders.api.points.menu`, the menu below the tree and context menu of the folders, and `entries` for nodes below the open library, such as the trash |
| What the table shows | `bibliograph.plugins.references.api.points.location`, the line above the table |
| A part of an item with a form of its own | `bibliograph.plugins.references.api.points.editorPages`, pages beside "Main", "About", "Notes" and "Attachments" in the editor. The action `showPage` brings one to the front |
| A way to show or edit notes or files | `bibliograph.plugins.references.api.points.viewers`, see [Notes and attachments](#notes-and-attachments) |
| Work with an attached file | `bibliograph.plugins.references.api.points.attachmentButtons`, below the list of attachments |
| Another way to change relations | `bibliograph.plugins.relations.api.points.buttons`, beside "Add relation" |
| Relations that need a form of their own | `bibliograph.plugins.relations.api.points.sections`, above the list of relations, which leaves out what a section shows |
| Relations that have a page of their own | `bibliograph.plugins.relations.api.points.folded`: "Relations" folds this kind at first and links to the page |
| Another way to find citations | `bibliograph.plugins.citation_links.api.points.citingButtons` and `citedByButtons`, above the lists "Citing" and "Cited by" |
| Work with references that were found in PDFs | `bibliograph.plugins.citation_links.api.points.referenceDetails` and `referenceActions`, beside and below the list "Citing", with the state `reference` and `ticked` |
| Progress of work with items | `bibliograph.plugins.references.api.points.status`, beside the number of items |
| The user | `bibliograph.api.points.userMenu`, the menu with the name of the user |
| Settings of the user | a setting or a tab in the window "Settings", see [Settings of the user](#settings-of-the-user) |
| The open library as a whole, such as its backups | `bibliograph.api.points.libraryMenu`, the menu "Library", and context menu of the libraries |
| Configuration and maintenance of the whole application | `bibliograph.api.points.adminMenu`, the menu "Admin", which only administrators see |
| What a link to the application should show again | `bibliograph.api.points.address`, see [Address of the page](#address-of-the-page) |
| The whole application | `bibliograph.api.points.toolbar`, `toolbarEnd`, `sidebar`, `workspace` and `statusbar` |

**Context menus** have no extension points of their own. A right click on an item, a folder or a library opens the same menu as the button with the gear or "Library", so a contribution to `itemMenu`, `menu` or `libraryMenu` is in both. The right click first selects the item, or opens the folder or library. Commands therefore always concern the present state, and never need to know what was clicked.

**Buttons of the toolbar:** plugins add entries to the menus of the toolbar, and no buttons of their own. A new button is only for an action that most users need often, and that fits in none of the menus. It is a contribution to `toolbar` with one of the sections `add`, `output` and `more`. For an action with alternatives, use `bibliograph.SplitButton`, and let the context fill its menu:

```javascript
@bibliograph.annotation.contributes(bibliograph.api.points.toolbar)
toolbarButton() {
  this.button = new bibliograph.SplitButton(this.tr("Cite"), "@BootstrapIcons/quote/16");
  return [{ id: "citations", section: "output", widget: this.button }];
}

@bibliograph.annotation.phase(bibliograph.api.phases.ready)
createMenu() {
  const menu = this.context.fillMenu(bibliograph.plugins.citations.api.points.citeMenu, this.button);
  const command = this.context.command({ label: this.tr("Bibliography and references …"), execute: () => … });
  menu.setOwn([{ id: "citations-window", widget: new qx.ui.menu.Button(null, null, command) }]);
}
```

- **A click does the first visible entry.** So the entry with the lowest `order` is the most common action. `setMainCommand()` is for the exception that a click must do something else.
- **A button without entries disappears,** and is grey if its entries are.
- **`fillMenu()` also shows administrators which plugin an entry comes from.** Other users never see it. If a plugin creates entries for others, `source` names the other plugin.
- **In a narrow window the buttons lose their labels,** so each needs an icon.

**Sections of menus:** a contribution to `userMenu` or `adminMenu` names its `section`. The sections are listed in [api.js](../../client/source/class/bibliograph/api.js), and `order` applies within a section:

```javascript
@bibliograph.annotation.contributes(bibliograph.api.points.adminMenu)
adminButtons() {
  const command = this.context.command({ label: this.tr("Check data"), icon: "icon/16/actions/system-run.png", admin: true, execute: () => … });
  return [{ id: "sample", section: "data", widget: new qx.ui.menu.Button(null, null, command) }];
}
```

Exclude an entry (`button.exclude()`) while the user cannot use it at all. Headings, lines and empty menus then disappear by themselves. The menu only hides what others may not do, so the server has to check the rights too.

Functions that need more space, such as a search in other services, open a window. Use `bibliograph.Window` for it, see [Windows](#windows). Pages in the workspace are for views that replace table and editor; tabs appear if there are several. The part `statusbar` and the menus are invisible while they are empty.

Use only icons of the icon theme (`icon/16/actions/list-add.png`) with an `@asset` for them, and leave colours, fonts and decorators to the theme.

### Windows

Windows are of the class `bibliograph.Window` or extend it. It is a `qx.ui.window.Window` with the mixin `qx.ui.window.MDetachable`, which the [fork of qooxdoo](contributing.md#qooxdoo) adds: a button in the caption bar moves the content to a browser window of its own, and closing that brings it back. Messages, questions and small forms are the exception: they stay a `qx.ui.window.Window`, because they have to be answered at once. For the code of a window this means:

- `isVisible()` is false while the content is in the other browser window. Ask `isVisible() || isDetached()`.
- The global `document` and `navigator` are always those of the main window. Use `qx.dom.Node.getWindow(element)` for the clipboard, for example.
- Listeners for keys on the window work in both states. Add other listeners for the content to `getChildrenContainer()`.
- `context.dialogs` opens in the browser window in which the user is working. Nothing needs to be done for this.
- A modal window stays modal: the main window is blocked until it is closed.

In end-to-end tests, `detachWindow(page, id)` presses the button and returns the new page.

Users can move the pages of the editor to browser windows too, also those that plugins contribute to `editorPages`. The page is the same widget with the same object ID, and `show` is called as before. For its code, the points about `document`, `navigator` and `context.dialogs` above apply, and also:

- Ask `isSeeable()` or listen to `appear` before loading what the page shows. Do not ask whether the page is the selected one.
- If the page opens a window, call `context.dialogs.place(window)` before, so that it appears where the user is working.
- If users can write longer texts on the page, give it a method `save()`. It is called when the page moves, because a field does not notice that the user has left it if its browser window is closed.

In end-to-end tests, `detachEditorPage(page, id)` moves a page and returns the new browser window.

### Dialogs and forms

Write dialogs and forms that are built by hand as XML files, with the library [qxl.markup](../../client/libraries/qxl.markup/README.md). The compiler checks the files and reports mistakes with file and line. The plugin `sample` has an example: [NoteDialog.xml](../../plugins/sample/client/source/class/bibliograph/plugins/sample/NoteDialog.xml) contains the widgets, and [NoteDialog.js](../../plugins/sample/client/source/class/bibliograph/plugins/sample/NoteDialog.js) beside it the behavior:

```javascript
/* global qxl */
@qx.define.Class()
class NoteDialog extends qxl.markup.Dialog {
  static markup = bibliograph.plugins.sample.markup.NoteDialog; // generated from NoteDialog.xml
}
```

```javascript
const dialog = new bibliograph.plugins.sample.NoteDialog();
this.page.addOwnedQxObject(dialog, "note"); // the field "text" is then application/workspace/sample/note/text
const values = await dialog.edit({ text: "" }); // null if the user cancels
```

- The comment `global` is for `qx lint`, which knows only the namespace of the plugin.
- Texts in the XML file are translated like those in the code: add them to the `.po` files of the plugin.
- For widgets of your own, put a file `markup.json` beside the `Manifest.json` of the client.
- Simple messages and questions need no file, use `context.dialogs`.

### Settings of the user

A plugin that requires `preferences` adds settings to the window with a contribution to `bibliograph.plugins.preferences.api.points.settings`: `{ id: "sample.compact", label, kind: "boolean", init: false }`. The state `values` of the same class contains what the user has chosen, or the default that administrators have set for everybody; if a setting is missing there, `init` applies. The action `set(values)` also stores values without a contribution, for example the citation style that was used last. A tab with a widget of its own is a contribution to `sections`: `{ id: "sample", label: this.tr("Sample"), widget, order }`. Its tab is hidden while the widget has the visibility `excluded`. The plugin `access_admin` adds the tab "Password" in this way.

**Panes and tables** remember how the user has arranged them after a contribution to `points.layout`: `{ id: "sample.panes", widget }` for a `qx.ui.splitpane.Pane`, and `{ id: "sample.table", widget, widths: ["2*", 60] }` for a `qx.ui.table.Table` with the column model `Resize`. `widths` are the original widths of the columns, which the plugin also gives to the table. Columns are stored by the IDs of the table model, so they can be added and removed later.

Settings for the whole installation are described on the server, see [Server](#server).

The state `secrets` lists the services that need a password or key, and the action `changeSecret(service)` lets the user enter one. Texts that the server sends by language, such as the `labels` of a service, are shown with `bibliograph.api.localize(texts)`.

### Waiting for jobs

If a route starts a job and returns its ID, `context.waitForJob(id, onProgress)` returns the result of the job, or throws its error. It does not matter if the job ends before the answer arrives, or if events are lost. The plugin [clipboard](../../plugins/clipboard/client/source/class/bibliograph/plugins/clipboard/Plugin.js) is an example.

### Working with table, editor and folders

A plugin that requires `references` finds everything in `bibliograph.plugins.references.api`:

- **What the user sees:** the state of `references` has the `selection` (keys), the `item` if exactly one is selected, the `info` about the open library with its schema, and `editable`.
- **Projects:** the state `projects` of the core has the projects of the user with the IDs of their libraries. A library can be in several projects. What the user may do with it does not depend on the project in which it was opened.
- **Folders** in the state of `folders` are those of the open library. The tree also shows folders of other libraries, but these cannot be changed before their library is open.
- **Other items in the table:** call the action `show(query)`. The query has the parameters of the route `find_items`, for example `{ folder }`, `{ search }`, `{ trashed: true }` or `{ among: "duplicates" }`.
- **Comparing items:** `ComparisonTable` shows items side by side, with a value to choose in each line, and names their links with the result of the action `listAuthorityFiles()`. `ResultLine` tells what was done, with a button to undo it.
- **Deleting:** the button calls the action `discard(keys)`, which the plugin `trash` handles. Without it, the items are deleted for good after a question.
- **After a change through the server** nothing has to be done. The event `library.changed` updates table, editor and folders of all users.
- **What a library allows** is in the state `info`, for example `can_add_files`. If this changes on the server, call the action `reload({ info: true })`.
- **Drag and drop:** dragged rows have the type `api.ITEMS`, the data are keys. Dragged folders have the type `api.FOLDER` of the plugin `folders`.
- **Drop targets:** the core highlights every widget with `droppable` that accepts what is dragged. Its listener for `dragover` calls `preventDefault()` if nothing can be dropped, or if nothing would change. If the drop always does the same, whatever keys are pressed, the listener calls `bibliograph.api.showDropAction("copy")` (or `"move"`, `"alias"`), so that the pointer shows it.
- **Items and folders dropped on other libraries** are handled by the first contribution to the extension point `copying` of `folders`, which is that of `clipboard`.

The editor saves a field when the user leaves it. `Draft` combines this with changes of others and asks the user only if both have changed the same field. Statements of an item are combined one by one, without a question. A page that another plugin adds to the editor saves with the action `edit({ key, parts })`, so that the same happens there. [relations](../../plugins/relations/client/source/class/bibliograph/plugins/relations/Plugin.js) is an example.

### Address of the page

The address can tell what the user sees, so that a link shows the same again: `#library=books&folder=K2M4P6QR&item=AB12CD34`. A plugin adds a part with two contributions. The names below are those of a plugin `sample`.

The client connects the part with a state, and opens a value from a link:

```javascript
@bibliograph.annotation.contributes(bibliograph.api.points.address)
addressParts() {
  const part = new bibliograph.AddressPart();
  this.context.bind(bibliograph.plugins.sample.api.state.view, part, "value");
  return [{ id: "sample-view", order: 80, part, open: async value => this.show(value ?? "default") }];
}
```

The server names it for administrators, who can switch parts off:

```python
@provides(AddressParts)
def address_parts(self) -> AddressParts:
    return AddressParts([AddressPart(id="sample-view", labels={"en": "View", "de": "Ansicht"}, needs=["library"])])
```

- **Values** are short texts, best keys that do not change. Null means the default, which the address leaves out.
- **`open` runs for each link**, with null if the link does not name the part. It ends when the next part can follow, and stops when its `signal` fires. An error has a message for the user. The entries `order` and `values` are described in the class [api](../../client/source/class/bibliograph/api.js).
- **Links come from strangers.** `open` only shows something. It never changes data, and it goes through the same requests as a click, so the server checks the rights.
- **`needs`** names the parts without which this one has no meaning.
- **Existing parts:** `project` and `folder` of `folders`, `list`, `item` and `page` of `references`, `search` of `search`. [url_state](../../plugins/url_state/README.md), which writes the address and follows links, adds `library`, because the open library belongs to the core.
- **Links that are followed once**, such as `#manual=…`, use no part. Take the parameter out of the address with `bibliograph.api.takeFromAddress(name)`, which leaves the others alone.

### Notes and attachments

The pages "Notes" and "Attachments" of the editor have a list at the left. What the user selects is shown at the right, or in a browser window of its own, by a viewer. Viewers are contributions to `bibliograph.plugins.references.api.points.viewers`:

```javascript
@bibliograph.annotation.contributes(bibliograph.plugins.references.api.points.viewers)
viewers() {
  return [{ id: "sample", label: this.tr("Sample"), kind: "attachment", order: 50, accepts: child => /\.txt$/i.test(child.getFileName()), create: () => new TextView() }];
}
```

- `accepts(child)` decides without loading the file. If it returns a text instead of `false`, the button of the viewer is disabled and shows the text as the reason.
- `create()` is called for the page and again for each window, so a viewer must not share widgets.
- The widget has `showChild(child)`, which is called again when the child has changed, and optionally `finish()`, which saves what is not finished. The child has the methods of the class [Child](../../plugins/references/client/source/class/bibliograph/plugins/references/Child.js), such as `getNote()` and `getFileAddress()`.
- The widget can be in another browser window. The global `document` is that of the main window, and `requestAnimationFrame` of the main window stops while that window is hidden. `PdfView` in `pdf_viewer` shows what to do.
- An editor has `isEditor: true` and calls `child.saveNote(from, to)` with the HTML before and after the change. Conflicts with changes of others are handled there. New notes are opened in the first editor. A WYSIWYG editor would be one more contribution of this kind, with a lower `order` than `markdown_editor`; the core and `references` stay as they are.
- A viewer for files reads them with `child.readFile(maxSize)`. If `child.canSaveFile()` is true, it can save them with `child.saveFile(content, version)`, which handles conflicts too. `TextView` in `text_editor` is an example.
- What works with the selected file, but does not show it, is a button: a contribution to `points.attachmentButtons`, whose `show(child)` is told what is selected. [ocr](../../plugins/ocr/client/source/class/bibliograph/plugins/ocr/Plugin.js) is an example.
- If you need the text of a PDF that contains only images, call the action `recognizeText({ key, reason })` of `references`. It is optional, so the result is undefined if no plugin can recognize text. The server tells the client with the error `NoTextLayer` that text is missing, best with the detail `attachment`.
- Notes are HTML that others have written. Show them only as `NoteView` in `note_viewer` does: cleaned, and in a frame without scripts.

### Files

A `File` or `Blob` as `body` of `context.request()` is sent as it is. `context.address(operation, parameters)` returns the address of a route with the method GET, for a link to a file. Both also reach routes of the core, whose names start with `core.`.

### Extensions

An extension is an ES module in `extensions/` that exports a class. It receives the same context, uses the global variables `qx` and `bibliograph`, and lists its annotations in a table, because browsers do not support decorators yet:

```javascript
export default class Counter {
  static annotations = { showNumber: bibliograph.annotation.observe(bibliograph.plugins.sample.api.state.notes) };
}
```

**Contributing to plugins that may be missing:** a compiled class can contribute only to the core and to plugins that it requires, because everything it names has to run. For other plugins, write an extension and name them in `[extensions]` of the manifest. It is loaded only while they run, and may then use them like a dependency. These plugins are no dependencies of the plugin itself, so they may even need it: `demo` needs `folders`, and `extensions/tour.js` of `folders` contributes to `demo`.

A plugin can consist of extensions only. Then the client does not have to be compiled again when it is added.

### Chapters of the tour

The plugin [demo](../../plugins/demo/README.md) leads users through the application, with chapters of other plugins. A plugin contributes chapters with the file `extensions/tour.js`, which `[extensions]` connects with `demo`. The one of [sample](../../plugins/sample/extensions/tour.js) is the shortest, and the types are described in the class [api](../../plugins/demo/client/source/class/bibliograph/plugins/demo/api.js) of `demo`:

```javascript
const { annotation, plugins } = bibliograph;

export default class Tour {
  static annotations = { chapters: annotation.contributes(plugins.demo.api.points.chapters) };

  constructor(context) {
    this.context = context;
    context.addTranslations({ de: { "Search for “Ehrlich”.": "Suchen Sie nach „Ehrlich“." /* … */ } });
  }

  chapters() {
    const { state, actions } = plugins.references.api;
    return [{
      id: "search",
      order: 20,
      title: this.context.tr("Search"),
      description: this.context.tr("In the table, and by author or year"),
      prepare: () => this.context.call(actions.show, {}),
      steps: [{
        task: this.context.tr("Search for “Ehrlich”."),
        target: ["application/toolbar/end/search"],
        done: this.context.condition([state.query], ({ query }) => query.search === "Ehrlich"),
        show: () => this.context.call(plugins.search.api.actions.find, "Ehrlich"),
        result: this.context.tr("The search looks into all fields.")
      }]
    }];
  }
}
```

- **A task is something real.** The user clicks in the application itself, and `done` follows its state, so it does not matter how the user has done it. `show` does the same through actions.
- **`target` lists object IDs**, and the last visible one is marked. For an entry of a menu, name the button first and the entry after it.
- **To click a button for the user**, call `plugins.demo.api.click(id)`. It waits until the button can be clicked, for example because a list is still being loaded.
- **Every step can be reached alone**, because users skip steps and come back later. Give a step a `prepare` if it builds on the one before.
- **The content is that of the example library** in `plugins/demo/server/examples`. Refer to items and folders by their keys. If a chapter changes items, name them in `examples`, and they are restored before it starts. Do not mention numbers that change with what the user does.
- **Texts are short:** a task is one sentence, a result one or two. Use the words of the interface.
- **Raise `version`** if a chapter shows something new. Users who have completed it see that.
- Two to four steps are enough for a chapter. `plugins/demo/tests/e2e/demo.spec.js` goes through all chapters with "Show me".

### Look

The theme [Bootlace](../../themes/bootlace/README.md) has a light and a dark version, and users can switch while the application runs.

- Use names for colors, for example `text-muted`, `invalid` for errors, `link`, `border` or `background-pane`. All names are in [ColorLight.js](../../themes/bootlace/source/class/qxl/bootlace/theme/ColorLight.js).
- Give the main button of a form the appearance `primary-button`.
- Use the icons of Bootstrap, for example `@BootstrapIcons/trash/16`, or the names in [Icon.js](../../themes/bootlace/source/class/qxl/bootlace/theme/Icon.js), such as `icon/16/actions/list-add.png`.

### Object IDs

The interface is a tree of qooxdoo objects, and the object IDs follow what the user sees: the button "New" is in the toolbar of the list on the page "references", so it is `application/workspace/references/list/toolbar/add`.

- **Write a class for every pane, window and group of widgets.** Its parts are methods with the decorator `@qx.define.Object()`, which create a widget when `getQxObject()` asks for it for the first time. The class then owns it. [ListView](../../plugins/references/client/source/class/bibliograph/plugins/references/ListView.js) and [SearchBox](../../plugins/search/client/source/class/bibliograph/plugins/search/SearchBox.js) are examples.
- **Such a class knows neither state nor context.** It announces what the user does with events, or offers its buttons. The class `Plugin` connects both: `list.getQxObject("toolbar/delete").setCommand(command)`.
- **Use `addOwnedQxObject(widget, id)`** only for widgets that depend on data, such as the fields of the editor, or if several are created in the same way.
- **Call `removeOwnedQxObject(widget)` before `destroy()`** when new widgets with the same IDs replace old ones. `destroy()` keeps the ID until later, so `addOwnedQxObject()` would throw an error.
- **Contributions belong to the part that shows them.** The parts of the window are `application/toolbar`, `application/toolbar/user`, `application/toolbar/admin`, `application/toolbar/library`, `application/toolbar/end`, `application/sidebar`, `application/workspace` and `application/statusbar`. A contribution with the ID `sample` in the workspace is `application/workspace/sample`.
- **A window belongs to the button that opens it,** for example `application/toolbar/user/preferences/window`.

IDs that others may use are documented in the class `api` and in the classes it refers to.

### Translations

Compiled plugins use `this.tr()` and `source/translation/<language>.po` in their own library. Write these files by hand: `qx compile --update-po-files` puts the texts of plugins into the files of the core, because their namespace starts with that of the core. Remove them there. Extensions use `context.addTranslations()` and `context.tr()`.

## Tests

- **Server:** the fixture `start_app("sample")` in `conftest.py` runs an application with the given plugins. `add_user("ann", "books", Right.EDIT)` returns a client that is logged in.
- **Client:** classes in `bibliograph.plugins.<id>.test` run with `npm run test:client`.
- **Both kinds of libraries:** a feature that reads or writes the content of libraries has to work with those of other systems too. Start the application with `simulated_remote` from `tests/plugins`, and run the test for the kinds `local` and `remote`, as in [test_folders.py](../../plugins/folders/tests/test_folders.py).
- **End to end:** `tests/e2e/helpers.js` logs in, opens pages and libraries, finds widgets by object ID, brings tabs to the front (`openTab`), finds nodes of the tree by library and key (`treeNode`), and switches plugins on and off. `tests/e2e/server.py` creates the users `ann` and `carl`, who can edit, and `bob`, who can only read, and the libraries `books` and `remote`. For two users at the same time, open a second browser context, as in [references.spec.js](../../plugins/references/tests/e2e/references.spec.js). Start a drag in the middle of a table cell, because its border changes the width of the column.
