# Search

Searches in the open library or in all your libraries, and saves searches.

## What you can do

Enter words in the search field of the toolbar. All of them have to occur in an item, in any field, and each matches the beginning of a word. Case and accents do not matter.

| Enter | To find |
| --- | --- |
| `smith access` | Items with both words |
| `"open access"` | These exact words |
| `title:faust` | A word in one field. Field names work in English and German |
| `author:"Smith, Jane"` | A name in the field for authors |
| `year:1990`, `year:1990-1999`, `year:1990-` | A year or a range |
| `type:book`, `tag:poetry` | A type or a tag |
| `goethe OR schiller` | One of the words |
| `goethe -faust`, `goethe NOT faust` | Items without a word |
| `(goethe OR schiller) year:1990-` | A combination |

Operators are written in capitals. In German, `ODER`, `NICHT` and `UND` work too.

- **In all libraries**, in the menu of the arrow beside the field, shows the results on a page of their own. A double click opens an item in its library.
- **Save search**, in the same menu, stores the present search below the library in the sidebar, for all users of this library.

## Good to know

Libraries that are used directly in [Zotero](../zotero/README.md), without a copy, allow only simple searches.
