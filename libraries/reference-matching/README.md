# reference-matching

Recognizes whether two references are the same publication. It works in memory, with plain data, and asks no service.

```python
from reference_matching import Index, Work

index = Index()
index.put("A", Work(ids=("doi:10.1000/x",), title="Law and Society: A Reader", author="Müller", year="1999"))

index.same(Work(ids=("doi:10.1000/x",)))  # "A": the identifier is the same
index.similar(Work(title="Law and society", author="Mueller", year="1999"))  # "A": probably the same
```

| Method | Condition | Certainty |
| --- | --- | --- |
| `same()` | One identifier is the same | Certain, as far as the identifiers are right |
| `similar()` | Same title, year and family name of the first author. A subtitle may be missing in one of the two | Probable. Ask the user before you do something that cannot be undone |

- **Identifiers** are texts such as `doi:10.1000/x`. The caller brings them into one form.
- **Titles and names** are compared without case, accents, punctuation and spaces, and with `ü` as `ue`.
- **Different identifiers of the same kind** mean different publications, even if everything else is the same.
- **Without title, author or year,** nothing is similar.
- **An `Index`** is not safe for several threads at once.

## Records from a database

`match()` tells how well each of the records that a database has found fits a publication:

```python
from reference_matching import Match, Work, main_title, match

wanted = Work(title="Law and Society: A Reader", author="Müller", year="1999")
main_title(wanted.title)  # "Law and Society", which finds more
match(wanted, [Work(title="Law and society", author="Müller", year="1999")])  # [Match.CERTAIN]
```

| Result | Condition |
| --- | --- |
| `CERTAIN` | The same identifier, and the title agrees. Or the same title, first author and year. Articles and chapters (`is_part`) also need the same `container`, or the same `volume` and `first_page`. If title and `container` are the same, the years of articles may differ by one, because many are online before their issue |
| `PROBABLE` | The same title and author, but something is missing or differs, or several records fit equally well. Or the same identifier with another title |
| `OTHER_EDITION` | The same title and author, or the same ISBN, but another year |
| `NONE` | Another title or author, or one of them is missing |

- **At most one record is certain.** Pass all records of one database together.
- **If the database has found more** than it has returned, pass `is_complete=False`. Then only an identifier makes a record certain.
- **Names of journals** are compared without "The" and without a volume before the name, as in "(2017) 105 Energy Policy".
- **The order of the records** does not matter. Databases often return reviews of a book first.
