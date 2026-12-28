"""What plugins need to find the records of many publications in databases.

`ItemSource` connects one database. `RecordFinder` asks them in the order of the administrator, and compares what they return. The
plugin `records` provides it, and `reference_extraction` uses it for the references that were found in PDFs.
"""

import threading
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence

from pydantic import BaseModel

from bibliograph.library_api import Item, ItemChange, Schema


class RecordDatabase(BaseModel):
    """A service with records."""

    id: str
    label: str


class RecordSuggestion(BaseModel):
    """A record with the same title and author as a publication, or with the same identifier."""

    address: str
    """What the database itself calls its record, see `ItemSource.record_address`"""
    page: str = ""
    """Page about the record, for users"""
    item: ItemChange
    """The content, with the general names of Zotero's fields, see `adapt`"""
    creators: str
    """In one line"""
    title: str
    date: str
    details: str
    """What distinguishes editions: edition, publisher and the like"""
    is_certain: bool
    """It is the only one that is the same publication. At most one record of a database is certain"""
    is_other_edition: bool
    """The year is another one"""


class RecordKeeper(ABC):
    """Stores what is found about many publications. The methods are called from several threads."""

    @abstractmethod
    def known(self, key: str) -> Mapping[str, list[RecordSuggestion]]:
        """What was found earlier for an item, by the ID of the database. These databases are not asked again."""

    @abstractmethod
    def remember(self, key: str, database: RecordDatabase, found: list[RecordSuggestion]) -> None:
        """A database has answered. It can have found nothing."""

    @abstractmethod
    def accept(self, key: str, database: RecordDatabase, suggestion: RecordSuggestion) -> bool:
        """This record is certain. Return whether it was taken. Otherwise the next database is asked."""


class RecordFinder(ABC):
    """Looks up publications in databases without a user who watches."""

    @abstractmethod
    def databases(self) -> Sequence[RecordDatabase]:
        """Those that may be asked for many publications, in the order in which to ask them."""

    @abstractmethod
    def can_find(self, item: Item, schema: Schema) -> bool:
        """Whether enough is known about a publication: an identifier, or title and author."""

    @abstractmethod
    def find(self, database: str, item: Item, schema: Schema) -> list[RecordSuggestion]:
        """The records of one database that could describe a publication, the best first.

        Blocks, also until it is the turn of this request, because all users share the pace that a database allows.

        Raises:
            ServiceUnavailable: If the database does not answer, or refuses more requests
        """

    @abstractmethod
    def find_all(
        self,
        items: Sequence[Item],
        schema: Schema,
        keeper: RecordKeeper,
        stopped: threading.Event,
        progress: Callable[[int], None],
    ) -> list[str]:
        """Look up many publications in one database after the other, until one has a certain match. Call it in a job.

        A database that does not answer is asked once more, and left out if this happens several times in a row.

        Args:
            items: Leave out those that `can_find` does not accept
            schema: Of their library
            keeper: Stores the results as they come
            stopped: Set it when the user has cancelled the job. The method then returns before the next request
            progress: Is called with the number of items that are done, from any thread

        Returns:
            Messages about databases that have not answered for some of the items
        """
