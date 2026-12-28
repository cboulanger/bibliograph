# Zotero

A library in [Zotero](https://www.zotero.org) can be used in Bibliograph, while others go on using it in the Zotero app. Both show the same items, folders, tags, notes and relations.

An administrator connects the library, see [Setting up a library](../../plugins/zotero/README.md#setting-up-a-library).

## What is different

- **Changes** arrive in Zotero and come from there. The state is shown below the table. "Synchronization with Zotero", in the menu with the name of the library, starts it by hand.
- **Conflicts:** if the same field was changed here and in Zotero, an editor decides which version to keep.
- **The author of changes** in Zotero is always the person whose key the administrator has entered.
- **Relations** that Zotero does not know are kept in a note with the title "Relations (Bibliograph)". Please do not change it.
- **Read-only:** if you cannot change anything, click on "read-only" below the table. It tells you the reason.

For all details, see [Zotero](../../plugins/zotero/README.md).
