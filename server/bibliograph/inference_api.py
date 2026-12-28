"""How plugins use language models. The plugin that provides `Inference` knows the providers, keys and limits."""

from abc import ABC, abstractmethod

from pydantic import JsonValue

from bibliograph.access import User
from bibliograph.events import Event


class LanguageModel(ABC):
    """A model that a user may use for a library. Its methods block, often for minutes: call them in a job."""

    label: str
    """Name of the provider and of the model, for messages"""

    @property
    @abstractmethod
    def reads_pdf(self) -> bool:
        """Whether the model accepts a PDF. Otherwise, send its text."""

    @abstractmethod
    def ask(self, instructions: str, text: str, pdf: bytes | None = None) -> str:
        """Ask the model, and return its answer.

        Args:
            instructions: What the model shall do. They come from the program
            text: What it shall work on. It can come from anybody, so do not trust the answer more than this text
            pdf: A file that belongs to the text, only if the model `reads_pdf`

        Raises:
            ServiceUnavailable: If the provider does not answer or refuses, with a message for the user
        """

    @abstractmethod
    def ask_for_list(self, instructions: str, text: str, pdf: bytes | None = None) -> list[dict[str, JsonValue]]:
        """Ask for a list of JSON objects, see `ask`. Text around the list and usual mistakes in JSON do not matter.

        Check the objects: a model can leave out or add entries. If the answer was cut off, the complete objects are there.

        Raises:
            ServiceUnavailable: Also if the answer contains no list
        """


class ModelsChanged(Event):
    """The models, or the libraries that they may be used for, can be different now. Emitted by what provides `Inference`."""


class Inference(ABC):
    """Gives plugins access to language models."""

    @abstractmethod
    def is_allowed(self, library_id: str) -> bool:
        """Whether an administrator allows it to send something from or for this library to the providers."""

    @abstractmethod
    def model(self, user: User, library_id: str, purpose: str) -> LanguageModel:
        """The model that the user has chosen, or the default. It may ask the provider which models there are, so it blocks.

        Call it in the route, before a job starts: the client asks the user for a missing key only there.

        Args:
            user: On whose behalf the model is used. Their key is used, and the usage is counted for them
            library_id: Library that the content belongs to
            purpose: Short name of the function, for the statistics. It starts with the ID of the plugin

        Raises:
            Forbidden: If the library does not allow it
            InvalidRequest: If no model is chosen, or the user may not use it any more
            SecretRequired: If a key is missing. Let it pass
            ServiceUnavailable: If the provider does not answer
        """
