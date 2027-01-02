# Authorities

Links the names in items with entries in authority files, so that it is clear which person, organization, archive, place, journal, license or language is meant.

## What you can do

In the editor, click `…` beside a name to search for it, and link it with the right entries. A name can have several links, for example with ORCID and Wikidata. If no file knows the name, create an entry of your own for this library.

The fields "Archive", "License" and "Language" can be linked in the same way: an archive is an organization, and licenses and languages are in Wikidata. Library catalogs are linked in a window of their own, see [References](../references/README.md).

A linked name replaces the fields of the form. It is the name of the first linked entry, and a new name there arrives by itself. Beside it are the printed name, if it is another one, and the authority files. Click one to open the entry in a new tab. Entries of your own and journals (ISSN) have no page.

Click `…` again to change the links:

- The linked entries are listed with all that is known about them, such as dates of life, profession or institution.
- `↑` moves an entry up, the pencil lets this library show another name for it, and `×` removes the link. Without links, the form shows the fields again.
- If a linked entry names other identifiers for the same person, organization or place, you can add them with one click.
- The printed name can be changed here too.
- "Show all items" lists all items with one of these links.

Nothing is stored before you click "Save". If you can only view a library, you can look at the links and open the entries.

| Service | Names of |
| --- | --- |
| [ROR](https://ror.org) | Research organizations, also many archives |
| [GeoNames](https://www.geonames.org) | Places |
| Journals of [Crossref](https://www.crossref.org) | Journals, by ISSN |

Other plugins add services: [ORCID](../orcid/README.md) for persons in research, [GND](../gnd/README.md) and [Wikidata](../wikidata/README.md).

## Settings

**Authority files**: the order in which users can choose the services. The window asks the first one that has names of the right kind as soon as it opens, for example for persons. If most of your names are of authors of older books, put the GND or Wikidata before ORCID. Services of other plugins are in the list too, as long as their plugins are switched on.

GeoNames needs the name of a user of GeoNames whose account allows web services. Enter it as a key in the plugin manager. Until then, GeoNames is not offered.

## Good to know

- Dates of life, professions and places of the entries can be used in questions to the graph, see [Graph](../graph/README.md).
- The printed name stays in the item and is used for citations and exports.
- Nothing is linked automatically, because different people can have the same name.
- The services receive a name only when somebody searches for it, and identifiers in order to look up their names. Switch the plugin off if your installation may not send them.
