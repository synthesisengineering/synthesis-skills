"""A49: a release installs Claude Code into every Claude folder synthesis serves here, not only the one its own process
names, and verifies each folder's installed files against the tag.

5.30.0 let a second Claude account run from a folder of its own, listed in the config's `claude_homes` (or bound by a
`browser_routing` workspace's `claude_home`), and the doctor checks each such folder as it checks ~/.claude. The release
installed only into the folder its own process names, so each other folder fell a release behind: the doctor failed
its `claude <folder> package` line, and `release complete` waited until setup ran there by hand, with CLAUDE_CONFIG_DIR
naming it, on the principal's code. Now the release runs Claude Code's own commands for each such folder with
CLAUDE_CONFIG_DIR naming it (unset for ~/.claude, as that folder's sessions run), and verifies the files there against
the tag. A folder that is not there, whose Claude Code is not signed in or cannot say, or whose install or verification
fails is named, and the release is not complete. With no such folder, the release is as it was.

Claude Code here is a fake that acts on the folder CLAUDE_CONFIG_DIR names: no login, harness or network.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from test_skills_manager_release_runtime import checkout, git, homes, paths, release  # noqa: F401  (homes: autouse)

import setup  # noqa: E402  (on the path the runtime tests put it on)

FAKE_CLAUDE = r'''#!{python}
"""Claude Code's own commands as a release runs them, for the folder CLAUDE_CONFIG_DIR names (else ~/.claude): each call
is logged with that variable; `plugin list` shows what was installed in the folder, `auth status` whether it is signed
in; a folder holding `install-fails` refuses every other command."""
import json, os, shutil, sys
from pathlib import Path
args = sys.argv[1:]
named = os.environ.get("CLAUDE_CONFIG_DIR")
folder = Path(named or Path.home() / ".claude")
with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps({{"argv": args, "CLAUDE_CONFIG_DIR": named}}) + "\n")
state = folder / "plugins" / "fake-installed.json"
if args[:2] == ["auth", "status"]:
    if (folder / "auth-garbled").exists():
        print("Something went wrong")
        sys.exit(1)
    print(json.dumps({{"loggedIn": not (folder / "signed-out").exists(), "authMethod": "claude.ai"}}))
    sys.exit(0)
if args[:2] == ["plugin", "list"]:
    print(json.dumps([json.loads(state.read_text())] if state.is_file() else []))
    sys.exit(0)
if (folder / "install-fails").exists():
    sys.stderr.write("could not reach the marketplace\n")
    sys.exit(1)
if args[:2] in (["plugin", "install"], ["plugin", "update"]):
    cache = folder / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.1.0"
    shutil.rmtree(cache, ignore_errors=True)
    shutil.copytree(os.environ["FAKE_TREE"], cache)
    state.write_text(json.dumps({{"id": "synthesis-skills@synthesis-engineering", "version": "5.1.0", "enabled": True,
                                  "installPath": str(cache)}}))
sys.exit(0)
'''


@pytest.fixture
def world(tmp_path, monkeypatch, homes):
    """The tag v5.1.0 in a checkout standing for the release's clone, and Claude Code, a fake, as the only harness here."""
    repo = checkout(tmp_path / "work" / "synthesis-skills", "5.1.0")
    git(repo, "tag", "-a", "v5.1.0", "-m", "Release v5.1.0")
    tree = tmp_path / "tree"
    setup.export_tree(repo, tree, "v5.1.0")  # what the marketplace serves for the tag
    fake, log = tmp_path / "bin" / "claude", tmp_path / "claude.log"
    fake.parent.mkdir()
    fake.write_text(FAKE_CLAUDE.format(python=sys.executable))
    fake.chmod(0o755)
    monkeypatch.setenv("SYNTHESIS_CLAUDE_BIN", str(fake))
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setenv("FAKE_TREE", str(tree))
    return {"repo": repo, "home": homes, "log": log, "default": Path(os.environ["CLAUDE_CONFIG_DIR"])}


def _seat(world, name: str, *marks: str) -> Path:
    """A Claude folder of another account's seat, there and signed in, unless `marks` says otherwise."""
    folder = world["home"] / name
    folder.mkdir()
    for mark in marks:
        (folder / mark).write_text("")
    return folder


def _config(world, homes: list, routed: Path | None = None) -> None:
    """The config names `homes` in `claude_homes`, and `routed` as a browser_routing workspace's `claude_home`."""
    config = {"claude_homes": [str(h) for h in homes]}
    if routed:
        config["browser_routing"] = {"workspaces": {str(world["home"] / "work"): {"claude_home": str(routed)}}}
    paths.config_file().parent.mkdir(parents=True, exist_ok=True)
    paths.config_file().write_text(json.dumps(config), encoding="utf-8")


def _calls(world) -> list:
    return [json.loads(line) for line in world["log"].read_text().splitlines()] if world["log"].exists() else []


def _ran_in(world, folder) -> list:
    """The commands Claude Code was asked to run with CLAUDE_CONFIG_DIR naming `folder` (None: the variable unset)."""
    return [call["argv"] for call in _calls(world) if call["CLAUDE_CONFIG_DIR"] == (str(folder) if folder else None)]


def _cache(folder: Path) -> Path:
    return folder / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.1.0"


def _lines_by_label(lines: list) -> dict:
    return {line.split(":", 1)[0]: line for line in lines}


def test_the_release_installs_into_and_verifies_each_folder_the_config_names(world):
    team, routed = _seat(world, ".claude-team"), _seat(world, ".claude-work")
    _config(world, [team], routed)
    checked = []
    lines, verified, found = release.install_and_verify(world["repo"], "5.1.0", ["claude"], check=checked.append)
    assert found == ["claude", "claude ~/.claude-team", "claude ~/.claude-work"] and set(verified) == set(found), lines
    said = _lines_by_label(lines)
    for folder, label in ((team, "claude ~/.claude-team"), (routed, "claude ~/.claude-work")):
        assert said[label] == f"{label}: verified, the installed files at {_cache(folder)} equal v5.1.0"
        ran = _ran_in(world, folder)  # Claude Code's own commands, run as that folder's sessions run it
        assert ["auth", "status", "--json"] in ran and ["plugin", "install", "synthesis-skills@synthesis-engineering"] in ran
    assert verified["claude"] == _cache(world["default"]) and ["auth", "status", "--json"] not in _ran_in(world, world["default"])
    assert checked == found  # the clone is held to its commit after each folder's commands, as after each harness's
    assert os.environ["CLAUDE_CONFIG_DIR"] == str(world["default"])  # put back as it was


def test_a_folder_that_is_not_there_not_signed_in_or_whose_install_fails_is_named_and_never_verified(world):
    out, unsure = _seat(world, ".claude-out", "signed-out"), _seat(world, ".claude-unsure", "auth-garbled")
    fails, gone = _seat(world, ".claude-fails", "install-fails"), world["home"] / ".claude-gone"
    _config(world, [out, unsure, fails, gone])
    lines, verified, found = release.install_and_verify(world["repo"], "5.1.0", ["claude"])
    labels = ["claude ~/.claude-out", "claude ~/.claude-unsure", "claude ~/.claude-fails", "claude ~/.claude-gone"]
    assert found == ["claude", *labels] and set(verified) == {"claude"}, lines
    said = _lines_by_label(lines)
    assert said["claude ~/.claude-out"].startswith("claude ~/.claude-out: NOT installed: its Claude Code is not signed in")
    assert said["claude ~/.claude-unsure"].startswith("claude ~/.claude-unsure: NOT installed: ") and "Something went wrong" in said[
        "claude ~/.claude-unsure"]
    assert said["claude ~/.claude-fails"].startswith("claude ~/.claude-fails: NOT verified: ") and "could not reach the marketplace" in said[
        "claude ~/.claude-fails"]
    assert said["claude ~/.claude-gone"].startswith("claude ~/.claude-gone: NOT installed: ") and "not there" in said["claude ~/.claude-gone"]
    for folder in (out, unsure):  # where it is not signed in, or cannot say, only its sign-in was asked
        assert _ran_in(world, folder) == [["auth", "status", "--json"]] and not _cache(folder).exists()
    assert _ran_in(world, gone) == [] and not gone.exists()  # a folder that is not there is never made
    assert os.environ["CLAUDE_CONFIG_DIR"] == str(world["default"])


def test_with_no_folder_named_the_release_installs_as_it_did(world):
    lines, verified, found = release.install_and_verify(world["repo"], "5.1.0", ["claude"])
    assert found == ["claude"] and set(verified) == {"claude"}
    assert lines == ["claude: installed synthesis-skills 5.1.0",
                     f"claude: verified, the installed files at {_cache(world['default'])} equal v5.1.0"]
    assert {call["CLAUDE_CONFIG_DIR"] for call in _calls(world)} == {str(world["default"])}
    assert ["auth", "status", "--json"] not in _ran_in(world, world["default"])


def test_a_release_run_from_a_seat_installs_into_the_default_folder_as_its_own_sessions_run(world, monkeypatch):
    """Run in another account's seat, the release's own folder is that seat's; ~/.claude is then one of the others, and
    its sessions run with CLAUDE_CONFIG_DIR unset."""
    team = _seat(world, ".claude-team")
    _config(world, [team])
    (world["home"] / ".claude").mkdir(exist_ok=True)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(team))
    lines, verified, found = release.install_and_verify(world["repo"], "5.1.0", ["claude"])
    assert found == ["claude", "claude ~/.claude"] and set(verified) == set(found), lines
    assert verified["claude"] == _cache(team) and verified["claude ~/.claude"] == _cache(world["home"] / ".claude")
    assert ["auth", "status", "--json"] in _ran_in(world, None) and ["auth", "status", "--json"] not in _ran_in(world, team)
    assert os.environ["CLAUDE_CONFIG_DIR"] == str(team)


def test_a_config_whose_claude_folders_cannot_be_read_installs_into_no_other_folder_and_is_not_verified(world):
    paths.config_file().parent.mkdir(parents=True, exist_ok=True)
    paths.config_file().write_text(json.dumps({"claude_homes": "~/.claude-team"}), encoding="utf-8")  # not a list
    lines, verified, found = release.install_and_verify(world["repo"], "5.1.0", ["claude"])
    assert found == ["claude", "claude homes"] and set(verified) == {"claude"}
    assert _lines_by_label(lines)["claude homes"].startswith("claude homes: NOT installed: ")


def test_a_dry_run_names_each_folder_and_installs_nothing(world):
    team, out = _seat(world, ".claude-team"), _seat(world, ".claude-out", "signed-out")
    _config(world, [team, out])
    lines, verified, found = release.install_and_verify(world["repo"], "5.1.0", ["claude"], dry_run=True)
    said = _lines_by_label(lines)
    assert said["claude ~/.claude-team"].startswith("claude ~/.claude-team: would run plugin marketplace add"), lines
    assert said["claude ~/.claude-out"].startswith("claude ~/.claude-out: would not install: its Claude Code is not signed in")
    assert not [argv for argv in (call["argv"] for call in _calls(world)) if argv[:2] != ["plugin", "list"]
                and argv[:2] != ["auth", "status"]]  # nothing but reads


def test_claude_not_on_this_mac_installs_into_no_folder_and_names_each(world, monkeypatch):
    team = _seat(world, ".claude-team")
    _config(world, [team])
    monkeypatch.setenv("SYNTHESIS_CLAUDE_BIN", "")  # named and empty: Claude Code is not on this machine
    lines, verified, found = release.install_and_verify(world["repo"], "5.1.0", ["claude"])
    assert found == ["claude ~/.claude-team"] and verified == {}
    assert lines[0] == "claude: not on this Mac; skipped" and _lines_by_label(lines)["claude ~/.claude-team"].startswith(
        "claude ~/.claude-team: NOT installed: ")


@pytest.mark.parametrize("fails", [False, True], ids=["every folder verified", "one folder's install fails"])
def test_a_folder_the_config_names_that_is_not_verified_leaves_the_release_not_complete(world, monkeypatch, capsys, fails):
    team = _seat(world, ".claude-team", *(["install-fails"] if fails else []))
    _config(world, [team])
    sha = git(world["repo"], "rev-parse", "HEAD")
    monkeypatch.setattr(release, "install_preflight", lambda tag, **k: ("5.1.0", sha, []))
    monkeypatch.setattr(release, "fresh_clone", lambda wanted: world["repo"])  # the clone, as GitHub serves the tag
    monkeypatch.setattr(release, "on_main", lambda clone, wanted: True)
    monkeypatch.setattr(release.install, "install", lambda source, **k: "runtime")  # tested where it lives
    monkeypatch.setattr(release.doctor, "run_checks", lambda: [])  # likewise
    assert release.main(["--install-only", "--tag", "v5.1.0", "--clients", "claude"]) == (1 if fails else 0)
    out = capsys.readouterr().out
    assert ("release NOT complete: v5.1.0" if fails else "release complete: v5.1.0") in out
    assert ("claude ~/.claude-team: NOT verified: " if fails else "claude ~/.claude-team: verified, ") in out
