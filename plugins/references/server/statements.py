"""Puts the statements of an item into the form in which they are stored."""

import uuid
from collections.abc import Sequence

from bibliograph.plugin_api import Statement


def arranged(statements: Sequence[Statement], before: Sequence[Statement]) -> list[Statement]:
    """The statements without repetitions, and with an ID exactly if they have qualifiers.

    Args:
        statements: What the item shall have
        before: What it has now. A statement that comes without its ID gets the same one again
    """
    used = {statement.id for statement in statements}
    known: dict[str, list[str]] = {}
    for statement in before:
        if statement.id and statement.id not in used:
            known.setdefault(_content(statement), []).append(statement.id)
    result: list[Statement] = []
    plain: set[str] = set()
    for statement in statements:
        qualifiers = [
            each for number, each in enumerate(statement.qualifiers) if each not in statement.qualifiers[:number]
        ]
        new = statement.model_copy(update={"qualifiers": qualifiers, "id": statement.id if qualifiers else ""})
        content = _content(new)
        if not qualifiers:
            if content in plain:
                continue
            plain.add(content)
        elif not new.id:
            same = known.get(content)
            new.id = same.pop(0) if same else f"urn:uuid:{uuid.uuid4()}"
        result.append(new)
    return result


def _content(statement: Statement) -> str:
    """What the statement says, to compare it with others."""
    return statement.model_dump_json(exclude={"id"})
