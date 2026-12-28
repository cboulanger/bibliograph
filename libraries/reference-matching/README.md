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
