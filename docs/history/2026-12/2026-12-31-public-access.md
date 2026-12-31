# Public access

Status: built, 2026-12-31. Christian approved the recommendations of the [spec](https://claude.ai/artifact/6s2FFV1pqnxvvuQ1UMrAio) with two changes: managers can open libraries too, and viewers get the page for reading instead of the disabled form.

## Goal

Everybody can read libraries that were opened, without an account: search, cite, export. The interface is reduced to that. The settings say which plugins work for visitors, with few of them at first.

## Decisions

- **The normal window, reduced**, not a separate page like a library catalogue. Otherwise every plugin would need a second interface.
- **Visitors have no account.** `VISITOR` is one user without an ID for all of them. The server stores nothing about them, and they get no cookie. That distinguishes it from `guest_login`, where each visitor becomes a user who can write.
- **Routes are opened one by one** with `Permission.VISIT`. Opening everything with `VIEW` would have been less work, but some of these routes synchronize with other systems, and some plugins show what is not meant for the public. A test calls every route as a visitor and compares the result with a list.
- **The right `VISIT` is below `VIEW`.** It comes only from a library that is open, never from a project. Members with an account who do not belong to such a library have it too, so they see the same as visitors.
- **The store filters the content**, not the routes. `LibraryStore.open()` returns a `PublicContent` for everybody who only has the right `VISIT`. So a plugin cannot show the trash or a note by mistake, and exports and citations need no code of their own for this.
- **Notes and files stay closed** until they are released for a library. PDF files of articles usually belong to a publisher.
- **A plugin says whether it can work for visitors** with `visitors` in `plugin.toml`, and administrators choose among these.
- **Managers of a project can open its libraries**, but not those that are read-only in their project, because these belong to others.
- **Libraries in Zotero** can be public only with a copy. Visitors never start a synchronization.

## Decided while building

- **What was found in PDF files is not public**, although `citation_links` shows it to members. It is work in progress and quotes from the files. The relations between items are public.
- **Notes about names** (`Entity.note`) are left out too.
- **A session that has ended is not a visit.** A request with an old cookie is answered with 401, so that a member does not suddenly see less without knowing why. `GET /session` then removes the cookie.
- **Searching in all libraries** covers the public ones for visitors only. Members search in their own.
- **`LibrarySettings` has `for_managers`**, so that other plugins can leave decisions about a library to its managers too.
- **`RateLimit`** is part of the plugin API, and `guest_login` uses it as well.

## Decided while building the client

- **Visitors start in the normal application** with a state `visitor` instead of a second one. When the user changes, all plugins stop and start again, so no plugin has to handle a login while it runs.
- **`ItemReader` replaces the form for everybody who cannot edit**, not only for visitors: viewers, and members in read-only libraries. It has the tags too, so the page "About" is not shown.
- **401 instead of 404** for a visitor who asks for a library that is not public. The client can then offer the login, and an old link of a member works after it. It says the same whether the library exists or not.
- **A member whose session ends sees the login page**, with a way to the public libraries, and not suddenly the public view.
- **Notes and files that are not released have no page.** The schema for these users leaves out their types.
- **Settings of visitors**, such as widths of columns, live only until the page is closed.
- **Managers find the settings of a library in "My projects"**, because the window for libraries is only for administrators. They see only the settings with `for_managers`.
- **No graph queries for visitors:** they can make the server work for a long time.

## Not included

- Pages for search engines, a layout for phones, and statistics.
- Hiding single fields or tags.
- A title and functions of their own for each library.
- Live updates: visitors see changes after a reload.
