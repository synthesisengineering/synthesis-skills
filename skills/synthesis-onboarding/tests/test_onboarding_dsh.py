"""setup.py dsh (C9, step 4): synthesis's adapter installed into DeepSeek Harness with dsh's own command, only when asked.

`setup.py dsh` finds dsh (on PATH, or the desktop app's own CLI), refuses a release outside the line the adapter is
written for, builds the adapter bundle (an npm tarball, made with tarfile so the same files give the same bytes),
installs it into the desktop and web profiles that are here with `dsh plugin --profile <p> add <tarball>`, reads the
installed bytes back, keeps the adapter's row on in $DSH_HOME/cordis.patch.yml (which outranks each profile's own patch)
and records what it did in the sealed install folder. It never edits a profile's own patch, and it waits for the
principal's code, as every `synthesis install` does. `setup.py dsh --remove` reverses both. One of its lines says what
synthesis claims in that dsh, the sentence the doctor's `dsh` line opens with (dsh.protection, from the doctor's own
`dsh plugin` and `dsh record` lines), so it is never `ok` where the doctor's would not be. The dsh here is a fake that
records its argv and does what pnpm would do to the profile.
"""

import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

import setup
from synthesis import dsh, install, paths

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
if profile == "desktop" and not {manages_desktop!r}:
    sys.exit('error: profile "desktop" is managed exclusively by the Electron application')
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


def fake_dsh(tmp_path, monkeypatch, version="0.3.0-rc.4", fail=False, manages_desktop=True):
    log, tool = tmp_path / "dsh.log", tmp_path / "bin" / "dsh"
    tool.parent.mkdir(parents=True, exist_ok=True)
    tool.write_text(FAKE.format(python=sys.executable, log=str(log), version=version, fail=fail,
                                manages_desktop=manages_desktop), encoding="utf-8")
    tool.chmod(0o755)
    monkeypatch.setenv("SYNTHESIS_DSH_BIN", str(tool))
    return log


def calls(log) -> list:
    return log.read_text().splitlines() if log.exists() else []


def bundle_version() -> str:
    return json.loads((setup.REPO / ".dsh-plugin" / "package.json").read_text(encoding="utf-8"))["version"]


def record() -> dict:
    return paths.read_json(paths.install_dir() / "registrations.json").get("dsh") or {}


def pinned(tmp_path, monkeypatch, reads=True) -> None:
    """The run's system, and a hook launcher here that pins an interpreter which does (or does not) import
    compression.zstd: what the doctor's `dsh record` line reads."""
    monkeypatch.setattr(dsh, "SYSTEM", "macOS")
    python = tmp_path / "pinned" / "python3"
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_text(f"#!/bin/sh\nexit {0 if reads else 1}\n", encoding="utf-8")
    python.chmod(0o755)
    launcher = paths.home() / "bin" / "synthesis-hook"
    launcher.parent.mkdir(parents=True, exist_ok=True)
    launcher.write_text(install.launcher_text(str(python), "hook.py"), encoding="utf-8")


READ = {"dsh plugin": "ok", "dsh record": "ok"}


def test_setup_finds_dsh_on_path_or_inside_the_desktop_app(tmp_path, monkeypatch):
    assert "/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh" in paths.INSTALLS["dsh"]
    log = fake_dsh(tmp_path, monkeypatch)
    found = setup.doctor.find_client("dsh")
    assert found == str(tmp_path / "bin" / "dsh") and setup.dsh_version(found) == "0.3.0-rc.4"
    assert calls(log) == ["--version"]


def test_desktop_profile_uses_its_bundled_command_when_npm_is_also_installed(harness, tmp_path, monkeypatch):
    npm_log = fake_dsh(tmp_path / "npm", monkeypatch, manages_desktop=False)
    npm = Path(os.environ["SYNTHESIS_DSH_BIN"])
    app_log = fake_dsh(tmp_path / "app", monkeypatch)
    app = Path(os.environ["SYNTHESIS_DSH_BIN"])
    monkeypatch.delenv("SYNTHESIS_DSH_BIN")
    monkeypatch.setenv("PATH", str(npm.parent) + os.pathsep + os.environ["PATH"])
    monkeypatch.setitem(paths.PROGRAM_PLACES, "dsh", (str(app),))
    monkeypatch.setitem(setup.doctor.KNOWN_LOCATIONS, "dsh", (str(app),))

    assert setup.main(["dsh"]) == 0
    assert record()["profiles"] == ["desktop", "web"]
    assert setup.main(["dsh", "--remove"]) == 0
    for profile in ("desktop", "web"):
        assert any(line.startswith(f"plugin --profile {profile} add ") for line in calls(app_log))
        assert f"plugin --profile {profile} remove {dsh.PACKAGE}" in calls(app_log)
    assert not calls(npm_log)

    assert setup.doctor.find_client("dsh", locations=[]) == str(npm)
    monkeypatch.setenv("SYNTHESIS_DSH_BIN", str(npm))
    assert setup.doctor.find_client("dsh") == str(npm)
    monkeypatch.delenv("SYNTHESIS_DSH_BIN")
    (harness / "profiles" / "desktop").rename(tmp_path / "unused-desktop")
    assert setup.doctor.find_client("dsh") == str(npm)


def test_it_installs_into_the_desktop_and_web_profiles_only_with_dshs_own_command(harness, tmp_path, monkeypatch, capsys):
    log = fake_dsh(tmp_path, monkeypatch)
    monkeypatch.setattr(dsh, "SYSTEM", "macOS")  # the run's system, wherever this runs
    assert setup.main(["dsh"]) == 0
    tarball = paths.install_dir() / "dsh" / f"{dsh.PACKAGE}-{bundle_version()}.tgz"
    assert calls(log) == ["--version", f"plugin --profile desktop add {tarball}", f"plugin --profile web add {tarball}"]
    files = setup.dsh_files(setup.REPO)
    for profile in ("desktop", "web"):
        installed = harness / "profiles" / profile / "node_modules" / dsh.PACKAGE
        assert dsh.package_files(installed) == {name: Path(source).read_bytes() for name, source in files.items()}
    assert not (harness / "profiles" / "headless" / "node_modules").exists()
    out = capsys.readouterr().out
    assert "dsh: installed synthesis-skills-dsh" in out and "verified" in out
    # no hook launcher pins an interpreter here, so the doctor's `dsh record` line is unknown and nothing is claimed
    assert dsh.protection("0.3.0-rc.4", ["desktop", "web"], {"dsh plugin": "ok", "dsh record": "unknown"}) == (
        "warn", next(line[5:] for line in out.splitlines() if line.startswith("dsh: synthesis claims ")))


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


def claim_line(lines) -> str:
    """The line of setup's that says what synthesis claims in this dsh, without its `dsh: `."""
    found = [line[len("dsh: "):] for line in lines if line.startswith("dsh: synthesis claims ")]
    assert len(found) == 1, lines
    return found[0]


@pytest.mark.parametrize("version, profiles, status", [
    ("0.3.0-rc.4", ("desktop", "web"), "ok"),    # in force: the release the run passed on, the adapter in the desktop app
    ("0.3.0", ("desktop", "web"), "warn"),       # another release inside the line: it installs, and the run was not made on it
    ("0.3.0-rc.4", ("web",), "warn"),            # only the web profile here: the run did not cover it
])
def test_each_install_line_says_what_the_doctor_says_of_what_is_installed(harness, tmp_path, monkeypatch, capsys, version,
                                                                          profiles, status):
    """setup's install, its verified repeat and its dry run each print dsh.protection's sentence for the version dsh says,
    the profiles the adapter is installed in and the doctor's own `dsh plugin` and `dsh record` lines, the sentence the
    doctor's `dsh` line opens with."""
    for gone in {"desktop", "web"} - set(profiles):
        shutil.rmtree(harness / "profiles" / gone)
    fake_dsh(tmp_path, monkeypatch, version=version)
    pinned(tmp_path, monkeypatch)
    said = dsh.protection(version, list(profiles), READ)
    assert said[0] == status and (dsh.RUN["release"] in said[1]) and (version in said[1])
    assert setup.main(["dsh"]) == 0 and record()["profiles"] == list(profiles)
    assert claim_line(capsys.readouterr().out.splitlines()) == said[1]
    for preview in (False, True):  # the verified repeat, then its dry run, both read only
        assert claim_line(setup.install_dsh(setup.REPO, dry_run=preview)) == said[1]
    doctor = {c.name: c for c in setup.doctor.dsh_checks(paths.home())}["dsh"]
    assert (doctor.status, doctor.detail.startswith(said[1] + "; ")) == (status, True)


def test_a_dry_run_before_any_install_says_no_adapter_is_installed(harness, tmp_path, monkeypatch):
    fake_dsh(tmp_path, monkeypatch)
    pinned(tmp_path, monkeypatch)
    said = dsh.protection("0.3.0-rc.4", [], {"dsh record": "ok"})
    assert said[0] == "warn" and "its adapter is not installed" in said[1]
    assert claim_line(setup.install_dsh(setup.REPO, dry_run=True)) == said[1] and not record()


def test_where_the_pinned_interpreter_cannot_read_dshs_log_the_install_claims_nothing(harness, tmp_path, monkeypatch, capsys):
    """The run's release, the adapter in the desktop profile and setup's own check of the installed files: still no
    claim, since the doctor's `dsh record` line warns, and the line says so as the doctor's does."""
    fake_dsh(tmp_path, monkeypatch)
    pinned(tmp_path, monkeypatch, reads=False)
    said = dsh.protection("0.3.0-rc.4", ["desktop", "web"], {**READ, "dsh record": "warn"})
    assert said[0] == "warn" and "its dsh record line is warn" in said[1]
    assert setup.main(["dsh"]) == 0 and claim_line(capsys.readouterr().out.splitlines()) == said[1]
    assert claim_line(setup.install_dsh(setup.REPO)) == said[1]
    doctor = {c.name: c for c in setup.doctor.dsh_checks(paths.home())}["dsh"]
    assert (doctor.status, doctor.detail.startswith(said[1] + "; ")) == ("warn", True)


def test_an_adapter_of_another_release_than_setups_own_claims_nothing(harness, two_releases, tmp_path, monkeypatch):
    """Installed from a source of another release, the bytes are verified and the doctor's `dsh plugin` line warns that
    the runtime is another release: the line claims nothing, and names it."""
    fake_dsh(tmp_path, monkeypatch)
    pinned(tmp_path, monkeypatch)
    source, _ = two_releases
    said = dsh.protection("0.3.0-rc.4", ["desktop", "web"], {**READ, "dsh plugin": "warn"})
    assert said[0] == "warn" and "its dsh plugin line is warn" in said[1]
    assert claim_line(setup.install_dsh(source)) == said[1]
    assert claim_line(setup.install_dsh(source)) == said[1]  # the verified repeat
    assert {c.name: c for c in setup.doctor.dsh_checks(paths.home())}["dsh plugin"].status == "warn"


def test_a_dsh_that_says_no_version_is_refused_before_anything_changes(harness, tmp_path, monkeypatch, capsys):
    log = fake_dsh(tmp_path, monkeypatch, version="not-a-version")
    assert setup.main(["dsh"]) == 1
    out = capsys.readouterr().out
    assert "(none read)" in out and dsh.ENGINES in out and calls(log) == ["--version"] and not record()
    assert "synthesis claims protection" not in out


def test_a_dsh_outside_the_line_the_adapter_is_written_for_is_refused_before_anything_changes(harness, tmp_path, monkeypatch,
                                                                                               capsys):
    log = fake_dsh(tmp_path, monkeypatch, version="0.3.0-rc.3")
    assert setup.main(["dsh"]) == 1
    out = capsys.readouterr().out
    assert "0.3.0-rc.3" in out and dsh.ENGINES in out and calls(log) == ["--version"] and not record()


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
    assert {"package.json", "cordis.patch.yml", "index.js", "client.js", "locale/en.json",
            "LICENSE-APACHE", "LICENSE-CC0"} <= set(files)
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


@pytest.fixture
def two_releases(tmp_path):
    sources = []
    for version in ("1.0.0", "1.1.0"):
        root = tmp_path / version
        (root / ".dsh-plugin").mkdir(parents=True)
        (root / "skills").mkdir()
        (root / ".dsh-plugin" / "package.json").write_text(json.dumps({"name": dsh.PACKAGE, "version": version}))
        (root / ".dsh-plugin" / "index.js").write_text("// " + version)
        for name in ("LICENSE-APACHE", "LICENSE-CC0"):
            (root / name).write_text(name)
        sources.append(root)
    return sources


def test_repeat_of_verified_dsh_install_is_read_only(harness, two_releases, tmp_path, monkeypatch):
    log = fake_dsh(tmp_path, monkeypatch)
    source, _ = two_releases
    setup.install_dsh(source)
    patch, receipt = harness / "cordis.patch.yml", paths.install_dir() / "registrations.json"
    installed_files = [patch, receipt, Path(record()["tarball"])]
    installed_files += [harness / "profiles" / p / "package.json" for p in dsh.PROFILES]
    before = [(f.read_bytes(), f.stat().st_mtime_ns) for f in installed_files]
    before_calls = calls(log)
    monkeypatch.setattr(setup, "_dsh_approve", lambda *args: pytest.fail("a read-only result requested installation authority"))
    for preview in (True, False):
        lines = setup.install_dsh(source, dry_run=preview)
        assert any("already" in line and "desktop" in line and "web" in line for line in lines)
    assert calls(log)[len(before_calls):] == ["--version", "--version"]
    assert before == [(f.read_bytes(), f.stat().st_mtime_ns) for f in installed_files]


def test_failed_second_profile_upgrade_keeps_first_available_and_retry_finishes(harness, two_releases, tmp_path, monkeypatch):
    log = fake_dsh(tmp_path, monkeypatch)
    old, new = two_releases
    setup.install_dsh(old)
    original = record()
    assert original["patch_made"]
    patch = harness / "cordis.patch.yml"
    before_patch = patch.read_bytes()
    original_run = setup.run
    attempted = []

    def fail_web(args, *positional, **kwargs):
        if args[1:3] == ["plugin", "--profile"]:
            attempted.append(args[3:5])
        if args[1:5] == ["plugin", "--profile", "web", "add"]:
            return subprocess.CompletedProcess(args, 1, "", "synthetic interruption")
        return original_run(args, *positional, **kwargs)

    monkeypatch.setattr(setup, "run", fail_web)
    with pytest.raises(setup.SetupError, match="web") as failure:
        setup.install_dsh(new)
    packages = {p: harness / "profiles" / p / "node_modules" / dsh.PACKAGE for p in dsh.PROFILES}
    assert dsh.package_files(packages["desktop"])["index.js"] == b"// 1.1.0"
    assert dsh.package_files(packages["web"])["index.js"] == b"// 1.0.0"
    assert "desktop" in str(failure.value) and "partial" in str(failure.value).lower()
    assert record() == original and before_patch == patch.read_bytes()
    assert attempted == [["desktop", "add"], ["web", "add"]]
    monkeypatch.setattr(setup, "run", original_run)
    previous_calls = calls(log)
    assert setup.install_dsh(new)
    commands = [c for c in calls(log)[len(previous_calls):] if c.startswith("plugin ")]
    assert len(commands) == 1 and commands[0].startswith("plugin --profile web add ")
    assert all(dsh.package_files(folder)["index.js"] == b"// 1.1.0" for folder in packages.values())
    assert record()["version"] == "1.1.0" and record()["patch_made"]
    assert setup.remove_dsh() and not patch.exists()


@pytest.mark.parametrize("change", ["extra bytes", "missing registration", "unlisted", "wrong dependency",
                                    "altered archive", "missing enablement", "extra profile"])
def test_a_partial_or_changed_dsh_install_still_requires_authority(harness, two_releases, tmp_path, monkeypatch, change):
    fake_dsh(tmp_path, monkeypatch)
    source, _ = two_releases
    setup.install_dsh(source)
    web = harness / "profiles" / "web"
    if change == "extra bytes":
        (web / "node_modules" / dsh.PACKAGE / "extra").write_text("local difference")
    elif change == "missing registration":
        (paths.install_dir() / "registrations.json").unlink()
    elif change in ("unlisted", "wrong dependency"):
        manifest = json.loads((web / "package.json").read_text())
        if change == "unlisted":
            manifest["dsh"]["profile"]["bundles"].remove(dsh.PACKAGE)
        else:
            manifest["dependencies"][dsh.PACKAGE] = "file:some-other-release.tgz"
        (web / "package.json").write_text(json.dumps(manifest))
    elif change == "altered archive":
        archive = Path(record()["tarball"])
        data = archive.read_bytes()
        archive.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    elif change == "missing enablement":
        (harness / "cordis.patch.yml").write_text("[]\n")
    else:
        entry = record()
        entry["profiles"] = ["desktop"]
        paths.write_json(paths.install_dir() / "registrations.json", {"dsh": entry})

    def hold(*args):
        raise setup.SetupError("ordinary installation approval required")

    monkeypatch.setattr(setup, "_dsh_approve", hold)
    with pytest.raises(setup.SetupError, match="ordinary installation approval required"):
        setup.install_dsh(source)


@pytest.mark.parametrize("cleanup_fails", [False, True])
def test_first_install_rereads_after_package_manager_reports_failure(harness, two_releases, tmp_path, monkeypatch, cleanup_fails):
    fake_dsh(tmp_path, monkeypatch)
    monkeypatch.setattr(setup, "REPO", two_releases[0])
    native_run = setup.run
    root = harness / "profiles"
    for profile in ("desktop", "web", "headless"):
        (root / profile / "package.json").write_text(json.dumps({"description": profile}))

    def interrupted(args, **kwargs):
        if cleanup_fails and args[1:5] == ["plugin", "--profile", "web", "remove"]:
            return subprocess.CompletedProcess(args, 1, "", "cleanup interrupted")
        result = native_run(args, **kwargs)
        if args[1:5] == ["plugin", "--profile", "web", "add"]:
            return subprocess.CompletedProcess(args, 1, "", "interrupted after writing")
        return result

    monkeypatch.setattr(setup, "run", interrupted)
    with pytest.raises(setup.SetupError) as failure:
        setup.install_dsh(two_releases[0])
    assert ("partial installation" if cleanup_fails else "no profile contains the adapter") in str(failure.value)
    assert not record() and not (harness / "cordis.patch.yml").exists()
    for profile in ("desktop", "web", "headless"):
        manifest = json.loads((root / profile / "package.json").read_bytes())
        assert manifest["description"] == profile
        assert (root / profile / "node_modules" / dsh.PACKAGE).exists() == (cleanup_fails and profile == "web")
    assert json.loads((root / "headless" / "package.json").read_bytes()) == {"description": "headless"}
    monkeypatch.setattr(setup, "run", native_run)
    assert setup.main(["dsh"]) == 0 and record()["profiles"] == ["desktop", "web"]


def test_upgrade_can_finish_after_both_native_writes_without_erasing_a_concurrent_edit(harness, two_releases,
                                                                                       tmp_path, monkeypatch):
    log = fake_dsh(tmp_path, monkeypatch)
    old, new = two_releases
    patch = harness / "cordis.patch.yml"
    own = b"# own settings\r\n- id: own-plugin\r\n"
    patch.write_bytes(own)
    setup.install_dsh(old)
    native_run = setup.run
    previous = record()
    changed = patch.read_bytes() + b"# edited during the update\r\n"

    def edit_after_add(args, **kwargs):
        result = native_run(args, **kwargs)
        if args[1:5] == ["plugin", "--profile", "web", "add"]:
            patch.write_bytes(changed)
        return result

    monkeypatch.setattr(setup, "run", edit_after_add)
    with pytest.raises(setup.SetupError, match="home patch changed"):
        setup.install_dsh(new)
    assert record() == previous and patch.read_bytes() == changed and changed.startswith(own)
    monkeypatch.setattr(setup, "run", native_run)
    before = calls(log)
    assert setup.install_dsh(new) and record()["version"] == "1.1.0"
    assert calls(log)[len(before):] == ["--version"] and patch.read_bytes() == changed
    assert setup.remove_dsh() and patch.read_bytes() == own + b"# edited during the update\r\n"


@pytest.mark.parametrize("metadata", [{"name": "another-package", "version": "1.0.0"}, {"name": dsh.PACKAGE, "version": ""}])
def test_invalid_adapter_identity_stops_before_planning_or_install(harness, two_releases, tmp_path, monkeypatch, metadata):
    log = fake_dsh(tmp_path, monkeypatch)
    source = two_releases[0]
    (source / ".dsh-plugin" / "package.json").write_text(json.dumps(metadata))
    with pytest.raises(setup.SetupError, match="expected adapter name and a release version"):
        setup.install_dsh(source, dry_run=True)
    assert calls(log) == ["--version"] and not record()
