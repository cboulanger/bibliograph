# Users, projects and libraries

A library can belong to a user, who shares it with others, or to projects, whose members reach it. Projects suit groups with several libraries. A new group needs three things: users, a library, and a project that connects them. All entries are in the menu "Admin", see [Administration](../../plugins/access_admin/README.md).

## Setting up a group

1. **Libraries:** create a library. Choose "Zotero" to use one that is there, see [Setting up a library](../../plugins/zotero/README.md#setting-up-a-library). If users connect their own libraries in Zotero, [register the server at Zotero](../../plugins/zotero/README.md#registering-the-server-at-zotero) once.
2. **Users and projects:** create the users. With [LDAP](../../plugins/ldap/README.md), they are created by themselves at their first login. Users can also sign in with their account at Zotero, and new users can create an account with it if you allow it, as soon as you [register the server there](../../plugins/zotero/README.md#registering-the-server-at-zotero).
3. In the same window, create a project, and add the library and the members with their roles.

| Role | Rights |
| --- | --- |
| Viewer | Read, search, cite and export |
| Editor | Also create, change and delete items and folders |
| Manager | Also change members and libraries of the project, and restore snapshots |

Give each project a manager. This person can then add members without you, under "My projects" in the menu with their name.

An administrator can manage everything, but can open a library only if it is shared with them, or as a member of a project with it.

## Who may create libraries

Users with "May create libraries" in the window "Users and projects" have a "+" beside "My libraries" in the sidebar, and create libraries that belong to them. Administrators may in any case. If you switch it off later, the user keeps the libraries that are there.

"New users may create libraries" in the menu "Admin", "General" decides whether it is on at first for users who are added from then on, also with LDAP. It is off by default. [Guests](../../plugins/guest_login/README.md) never may.

Where the files of a library are stored on the server is decided by administrators only.

## Owners

The window "Libraries" shows to whom a library belongs and with how many users it is shared. With "Change …" you name another owner, for example when somebody leaves. The previous owner can still manage the library, until somebody removes them under "Share …". Owners share, rename and delete their libraries themselves, see [Sharing a library](../user-manual/projects-and-libraries.md#sharing-a-library).

Libraries without an owner are reached through their projects only, or by users with whom you share them. Several libraries can have the same name, so the list shows the owner too.

## Reading without an account

Switch on the plugin [public_access](../../plugins/public_access/README.md) to let everybody read chosen libraries. Managers can then open the libraries of their projects themselves.

## Moving or copying a library

"Library from an archive …" in the menu "Admin" creates a library from a file that somebody has exported here or on another server, see [Library archives](../../plugins/library_archive/README.md).

## When somebody leaves

Give their libraries another owner, and remove the user from the projects, or lock them out. As long as nobody changes the owner, their libraries stay as they are for everybody else. Users are not deleted, because other data can refer to them. Only [guests](../../plugins/guest_login/README.md) of a demo are, by themselves.

## Deleting

- Deleting a project keeps its libraries.
- Deleting a library is final. Bibliograph asks for its ID, so that this does not happen by accident.
