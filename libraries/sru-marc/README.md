# sru-marc

Searches in library catalogues and authority files with [SRU](https://www.loc.gov/standards/sru/), and reads their records in [MARC 21](https://www.loc.gov/marc/) and UNIMARC.

It does not depend on Bibliograph, for which it was written, and on no other package. It sends no requests itself: the application gives it a function for this, and so decides about time limits, retries and the address.

## Use

```python
import httpx2
from sru_marc import Sru, all_words

ADDRESS = "https://services.dnb.de/sru/authorities"

gnd = Sru(lambda parameters: httpx2.get(ADDRESS, params=parameters).content, schema="MARC21-xml")
page = gnd.search(all_words('PER="{word}"', "max weber") + " and BBG=Tp*", limit=10)
print(page.total)
for record in page.records:
    print(record.id, record.text("100", "a"), [field.get("a") for field in record.fields("550")])
```

- `explain()` asks a server to describe itself, and returns its name, the indexes in which it can search, and its formats with marks for those that are MARC 21 or UNIMARC. It raises `NoSruServer`, a kind of `SruError`, if there is something else at the address.
- `Sru.search()` returns a `Page` with the total number and the records. It raises `SruError` if the server refuses the search or answers something else. `start` counts from 1.
- Requests have version 1.1 of SRU, or 1.2 if the server does not support that.
- `all_words()` makes a query from what a user has typed. Characters with a meaning in the query are left out. The condition contains `{word}`, because each server has other names for its indexes.
- `Record` has the fields with letters such as `ü` as one character, and without the marks around words that are ignored when sorting.
- `Record.is_unimarc` tells which of the two formats a record has. The same fields have other numbers in them.
- What the fields mean is left to the application, because it differs between titles and authority records.

`sru_marc.testing` builds answers for tests.
