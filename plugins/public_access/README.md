# Public access

Lets everybody read libraries that you open, without an account. Visitors can search, cite and export. They cannot change anything. The plugin is switched off by default, and nothing is public until you open a library.

## For visitors

The page shows the public libraries with their folders at once, and each item on a page that is easy to read, with working links. "Log in" leads members to the login page, and "To the public libraries" there leads back.

Members see the public libraries of others too, in a part of their own in the sidebar. They cannot change them.

Visitors have no account, and the server stores nothing about them. A choice such as the width of a column lasts until the page is closed.

## For managers

Managers of a project can open its libraries. In the menu with your name, open "My projects", select the project, and click "Settings …" beside the library. The library then has these settings, all of them off at first:

| Setting | What it does |
| --- | --- |
| Open to everybody | Everybody can read, cite and export the items, and see folders and tags |
| Show notes | Notes appear with the items and in exported files |
| Offer attached files | Everybody can open the PDF files and other attachments |

- **Attached files:** release them only if you may publish all of them. PDF files of articles usually belong to a publisher.
- **Everything else is public:** all fields of the items, tags, relations and names. If something is not meant for others, move it to a library that stays closed. The trash is always closed.
- **Closing a library** takes effect at once.
- **A library that is read-only in your project** belongs to others. Only its own managers can open it.

## For administrators

Administrators can open every library in the window for libraries. Those that only administrators can open cannot be public, and libraries in Zotero can only if Bibliograph keeps a copy of them.

These settings are in the menu "Admin", "Plugins":

| Setting | At first |
| --- | --- |
| Title | "Public libraries" |
| Text for visitors | None |
| Functions for visitors | Search, citations, export, links |
| Show "Log in" | On |
| Address of the imprint, address of the privacy policy | None |
| Requests per minute from the same network address | 600 |
| Citations and exports per minute from the same network address | 60 |

- **Functions for visitors** lists the plugins that can work without an account. Tick others if you need them, such as relations, or the viewers for notes and PDF files. The viewers show something only in libraries whose notes or files are released.
- **Without "Log in",** members open the page with `#login` at the end of the address.
- **Behind a web server,** the limit for each address needs the address of the visitor, see [Without these files](https://github.com/cboulanger/bibliograph/blob/main/docs/administration/deployment.md#without-these-files).
- **To close everything at once,** switch the plugin off. It remembers which libraries were open.
