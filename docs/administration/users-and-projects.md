# Users, projects and libraries

People reach libraries through projects. So a new group needs three things: users, a library, and a project that connects them. All entries are in the menu "Admin", see [Administration](../../plugins/access_admin/README.md).

## Setting up a group

1. **Libraries:** create a library. Choose "Zotero" to use one that is there, see [Setting up a library](../../plugins/zotero/README.md#setting-up-a-library).
2. **Users and projects:** create the users. With [LDAP](../../plugins/ldap/README.md), they are created by themselves at their first login.
3. In the same window, create a project, and add the library and the members with their roles.

| Role | Rights |
| --- | --- |
| Viewer | Read, search, cite and export |
| Editor | Also create, change and delete items and folders |
| Manager | Also change members and libraries of the project, and restore snapshots |

Give each project a manager. This person can then add members without you, under "My projects" in the menu with their name.

An administrator can manage everything, but sees a library in the sidebar only as a member of a project with it.

## Reading without an account

Switch on the plugin [public_access](../../plugins/public_access/README.md) to let everybody read chosen libraries. Managers can then open the libraries of their projects themselves.

## Moving or copying a library

"Library from an archive …" in the menu "Admin" creates a library from a file that somebody has exported here or on another server, see [Library archives](../../plugins/library_archive/README.md).

## When somebody leaves

Remove the user from the projects, or lock them out. Users are not deleted, because other data can refer to them. Only [guests](../../plugins/guest_login/README.md) of a demo are, by themselves.

## Deleting

- Deleting a project keeps its libraries.
- Deleting a library is final. Bibliograph asks for its ID, so that this does not happen by accident.
