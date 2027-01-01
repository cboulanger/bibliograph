# Zotero

A library in [Zotero](https://www.zotero.org) can be used in Bibliograph, while others go on using it in the Zotero app. Both show the same items, folders, tags, notes and relations.

## Connecting libraries

If you may create libraries, click on "+" beside "My libraries" in the sidebar, and choose "Zotero …". Bibliograph leads you to Zotero, where you create a key for it. Then you see all your libraries and groups there, and tick those that you want to use here. See [Connecting your libraries](../../plugins/zotero/README.md#connecting-your-libraries).

You can share such a library like every other. The others then use it with your key, which they do not see.

## Signing in with Zotero

If the login page has the button "Sign in with Zotero", you can use your account there instead of a password. The first time, you enter your password of Bibliograph once, to connect the two accounts. If you have no account here, you may be able to create one there. See [Signing in with Zotero](../../plugins/zotero/README.md#signing-in-with-zotero).

## What is different

- **Changes** arrive in Zotero and come from there. The state is shown below the table. "Synchronization with Zotero", in the menu "Library", starts it by hand.
- **Conflicts:** if the same field was changed here and in Zotero, an editor decides which version to keep.
- **The author of changes** in Zotero is always the person whose key the library uses. This is its owner, or somebody whose key was entered for this library.
- **Relations** that Zotero does not know are kept in a note with the title "Relations (Bibliograph)". Please do not change it.
- **Read-only:** if you cannot change anything, click on "read-only" below the table. It tells you the reason.

For all details, see [Zotero](../../plugins/zotero/README.md).
