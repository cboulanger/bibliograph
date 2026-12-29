"""Recognizes the same publication among the items of a library.

Plugins share one index for each library, because reading a large library takes time. The plugin that keeps the content
provides `PublicationIndexes`.
"""

import re
from abc import ABC, abstractmethod
from collections.abc import Callable

from reference_matching import Index
from reference_matching import Work as Publication

from bibliograph.citation_api import ids_of
from bibliograph.library_api import Item, LibraryContent, Schema
from bibliograph.linked_items import describe

NO_PUBLICATIONS = frozenset({"note", "attachment", "annotation"})
"""Types of items that never describe a publication"""
_NUMBER = re.compile(r"[0-9]+")


def publication_of(item: Item, schema: Schema) -> Publication:
    """What is needed to compare the publication that an item describes with others."""

    def value(base: str) -> str:
        return item.fields.get(schema.field_for(item.type, base) or "", "")

    _, year, title = describe(item, schema)
    page = _NUMBER.search(value("pages"))
    return Publication(
        ids=tuple(ids_of(item, schema)),
        title=title,
        author=item.creators[0].family if item.creators else "",
        year=year,
        is_part=schema.field_for(item.type, "publicationTitle") is not None,
        container=value("publicationTitle"),
        volume=value("volume"),
        first_page=page.group() if page else "",
    )


class PublicationIndexes(ABC):
    """One index for each library that was needed. They follow the changes of the libraries.

    An index contains the items that are neither notes nor attachments nor in the trash, by their keys.
    """

    @abstractmethod
    def use[T](self, library: str, content: LibraryContent, run: Callable[[Index], T]) -> T:
        """Call a function with the index of a library as it is now. Nobody else can use this index in the meantime.

        Args:
            library: ID of the library
            content: Its content
            run: Must neither keep the index nor use that of another library
        """

    @abstractmethod
    def forget(self, library: str) -> None:
        """Read a library again from the beginning the next time."""
