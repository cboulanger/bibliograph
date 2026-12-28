# tei-references

Reads the references in a TEI document, as [GROBID](https://github.com/kermitt2/grobid) and similar services return them, into simple data. It has no dependencies.

```python
from tei_references import parse, references

for reference in references(parse(content)):
    print(reference.type, reference.fields.get("title"), reference.people, reference.number)
```

- `parse()` raises `NoTei` if the content is something else.
- `references()` returns the entries (`biblStruct`) of all lists of references (`listBibl`), but not the description of the document in its header.
- Types and fields have the names of Zotero. The type is a guess from the structure: reports, theses and court decisions become books or documents.
- Without a title, the printed text takes its place. `says_something` is false for short forms such as "Ibid., p. 5".
- `number` is the attribute `n`, with which a flavor of GROBID tells the number of the footnote.

## Tests

```bash
uv run pytest libraries/tei-references
```
