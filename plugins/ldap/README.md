# LDAP

Lets users log in with their passwords from an LDAP server, such as OpenLDAP or Active Directory. The plugin is switched off by default.

## How it works

When somebody without a password in Bibliograph logs in, the plugin searches for the user on the LDAP server and checks the password there. The first login creates the user in Bibliograph. The password is not stored. Name and email address are taken over from the server.

New users have no access to libraries until an administrator adds them to a [project](../access_admin/README.md).

## Settings

1. Switch the plugin on.
2. Enter the **address** of the server, for example `ldaps://ldap.example.org`, and the place where the users are, for example `ou=people,dc=example,dc=org`.
3. If the server does not let everybody search, enter the distinguished name of a **user who searches**, and the password as a key of this plugin.
4. For **Active Directory**, change the filter to `(&(objectClass=user)(sAMAccountName={username}))` and the attribute with the user name to `sAMAccountName`.
5. Press "Save and check".

If you enter where the groups are, the groups of a user are taken over at each login. They give access to nothing yet.

## Good to know

- The filter decides who may log in. Make it narrower to admit fewer people.
- Certificates are always checked. If the server has a certificate of its own, name the file with it in the environment variable `SSL_CERT_FILE`.
- Keep StartTLS on for addresses with `ldap://`. Otherwise passwords can be read on the network.
