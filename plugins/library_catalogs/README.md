# Library catalogues

Finds books and other publications in the catalogues of libraries.

The plugin adds these catalogues to the window of [Search in other services](../sources/README.md):

- [K10plus](https://opac.k10plus.de), the union catalogue of many German libraries
- [German National Library](https://www.dnb.de/EN/)
- [Library of Congress](https://catalog.loc.gov), switched off at first
- [British Library](https://catalogue.bl.uk), switched off at first
- [Bibliothèque nationale de France](https://catalogue.bnf.fr) (BnF), switched off at first

Search with words from the title, names, or an ISBN. Items can also be linked and compared with their [records](../records/README.md) in a catalogue.

## Choosing catalogues

Administrators find the list of catalogues in the menu "Admin", "Plugins", "Library catalogues". Users can search in those with a tick. Each change applies at once. The [order of the databases](../records/README.md#databases) is a setting of "Records in databases".

- **Library of Congress:** its catalogue also has many books in German, French and other languages, and answers fast.
- **British Library:** it needs some seconds for a search. Its interface is open, but we know of no terms of use. Please ask the library (metadata@bl.uk) before you offer it to many users.
- **BnF:** the best one for books in French, but often slow.

Catalogues that come with the plugin can only be switched on and off. Others can also be edited and removed.

## Adding a catalogue

Any catalogue that offers [SRU](https://www.loc.gov/standards/sru/) with records in MARC 21 or UNIMARC can be added:

1. Press "Add a catalogue …" and paste the address of the server. The library's page about its interfaces names it, often under "SRU". It is not the address of the page on which one searches.
2. Press "Look up". Bibliograph asks the server to describe itself, and fills in the other fields. Some servers do not tell their name.
3. Try a search. The dialog shows how many titles were found and the first three, as they would be imported.
4. If you want links to the catalogue, open one of these titles there and paste the address of its page into "Page about a title". Its number is replaced by `{id}`.
5. To compare items with their records in the catalogue, it also needs a field under "Numbers of titles are searched in". Bibliograph fills it in if it recognizes the field.
6. With fields under "Titles are searched in" and "Authors are searched in", [Find records](../records/README.md) asks for both separately, and finds less that does not fit. They are optional too.
7. Press "Add".

If a search finds too little or too much, choose another field under "Words are searched in", and try again.

**If the server does not describe itself,** fill in the fields with the help of its documentation. A condition is a part of a query in the language CQL, with `{word}`, `{isbn}` or `{id}` in place of what users enter, such as `pica.all="{word}"`. The record format is the name under which the server supplies MARC 21 or UNIMARC, often `marcxml`.

The look-up was tried with the German National Library and its Music Archive, and with swisscovery, whose system Alma is used by many libraries.
