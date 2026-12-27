# Authorities

Links the names in items with entries in authority files, so that it is clear which person, organization, place or journal is meant.

## What you can do

In the editor, click `…` beside a name to search for it, and link it with the right entries. A name can have several links, for example with ORCID and the GND. If no file knows the name, create an entry of your own for this library.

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
| [ORCID](https://orcid.org) | Persons in research |
| [GND](https://www.dnb.de/gnd), from the [German National Library](https://www.dnb.de/sru) or [lobid](https://lobid.org/gnd) | Persons, organizations and places |
| [ROR](https://ror.org) | Research organizations |
| [GeoNames](https://www.geonames.org) | Places |
| Journals of [Crossref](https://www.crossref.org) | Journals, by ISSN |

Other plugins can add services, such as [Wikidata](../wikidata/README.md).

## Settings

GeoNames needs the name of a user of GeoNames whose account allows web services. Enter it as a key in the plugin manager. Until then, GeoNames is not offered.

**Service for the GND**: the German National Library is asked by default. You can choose lobid instead, which has the same entries, sorts results by relevance and also finds professions. Its protection against bots can block a server, so check after saving whether it answers.

## Good to know

- Dates of life, professions and places of the entries can be used in questions to the graph, see [Graph](../graph/README.md).
- The printed name stays in the item and is used for citations and exports.
- Nothing is linked automatically, because different people can have the same name.
- The services receive a name only when somebody searches for it, and identifiers in order to look up their names. Switch the plugin off if your installation may not send them.
