"""What plugins tell about the address of the page, which can show what the user sees."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, Field


class AddressPart(BaseModel):
    """A part of what the user sees, such as the open folder. The client part of the plugin contributes its value."""

    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$", max_length=64)
    """Name of the parameter in the address, and ID of the contribution in the client. New plugins use their own ID, or one
    that starts with it and a hyphen"""
    labels: dict[str, str]
    """By language, for administrators. There is always `en`"""
    needs: list[str] = []
    """IDs of the parts without which this one has no meaning. A folder, for example, needs its library"""


@dataclass(frozen=True)
class AddressParts:
    """The parts that a plugin knows. Return them from a method with `@provides(AddressParts)`."""

    parts: Sequence[AddressPart]
