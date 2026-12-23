"""A close lists the approval asks that still wait, which it reads from the synthesis home, so no test here meets the
person's own: each has an empty one, and a test that needs another names it."""

import pytest


@pytest.fixture(autouse=True)
def own_synthesis_home(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("synthesis-home")
    monkeypatch.setenv("SYNTHESIS_HOME", str(home))
    return home
