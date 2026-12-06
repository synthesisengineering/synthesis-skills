"""A direct help request prints usage before the command reads its inputs."""

import builtins
import io
from pathlib import Path
import runpy
import sys

import pytest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
COMMANDS = (
    "icloud_apply", "icloud_archive_senders", "icloud_catchall_google_purge",
    "icloud_census", "icloud_inspect_senders", "icloud_plan", "icloud_tail", "sanitize",
)


@pytest.mark.parametrize("name", COMMANDS)
@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_prints_usage_before_loading_a_mailbox_or_reading_input(name, flag, tmp_path, monkeypatch, capsys):
    script = SCRIPTS / (name + ".py")
    original_import = builtins.__import__

    def imports(module, *args, **kwargs):
        if module == "_lib":
            pytest.fail("help tried to load the mailbox settings")
        return original_import(module, *args, **kwargs)

    class UnreadInput(io.StringIO):
        def read(self, *args):
            pytest.fail("help tried to read standard input")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(builtins, "__import__", imports)
    monkeypatch.setattr(sys, "argv", [str(script), flag])
    monkeypatch.setattr(sys, "stdin", UnreadInput("Inventory for spring\n"))
    with pytest.raises(SystemExit) as exit_:
        runpy.run_path(str(script), run_name="__main__")
    assert exit_.value.code == 0
    output = capsys.readouterr()
    assert "usage: " in output.out.lower() and script.name in output.out
    assert not output.err and not list(tmp_path.iterdir())


def test_sanitizer_still_reads_ordinary_message_text(tmp_path, monkeypatch, capsys):
    script = SCRIPTS / "sanitize.py"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [str(script)])
    monkeypatch.setattr(sys, "stdin", io.StringIO("Subject: Spring catalog\n\nThe new catalog has four pages.\n"))
    runpy.run_path(str(script), run_name="__main__")
    assert "Spring catalog" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())
