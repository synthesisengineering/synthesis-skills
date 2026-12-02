"""A48: an install over an installed runtime that is already the release it would install changes nothing and asks no
code; one that would change anything asks as before; a first install is as it was.

Setting up a second Claude Code folder (C2), `setup.py plugin`, run from the installed runtime with CLAUDE_CONFIG_DIR
naming the new folder, stopped at its runtime step for the principal's code, though the runtime it would install was
the one installed: a second code, for nothing. The install now says so and moves nothing when `current` already holds
exactly the release it would install. What it takes is hashed from its staged copy, never read from a hash the source
names; `current` must lead to the release of that name, its HASH must say so, and every one of its files must be that
copy's, none missing, extra or different; and every launcher, day-end copy and record the install writes must already be
what it would write. Anything else asks, as before.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from synthesis import approvals, install, paths

ROOT = Path(__file__).resolve().parents[1]
STUB = "def check(*args, **kwargs):\n    return None\n"
HELD = "approve followed by the code"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A home of the test's own with the runtime installed from this tree: a first install, with no code."""
    home = tmp_path / "home"
    for key, value in (("HOME", home), ("SYNTHESIS_HOME", home / ".synthesis" / "v5"), ("CLAUDE_CONFIG_DIR", home / ".claude"),
                       ("CODEX_HOME", home / ".codex"), ("XDG_DATA_HOME", home / ".local" / "share"),
                       ("SYNTHESIS_CLAUDE_DESKTOP_DIR", home / "Library" / "Application Support" / "Claude")):
        monkeypatch.setenv(key, str(value))
    for key in ("SYNTHESIS_SESSION", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MUSE_SESSION_ID"):
        monkeypatch.delenv(key, raising=False)
    said = install.install(ROOT)
    return {"v5": paths.home(), "first": said, "tmp": tmp_path, "release": Path(os.path.realpath(paths.home() / "current"))}


def _snapshot(folder: Path) -> dict:
    """Every file and link under the synthesis home, by its path: its bytes (or where it leads), its mode and when it last
    changed. A folder's own entry is left out: an install's staged copy comes and goes in the releases folder."""
    found = {}
    for path in sorted(folder.rglob("*")):
        if path.is_dir() and not path.is_symlink():
            continue
        try:
            data = os.readlink(path) if path.is_symlink() else path.read_bytes()
        except OSError:
            data = None  # install's lock, a file this user may only write
        found[path.relative_to(folder).as_posix()] = (data, path.lstat().st_mode, path.lstat().st_mtime_ns)
    return found


def _setup():
    sys.path.insert(0, str(ROOT / "skills" / "synthesis-onboarding" / "scripts"))
    import setup
    return setup


def _copy(world, name: str, names: bool = False) -> Path:
    """A folder holding the installed release's files, as a checkout of it does; with `names`, its HASH and SOURCE too, so
    it names the installed release's hash itself."""
    dest = world["tmp"] / name
    ignored = ("__pycache__",) + (() if names else ("HASH", "SOURCE"))
    shutil.copytree(world["release"], dest, ignore=shutil.ignore_patterns(*ignored))
    return dest


def _asks(world, source: Path, **given) -> None:
    """The install of `source` waits for the principal's code, files one request for it, and leaves `current` as it was."""
    before = os.path.realpath(world["v5"] / "current")
    with pytest.raises(install.Unapproved, match=HELD):
        install.install(source, **given)
    assert len(approvals.pending()) == 1 and os.path.realpath(world["v5"] / "current") == before


# ---- a first install is as it was ------------------------------------------------------------------------------------

def test_a_first_install_is_as_it_was(world, tmp_path, monkeypatch):
    assert world["first"] == f"synthesis runtime {world['release'].name} at {world['v5'] / 'current'}"
    assert world["release"].name == install.package_hash(ROOT)
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "fresh"))
    assert install.install(ROOT) == f"synthesis runtime {install.package_hash(ROOT)} at {tmp_path / 'fresh' / 'current'}"
    assert (tmp_path / "fresh" / "current" / "synthesis" / "hook.py").is_file() and approvals.pending() == []


# ---- the release already current: nothing changes, no code is asked --------------------------------------------------

@pytest.mark.parametrize("source", ["the installed release", "a checkout of it"])
def test_an_install_of_the_release_already_current_changes_nothing_and_asks_no_code(world, source):
    """Run from the installed runtime, setup's folder is the installed release itself (tonight's case); from a checkout
    of that commit it holds the same files. Either way the install says so, and not one file of the home changes."""
    before = _snapshot(world["v5"])
    said = install.install(world["release"] if source == "the installed release" else ROOT)
    assert said.startswith(f"synthesis runtime {world['release'].name} unchanged") and "no code" in said, said
    assert said.endswith(str(world["v5"] / "current"))
    assert approvals.pending() == [] and _snapshot(world["v5"]) == before


def test_setup_over_the_release_already_current_asks_no_code(world):
    """setup.py plugin's runtime step, as the principal ran it for the second Claude folder."""
    lines = _setup().install_runtime(False, session={"session_id": ""})
    assert lines[0].startswith(f"synthesis runtime {world['release'].name} unchanged"), lines
    assert approvals.pending() == []


def test_the_clis_own_install_of_the_release_already_current_asks_no_code(world):
    """`synthesis install` with no folder installs from the CLI's own folder, the installed release: run by the stable
    launcher, as from the principal's own terminal."""
    done = subprocess.run([str(world["v5"] / "bin" / "synthesis"), "install"], capture_output=True, text=True, timeout=300,
                          env=dict(os.environ))
    assert done.returncode == 0 and "unchanged" in done.stdout, done.stdout + done.stderr
    assert approvals.pending() == []


def test_the_release_tools_install_of_the_tag_already_current_asks_for_neither_a_grant_nor_a_code(world):
    """The release's install, its staged copy held to the tag's listing, with no grant from the hook: nothing to install,
    so nothing to spend."""
    listing = {rel: install._blob(path) for rel, path in install._files(ROOT)}
    said = install.install(ROOT, expected=listing)
    assert said.startswith(f"synthesis runtime {world['release'].name} unchanged") and approvals.pending() == [], said


def test_git_hooks_already_pointed_at_the_commit_check_change_nothing(world):
    subprocess.run(["git", "config", "--global", "core.hooksPath", str(world["v5"] / "git-hooks")], check=True)
    assert "unchanged" in install.install(ROOT, git_hooks=True) and approvals.pending() == []


# ---- anything that would change still asks ---------------------------------------------------------------------------

def test_a_source_with_a_changed_file_still_asks(world):
    changed = _copy(world, "next-release")
    with open(changed / "synthesis" / "paths.py", "a", encoding="utf-8") as handle:
        handle.write("\n# a release of its own\n")
    _asks(world, changed)


def test_a_hash_the_source_names_is_never_taken_for_the_one_it_has(world):
    """A folder that carries the installed release's HASH, and its own guard: the install computes what it takes."""
    claimed = _copy(world, "claims-the-hash", names=True)
    assert (claimed / "HASH").read_text().strip() == world["release"].name
    (claimed / "synthesis" / "guards.py").write_text(STUB)
    _asks(world, claimed)
    assert (world["v5"] / "current" / "synthesis" / "guards.py").read_text() != STUB


def _changed_file(world):
    with open(world["release"] / "synthesis" / "paths.py", "a", encoding="utf-8") as handle:
        handle.write("\n# changed since install\n")


def _extra_file(world):
    (world["release"] / "synthesis" / "planted.py").write_text(STUB)


def _missing_file(world):
    (world["release"] / "CHANGELOG.md").unlink()


def _another_hash_recorded(world):
    (world["release"] / "HASH").write_text("0" * 16 + "\n")


def _current_elsewhere(world):
    """`current` leads to a copy of the release under another name: its files are the same, its name is not the hash."""
    other = world["v5"] / "releases" / "elsewhere"
    shutil.copytree(world["release"], other)
    link = world["v5"] / ".current.test"
    link.symlink_to(other)
    os.replace(link, world["v5"] / "current")
    world["release"] = other


def _launcher_changed(world):
    with open(world["v5"] / "bin" / "synthesis-hook", "a", encoding="utf-8") as handle:
        handle.write("# edited\n")


def _git_hook_missing(world):
    (world["v5"] / "git-hooks" / "pre-commit").unlink()


def _day_end_changed(world):
    with open(world["v5"] / "bin" / "day-end", "a", encoding="utf-8") as handle:
        handle.write("# edited\n")


def _config_missing(world):
    (world["v5"] / "config.json").unlink()


def _board_left_behind(world):
    """A board file where a release before 5.1.18 kept it: an install moves it."""
    (world["v5"] / "state" / "messages").mkdir(parents=True)


@pytest.mark.parametrize("change", [_changed_file, _extra_file, _missing_file, _another_hash_recorded, _current_elsewhere,
                                    _launcher_changed, _git_hook_missing, _day_end_changed, _config_missing,
                                    _board_left_behind], ids=lambda change: change.__name__.strip("_").replace("_", " "))
def test_an_install_that_would_change_anything_still_asks(world, change):
    """The installed release's files against the copy the install stages, its name and its HASH, then everything else the
    install writes: each that differs is a change, which waits for the principal's code as before."""
    change(world)
    _asks(world, ROOT)


def test_git_hooks_asked_for_and_not_yet_pointed_at_the_commit_check_still_ask(world):
    _asks(world, ROOT, git_hooks=True)


def test_setup_over_a_runtime_that_differs_still_asks(world):
    _launcher_changed(world)
    with pytest.raises(install.Unapproved, match=HELD):
        _setup().install_runtime(False, session={"session_id": ""})


def test_an_install_that_asks_does_what_it_did_before_once_the_code_is_given(world, monkeypatch):
    """Asking is all that changed: given the code, the install writes the launcher again, as it did before A48."""
    asked = []
    monkeypatch.setattr(install, "_approve", lambda wanted, said, session: asked.append(wanted["action"]))
    _launcher_changed(world)
    assert install.install(ROOT) == f"synthesis runtime {world['release'].name} at {world['v5'] / 'current'}"
    assert asked == ["install"] and "# edited" not in (world["v5"] / "bin" / "synthesis-hook").read_text()
    assert "unchanged" in install.install(ROOT) and asked == ["install"]  # and now there is nothing left to change
