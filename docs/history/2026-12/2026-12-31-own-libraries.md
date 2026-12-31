# Own libraries and sharing

Status: built in three steps, 2026-12-31. Christian approved the [spec](https://claude.ai/artifact/UJjePk5AZAex6wCvhEtRVJ) with its recommendations.

## Goal

Users create libraries of their own, in Bibliograph or from Zotero with their own key, and share them with others who may view, edit or manage. Administrators decide who may create libraries.

1. Owners and sharing
2. Creating libraries
3. Libraries from Zotero

## Decisions

- **A library has at most one owner, and people with whom it is shared.** Both are stored in `app.db`, beside the projects, and `Access.libraries()` joins all three. The highest right counts. All other code asks `Access`, so no plugin had to change.
- **Projects stay.** Sharing is for single libraries, projects are for groups with several.
- **The owner is no right of its own.** `Right` still ends with `MANAGE`, because it is stored in the database and compared everywhere. Only deleting and handing over ask for the owner, in `access_admin`.
- **Managers can share a library further,** as managers of a project can add members.
- **Administrators do not see the content** of libraries that are not shared with them. They can add themselves, which the owner sees.
- **Login names have to be entered completely.** A list would show everybody who has an account.
- **Names of libraries may repeat,** because users do not know those of others. The ID is unique. The migration has to build the table again, since SQLite cannot remove `UNIQUE`; dropping the old table empties those that refer to it, so their content is copied before.

## Decided while building owners and sharing

- **"My libraries" and "Shared with me" are groups like projects** in the session (`own` and `shared`), as "Administration" was already. So the sidebar, links and other plugins show them without knowing more. They appear only if there is something in them.
- **Whoever hands a library over can still manage it.** Otherwise they would lose access at once, also by mistake. The new owner can remove them.
- **If a user is deleted, the library stays without an owner.** This happens only to guests, who have no libraries of their own.
- **Guests cannot share,** because anybody can become one.
- **Libraries that only administrators can open** have no owner and cannot be shared, as they belong to no project.
- **Managers do not learn the names of projects** to which they do not belong, only how many there are.
- **"Rename …", "Settings …" and "Delete …" are in the menu "Library"** too, because owners and people with the right to manage may be in no project, and find no other window with them.

## Decided while building the creation of libraries

- **The menu "+" is a point of the core** (`newLibraryMenu`), because the button is in `folders`, and the entries come from `access_admin` and `zotero`, which do not depend on it.
- **The permission is stored for each user** when the user is added, so a change of the default for new users changes nobody else.
- **IDs are never used again**, also after a library was deleted. Links and snapshots of the old library would otherwise lead to a new one, perhaps of somebody else. Administrators, who enter IDs themselves, still can do it.
- **Single settings can be stricter than the others** (`changed_by`). With `administrators`, a user cannot make the server write into any directory. With `owner`, a manager cannot choose another library that the key of the owner can reach; administrators cannot either, unless the library has no owner.

## Decided while building the connection with Zotero

- **A library refers to the key of its owner and has no copy of it.** So a replaced key applies everywhere at once. Libraries that existed before keep the key that was entered for them (`key_source`).
- **Without the key, the local copy can still be read,** but not changed, because changes could not be sent. If the same key comes back, nothing has to be fetched again.
- **A key is tried before it is stored** in the window for new libraries. A typing mistake does not replace a key that works. "API keys" stores it without a trial, like all others.
- **The client connects the libraries one after the other,** each with a request of its own. So it can show the progress, and an error concerns one library. The server checks the access before it creates anything.
- **The list leaves out what the user can open already,** also through a project. By hand, somebody who can only read a library in a project can still connect a copy of their own. The same user cannot connect a library twice.
- **Zotero lists the groups of the user,** also public ones to which the key gives no right. They are shown as "Read only" if everybody may read them.
- **`LibraryProvider` got three methods** for the owner instead of a new service, because only the plugin of the library can know what a new owner means.
- **The list was tested only with the simulated Zotero.** Its answer for groups was compared with that of the real web API for a public user. A real key was not tried.
- **Whoever chooses another library in Zotero enters the key again,** if the library has a key of its own and an owner. Otherwise somebody to whom it was handed over could open private libraries of the previous owner.
