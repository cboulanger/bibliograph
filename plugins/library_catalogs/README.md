# Library catalogues

Finds books and other publications in the catalogues of libraries.

The plugin adds these catalogues to the window of [Search in other services](../sources/README.md):

- [K10plus](https://opac.k10plus.de), the union catalogue of many German libraries
- [German National Library](https://www.dnb.de/EN/)

Search with words from the title, names, or an ISBN.

## Adding a catalogue

Any catalogue that offers SRU with MARC 21 records can be added in the settings of the plugin, one line for each:

```text
name | address of the SRU server | record schema | condition for each word | condition for an ISBN | page about a title
```

`{word}`, `{isbn}` and `{id}` stand for what the user has entered and for the number of the title. The last two parts may be missing. The line for the German National Library is an example:

```text
Deutsche Nationalbibliothek | https://services.dnb.de/sru/dnb | MARC21-xml | WOE="{word}" | NUM="{isbn}" | https://d-nb.info/{id}
```
