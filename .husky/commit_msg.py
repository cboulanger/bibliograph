"""Check that a commit message or pull request title follows Conventional Commits.

Called by the `commit-msg` hook and by the workflow `commit-messages.yml`.
"""

import re
import sys
from pathlib import Path

TYPES = ("feat", "fix", "docs", "style", "refactor", "perf", "test", "build", "ci", "chore", "revert")
SUBJECT = re.compile(rf"(?:{'|'.join(TYPES)})(?:\([a-zA-Z0-9_-]+\))?!?: \S.*")
# Subjects written by git itself
GENERATED = ("Merge ", 'Revert "')


def is_valid(message: str) -> bool:
    """Whether the first line of the message is a valid subject. Empty messages are left to git."""
    subject = message.strip().split("\n")[0]
    return not subject or subject.startswith(GENERATED) or SUBJECT.fullmatch(subject) is not None


def main() -> int:
    """Check the message in the file given as the only argument."""
    message = Path(sys.argv[1]).read_text(encoding="utf-8")
    if is_valid(message):
        return 0
    print(f"Not a Conventional Commit message: {message.strip().splitlines()[0]}", file=sys.stderr)
    print("Expected: <type>[(scope)][!]: <description>, for example 'fix(api): handle empty results'", file=sys.stderr)
    print(f"Types: {', '.join(TYPES)}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
