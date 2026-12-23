import io
from pathlib import Path

import pytest
from bibliograph.__main__ import main
from bibliograph.config import Settings
from bibliograph.core import Core


def test_commands_prepare_a_library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BIBLIOGRAPH_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("sys.stdin", io.StringIO("a password\n"))
    assert main(["add-user", "ann", "--admin"]) == 0
    assert main(["add-project", "Project"]) == 0
    assert main(["add-member", "Project", "ann", "--role", "editor"]) == 0
    assert main(["add-library", "Project", "books", "--name", "Books"]) == 0
    assert main(["add-library", "Unknown", "more"]) == 1

    core = Core(Settings(data_dir=tmp_path), lambda router: lambda: None)
    ann, _ = core.access.login("ann", "a password", "")
    assert ann.is_admin
    assert [(library.name, library.right.name) for library in core.access.libraries(ann)] == [("Books", "EDIT")]
