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

import json
import os
import shutil
import stat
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


def test_an_existing_git_hooks_directory_is_preserved_until_its_replacement_is_approved(world):
    configured = world["tmp"] / "team-hooks"
    configured.mkdir()
    gitconfig = Path(os.environ["GIT_CONFIG_GLOBAL"])
    assert gitconfig.parent == world["tmp"]
    subprocess.run(["git", "config", "--file", str(gitconfig), "core.hooksPath", str(configured)], check=True)
    before = gitconfig.read_bytes()

    assert "unchanged" in install.install(ROOT) and approvals.pending() == []
    _asks(world, ROOT, git_hooks=True)
    assert install.hooks_path_values() == [str(configured)] and gitconfig.read_bytes() == before


@pytest.mark.parametrize("kind", ["file link", "named pipe"])
def test_the_release_file_comparison_reports_a_replaced_note_without_opening_it(tmp_path, monkeypatch, kind):
    folder = tmp_path / "package"
    folder.mkdir()
    note, copy = folder / "note.txt", folder / "copy.txt"
    for path in (note, copy):
        path.write_bytes(b"Release notes\n")
    expected = {path.name: install._blob(path) for path in (note, copy)}
    assert install._differences(folder, expected) == []
    note.unlink()
    if kind == "file link":
        note.symlink_to(copy.name)
    else:
        os.mkfifo(note)

    original_open = Path.open

    def open_regular_file(path, *args, **kwargs):
        assert path != note, f"the file comparison tried to open the {kind}"
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_regular_file)
    assert install._differences(folder, expected) == ["differs note.txt"]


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


def _finder_file(world):
    """The metadata Finder leaves in a folder it shows: no file of the release."""
    (world["release"] / ".DS_Store").write_bytes(b"\0\0\0\1Bud1")


def _folder_linked_in_release(world):
    """A link to a folder elsewhere, inside the release's package: none of its files, and anything may be put behind it."""
    elsewhere = world["tmp"] / "elsewhere-package"
    elsewhere.mkdir()
    (elsewhere / "guards.py").write_text(STUB)
    (world["release"] / "synthesis" / "linked").symlink_to(elsewhere, target_is_directory=True)


def _release_replaced_by_link(world):
    """The release's folder moved elsewhere, a link left in its name: what it holds is no longer the sealed folder's."""
    moved = world["tmp"] / "moved-release"
    os.replace(world["release"], moved)
    world["release"].symlink_to(moved, target_is_directory=True)


def _current_into_release(world):
    """`current` leading into the installed release's folder rather than to it (review round 2 of A48, finding 1): a
    whole runtime nested there, which the archive move would carry off unless `current` first leads to the bridge."""
    nested = world["tmp"] / "nested-runtime"
    shutil.copytree(world["release"], nested, symlinks=True)
    os.replace(nested, world["release"] / "nested")
    link = world["v5"] / "current"
    link.unlink()
    link.symlink_to(world["release"] / "nested")


def _unreadable_file(world):
    if os.geteuid() == 0:
        pytest.skip("root reads a file whatever its mode")
    (world["release"] / "synthesis" / "paths.py").chmod(0)


def _launcher_not_executable(world):
    """The hook launcher, its text as install writes it, its exec bit gone: every tool call it guards is held."""
    hook = world["v5"] / "bin" / "synthesis-hook"
    hook.chmod(0o644)
    return hook


def _launcher_linked(world):
    """A launcher replaced by a link to a file of the same text elsewhere, which whoever may write there can change."""
    launcher, elsewhere = world["v5"] / "bin" / "synthesis", world["tmp"] / "elsewhere-launcher"
    elsewhere.write_bytes(launcher.read_bytes())
    elsewhere.chmod(0o755)
    launcher.unlink()
    launcher.symlink_to(elsewhere)
    return launcher


def _day_end_not_executable(world):
    copy = world["v5"] / "bin" / "day-end"
    copy.chmod(0o644)
    return copy


def _day_end_record_differs(world):
    """The installer's record of the day-end copies, by which uninstall tells them from the person's edits."""
    record = world["v5"] / "install" / "registrations.json"
    data = json.loads(record.read_text(encoding="utf-8"))
    data["copies"] = {name: "0" * 64 for name in data["copies"]}
    record.write_text(json.dumps(data), encoding="utf-8")


def _records_not_moved(world):
    """The sealed records not yet moved into approvals/, as a release before the sandbox left them: an install moves them."""
    (world["v5"] / "approvals" / "line-allowances.json").unlink()


IN_FOLDER = [_changed_file, _extra_file, _missing_file, _finder_file, _another_hash_recorded, _folder_linked_in_release,
             _release_replaced_by_link, _unreadable_file, _current_into_release]  # each a difference inside the installed release's own folder
LAUNCHERS = [_launcher_not_executable, _launcher_linked, _day_end_not_executable]


def _named(change) -> str:
    return change.__name__.strip("_").replace("_", " ")


@pytest.mark.parametrize("change", IN_FOLDER + LAUNCHERS + [
    _current_elsewhere, _launcher_changed, _git_hook_missing, _day_end_changed, _config_missing, _board_left_behind,
    _day_end_record_differs, _records_not_moved], ids=_named)
def test_an_install_that_would_change_anything_still_asks(world, change):
    """The installed release's files against the copy the install stages, its name and its HASH, then everything else the
    install writes: each that differs is a change, which waits for the principal's code as before. A launcher or day-end
    copy is what install writes only as a regular file of its own, no link, executable (review round 1, finding 3)."""
    change(world)
    _asks(world, ROOT)


def _watched(monkeypatch) -> list:
    """os.replace, with whether `current` leads to a whole runtime noted after each call."""
    seen, real = [], os.replace

    def replacing(source, target):
        real(source, target)
        seen.append((install._home() / "current" / "synthesis" / "hook.py").is_file() and (install._home() / "current" / "HASH").is_file())
    monkeypatch.setattr(os, "replace", replacing)
    return seen


@pytest.mark.parametrize("change", IN_FOLDER + [_current_elsewhere], ids=_named)
def test_the_code_buys_the_change_a_differing_release_folder_is_rebuilt_and_current_never_leads_nowhere(world, monkeypatch, change):
    """Review round 1, finding 2: where the difference was inside the installed release's own folder, the approved install
    reused the folder as it was, so the code bought nothing and the next install asked again. Now the folder goes to the
    archive and the staged copy takes its name, under the lock, `current` leading to a whole runtime at every step."""
    asked, name = [], world["release"].name
    monkeypatch.setattr(install, "_approve", lambda wanted, said, session: asked.append(wanted["action"]))
    change(world)
    seen = _watched(monkeypatch)
    assert install.install(ROOT) == f"synthesis runtime {name} at {world['v5'] / 'current'}"
    release = world["v5"] / "releases" / name
    assert asked == ["install"] and seen and all(seen), seen
    assert os.readlink(world["v5"] / "current") == str(release) and release.is_dir() and not release.is_symlink()
    assert "unchanged" in install.install(ROOT) and asked == ["install"]  # nothing left to change: no second code
    archived = list((world["v5"] / "archive").glob(f"release-{name}-*"))
    assert len(archived) == (change is not _current_elsewhere)  # the differing folder kept, never deleted
    assert not [p for p in (world["v5"] / "releases").iterdir() if p.name.startswith(".") and p.name != ".install.lock"]


def test_a_short_bridge_copy_stops_before_switching_the_live_runtime(world, monkeypatch):
    home, release = world["v5"], world["release"]
    _finder_file(world)
    checked, real_copy = [], shutil.copytree

    def short_copy(source, target, *args, **kwargs):
        copied = real_copy(source, target, *args, **kwargs)
        if Path(target).parent == home / "releases" and Path(target).name.startswith(".bridge."):
            checked.append(Path(target))
            (Path(target) / "synthesis" / "__init__.py").write_bytes(b"")
        return copied

    monkeypatch.setattr(install, "_approve", lambda request, said, session: None)
    monkeypatch.setattr(shutil, "copytree", short_copy)
    with pytest.raises(install.Refused, match="copy of the staged runtime"):
        install.install(ROOT)
    assert len(checked) == 1 and not checked[0].exists()
    assert (home / "current").resolve(strict=True) == release
    assert (release / ".DS_Store").is_file()
    assert (release / "synthesis" / "__init__.py").read_bytes() == (ROOT / "synthesis" / "__init__.py").read_bytes()


def test_a_retry_after_an_archive_write_failure_retires_only_the_previous_bridge(world, monkeypatch):
    home, release = world["v5"], world["release"]
    _finder_file(world)
    finder_bytes = (release / ".DS_Store").read_bytes()
    expected = install.package_digest(ROOT)
    real_replace = os.replace

    def volume_full(source, target):
        if Path(source) == release and Path(target).parent == home / "archive":
            raise OSError("fixture volume is full")
        return real_replace(source, target)

    monkeypatch.setattr(install, "_approve", lambda request, said, session: None)
    with monkeypatch.context() as disk:
        disk.setattr(os, "replace", volume_full)
        with pytest.raises(OSError, match="fixture volume is full"):
            install.install(ROOT)
    bridge = (home / "current").resolve(strict=True)
    assert bridge.parent == home / "releases" and bridge.name.startswith(".bridge.")
    assert install.package_digest(bridge) == expected and (release / ".DS_Store").read_bytes() == finder_bytes
    unrelated = home / "releases" / ".bridge.notes"
    unrelated.mkdir()
    (unrelated / "notes").write_text("keep")
    assert install.install(ROOT).endswith(str(home / "current"))
    assert (home / "current").resolve(strict=True) == release and install.package_digest(release) == expected
    archived, = (home / "archive").glob("release-*")
    assert (archived / ".DS_Store").read_bytes() == finder_bytes
    assert not bridge.exists() and (unrelated / "notes").read_text() == "keep"
    preserved, = (home / "archive").glob("interrupted-bridge.*")
    assert install.package_digest(preserved) == expected
    assert "unchanged" in install.install(ROOT)


def test_a_leftover_repair_copy_is_preserved_on_approval_and_records_outside_it_stay_put(world, monkeypatch):
    home, release = world["v5"], world["release"]
    previous = home / "releases" / ".bridge.1212.aabbccdd"
    shutil.copytree(release, previous)
    (previous / "operator-note").write_text("retain the record")
    unmarked = home / "releases" / ".bridge.1313.aabbccdd"
    unmarked.mkdir()
    (unmarked / "note").write_text("unrelated")
    _asks(world, ROOT)
    assert previous.is_dir() and (home / "current").resolve() == release
    requests = []
    monkeypatch.setattr(install, "_approve", lambda request, said, session: requests.append(said))
    install.install(ROOT)
    assert len(requests) == 1 and "archives 1" in requests[0]
    archived, = (home / "archive").glob("interrupted-bridge.*")
    assert (archived / "operator-note").read_text() == "retain the record" and not previous.exists()
    assert (unmarked / "note").read_text() == "unrelated" and (home / "current").resolve() == release
    assert "unchanged" in install.install(ROOT) and len(requests) == 1


def test_an_unusable_archive_refuses_the_repair_before_current_moves(world, monkeypatch):
    home, release = world["v5"], world["release"]
    _finder_file(world)
    archive = home / "archive"
    archive.write_text("kept from backup")
    monkeypatch.setattr(install, "_approve", lambda request, said, session: None)
    with pytest.raises(install.Refused, match="archive must be a directory"):
        install.install(ROOT)
    assert archive.read_text() == "kept from backup" and (home / "current").resolve(strict=True) == release
    assert not list((home / "releases").glob(".bridge.*"))



def test_a_switch_to_a_release_whose_folder_changed_since_it_ran_rebuilds_that_folder_first(world, monkeypatch):
    """An earlier release's folder, changed while another release runs: switching back on the code links `current` to the
    staged copy, never to the changed folder."""
    asked, name = [], world["release"].name
    monkeypatch.setattr(install, "_approve", lambda wanted, said, session: asked.append(wanted["action"]))
    other = _copy(world, "other-release")
    with open(other / "synthesis" / "paths.py", "a", encoding="utf-8") as handle:
        handle.write("\n# a release of its own\n")
    install.install(other)
    _changed_file(world)
    seen = _watched(monkeypatch)
    install.install(ROOT)
    assert asked == ["install", "install"] and seen and all(seen)
    assert os.readlink(world["v5"] / "current") == str(world["v5"] / "releases" / name)
    assert "# changed since install" not in (world["v5"] / "current" / "synthesis" / "paths.py").read_text()
    assert "unchanged" in install.install(ROOT) and len(asked) == 2


@pytest.mark.parametrize("change", LAUNCHERS, ids=_named)
def test_the_code_makes_each_launcher_a_regular_executable_file_of_its_own_again(world, monkeypatch, change):
    asked = []
    monkeypatch.setattr(install, "_approve", lambda wanted, said, session: asked.append(wanted["action"]))
    path = change(world)
    install.install(ROOT)
    found = os.lstat(path)
    assert asked == ["install"] and stat.S_ISREG(found.st_mode) and stat.S_IMODE(found.st_mode) == 0o755
    assert "unchanged" in install.install(ROOT) and asked == ["install"]


def test_a_session_start_puts_back_a_launcher_that_lost_its_mode_or_was_linked(world):
    """The session start rewrites any launcher that is not what the runtime writes (round 2, N4), by the same test."""
    hook, linked = _launcher_not_executable(world), _launcher_linked(world)
    assert {"synthesis-hook", "synthesis"} <= set(install.refresh_launchers(world["v5"]))
    for path in (hook, linked):
        found = os.lstat(path)
        assert stat.S_ISREG(found.st_mode) and stat.S_IMODE(found.st_mode) == 0o755, path


@pytest.mark.parametrize("change", [_launcher_not_executable, _launcher_linked], ids=_named)
def test_the_doctor_fails_a_launcher_that_is_not_a_regular_executable_file_of_its_own(world, change):
    from synthesis import doctor
    assert doctor.check_hook_script(world["v5"]).status == "ok"
    change(world)
    assert doctor.check_hook_script(world["v5"]).status == "fail"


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
