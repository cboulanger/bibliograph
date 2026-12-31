# Guest accounts

Lets visitors try Bibliograph without an account. The plugin is meant for a public demo, together with the [guided tour](../demo/README.md). It is switched off by default.

**Do not switch it on where others work with their own data.** Everybody who can reach the server can then log in. Guests see no library of others, but they use the server, and all plugins that are switched on.

## For visitors

The login page has the button "Try it without an account". It creates an account with a random name and logs in. If the guided tour is switched on too, each visitor gets an example library that belongs to this account alone.

There is no password. You can come back with the same browser until the account is deleted: 7 days after your last visit, or soon after you have logged out.

## For administrators

Switch the plugin on in the plugin manager, or start the server with `BIBLIOGRAPH_ENABLED_PLUGINS=demo,guest_login`. [Installing Bibliograph on a server](https://github.com/cboulanger/bibliograph/blob/main/docs/administration/deployment.md#demo) describes a server only for the demo.

These settings are in the menu "Admin", "Plugins":

| Setting | At first |
| --- | --- |
| Days until a guest is deleted | 7 |
| Guests at the same time | 200 |
| New guests per hour from the same network address | 5 |
| Megabytes that a guest can upload, in total | 20 |

- **What is deleted:** the account with its settings, keys and rights, and the example library with its files and snapshots.
- **Keys:** store no keys for the whole installation, for example for language models. Guests could use them at your expense.
- **Behind a web server,** the limit for each address needs the address of the visitor, see [Without these files](https://github.com/cboulanger/bibliograph/blob/main/docs/administration/deployment.md#without-these-files).
- **To keep a guest,** make the account an administrator. All other guests are temporary, also if you add them to projects.
- **If you switch the plugin off,** guests who are there stay, without limits. Lock them out in the window for users.
