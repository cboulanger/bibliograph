# Zotero

Connects libraries with [Zotero](https://www.zotero.org), so that you can work with the library of a group or a user in Bibliograph and in Zotero.

## Connecting your libraries

If you may create libraries, see [Users and projects](../access_admin/README.md):

1. Click on "+" beside "My libraries" in the sidebar, and choose "Zotero …".
2. The first time, Bibliograph needs a key from Zotero. Choose what Bibliograph should be able to do, and click on "Get a key from Zotero". Zotero opens in a second window. Sign in there if it asks you, and save the key. It comes to Bibliograph by itself, and is stored with your "API keys".
3. Tick the libraries that you want to use here. The pencil gives a library another name in Bibliograph.
4. Choose how to use them, and click on "Connect".

If "Get a key from Zotero" is missing, the server is not registered at Zotero, see below. Then the window leads you to the page where you create a key, and you copy it from there.

The list has all libraries that your key gives access to and that you do not have here yet. For a public library, or one that needs another key, choose "Set up a library by hand".

The libraries belong to you, and you can share them. **Everybody with whom you share a library uses it with your key,** and Zotero shows you as the author of their changes. Nobody else sees the key.

- **Replacing the key:** get a new one with "Change key …", or enter it in "API keys". It applies to all libraries that use it. If Bibliograph got the old one from Zotero, "Change key …" deletes it there. If libraries would stop working with the new key, Bibliograph asks first.
- **Removing the key:** the libraries are not synchronized any more. What was copied can still be read.
- **Handing a library over:** the key of the new owner has to give access to it, and is used from then on.

## Signing in with Zotero

If an administrator allows it, the login page has the button "Sign in with Zotero". Your account in Bibliograph stays the same, and Zotero only confirms that it is you.

1. Click on "Sign in with Zotero", and confirm it at Zotero.
2. The first time, enter your user name and password of Bibliograph, and click on "Log in and connect". From then on, Zotero is enough.

If you have no account in Bibliograph, click on "Create an account" instead, if it is there. Choose a user name, enter your name, and an email address if you want. An administrator may have to approve the account before you can sign in. Without this button, an administrator has to create an account for you.

"Zotero account …" in the menu with your name does the same while you are logged in. It shows the connected account, lets you disconnect it, and has the key for your libraries.

- Your password still works. If you have none, because you have created your account with Zotero, set one in "Settings", "Password". You need it before you can disconnect the account.
- Your name and email address are kept in Bibliograph. What you change in Zotero later has no effect here.
- Signing in gives Bibliograph no access to your libraries in Zotero. For these, you need a key, see above. A key does not let you sign in either.
- Administrators, and users whose password is checked elsewhere, for example with [LDAP](../ldap/README.md), cannot sign in with Zotero. They can use a key.
- Whoever can sign in to your account at Zotero can also sign in here. Disconnect it if you lose control of it.

## Registering the server at Zotero

With this, users get their keys without copying them, and can sign in with Zotero. Administrators do it once for each server:

1. Choose "Registration at Zotero …" in the menu "Admin", and click on "Open zotero.org". Sign in with the account that should own the registration, for example one of your institution.
2. Copy the name, the website and the callback URL into the form there.
3. Zotero then shows a client key and a client secret. Enter both in Bibliograph. The secret is stored encrypted, and nobody can read it here again.
4. Click on "Save, and sign in at Zotero". Zotero only tells who you are. This creates no key.
5. Choose who may sign in with Zotero, and save:

| Choice | What it means |
| --- | --- |
| Nobody | Zotero is used only to get keys for libraries |
| Users who have an account here | They connect it with Zotero once. Nobody gets a new account |
| Also new users, after an administrator has approved them | New users create an account, and wait. See [Administration](../access_admin/README.md) for how to approve them |
| Also new users, at once | Anybody with an account at Zotero can come in, and anybody can open one |

New users see no libraries until somebody shares one with them or adds them to a project. "New users may create libraries" in the menu "Admin", "General" applies to them too. They choose their user names, so check who somebody is before you share something. If you also use [LDAP](../ldap/README.md), do not let new users in at once: somebody could take the user name of a person who has not logged in yet.


- **The address has to start with `https://`,** except on your own computer. Users have to open Bibliograph at this address. If it changes, change it at Zotero too.
- **Removing the registration** changes nothing for the keys that users have got already. Nobody can sign in with Zotero any more, so users need their passwords.

## Setting up a library

Administrators can also create a library that belongs to nobody, for a project:

1. Choose "Libraries" in the menu "Admin", then "New" and "Zotero".
2. Enter the address of the group on zotero.org, or `users/<number>` for the library of a user.
3. Enter a [key for Zotero](https://www.zotero.org/settings/keys) for this library. Public libraries can be read without one.
4. Choose how to use the library, and press "Save and check".
5. Add the library to a [project](../access_admin/README.md), so that its members can use it.

| Use | Advantages | Limits |
| --- | --- | --- |
| With a copy | Fast, searchable in all ways, works without a connection to Zotero | The first synchronization can take a while |
| Without a copy | Nothing is stored in Bibliograph | Every step waits for Zotero, only simple searches, no identifiers of names |

## If a library is read-only

"Save and check" in the settings of the library says whether it can be changed, and otherwise why. Users see "read-only" below the table, and the reason when they click on it. Without a copy, refresh the library after you have changed something in Zotero.

| Reason | What to do |
| --- | --- |
| The key does not allow changes | Give the key write access in Zotero. The rights to groups are separate from those to the user's own library |
| The group does not let the owner of the key change it | In the settings of the group in Zotero, let all members edit the library, or make the owner of the key an administrator |
| The library belongs to another user than the key | Use a key of this user, or correct the number in the address |
| Nothing is said about Zotero | The limit is in Bibliograph: the user needs the role of an editor or manager in the [project](../access_admin/README.md), and "Read-only" must be off for the library there |

## Synchronization

A library with a copy is synchronized when somebody opens or changes it, and every 15 minutes, which can be changed. The state is shown below the table. "Synchronization with Zotero", in the menu "Library" of the toolbar, shows problems and starts it by hand.

If the same field was changed here and in Zotero, an editor decides which version to keep. Everything else goes on.

## Relations

The [relations](../relations/README.md) of an item are stored in Zotero, so that everybody who uses the library has them.

| Relation | In Zotero |
| --- | --- |
| "Is related to", with an item of the same library and without details | "Related", at both items |
| "Replaces", with an item of the same library | `dc:replaces`, as after "Merge Items" in Zotero |
| Everything else | A note below the item with the title "Relations (Bibliograph)" and the tag `bibliograph:relations` |

- The note has a list to read, and below it the lines that Bibliograph reads. Please leave these lines and the tag as they are. You can write something before and after them.
- Bibliograph does not show this note among the notes of the item. When the last relation is removed, the note goes to Zotero's trash.
- If the lines are missing, the relations cannot be changed until you restore the note in Zotero or delete it there.
- Zotero notes itself that an item is a copy of one in another library ("is the same as"). This cannot be removed in Bibliograph. Bibliograph does the same when you copy an item from another library in Zotero. If the original is in a library that is not in Zotero, the relation is in the note. An item that you copy from Zotero to another library also gets its relation in the note.
- Notes and attachments can only be related to other items of the library, because they cannot have notes.
- Without a copy, "Linked from" stays empty.

## Who has created and changed items

Zotero knows who has created and last changed an item in a group. Bibliograph shows these people in the editor, together with those who have [worked in Bibliograph](../references/README.md). In the library of a user, this user has created everything that does not come from Bibliograph.

- Zotero names only the last editor. If several people change an item between two synchronizations, only the last one is added. What the first synchronization finds has no time of the change, because Zotero does not tell it.
- If somebody works both here and in Zotero, Bibliograph knows that it is the same person if the user signs in with Zotero or has stored a key there.
- After the update to the version with this function, the next synchronization reads all items once more.
- If an administrator has switched the recording off, people from Zotero are not recorded either.
- Zotero sees only the owner of the key, whoever has changed something in Bibliograph. Bibliograph knows who it was. Only if you change an attached file, Zotero may add the owner of the key.
- Without a copy, the editor shows what Zotero knows at the moment, and the knowledge graph contains nobody.

## Files

Text files can be changed in Bibliograph, see [Text files](../text_editor/README.md).

Attached files of a library with a copy are stored in a directory on the server, with WebDAV or in S3. You choose whether all files are copied, each when somebody opens it, or none. Only administrators choose the place.

## Good to know

- **Everybody who may use the library in Bibliograph uses it with one key,** that of the owner or one for this library. Zotero shows the owner of the key as the author of all changes.
- The address of a library cannot be changed after the first synchronization.
- Writing items, notes and relations, and adding and changing files, was tested with the real Zotero in a small group. Try it with a group made for this first.
- The plugin [Backup](../backup/README.md) does not save these libraries.
