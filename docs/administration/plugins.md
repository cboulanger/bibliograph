# Plugins and their settings

Nearly all functions of Bibliograph are plugins. "Plugins" in the menu "Admin" switches them on and off, and has their settings.

## Switching a plugin on or off

Select it in the list, and use the switch at the top. Changes apply at once, and nobody has to log in again. If other plugins need it, Bibliograph asks before it switches them off too.

A "!" after the name means that a plugin is switched on but cannot run. The tab "System" says why. The tab "Info" describes the plugin.

The data of a plugin stays when you switch it off.

## What needs a decision

| Plugin | What to do |
| --- | --- |
| [Language models](../../plugins/inference/README.md) | Enter keys, choose a default model, and allow it for single libraries |
| [Knowledge graph](../../plugins/graph/README.md#setting-it-up) | Enter the base address |
| [Library catalogues](../../plugins/library_catalogs/README.md) | Choose the catalogues for your users |
| [GROBID](../../plugins/grobid/README.md) | Enter the address of a server |
| [Authorities](../../plugins/authorities/README.md) | Put the authority file first that knows most of your names, and enter a user name for GeoNames |
| [ORCID](../../plugins/orcid/README.md#registering-the-server-at-orcid) | Register the server if users should be able to connect their ORCID iD |
| [LDAP](../../plugins/ldap/README.md) | Switch it on if your users have accounts there |
| [Guided tour](../../plugins/demo/README.md) | Switch it on if new users should be shown around |
| [Guest accounts](../../plugins/guest_login/README.md) | Leave it off, except for a public demo |
| [Public access](../../plugins/public_access/README.md) | Switch it on if everybody should be able to read some libraries without an account |
| [Backup](../../plugins/backup/README.md) | Choose how often snapshots are made |

## Keys for everybody

A key that you enter in the settings of a plugin is used for all users. It is encrypted, and nobody can read it again. Users can have keys of their own for some services, which are then used instead.

## What is sent to others

Plugins that connect services send what a user enters there. Each plugin tells on its page what this is. Switch off those that your rules do not allow.

## The manual

Users see in the [manual](../../plugins/manual/README.md) only the pages of plugins that are switched on.
