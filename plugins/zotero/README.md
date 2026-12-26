# Zotero

Connects libraries with [Zotero](https://www.zotero.org), so that you can work with the library of a group or a user in Bibliograph and in Zotero.

## Setting up a library

1. Choose "Libraries" in the menu "Admin", then "New" and "Zotero".
2. Enter the address of the group on zotero.org, or `users/<number>` for the library of a user.
3. Enter a [key for Zotero](https://www.zotero.org/settings/keys). Public libraries can be read without one.
4. Choose how to use the library, and press "Save and check".
5. Add the library to a [project](../access_admin/README.md), so that its members can use it.

| Use | Advantages | Limits |
| --- | --- | --- |
| With a copy | Fast, searchable in all ways, works without a connection to Zotero | The first synchronization can take a while |
| Without a copy | Nothing is stored in Bibliograph | Every step waits for Zotero, only simple searches, no identifiers of names |

## Synchronization

A library with a copy is synchronized when somebody opens or changes it, and every 15 minutes, which can be changed. The state is shown below the table. "Synchronization with Zotero", in the menu with the name of the library, shows problems and starts it by hand.

If the same field was changed here and in Zotero, an editor decides which version to keep. Everything else goes on.

## Files

Attached files of a library with a copy are stored in a directory on the server, with WebDAV or in S3. You choose whether all files are copied, each when somebody opens it, or none.

## Good to know

- **Everybody who may use the library in Bibliograph uses it with this one key.** Zotero shows the owner of the key as the author of all changes.
- The address of a library cannot be changed after the first synchronization.
- Writing to Zotero was tested only with a simulated server so far. Try it with a group made for this first.
- The plugin [Backup](../backup/README.md) does not save these libraries.
