# References

The heart of Bibliograph: stores the items of the libraries, and shows them in the table and the editor. The plugin is always switched on.

## What you can do

- **Browse:** a click on the title of a column sorts the table.
- **Create an item** with "New" in the toolbar. A click uses the type that you have chosen last, and the arrow beside it lets you choose another one, such as book or article. The plus sign below the table has all types too.
- **Edit:** select an item, and change its fields, persons and tags in the editor. A field is saved when you leave it.
- **Read:** if you cannot change an item, because you are a viewer or the library is read-only, you see a page for reading instead of the form. It shows only the fields that are filled in, with the tags.
- **Library catalogs and call numbers:** an item can have any number of them. Click `…` beside "Library Catalog", add an entry for each catalog or library, and link it with an authority file if you like. As soon as there are entries, a list replaces the two fields. The first entry stays in the fields of the item, so citations, exports and Zotero have it. All of them are also among the [relations](../relations/README.md) as "is held by".
- **Do something with items:** a right click shows the same menu as the button with the gear below the table. If several items are selected, it is for all of them.
- **Tag an item:** on the page "About" of the editor, type a tag and press Enter. The `×` on a tag deletes it from the item.
- **Who has changed an item:** the end of the page "About" tells who has created the item and who has changed it last. "All editors" shows everybody who has changed it, each with the time of the latest change. If you cannot change the item, you find this below its fields.
- **Notes and attachments** have pages of their own below the editor. Click one in the list to see it at the right. The button at the upper right moves it to a window of its own.
- **Pages in windows of their own:** the name of the page that you see below the editor has a button that moves the page to a window of its own, for example to another screen. The window always shows the item that is selected in the table. Close it, and the page is back in the editor. A click on the name of the page brings its window to the front.
- **Delete** the selected items. With the plugin [Trash](../trash/README.md) you can restore them.

Types and fields are those of [Zotero](https://www.zotero.org).

## Working together

Changes of others appear at once, so there is no button to reload. If you and somebody else change the same field at the same time, Bibliograph asks which version to keep.

## Who has created and changed items

Bibliograph records this from the moment on when it has this function, so nothing is known about earlier changes.

- All members of a library see it, visitors without an account never. It is not in exports, copies and archives. If you copy or import an item, you are the one who has created the copy.
- Managers and administrators can query it in the [knowledge graph](../graph/README.md).
- If a user is deleted, "a former user" stands instead of the name.
- Administrators choose in the menu "Admin", "Plugins", "References" whether it is recorded. They can also delete what was recorded, in all libraries at once. [Snapshots](../backup/README.md) from before still contain it. If such a snapshot comes back while "delete" is chosen, it is deleted there too.
- In libraries of [Zotero groups](../zotero/README.md), the people who work with Zotero itself are there too.

## Good to know

- If the system that a library belongs to cannot be reached, the reason appears below the table. Click on it to try again.
- If you change the type of an item, fields that the new type does not have are lost. Bibliograph asks before.
- Notes and files are shown by other plugins: [Notes](../note_viewer/README.md), [Markdown editor](../markdown_editor/README.md), [PDF files](../pdf_viewer/README.md) and [Text files](../text_editor/README.md). Other files open in the browser.
- Files can be attached to items in Bibliograph's own libraries, and in those of [Zotero](../zotero/README.md) if it allows that. A file can have up to 500 MB.

## Storage for files

Administrators choose for each library where its files are, in the menu "Admin", "Libraries". This is for Bibliograph's own libraries; those of Zotero have the same settings in their own form.

| Storage | Format |
| --- | --- |
| Directory on the server | One directory for each attachment with the file in it, as in Zotero's directory `storage`. Without another path, it is in `plugins/references/files` of the data directory |
| WebDAV server | A ZIP archive and a file with the checksum for each attachment, as the Zotero app writes them |
| S3 storage | As in a directory |

- **Each library has a directory of its own.** On a WebDAV server, its name begins with `bibliograph-`. Never put it into the directory `zotero` of a Zotero app: the app deletes files there that it does not know.
- **Moving the files:** a library that has files already accepts another place only if the files are there. Copy the directory first, then change the setting. The files cannot be moved to another kind of storage yet.
- **Deleting:** the trash keeps the files. After an attachment is deleted for good, its file stays as long as a [snapshot](../backup/README.md) of the library knows it, so that you can go back. If the plugin "Backup" is switched off, all files stay.
- If a library is deleted, its files in the data directory are deleted too. Those in other places stay.
