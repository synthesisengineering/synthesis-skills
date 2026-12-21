"""C9: what `synthesis doctor` says of DeepSeek Harness. synthesis claims protection in dsh only as far as the adapter's
live run passed (dsh.RUN: the release, the date, the desktop app), and the doctor says on every run that finds dsh here
whether that claim is in force. It reads dsh's files, never its `--dump-config`, which refuses the desktop profile and
initializes a profile's missing files.

The lines: `dsh` (`ok` only on the release the run passed on with the adapter in the desktop profile, else a warning that
says why: no adapter, no version read, another release, only a profile the run did not cover; and what is installed),
`dsh version` (inside the line the adapter is written for), `dsh plugin` (in each profile setup installed into: the
bundle listed, its bytes those setup recorded, the home patch keeping its row on), `dsh sandbox` (a patch that runs
sessions at full access), `dsh session-log upload` (reported), `dsh skill roots` (skills dsh loads from ~/.agents/skills
with no guard) and `dsh record` (whether the interpreter the hook launcher pins reads dsh's compressed logs).
"""

import json
from pathlib import Path

import pytest

from synthesis import __version__, doctor, dsh, install, paths

ROOT = Path(__file__).resolve().parents[1]
NONE = "synthesis claims no protection in this DeepSeek Harness, since "
IN_FORCE = "synthesis claims protection in this DeepSeek Harness only in the desktop app"


@pytest.fixture
def mac(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".dsh" / "profiles" / "desktop").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DSH_HOME", str(home / ".dsh"))
    return home


def fake_dsh(tmp_path, version="0.3.0-rc.4") -> str:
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


RAN = (f"the adapter's live run passed on dsh {dsh.RUN['release']} on {dsh.RUN['date']}, in the desktop app on macOS "
       f"with the adapter of synthesis {dsh.RUN['synthesis']} (docs/runtime-integration.md, What synthesis claims in "
       "DeepSeek Harness)")


@pytest.mark.parametrize("version, profiles, status, why", [
    (dsh.RUN["release"], ["desktop"], "ok", ""),
    (dsh.RUN["release"], ["desktop", "web"], "ok", ""),
    ("0.3.0", ["desktop", "web"], "warn", "this is dsh 0.3.0, and the run has not been made on that release"),
    ("0.3.1", ["desktop"], "warn", "this is dsh 0.3.1, and the run has not been made on that release"),
    ("", ["desktop"], "warn", "no version was read from dsh"),
    (dsh.RUN["release"], [], "warn", "its adapter is not installed (setup.py dsh installs it, on the principal's code)"),
    ("", [], "warn", "its adapter is not installed (setup.py dsh installs it, on the principal's code)"),
    (dsh.RUN["release"], ["web"], "warn", "its adapter is installed only in the web profile, which the run did not cover"),
])
def test_protection_is_in_force_only_on_the_release_the_run_passed_on_with_the_adapter_in_the_desktop_app(
        version, profiles, status, why):
    """The one sentence the doctor and setup say: in force (the exact release, the adapter in the desktop profile), or why
    not, in that order (no adapter, no version, another release, only a profile the run did not cover). Either way it
    names the run it rests on and where the contract states the claim's limits."""
    said = dsh.protection(version, profiles)
    assert said[0] == status
    assert said[1] == (f"{NONE}{why}; {RAN}" if why else
                       f"{IN_FORCE}, in sessions at dsh's workspace-write default; {RAN}")


def test_the_contract_and_the_audit_name_the_run_the_doctor_says_its_claim_rests_on():
    """dsh.RUN is the one place the run's release and date are held: the runtime contract's statement of the claim and the
    audit's record of the run name the same, and a correction there names each text that must follow it."""
    contract = (ROOT / "docs" / "runtime-integration.md").read_text(encoding="utf-8")
    statement = contract[contract.index("### What synthesis claims in DeepSeek Harness, and what it does not"):
                         contract.index("### The adapter")]
    audit = (ROOT / "skills" / "synthesis-agent-conformance" / "references" / "audit.md").read_text(encoding="utf-8")
    record = audit[audit.index("## DeepSeek Harness: the live run"):audit.index("## Continuity")]
    for text in (" ".join(statement.split()), " ".join(record.split())):
        assert f"passed on dsh {dsh.RUN['release']} on {dsh.RUN['date']}, in the desktop app on macOS" in text
        assert f"with the adapter of synthesis {dsh.RUN['synthesis']}" in text
    assert "(#what-synthesis-claims-in-deepseek-harness-and-what-it-does-not)" in contract


def test_dsh_found_with_nothing_installed_claims_no_protection_and_names_the_skills_it_loads_unguarded(mac, tmp_path):
    for name in ("one-skill", "two-skill"):
        (mac / ".agents" / "skills" / name).mkdir(parents=True)
        (mac / ".agents" / "skills" / name / "SKILL.md").write_text("---\nname: x\n---\n")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(NONE + "its adapter is not installed")
    assert "not installed" in found["dsh"].detail and "0.3.0-rc.4" in found["dsh"].detail
    assert found["dsh"].detail == f"{dsh.protection('0.3.0-rc.4', [])[1]}; dsh 0.3.0-rc.4 at {doctor._short(fake_dsh(tmp_path))}"
    assert found["dsh version"].status == "ok"
    assert found["dsh skill roots"].status == "warn" and "2 skills" in found["dsh skill roots"].detail
    assert "dsh plugin" not in found


def test_an_installed_adapter_on_the_release_the_run_passed_on_is_in_force_and_checked_byte_for_byte(mac, tmp_path):
    package = installed(mac)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, dsh.RUN["release"])))
    assert found["dsh"].status == "ok" and found["dsh"].detail.startswith(IN_FORCE)
    assert found["dsh"].detail.endswith(f"{RAN}; dsh {dsh.RUN['release']} at {doctor._short(fake_dsh(tmp_path))}; the adapter "
                                        "is installed in its desktop profile")
    assert found["dsh plugin"].status == "ok" and "desktop" in found["dsh plugin"].detail
    assert found["dsh skill roots"].status != "warn"  # the adapter is in place; ~/.agents/skills holds none here anyway
    (package / "index.js").write_text("export function apply() {}\n", encoding="utf-8")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh plugin"].status == "fail" and "differ" in found["dsh plugin"].detail


def test_another_release_inside_the_line_loads_the_adapter_and_the_doctor_warns_that_the_run_was_not_made_on_it(mac, tmp_path):
    installed(mac)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, "0.3.0")))
    assert dsh.inside("0.3.0") and found["dsh version"].status == "ok" and found["dsh plugin"].status == "ok"
    assert found["dsh"].status == "warn"
    assert found["dsh"].detail.startswith(NONE + "this is dsh 0.3.0, and the run has not been made on that release")
    assert "; dsh 0.3.0 at " in found["dsh"].detail


def test_an_adapter_with_no_version_read_from_dsh_is_not_in_force(mac, tmp_path):
    installed(mac)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, "not-a-version")))
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(NONE + "no version was read from dsh")
    assert "dsh (it says no version) at " in found["dsh"].detail and found["dsh version"].status == "unknown"
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: None))
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(NONE + "no version was read from dsh")
    assert "no dsh command" in found["dsh"].detail and found["dsh plugin"].status == "ok"


def test_an_adapter_only_in_the_web_profile_is_not_in_force(mac, tmp_path):
    installed(mac, "web")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, dsh.RUN["release"])))
    assert found["dsh"].status == "warn"
    assert found["dsh"].detail.startswith(NONE + "its adapter is installed only in the web profile, which the run did not cover")
    assert found["dsh"].detail.endswith("; the adapter is installed in its web profile") and found["dsh plugin"].status == "ok"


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


def test_each_profile_reports_its_own_adapter_version_even_after_a_partial_update(mac):
    old = {"package.json": json.dumps({"name": dsh.PACKAGE, "version": "5.0.0"}), "index.js": "// fixture"}
    installed(mac, "desktop", old)
    web = installed(mac, "web", old)
    record = paths.read_json(paths.install_dir() / "registrations.json")
    record["dsh"]["version"] = "5.0.0"
    paths.write_json(paths.install_dir() / "registrations.json", record)
    before = lines(doctor.dsh_checks(paths.home(), find=lambda: None))["dsh plugin"]
    assert before.status == "warn" and "desktop 5.0.0, web 5.0.0" in before.detail
    (web / "package.json").write_text(json.dumps({"name": dsh.PACKAGE, "version": __version__}))
    changed = lines(doctor.dsh_checks(paths.home(), find=lambda: None))["dsh plugin"]
    assert changed.status == "fail" and f"desktop 5.0.0, web {__version__}" in changed.detail
    assert "web profile differ" in changed.detail


@pytest.mark.parametrize("manifest", ["[]", "{{", '{"version": null}'])
def test_a_recorded_digest_with_no_readable_package_version_cannot_verify_a_profile(mac, manifest):
    installed(mac, files={"package.json": manifest})
    result = lines(doctor.dsh_checks(paths.home(), find=lambda: None))["dsh plugin"]
    assert result.status == "fail" and "desktop unknown" in result.detail


@pytest.mark.parametrize("version", ["0.3.0-rc.3", "0.3.1-alpha.1", "0.2.2-rc.5"])
def test_a_dsh_outside_the_line_the_adapter_is_written_for_is_named(mac, tmp_path, version):
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, version)))
    assert found["dsh version"].status == "warn" and version in found["dsh version"].detail and dsh.ENGINES in found["dsh version"].detail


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
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(NONE + "its adapter is not installed")
    assert "no dsh command" in found["dsh"].detail and found["dsh version"].status == "unknown"
