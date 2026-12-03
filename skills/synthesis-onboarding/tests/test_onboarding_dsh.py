"""setup.py dsh (C9, step 4): synthesis's adapter installed into DeepSeek Harness with dsh's own command, only when asked.

`setup.py dsh` finds dsh (on PATH, or the desktop app's own CLI), refuses a release outside the line the adapter is
written for, builds the adapter bundle (an npm tarball, made with tarfile so the same files give the same bytes),
installs it into the desktop and web profiles that are here with `dsh plugin --profile <p> add <tarball>`, reads the
installed bytes back, keeps the adapter's row on in $DSH_HOME/cordis.patch.yml (which outranks each profile's own patch)
and records what it did in the sealed install folder. It never edits a profile's own patch, and it waits for the
principal's code, as every `synthesis install` does. `setup.py dsh --remove` reverses both. The dsh here is a fake that
records its argv and does what pnpm would do to the profile.
"""

import json
import os
import sys
import tarfile
from pathlib import Path

import pytest

import setup
from synthesis import dsh, paths

FAKE = r'''#!{python}
import json, os, shutil, sys, tarfile
args = sys.argv[1:]
with open({log!r}, "a") as handle:
    handle.write(" ".join(args) + "\n")
if args in (["--version"], ["-V"]):
    print({version!r})
    sys.exit(0)
if args[:2] != ["plugin", "--profile"] or len(args) < 5 or {fail!r}:
    sys.exit(1)
profile, verb, spec = args[2], args[3], args[4]
folder = os.path.join(os.environ.get("DSH_HOME") or os.path.expanduser("~/.dsh"), "profiles", profile)
manifest_file = os.path.join(folder, "package.json")
manifest = json.load(open(manifest_file)) if os.path.exists(manifest_file) else {{}}
bundles = manifest.setdefault("dsh", {{}}).setdefault("profile", {{}}).setdefault("bundles", ["@deepseek-ai/dsh-base"])
deps = manifest.setdefault("dependencies", {{}})
target = os.path.join(folder, "node_modules", "synthesis-skills-dsh")
shutil.rmtree(target, ignore_errors=True)
if verb == "add":
    with tarfile.open(spec) as tar:
        for member in tar.getmembers():
            if member.isfile() and member.name.startswith("package/"):
                path = os.path.join(target, member.name[len("package/"):])
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "wb").write(tar.extractfile(member).read())
                os.chmod(path, member.mode)
    deps["synthesis-skills-dsh"] = "file:" + spec
    bundles.append("synthesis-skills-dsh") if "synthesis-skills-dsh" not in bundles else None
elif verb == "remove":
    deps.pop(spec, None)
    bundles[:] = [b for b in bundles if b != spec]
json.dump(manifest, open(manifest_file, "w"))
'''


@pytest.fixture
def harness(tmp_path, monkeypatch):
    """dsh's home with its desktop, web and headless profiles, and the principal's code given for each change (the
    test of the wait asks for it itself)."""
    home = Path(os.environ["HOME"]) / ".dsh"
    for profile in ("desktop", "web", "headless"):
        (home / "profiles" / profile).mkdir(parents=True)
        (home / "profiles" / profile / "cordis.patch.yml").write_text(f"# {profile}'s own patch\n[]\n", encoding="utf-8")
    monkeypatch.setattr(setup, "_dsh_approve", lambda subject, said, session: None)
    return home


def fake_dsh(tmp_path, monkeypatch, version="0.2.2-rc.5", fail=False):
    log, tool = tmp_path / "dsh.log", tmp_path / "bin" / "dsh"
    tool.parent.mkdir(exist_ok=True)
    tool.write_text(FAKE.format(python=sys.executable, log=str(log), version=version, fail=fail), encoding="utf-8")
    tool.chmod(0o755)
    monkeypatch.setenv("SYNTHESIS_DSH_BIN", str(tool))
    return log


def calls(log) -> list:
    return log.read_text().splitlines() if log.exists() else []


def bundle_version() -> str:
    return json.loads((setup.REPO / ".dsh-plugin" / "package.json").read_text(encoding="utf-8"))["version"]


def record() -> dict:
    return paths.read_json(paths.install_dir() / "registrations.json").get("dsh") or {}


def test_setup_finds_dsh_on_path_or_inside_the_desktop_app(tmp_path, monkeypatch):
    assert "/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh" in paths.INSTALLS["dsh"]
    log = fake_dsh(tmp_path, monkeypatch)
    found = setup.doctor.find_client("dsh")
    assert found == str(tmp_path / "bin" / "dsh") and setup.dsh_version(found) == "0.2.2-rc.5"
    assert calls(log) == ["--version"]


def test_it_installs_into_the_desktop_and_web_profiles_only_with_dshs_own_command(harness, tmp_path, monkeypatch, capsys):
    log = fake_dsh(tmp_path, monkeypatch)
    assert setup.main(["dsh"]) == 0
    tarball = paths.install_dir() / "dsh" / f"{dsh.PACKAGE}-{bundle_version()}.tgz"
    assert calls(log) == ["--version", f"plugin --profile desktop add {tarball}", f"plugin --profile web add {tarball}"]
    files = setup.dsh_files(setup.REPO)
    for profile in ("desktop", "web"):
        installed = harness / "profiles" / profile / "node_modules" / dsh.PACKAGE
        assert dsh.package_files(installed) == {name: Path(source).read_bytes() for name, source in files.items()}
    assert not (harness / "profiles" / "headless" / "node_modules").exists()
    out = capsys.readouterr().out
    assert "dsh: installed synthesis-skills-dsh" in out and "verified" in out and dsh.NOT_PROTECTED in out


def test_the_adapters_row_is_kept_on_in_the_home_patch_and_recorded(harness, tmp_path, monkeypatch):
    fake_dsh(tmp_path, monkeypatch)
    own = "# the principal's own rows\n- id: skill-filesystem\n  config:\n    agentsHome: /elsewhere\n"
    (harness / "cordis.patch.yml").write_text(own, encoding="utf-8")
    assert setup.main(["dsh"]) == 0
    assert (harness / "cordis.patch.yml").read_text(encoding="utf-8") == own + dsh.BLOCK
    mine = record()
    assert mine["profiles"] == ["desktop", "web"] and mine["home"] == str(harness) and mine["sessions"] == str(harness / "sessions")
    assert mine["version"] == bundle_version()
    assert mine["digest"] == dsh.digest({name: Path(source).read_bytes() for name, source in setup.dsh_files(setup.REPO).items()})
    assert setup.main(["dsh"]) == 0  # again: nothing doubled
    assert (harness / "cordis.patch.yml").read_text(encoding="utf-8") == own + dsh.BLOCK


def test_an_empty_home_patch_takes_the_block_in_place_of_its_empty_list(harness, tmp_path, monkeypatch):
    fake_dsh(tmp_path, monkeypatch)
    (harness / "cordis.patch.yml").write_text("# none yet\n[]\n", encoding="utf-8")
    assert setup.main(["dsh"]) == 0
    assert (harness / "cordis.patch.yml").read_text(encoding="utf-8") == "# none yet\n" + dsh.BLOCK


def test_a_home_patch_it_cannot_add_to_safely_stops_before_anything_changes(harness, tmp_path, monkeypatch, capsys):
    log = fake_dsh(tmp_path, monkeypatch)
    (harness / "cordis.patch.yml").write_text("[{id: x, disabled: true}]\n", encoding="utf-8")
    assert setup.main(["dsh"]) == 1
    assert "cordis.patch.yml" in capsys.readouterr().out and calls(log) == ["--version"] and not record()


def test_a_profiles_own_patch_is_never_edited(harness, tmp_path, monkeypatch):
    fake_dsh(tmp_path, monkeypatch)
    before = {p: (harness / "profiles" / p / "cordis.patch.yml").read_text() for p in ("desktop", "web", "headless")}
    assert setup.main(["dsh"]) == 0 and setup.main(["dsh", "--remove"]) == 0
    assert before == {p: (harness / "profiles" / p / "cordis.patch.yml").read_text() for p in before}


def test_remove_reverses_both(harness, tmp_path, monkeypatch, capsys):
    log = fake_dsh(tmp_path, monkeypatch)
    own = "- id: skill-filesystem\n  config:\n    agentsHome: /elsewhere\n"
    (harness / "cordis.patch.yml").write_text(own, encoding="utf-8")
    assert setup.main(["dsh"]) == 0
    assert setup.main(["dsh", "--remove"]) == 0
    assert calls(log)[-2:] == [f"plugin --profile desktop remove {dsh.PACKAGE}", f"plugin --profile web remove {dsh.PACKAGE}"]
    assert (harness / "cordis.patch.yml").read_text(encoding="utf-8") == own
    assert not record() and not list((paths.install_dir() / "dsh").glob("*.tgz"))
    assert not (harness / "profiles" / "desktop" / "node_modules" / dsh.PACKAGE).exists()
    assert "dsh: removed" in capsys.readouterr().out
    assert setup.main(["dsh", "--remove"]) == 0  # nothing left to remove is no failure


def test_a_dry_run_says_would_install_and_changes_nothing(harness, tmp_path, monkeypatch, capsys):
    log = fake_dsh(tmp_path, monkeypatch)
    before = sorted(str(p) for p in Path(os.environ["HOME"]).rglob("*"))
    assert setup.main(["dsh", "--dry-run"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert any(line.startswith(f"dsh: would install {dsh.PACKAGE}") and "desktop" in line and "web" in line for line in out), out
    assert any("would keep its row on" in line for line in out) and out[-1] == "Dry run: nothing was changed."
    assert calls(log) == ["--version"] and sorted(str(p) for p in Path(os.environ["HOME"]).rglob("*")) == before


def test_a_dsh_outside_the_line_the_adapter_is_written_for_is_refused_before_anything_changes(harness, tmp_path, monkeypatch,
                                                                                               capsys):
    log = fake_dsh(tmp_path, monkeypatch, version="0.2.2-rc.1")
    assert setup.main(["dsh"]) == 1
    out = capsys.readouterr().out
    assert "0.2.2-rc.1" in out and dsh.ENGINES in out and calls(log) == ["--version"] and not record()


@pytest.mark.parametrize("arguments", [["dsh", "--dry-run"], ["dsh"]], ids=["preview", "install"])
def test_an_older_desktop_host_refuses_both_profiles_before_any_change(harness, tmp_path, monkeypatch, capsys,
                                                                      dsh_desktop_cli, arguments):
    log = fake_dsh(tmp_path, monkeypatch)
    dsh_desktop_cli.write_text("#!/bin/sh\necho 0.2.2-rc.1\n")
    dsh_desktop_cli.chmod(0o755)
    approvals = []
    monkeypatch.setattr(setup, "_dsh_approve", lambda *args: approvals.append(args))
    before = sorted(harness.rglob("*"))
    result = setup.main(arguments)
    report = capsys.readouterr().out
    assert result == 1, report
    assert "desktop app" in report and "0.2.2-rc.1" in report and dsh.ENGINES in report
    assert calls(log) == ["--version"] and approvals == []
    assert sorted(harness.rglob("*")) == before and not record()


def test_a_supported_desktop_and_web_install_through_the_selected_command(harness, tmp_path, monkeypatch, dsh_desktop_cli):
    log = fake_dsh(tmp_path, monkeypatch)
    dsh_desktop_cli.write_text('#!/bin/sh\n[ "$1" = --version ] || exit 2\necho 0.2.2-rc.6\n')
    dsh_desktop_cli.chmod(0o755)
    assert setup.main(["dsh"]) == 0
    assert record()["profiles"] == ["desktop", "web"]
    assert [line.split()[:4] for line in calls(log)] == [
        ["--version"], ["plugin", "--profile", "desktop", "add"], ["plugin", "--profile", "web", "add"],
    ]


def test_a_web_only_preview_checks_the_web_command(harness, tmp_path, monkeypatch, capsys, dsh_desktop_cli):
    (harness / "profiles" / "desktop").rename(harness / "unused-desktop-profile")
    log = fake_dsh(tmp_path, monkeypatch)
    assert setup.main(["dsh", "--dry-run"]) == 0
    assert "into the web profile" in capsys.readouterr().out and calls(log) == ["--version"]
    assert not record()


def test_with_no_desktop_or_web_profile_here_nothing_is_installed(tmp_path, monkeypatch, capsys):
    (Path(os.environ["HOME"]) / ".dsh" / "profiles" / "headless").mkdir(parents=True)
    monkeypatch.setattr(setup, "_dsh_approve", lambda subject, said, session: None)
    log = fake_dsh(tmp_path, monkeypatch)
    assert setup.main(["dsh"]) == 1
    assert "desktop" in capsys.readouterr().out and calls(log) == ["--version"]


def test_it_waits_for_the_principals_code_as_every_install_does(tmp_path, monkeypatch, capsys):
    home = Path(os.environ["HOME"]) / ".dsh"
    (home / "profiles" / "desktop").mkdir(parents=True)
    log = fake_dsh(tmp_path, monkeypatch)
    monkeypatch.setattr(setup.paths, "session_id", lambda payload=None: "session-1")
    assert setup.main(["dsh"]) == 1
    out = capsys.readouterr().out
    assert "approve followed by the code" in out and "DeepSeek Harness" in out
    assert calls(log) == ["--version"] and not record()


def test_a_failed_add_stops_and_records_nothing(harness, tmp_path, monkeypatch, capsys):
    fake_dsh(tmp_path, monkeypatch, fail=True)
    assert setup.main(["dsh"]) == 1
    assert "dsh plugin --profile desktop add" in capsys.readouterr().out and not record()
    assert dsh.BLOCK not in ((harness / "cordis.patch.yml").read_text() if (harness / "cordis.patch.yml").exists() else "")


def test_a_full_uninstall_waits_while_dshs_adapter_runs_the_runtime(harness, tmp_path, monkeypatch, capsys):
    fake_dsh(tmp_path, monkeypatch)
    assert setup.main(["dsh"]) == 0
    assert setup.main(["uninstall", "--clients", "claude"]) == 1
    out = capsys.readouterr().out
    assert "setup.py dsh --remove" in out and "nothing was removed" in out


def test_the_bundle_holds_the_adapter_the_skills_and_the_licenses_and_no_tests(tmp_path):
    files = setup.dsh_files(setup.REPO)
    assert {"package.json", "cordis.patch.yml", "index.js", "locale/en.json", "LICENSE-APACHE", "LICENSE-CC0"} <= set(files)
    assert "skills/synthesis-onboarding/SKILL.md" in files and "skills/synthesis-onboarding/scripts/setup.py" in files
    assert not [f for f in files if "/tests/" in f or f.startswith("tests/") or Path(f).name.startswith("test_")
                or "__pycache__" in f or f.endswith(".DS_Store")]
    first = setup.dsh_tarball(files, tmp_path / "one")
    again = setup.dsh_tarball(files, tmp_path / "two")
    assert first.read_bytes() == again.read_bytes()  # the same files give the same bytes
    with tarfile.open(first) as tar:
        members = {m.name: m for m in tar.getmembers()}
    assert set(members) == {f"package/{name}" for name in files}
    assert {(m.uid, m.gid, m.uname, m.gname) for m in members.values()} == {(0, 0, "", "")}
    script = members["package/skills/synthesis-onboarding/scripts/setup.py"]
    assert script.mode & 0o111 == (os.stat(files["skills/synthesis-onboarding/scripts/setup.py"]).st_mode & 0o111)
    assert members["package/package.json"].mode == 0o644
