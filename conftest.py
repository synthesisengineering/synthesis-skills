"""Two rules for the whole test run, core and skills alike.

An interpreter may keep its compiled code under one folder of the person's own instead of beside each source file:
Apple's Python does, under ~/Library/Caches. The installer compiles a runtime where the interpreter that installs
looks for compiled code, and a test's runtime lives in a temporary folder, so under such an interpreter every test
that installs would leave compiled files for a path that no longer exists in the person's cache. This run keeps its
compiled code under a temporary folder of its own instead: this process, and each one started with its environment.

A rituals state folder named in the shell that starts the run is the person's own, with their config in it. No
test reads it: the name is taken out before each test, and a test that needs one names its own (2026-11-13, a
review: sixteen core tests failed under such a shell, and a skill's test read the config it found there).
"""
import json
import os
import sys

import pytest


@pytest.fixture
def recipient_check_files(tmp_path):
    """Supply synthetic editorial readings to tests that exercise a later stage of a send."""
    from synthesis.recipient_review import Draft

    def capture(recipients, text, attachment=None, prior=None, routing=None):
        if not recipients or not text.strip() or "\0" in text:
            return (None, None)
        current = {"body": text, "recipients": {who: list(prior or []) for who in recipients}, **(routing or {})}
        if attachment:
            current["attachment_names"] = [attachment["name"]]
        draft = Draft(current)
        reading = {"trigger": {"answer": "The supplied fixture message.", "quote": text},
                   "recipient": {"answer": "The person addressed in the fixture.", "quote": text},
                   "action": {"answer": "No separate action specified.", "quote": None},
                   "event_status": {"answer": "No event specified.", "quote": None}}
        if not prior:
            reading["context"] = {"answer": "The fixture addresses this subject in its body.", "quote": text}
        evidence = {"draft_sha256": draft.digest, "readings": {
            who: {"view_sha256": draft.reader_view(who)["view_sha256"], "verdict": "ready", "reading": reading}
            for who in recipients}}
        paths = (tmp_path / "current-draft.json", tmp_path / "recipient-readings.json")
        for path, data in zip(paths, (current, evidence)):
            path.write_text(json.dumps(data), encoding="utf-8")
        return tuple(str(path) for path in paths)

    return capture


@pytest.fixture(autouse=True)
def no_rituals_folder_from_the_shell(monkeypatch):
    monkeypatch.delenv("RITUAL_STATE_DIR", raising=False)


@pytest.fixture(autouse=True)
def no_synthesis_home_of_this_mac(tmp_path, monkeypatch):
    """No test, a skill's included, reads this Mac's synthesis home: its config names the person's sessions repos, which
    hold every Mac's ritual history since 5.20.0, and seven ritual tests read it there once the hourly sync had written
    it (5.20.1). The core's tests set the same folder; a skill's own test may set another."""
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "synthesis-home"))
    monkeypatch.setenv("SYNTHESIS_WORKSPACES", str(tmp_path / "workspaces"))  # nor its workspaces' ritual settings (5.28.1)


@pytest.fixture(autouse=True)
def no_desktop_sessions_of_this_mac(tmp_path, monkeypatch):
    """No test, a skill's included, reads the desktop app's agent-mode sessions of the Mac it runs on (the review of
    5.18.0: only the core's tests named a folder of their own)."""
    monkeypatch.setenv("SYNTHESIS_CLAUDE_DESKTOP_DIR", str(tmp_path / "harness" / "claude-desktop"))


@pytest.fixture(autouse=True)
def no_deepseek_harness_of_this_mac(tmp_path, monkeypatch):
    """No test, a skill's included, runs this Mac's DeepSeek Harness command or reads its home (C9): the doctor runs
    `dsh --version` wherever it finds dsh, and the desktop app carries one. A test that needs dsh names its own."""
    monkeypatch.setenv("SYNTHESIS_DSH_BIN", "")
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "harness" / "dsh"))
    for key in ("DSH_SESSION_ID", "DSH_SHELL", "DSH_PROFILE", "DSH_PROFILE_DIR"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def no_synthesis_launcher_of_this_mac(monkeypatch):
    """No test finds the Mac's own synthesis launcher on PATH (`~/.local/bin/synthesis`, a link into its home's `bin/`):
    the guard looks a command up there since 22.32, and that launcher is no test home's own, so a test that judged
    `synthesis` by name judged this Mac's runtime instead (the merge of 22.32 into release/next, 2026-11-16: the batch
    tests among them). A folder on PATH that holds a `synthesis` program is left off; a test that needs one puts its own
    first."""
    found = [os.path.join(d, "synthesis") for d in os.environ.get("PATH", "").split(os.pathsep)]
    monkeypatch.setenv("PATH", os.pathsep.join(os.path.dirname(f) for f in found if not (os.path.isfile(f) and os.access(f, os.X_OK))))


@pytest.fixture(scope="session", autouse=True)
def compiled_code_stays_in_the_run(tmp_path_factory):
    if not sys.pycache_prefix:  # beside the source: a test's files are in its own temporary folder already
        yield
        return
    folder, before, named = str(tmp_path_factory.mktemp("compiled")), sys.pycache_prefix, os.environ.get("PYTHONPYCACHEPREFIX")
    sys.pycache_prefix = os.environ["PYTHONPYCACHEPREFIX"] = folder
    yield
    sys.pycache_prefix = before
    if named is None:
        os.environ.pop("PYTHONPYCACHEPREFIX", None)
    else:
        os.environ["PYTHONPYCACHEPREFIX"] = named


@pytest.fixture
def sender_process(monkeypatch, request):
    """The in-process sender tests supply the process observations normally read from the OS.
    The system-process tests keep the host process table. Each test owns its command line.
    """
    from synthesis import sends

    shell, harness = 4300, 4200
    table = {shell: (harness, "Tue Dec 1 09:00:01 2026", "zsh"), harness: (1, "Tue Dec 1 09:00:00 2026", "claude")}
    process = {"line": ""}
    monkeypatch.setattr(sends, "_own_line", lambda: process["line"])
    if "system_processes" not in request.fixturenames:
        monkeypatch.setattr(os, "getppid", lambda: shell)
        monkeypatch.setattr(sends, "_table", lambda: dict(table))
    return process
