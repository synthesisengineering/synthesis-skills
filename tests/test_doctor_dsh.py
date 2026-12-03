"""C9: what `synthesis doctor` says of DeepSeek Harness. Until the live run passes, synthesis claims no protection in dsh,
and the doctor says so on every run that finds dsh here, whatever else it finds. It reads dsh's files, never its
`--dump-config`, which refuses the desktop profile and initializes a profile's missing files.

The lines: `dsh` (no protection claimed, and what is installed), `dsh version` (inside the line the adapter is written
for), `dsh plugin` (in each profile setup installed into: the bundle listed, its bytes those setup recorded, the home
patch keeping its row on), `dsh sandbox` (a patch that runs sessions at full access), `dsh session-log upload`
(reported), `dsh skill roots` (skills dsh loads from ~/.agents/skills with no guard) and `dsh record` (whether the
interpreter the hook launcher pins reads dsh's compressed logs).
"""

import json
from pathlib import Path

import pytest

from synthesis import __version__, doctor, dsh, install, paths


@pytest.fixture
def mac(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".dsh" / "profiles" / "desktop").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DSH_HOME", str(home / ".dsh"))
    return home


def fake_dsh(tmp_path, version="0.2.2-rc.5") -> str:
    tool = tmp_path / "bin" / "dsh"
    tool.parent.mkdir(parents=True, exist_ok=True)
    tool.write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
    tool.chmod(0o755)
    return str(tool)


def lines(checks) -> dict:
    return {c.name: c for c in checks}


def installed(mac: Path, profile="desktop", files=None) -> Path:
    """The adapter as setup leaves it in one profile: the bundle listed, its files, setup's record and the home patch."""
    folder = mac / ".dsh" / "profiles" / profile
    package = folder / "node_modules" / dsh.PACKAGE
    package.mkdir(parents=True)
    for name, data in (files or {"package.json": json.dumps({"name": dsh.PACKAGE, "version": __version__}),
                                 "index.js": "export const name = 'synthesis-skills-dsh'\n", "cordis.patch.yml": "- insert: []\n"}).items():
        (package / name).write_text(data, encoding="utf-8")
    (folder / "package.json").write_text(json.dumps({"dependencies": {dsh.PACKAGE: "file:/x.tgz"},
                                                     "dsh": {"profile": {"bundles": ["@deepseek-ai/dsh-base", dsh.PACKAGE]}}}))
    (mac / ".dsh" / "cordis.patch.yml").write_text(dsh.BLOCK, encoding="utf-8")
    record = paths.read_json(paths.install_dir() / "registrations.json")
    mine = record.get("dsh") or {"home": str(mac / ".dsh"), "sessions": str(mac / ".dsh" / "sessions"), "profiles": [],
                                 "version": __version__}
    mine["profiles"] = sorted(set(mine["profiles"]) | {profile})
    mine["digest"] = dsh.digest(dsh.package_files(package))
    paths.write_json(paths.install_dir() / "registrations.json", {**record, "dsh": mine})
    return package


def test_with_no_dsh_on_this_mac_the_doctor_says_nothing_of_it(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "home" / ".dsh"))
    assert doctor.dsh_checks(paths.home(), find=lambda: None) == []


def test_dsh_found_with_nothing_installed_claims_no_protection_and_names_the_skills_it_loads_unguarded(mac, tmp_path):
    for name in ("one-skill", "two-skill"):
        (mac / ".agents" / "skills" / name).mkdir(parents=True)
        (mac / ".agents" / "skills" / name / "SKILL.md").write_text("---\nname: x\n---\n")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(dsh.NOT_PROTECTED)
    assert "not installed" in found["dsh"].detail and "0.2.2-rc.5" in found["dsh"].detail
    assert found["dsh version"].status == "ok"
    assert found["dsh skill roots"].status == "warn" and "2 skills" in found["dsh skill roots"].detail
    assert "dsh plugin" not in found


def test_an_installed_adapter_is_checked_byte_for_byte_and_protection_is_still_not_claimed(mac, tmp_path):
    package = installed(mac)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(dsh.NOT_PROTECTED)
    assert found["dsh plugin"].status == "ok" and "desktop" in found["dsh plugin"].detail
    assert found["dsh skill roots"].status != "warn"  # the adapter is in place; ~/.agents/skills holds none here anyway
    (package / "index.js").write_text("export function apply() {}\n", encoding="utf-8")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh plugin"].status == "fail" and "differ" in found["dsh plugin"].detail


def test_a_profile_that_lost_the_bundle_or_a_home_patch_that_lost_the_row_fails(mac, tmp_path):
    installed(mac)
    (mac / ".dsh" / "cordis.patch.yml").write_text("[]\n", encoding="utf-8")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh plugin"].status == "fail" and "cordis.patch.yml" in found["dsh plugin"].detail
    installed_web = mac / ".dsh" / "profiles" / "web"
    installed_web.mkdir(parents=True)
    record = paths.read_json(paths.install_dir() / "registrations.json")
    record["dsh"]["profiles"] = ["desktop", "web"]
    paths.write_json(paths.install_dir() / "registrations.json", record)
    (mac / ".dsh" / "cordis.patch.yml").write_text(dsh.BLOCK, encoding="utf-8")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh plugin"].status == "fail" and "web" in found["dsh plugin"].detail


@pytest.mark.parametrize("version", ["0.2.2-rc.1", "0.2.3-alpha.3"])
def test_a_dsh_outside_the_line_the_adapter_is_written_for_is_named(mac, tmp_path, version):
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, version)))
    assert found["dsh version"].status == "warn" and version in found["dsh version"].detail and dsh.ENGINES in found["dsh version"].detail


@pytest.mark.parametrize(("reported", "code", "grade"), [
    ("0.2.2-rc.1", 0, "warn"), ("0.2.2-rc.6", 0, "ok"),
    ("0.2.2-rc.6", 1, "unknown"), ("unreadable", 0, "unknown"), (None, None, "unknown"),
])
def test_doctor_checks_the_desktop_host_independently(mac, tmp_path, dsh_desktop_cli, reported, code, grade):
    if reported is not None:
        dsh_desktop_cli.write_text(f"#!/bin/sh\necho {reported}\nexit {code}\n")
        dsh_desktop_cli.chmod(0o755)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    version = found["dsh version"]
    assert version.status == grade, version.detail
    assert "0.2.2-rc.5" in version.detail and "desktop app" in version.detail
    assert (reported if grade != "unknown" else "no version") in version.detail
    assert found["dsh"].detail.startswith(dsh.NOT_PROTECTED)


def test_doctor_reads_a_shared_desktop_host_executable_once(mac, tmp_path, dsh_desktop_cli, monkeypatch):
    command = fake_dsh(tmp_path)
    dsh_desktop_cli.symlink_to(command)
    calls, version_of = [], dsh.version_of

    def observed(path):
        calls.append(path)
        return version_of(path)

    monkeypatch.setattr(dsh, "version_of", observed)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: command))
    assert calls == [command] and found["dsh version"].status == "ok"
    assert "desktop app" in found["dsh version"].detail


def test_a_patch_that_runs_sessions_at_full_access_is_a_warning(mac, tmp_path):
    (mac / ".dsh" / "cordis.patch.yml").write_text(
        "- id: sandbox-policy\n  config:\n    mode: danger-full-access\n", encoding="utf-8")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh sandbox"].status == "warn" and "danger-full-access" in found["dsh sandbox"].detail
    (mac / ".dsh" / "cordis.patch.yml").write_text("[]\n", encoding="utf-8")
    assert lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))["dsh sandbox"].status == "ok"


def test_the_upload_of_session_logs_to_deepseek_is_reported(mac, tmp_path):
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh session-log upload"].status == "info" and "on" in found["dsh session-log upload"].detail
    (mac / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml").write_text(
        "- id: session-log-deepseek\n  config:\n    enabled: false\n", encoding="utf-8")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert "off" in found["dsh session-log upload"].detail


@pytest.mark.parametrize("reads", [True, False])
def test_the_record_line_says_whether_the_pinned_interpreter_reads_dshs_compressed_logs(mac, tmp_path, reads):
    python = tmp_path / "python3"
    python.write_text(f"#!/bin/sh\nexit {0 if reads else 1}\n", encoding="utf-8")
    python.chmod(0o755)
    launcher = paths.home() / "bin" / "synthesis-hook"
    launcher.parent.mkdir(parents=True, exist_ok=True)
    launcher.write_text(install.launcher_text(str(python), "hook.py"), encoding="utf-8")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))["dsh record"]
    assert (found.status, "compression.zstd" in found.detail) == (("ok", True) if reads else ("warn", True))


def test_the_record_line_cannot_tell_where_no_hook_launcher_pins_an_interpreter(mac, tmp_path):
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))["dsh record"]
    assert found.status == "unknown" and "no hook launcher" in found.detail


def test_a_dsh_home_with_no_dsh_command_still_claims_nothing(mac):
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: None))
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(dsh.NOT_PROTECTED)
    assert "no dsh command" in found["dsh"].detail and found["dsh version"].status == "unknown"
