"""C9: what `synthesis doctor` says of DeepSeek Harness. synthesis claims protection in dsh only as far as the adapter's
live run passed (dsh.RUN: the release, the date, the desktop app, the system and the adapter's running code), and the
doctor says on every run that finds dsh here whether that claim is in force. It reads dsh's files, never its
`--dump-config`, which refuses the desktop profile and initializes a profile's missing files.

The lines: `dsh` (`ok` only where the run's step 1 holds, on the release the run passed on and the run's system, with the
adapter in the desktop profile, else a warning that says why: no adapter, no version read, another release, another
system, only a profile the run did not cover, a `dsh plugin` or `dsh record` line that is not ok; and what is installed),
`dsh version` (inside the line the adapter is written for), `dsh plugin` (in each profile setup installed into: the
bundle listed, its bytes those setup recorded, the home patch keeping its row on), `dsh sandbox` (a patch that runs
sessions at full access), `dsh session-log upload` (reported), `dsh skill roots` (skills dsh loads from ~/.agents/skills
with no guard) and `dsh record` (whether the interpreter the hook launcher pins reads dsh's compressed logs).
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

from synthesis import __version__, doctor, dsh, install, paths

ROOT = Path(__file__).resolve().parents[1]
NONE = "synthesis claims no protection in this DeepSeek Harness, since "
IN_FORCE = "synthesis claims protection in this DeepSeek Harness only for a session of the desktop app"
WHERE = ("at dsh's workspace-write default whose working folder and writable roots neither hold nor lie in synthesis's or "
         "dsh's own folders, within the other limits the contract names")
READ = {"dsh plugin": "ok", "dsh record": "ok"}  # the doctor's two lines protection is given, as the live run's step 1 had them


@pytest.fixture
def mac(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".dsh" / "profiles" / "desktop").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DSH_HOME", str(home / ".dsh"))
    monkeypatch.setattr(dsh, "SYSTEM", "macOS")  # the run's system, wherever these tests run
    return home


def fake_dsh(tmp_path, version="0.3.0-rc.4") -> str:
    tool = tmp_path / "bin" / "dsh"
    tool.parent.mkdir(parents=True, exist_ok=True)
    tool.write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
    tool.chmod(0o755)
    return str(tool)


def lines(checks) -> dict:
    return {c.name: c for c in checks}


def pinned(tmp_path, reads=True) -> None:
    """A hook launcher here that pins an interpreter which does (or does not) import compression.zstd."""
    python = tmp_path / "python3"
    python.write_text(f"#!/bin/sh\nexit {0 if reads else 1}\n", encoding="utf-8")
    python.chmod(0o755)
    launcher = paths.home() / "bin" / "synthesis-hook"
    launcher.parent.mkdir(parents=True, exist_ok=True)
    launcher.write_text(install.launcher_text(str(python), "hook.py"), encoding="utf-8")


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


NEEDS = "the claim needs the doctor's dsh plugin, dsh version and dsh record lines ok, and its "


@pytest.mark.parametrize("version, profiles, read, system, why", [
    (dsh.RUN["release"], ["desktop"], READ, "macOS", ""),
    (dsh.RUN["release"], ["desktop", "web"], READ, "macOS", ""),
    ("0.3.0", ["desktop", "web"], READ, "macOS", "this is dsh 0.3.0, and the run has not been made on that release"),
    ("0.3.1", ["desktop"], READ, "macOS", "this is dsh 0.3.1, and the run has not been made on that release"),
    ("", ["desktop"], READ, "macOS", "no version was read from dsh"),
    (dsh.RUN["release"], [], READ, "macOS", "its adapter is not installed (setup.py dsh installs it, on the principal's code)"),
    ("", [], {}, "macOS", "its adapter is not installed (setup.py dsh installs it, on the principal's code)"),
    (dsh.RUN["release"], ["web"], READ, "macOS", "its adapter is installed only in the web profile, which the run did not cover"),
    (dsh.RUN["release"], ["desktop"], READ, "Linux", "this system is Linux, and the run was made on macOS"),
    (dsh.RUN["release"], ["desktop"], READ, "Windows", "this system is Windows, and the run was made on macOS"),
    (dsh.RUN["release"], ["desktop"], {**READ, "dsh plugin": "fail"}, "macOS", NEEDS + "dsh plugin line is fail"),
    (dsh.RUN["release"], ["desktop"], {**READ, "dsh plugin": "warn"}, "macOS", NEEDS + "dsh plugin line is warn"),
    (dsh.RUN["release"], ["desktop"], {"dsh record": "ok"}, "macOS", NEEDS + "dsh plugin line was not read"),
    (dsh.RUN["release"], ["desktop"], {**READ, "dsh record": "warn"}, "macOS", NEEDS + "dsh record line is warn"),
    (dsh.RUN["release"], ["desktop"], {**READ, "dsh record": "unknown"}, "macOS", NEEDS + "dsh record line is unknown"),
    (dsh.RUN["release"], ["desktop"], {"dsh plugin": "ok"}, "macOS", NEEDS + "dsh record line was not read"),
    (dsh.RUN["release"], ["desktop"], {}, "macOS", NEEDS + "dsh plugin line was not read"),
    (dsh.RUN["release"], ["desktop"], {"dsh plugin": "fail", "dsh record": "warn"}, "Linux",
     "this system is Linux, and the run was made on macOS"),
])
def test_protection_is_in_force_only_where_the_live_runs_step_one_holds_on_its_release_system_and_profile(
        monkeypatch, version, profiles, read, system, why):
    """The one sentence the doctor and setup say: in force (the exact release, the run's system, the adapter in the
    desktop profile, and the doctor's `dsh plugin` and `dsh record` lines ok), or why not, the first reason in that order
    (no adapter, no version, another release, another system, only a profile the run did not cover, then the first of
    those two lines that is not ok or was not read). Either way it names the run it rests on and where the contract
    states the claim's limits; in force, it names the conditions on the session that the doctor cannot see."""
    monkeypatch.setattr(dsh, "SYSTEM", system)
    said = dsh.protection(version, profiles, read)
    assert said == (("warn", f"{NONE}{why}; {RAN}") if why else ("ok", f"{IN_FORCE} {WHERE}; {RAN}"))


def test_the_release_the_run_passed_on_is_inside_the_adapters_line_so_its_dsh_version_line_is_ok():
    """protection reads `dsh version` from the version itself: the run's release, and only it, is in force, and it is
    inside `engines.dsh`, where the doctor's `dsh version` line is ok."""
    assert dsh.inside(dsh.RUN["release"]) and dsh.RUN["release"] == dsh.FLOOR


def running_code(root: Path) -> str:
    """The SHA-256 of the adapter's running code in a plugin folder: each file setup ships from its .dsh-plugin/
    (setup.dsh_files, so tests and test files are left out), by its path; a .js file with its whole-line // comments
    removed, a JSON file with every `description` and `version` set aside, any other file as it is."""
    sys.path.insert(0, str(ROOT / "skills" / "synthesis-onboarding" / "scripts"))
    import setup

    def aside(value):
        if isinstance(value, dict):
            return {k: aside(v) for k, v in value.items() if k not in ("description", "version")}
        return [aside(v) for v in value] if isinstance(value, list) else value

    made = hashlib.sha256()
    for name, source in sorted(setup.dsh_files(root).items()):
        if name.startswith("skills/") or name in ("LICENSE-APACHE", "LICENSE-CC0"):
            continue
        data = Path(source).read_bytes()
        if name.endswith(".js"):
            data = "\n".join(line for line in data.decode("utf-8").splitlines() if not line.lstrip().startswith("//")).encode()
        elif name.endswith(".json"):
            data = json.dumps(aside(json.loads(data)), sort_keys=True).encode()
        made.update(f"{name}\0{len(data)}\0".encode("utf-8") + data)
    return made.hexdigest()


def test_the_adapters_running_code_is_the_code_the_live_run_was_made_on():
    """The claim covers the adapter code the run was made on, and dsh.RUN holds its digest: a change to code that runs in
    .dsh-plugin/ fails here until a new live run passes on it and is recorded in dsh.RUN. A comment, a description or a
    version is no code that runs."""
    assert running_code(ROOT) == dsh.RUN["adapter"], (
        "the adapter's running code is not the code the live run was made on: make the run on this code, or keep the code")


def test_the_digest_sees_a_change_to_code_that_runs_and_no_other(tmp_path):
    shutil.copytree(ROOT / ".dsh-plugin", tmp_path / ".dsh-plugin", ignore=shutil.ignore_patterns("node_modules"))
    (tmp_path / "skills").mkdir()
    index, package = tmp_path / ".dsh-plugin" / "index.js", tmp_path / ".dsh-plugin" / "package.json"
    index.write_text("// a comment of its own\n" + index.read_text(encoding="utf-8"), encoding="utf-8")
    manifest = json.loads(package.read_text(encoding="utf-8"))
    package.write_text(json.dumps({**manifest, "version": "9.9.9", "description": "another"}, indent=2), encoding="utf-8")
    (tmp_path / ".dsh-plugin" / "tests" / "another.test.mjs").write_text("// a test\n", encoding="utf-8")
    assert running_code(tmp_path) == dsh.RUN["adapter"]
    index.write_text(index.read_text(encoding="utf-8") + "export const another = 1\n", encoding="utf-8")
    assert running_code(tmp_path) != dsh.RUN["adapter"]
    index.write_text(index.read_text(encoding="utf-8").replace("export const another = 1\n", ""), encoding="utf-8")
    assert running_code(tmp_path) == dsh.RUN["adapter"]
    (tmp_path / ".dsh-plugin" / "another.js").write_text("export {}\n", encoding="utf-8")
    assert running_code(tmp_path) != dsh.RUN["adapter"]


def test_the_contract_and_the_audit_name_the_run_the_doctor_says_its_claim_rests_on():
    """dsh.RUN is the one place the run's release, date, system and adapter code are held: the runtime contract's
    statement of the claim and the audit's record of the run name the same, and a correction there names each text that
    must follow it."""
    contract = (ROOT / "docs" / "runtime-integration.md").read_text(encoding="utf-8")
    statement = contract[contract.index("### What synthesis claims in DeepSeek Harness, and what it does not"):
                         contract.index("### The adapter")]
    audit = (ROOT / "skills" / "synthesis-agent-conformance" / "references" / "audit.md").read_text(encoding="utf-8")
    record = audit[audit.index("## DeepSeek Harness: the live run"):audit.index("## Continuity")]
    for text in (" ".join(statement.split()), " ".join(record.split())):
        assert f"passed on dsh {dsh.RUN['release']} on {dsh.RUN['date']}, in the desktop app on {dsh.RUN['system']}" in text
        assert f"with the adapter of synthesis {dsh.RUN['synthesis']}" in text
        assert f"`{dsh.RUN['adapter']}`" in text
    assert "tests/test_doctor_dsh.py" in statement
    assert "(#what-synthesis-claims-in-deepseek-harness-and-what-it-does-not)" in contract


def test_dsh_found_with_nothing_installed_claims_no_protection_and_names_the_skills_it_loads_unguarded(mac, tmp_path):
    for name in ("one-skill", "two-skill"):
        (mac / ".agents" / "skills" / name).mkdir(parents=True)
        (mac / ".agents" / "skills" / name / "SKILL.md").write_text("---\nname: x\n---\n")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(NONE + "its adapter is not installed")
    assert "not installed" in found["dsh"].detail and "0.3.0-rc.4" in found["dsh"].detail
    assert found["dsh"].detail == f"{dsh.protection('0.3.0-rc.4', [], {})[1]}; dsh 0.3.0-rc.4 at {doctor._short(fake_dsh(tmp_path))}"
    assert found["dsh version"].status == "ok"
    assert found["dsh skill roots"].status == "warn" and "2 skills" in found["dsh skill roots"].detail
    assert "dsh plugin" not in found


def test_an_installed_adapter_on_the_release_the_run_passed_on_is_in_force_and_checked_byte_for_byte(mac, tmp_path):
    package = installed(mac)
    pinned(tmp_path)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, dsh.RUN["release"])))
    assert [found[name].status for name in ("dsh", "dsh version", "dsh plugin", "dsh record")] == ["ok"] * 4
    assert found["dsh"].detail == (f"{IN_FORCE} {WHERE}; {RAN}; dsh {dsh.RUN['release']} at {doctor._short(fake_dsh(tmp_path))}; "
                                   "the adapter is installed in its desktop profile")
    assert "desktop" in found["dsh plugin"].detail
    assert found["dsh skill roots"].status != "warn"  # the adapter is in place; ~/.agents/skills holds none here anyway
    (package / "index.js").write_text("export function apply() {}\n", encoding="utf-8")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))
    assert found["dsh plugin"].status == "fail" and "differ" in found["dsh plugin"].detail
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(NONE + NEEDS + "dsh plugin line is fail; ")


def test_the_claim_is_not_in_force_where_the_plugin_line_warns_of_another_release_of_the_adapter(mac, tmp_path):
    installed(mac)
    pinned(tmp_path)
    record = paths.read_json(paths.install_dir() / "registrations.json")
    record["dsh"]["version"] = "5.0.0"
    paths.write_json(paths.install_dir() / "registrations.json", record)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, dsh.RUN["release"])))
    assert found["dsh plugin"].status in ("warn", "fail")
    assert found["dsh"].status == "warn"
    assert found["dsh"].detail.startswith(f"{NONE}{NEEDS}dsh plugin line is {found['dsh plugin'].status}; {RAN}")


@pytest.mark.parametrize("reads, status", [(False, "warn"), (None, "unknown")])
def test_the_claim_is_not_in_force_where_the_pinned_interpreter_cannot_read_dshs_log_or_none_is_pinned(mac, tmp_path, reads,
                                                                                                       status):
    installed(mac)
    if reads is not None:
        pinned(tmp_path, reads)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, dsh.RUN["release"])))
    assert (found["dsh plugin"].status, found["dsh version"].status, found["dsh record"].status) == ("ok", "ok", status)
    assert found["dsh"].status == "warn"
    assert found["dsh"].detail.startswith(f"{NONE}{NEEDS}dsh record line is {status}; {RAN}")


def test_the_claim_is_not_in_force_on_a_system_other_than_the_runs(mac, tmp_path, monkeypatch):
    installed(mac)
    pinned(tmp_path)
    monkeypatch.setattr(dsh, "SYSTEM", "Linux")
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path, dsh.RUN["release"])))
    assert (found["dsh plugin"].status, found["dsh record"].status, found["dsh"].status) == ("ok", "ok", "warn")
    assert found["dsh"].detail.startswith(f"{NONE}this system is Linux, and the run was made on macOS; {RAN}")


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
    pinned(tmp_path, reads)
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))["dsh record"]
    assert (found.status, "compression.zstd" in found.detail) == (("ok", True) if reads else ("warn", True))


def test_the_record_line_cannot_tell_where_no_hook_launcher_pins_an_interpreter(mac, tmp_path):
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: fake_dsh(tmp_path)))["dsh record"]
    assert found.status == "unknown" and "no hook launcher" in found.detail


def test_a_dsh_home_with_no_dsh_command_still_claims_nothing(mac):
    found = lines(doctor.dsh_checks(paths.home(), find=lambda: None))
    assert found["dsh"].status == "warn" and found["dsh"].detail.startswith(NONE + "its adapter is not installed")
    assert "no dsh command" in found["dsh"].detail and found["dsh version"].status == "unknown"
