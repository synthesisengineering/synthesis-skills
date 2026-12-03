"""A55: a release finishes with the installed runtime's own code.

A release runs the installed runtime's release tool, the release before the one it installs. Its install moved `current`
to the new release and then wrote every launcher with its own `launcher_text`, so a release that changed that text
(5.35.0 added five DeepSeek variables) kept the older launchers until a session start ran the new hook's
`refresh_launchers`, and meanwhile the new doctor failed `hook script` (2026-12-01: the principal spent a code on
`synthesis install` to put it right). Now, once `current` leads to the new release, the launchers are written as that
release's own code writes them: its own `refresh_launchers`, run for the home in a process of its own with the
interpreter the launchers pin, isolated. Where that code cannot (a release before 5.24.0 has no `refresh_launchers`, or
the run fails or does not end), they hold the running installer's text, as before.

The release's closing check reads `synthesis doctor --json`, which now names for each check whether it waits on the
person, by the installed doctor's own rule (the release's side: the skills manager's
tests/test_skills_manager_release_doctor.py).
"""

import hashlib
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from synthesis import approvals, doctor, install, paths

ROOT = Path(__file__).resolve().parents[1]
ANCHOR = 'f"#!/bin/sh\\n# A synthesis entry point:'  # launcher_text's first line, as install.py spells it
MARK = "# A55: the staged release's own launcher text"
MARKED = ANCHOR.replace("\\n#", f"\\n{MARK}\\n#", 1)


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home of the test's own, with nothing installed in it."""
    account = tmp_path / "account"
    for key, value in (("HOME", account), ("SYNTHESIS_HOME", account / ".synthesis" / "v5"), ("CLAUDE_CONFIG_DIR", account / ".claude"),
                       ("CODEX_HOME", account / ".codex"), ("XDG_DATA_HOME", account / ".local" / "share"),
                       ("SYNTHESIS_CLAUDE_DESKTOP_DIR", account / "Library" / "Application Support" / "Claude")):
        monkeypatch.setenv(key, str(value))
    for key in ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID"):
        monkeypatch.delenv(key, raising=False)
    return paths.home()


def _once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, f"{old!r} moved in install.py, so this test changes nothing"
    return text.replace(old, new)


def _release(tmp_path, name: str, *changes) -> Path:
    """A plugin folder holding this tree's runtime package as a release of its own: its install.py writes every launcher
    with a line of its own (MARK) after the first, then takes each of `changes` to its text."""
    folder = tmp_path / name
    shutil.copytree(ROOT / "synthesis", folder / "synthesis", ignore=shutil.ignore_patterns("__pycache__"))
    source = folder / "synthesis" / "install.py"
    text = _once(source.read_text(encoding="utf-8"), ANCHOR, MARKED)
    for change in changes:
        text = change(text)
    source.write_text(text, encoding="utf-8")
    return folder


def _no_refresh(text: str) -> str:
    """A release before 5.24.0, which has no `refresh_launchers`."""
    return _once(text, "\ndef refresh_launchers(", "\ndef refresh_launchers_of_a_later_release(")


def _refresh_fails_after_writing(text: str) -> str:
    """A release whose `refresh_launchers` writes every launcher and then fails."""
    return text + ("\n\n_refresh = refresh_launchers\n\n\ndef refresh_launchers(home):\n    _refresh(home)\n"
                   "    raise SystemExit('the release could not finish writing its launchers')\n")


def _launchers(home: Path) -> list:
    return [(home / ("git-hooks" if name in install.GIT_HOOKS else "bin") / name, name)
            for name in (*install.ENTRY_POINTS, *install.GIT_HOOKS)]


def _marked(text: str) -> str:
    """The text the marked release writes where this tree's install.py writes `text`."""
    assert text.startswith("#!/bin/sh\n# A synthesis entry point:"), text[:80]
    return text.replace("#!/bin/sh\n", f"#!/bin/sh\n{MARK}\n", 1)


def _holds(home: Path, marked: bool) -> list:
    """Each launcher that is not a regular executable file of its own holding the marked release's text (marked) or this
    tree's (not), for the interpreter the hook launcher pins."""
    python = install.pinned(home)
    assert python, "the hook launcher pins no interpreter"
    return [str(path) for path, name in _launchers(home)
            if not install._written(path, _marked(install.launcher(home, python, name)) if marked else install.launcher(home, python, name))]


def _code_given(monkeypatch) -> list:
    asked = []
    monkeypatch.setattr(install, "_approve", lambda wanted, said, session: asked.append(wanted["action"]))
    return asked


# ---- the launchers are the ones the release it installs writes ----------------------------------------------------------

@pytest.mark.parametrize("over", [False, True], ids=["a first install", "over an installed runtime"])
def test_the_launchers_are_written_as_the_release_installed_writes_them(home, tmp_path, monkeypatch, over):
    """The release tool's case: the running installer is this tree's, and the release it installs writes its launchers
    otherwise. Every launcher, in bin/ and git-hooks/, holds that release's text, and the runtime is compiled as before."""
    if over:
        install.install(ROOT)  # the runtime the release tool runs from
        asked = _code_given(monkeypatch)
    said = install.install(_release(tmp_path, "next-release"))
    assert said.startswith("synthesis runtime ") and "unchanged" not in said and "installer's" not in said, said
    assert not over or asked == ["install"]
    assert _holds(home, marked=True) == []
    assert install._compiled(home / "current" / "synthesis")  # as the install compiles it, whoever rewrote the launchers


def test_the_installed_releases_own_doctor_and_installer_agree_with_its_launchers(home, tmp_path, monkeypatch):
    """2026-12-01: after 5.35.0's release the new doctor failed `hook script`, since the launchers were the older tool's.
    Now the installed release's own `check_hook_script` passes them, and its own `synthesis install` finds nothing to
    change and asks no code (A48 stands)."""
    install.install(ROOT)
    _code_given(monkeypatch)
    install.install(_release(tmp_path, "next-release"))
    current, python = home / "current", install.pinned(home)
    judged = subprocess.run([python, "-I", "-S", "-B", "-c", "import pathlib, sys\nsys.path.insert(0, sys.argv[1])\n"
                             "from synthesis import doctor\nprint(doctor.check_hook_script(pathlib.Path(sys.argv[2])).status)",
                             str(current), str(home)], capture_output=True, text=True, timeout=120, env={})
    assert judged.stdout.strip() == "ok", judged.stdout + judged.stderr
    done = subprocess.run([str(home / "bin" / "synthesis"), "install"], capture_output=True, text=True, timeout=300,
                          env=dict(os.environ))  # the release's own CLI, in a process of its own: the code above is not given there
    assert done.returncode == 0 and "unchanged" in done.stdout, done.stdout + done.stderr
    assert approvals.pending() == []


# ---- where the release's code cannot, the running installer's text, as before ---------------------------------------------

def _timed_out(monkeypatch) -> None:
    """The release's own run starts and writes, and the installer stops waiting for it."""
    real = subprocess.run

    def run(argv, *args, **kwargs):
        if any("refresh_launchers" in str(word) for word in argv):
            real(argv, *args, **kwargs)
            raise subprocess.TimeoutExpired(argv, kwargs.get("timeout") or 0)
        return real(argv, *args, **kwargs)
    monkeypatch.setattr(subprocess, "run", run)


WHY = {"no refresh_launchers": "has no attribute 'refresh_launchers'",  # the child's last line on stderr
       "a refresh that fails after it wrote": "the release could not finish writing its launchers",
       "a refresh that does not end": "did not end within 300 s"}


@pytest.mark.parametrize("cannot", ["no refresh_launchers", "a refresh that fails after it wrote", "a refresh that does not end"])
@pytest.mark.parametrize("over", [False, True], ids=["a first install", "over an installed runtime"])
def test_a_release_whose_code_cannot_write_its_launchers_gets_the_installers_own(home, tmp_path, monkeypatch, cannot, over):
    """Each launcher holds the running installer's text, as every install wrote it before, never a mixture: what the
    release's run wrote before it failed or was given up on is written over. And the install's line says so, why, and
    the step that writes the release's own with no code (review round 1 of A55, finding 1: the release ended not complete
    on the doctor's `hook script ... run install`, and `synthesis install` asks a code)."""
    if over:
        install.install(ROOT)
        _code_given(monkeypatch)
    changes = {"no refresh_launchers": [_no_refresh], "a refresh that fails after it wrote": [_refresh_fails_after_writing],
               "a refresh that does not end": []}[cannot]
    if cannot == "a refresh that does not end":
        _timed_out(monkeypatch)
    said = install.install(_release(tmp_path, "next-release", *changes))
    tag = ".".join(map(str, install.version(home / "current")))
    assert said.startswith(f"synthesis runtime {Path(os.path.realpath(home / 'current')).name} at {home / 'current'}; "), said
    assert "its launchers are this installer's, not the release's own" in said and WHY[cannot] in said, said
    assert "a session start writes the release's own with no code" in said, said
    # Not the release launcher's --install-only: the guard grants that line only where the launcher is the installed
    # runtime's own, so in this state it waits for a code (review round 2 of A55, open-list A)
    assert "--install-only" not in said and tag, said
    assert _holds(home, marked=False) == []
    for path, _ in _launchers(home):
        found = os.lstat(path)
        assert stat.S_ISREG(found.st_mode) and stat.S_IMODE(found.st_mode) == 0o755, path
    assert install._compiled(home / "current" / "synthesis")


# ---- the call the installer before makes: refresh_launchers is a contract with the release before (A55's review round 1,
# finding 2) ---------------------------------------------------------------------------------------------------------------

# What each release's installer runs in the release it installs (install.REFRESH), exactly as that installer shipped it.
# The release after it must answer, and none of that release's own tests runs the installer before it: a release that
# renamed refresh_launchers or changed its argument would pass its own CI while the tool before it fell back. A release
# that changes REFRESH adds its text here beside the earlier ones; none is edited.
# Each key is the SHA-256 of the call in the published install.py, so editing an earlier call also changes its digest.
FROZEN_REFRESH = {
    # First shipped in v5.41.0.
    "5bbb3c64a757251303723d685790e1198f101ca8b2923005d2581ad0eb4a2451": (
        "import pathlib, sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, str(pathlib.Path(sys.argv[1]).parent))\n"
        "from synthesis import install\ninstall.refresh_launchers(pathlib.Path(sys.argv[2]))"
    ),
}


def _frozen_call(home: Path, code: str, python: str) -> subprocess.CompletedProcess:
    """`code` run as the installer before runs REFRESH: `python`, the interpreter the launchers pinned, -I -S, no
    environment, the package `current` leads to and the home as its arguments, while that installer holds the home's
    install lock."""
    with install._install_lock(home):
        return subprocess.run([python, "-I", "-S", "-c", code, str(home / "current" / "synthesis"), str(home)], env={},
                              capture_output=True, text=True, timeout=300)


def _stale(home: Path) -> None:
    for path, _ in _launchers(home):
        path.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")


@pytest.mark.parametrize("digest", FROZEN_REFRESH)
def test_each_frozen_call_matches_its_published_bytes(digest):
    assert hashlib.sha256(FROZEN_REFRESH[digest].encode("utf-8")).hexdigest() == digest


def test_the_call_this_installer_sends_is_one_every_later_release_is_held_to():
    assert install.REFRESH in FROZEN_REFRESH.values(), "REFRESH changed: add its text to FROZEN_REFRESH beside the others"


@pytest.mark.parametrize("stale", [True, False], ids=["launchers to rewrite", "launchers already its own"])
@pytest.mark.parametrize("digest", FROZEN_REFRESH)
def test_the_call_an_earlier_installer_sends_is_answered_by_this_trees_package(home, digest, stale):
    """Run against the tree's package as installed: every launcher is this tree's own afterwards. The call's own imports
    write no compiled code; refresh_launchers compiles the package when it rewrote a launcher, and only then."""
    install.install(ROOT)
    package, python = home / "current" / "synthesis", install.pinned(home)
    if stale:
        _stale(home)
    before = {path: os.lstat(path).st_mtime_ns for path, _ in _launchers(home)}
    shutil.rmtree(package / "__pycache__")
    done = _frozen_call(home, FROZEN_REFRESH[digest], python)
    assert done.returncode == 0, done.stderr
    assert _holds(home, marked=False) == []
    if stale:
        assert install._compiled(package)
    else:
        assert not (package / "__pycache__").exists() and {path: os.lstat(path).st_mtime_ns for path in before} == before


@pytest.mark.parametrize("change", [_no_refresh, lambda text: _once(text, "def refresh_launchers(home: Path) -> list:",
                                                                     "def refresh_launchers(home: Path, python: str) -> list:")],
                         ids=["renamed", "another argument"])
def test_the_call_fails_for_a_release_that_no_longer_answers_it(home, tmp_path, change):
    """The control: a package whose refresh_launchers is renamed, or asks another argument, fails the frozen call, so the
    test above holds the contract and not only today's code."""
    install.install(_release(tmp_path, "later-release", change))
    python = install.pinned(home)
    _stale(home)
    done = _frozen_call(home, next(iter(FROZEN_REFRESH.values())), python)
    assert done.returncode != 0 and "refresh_launchers" in done.stderr, done.stderr


# ---- `synthesis doctor --json` names what waits on the person, by its own rule ------------------------------------------

def test_the_doctors_json_says_for_each_check_whether_it_waits_on_the_person(monkeypatch, capsys):
    """The field is the doctor's own `waits_on_person`: an approval only the person gives in a harness, and no other line,
    a failing line of the same name that names a fault of setup included."""
    asks = [doctor.Check("fail", name, ask + "pre_tool_use:0:0 untrusted") for name, ask in doctor.ASKS.items()]
    others = [doctor.Check("fail", name, "the installed plugin has no hooks/hooks.json") for name in doctor.ASKS] + [
        doctor.Check("fail", "hook script", "~/.synthesis/v5/bin/synthesis-hook differs from what install writes; run install"),
        doctor.Check("warn", "codex hook trust", "plugin copies stand down"), doctor.Check("ok", "runtime", "current")]
    monkeypatch.setattr(doctor, "run_checks", lambda latest_ref="": asks + others)
    assert doctor.main(["--json"]) == 1
    printed = json.loads(capsys.readouterr().out)["checks"]
    assert [(c["status"], c["name"], c["detail"]) for c in printed] == [tuple(c) for c in asks + others]
    assert [c["waits_on_person"] for c in printed] == [True] * len(asks) + [False] * len(others)
    assert [c["waits_on_person"] for c in printed] == [doctor.waits_on_person(c) for c in asks + others]
