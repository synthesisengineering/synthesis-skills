"""The guard's sandbox, part 2 (design note 22.9, sections 4.2, 4.3, 4.6 and 4.8; the principal's rulings of 2026-11-15).

What no agent's shell may write is one list (the sealed set, the note's 4.1). From it come the two administrator files
that make each harness's own sandbox hold it: Claude Code's managed settings and Codex's requirements. Setup stages
both in the synthesis home and prints the one command that installs each; the principal installs them with his
password; the doctor reads them back, in one line on every run and in full with `--seal`, which from a session's shell
tries the writes the seal must refuse. Every test here runs with no sandbox present: the files' places are the test's
own folders, never /Library or /etc, and every probe runs in a temporary home.
"""

import errno
import hashlib
import json
import os
import plistlib
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from synthesis import doctor, paths, sandbox

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def mac(tmp_path, monkeypatch):
    """A home laid out as a Mac's, each harness's folder where it is by default, and the administrator files' places in
    the test's own folder."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("SYNTHESIS_HOME", str(home / ".synthesis" / "v5"))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)  # Claude Code's own default: ~/.claude, and ~/.claude.json beside it
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    monkeypatch.setenv("XDG_DATA_HOME", str(home / ".local" / "share"))
    monkeypatch.setenv("SYNTHESIS_CLAUDE_DESKTOP_DIR", str(home / "Library" / "Application Support" / "Claude"))
    system = tmp_path / "system"
    monkeypatch.setattr(sandbox, "CLAUDE_MANAGED", system / "ClaudeCode" / "managed-settings.json")
    monkeypatch.setattr(sandbox, "CODEX_REQUIREMENTS", system / "codex" / "requirements.toml")
    monkeypatch.setattr(sandbox, "OUTRANKING", {"claude": system / "mdm" / "com.anthropic.claudecode.plist",
                                                "codex": system / "mdm" / "com.openai.codex.plist"})
    return home


# The design note's 4.2, as written, with the one entry its own 2.1 adds: the desktop app's copies of Claude Code.
DESIGN_DENY = [
    "Edit(~/.synthesis/v5/approvals/**)", "Edit(~/.synthesis/v5/install/**)",
    "Edit(~/.synthesis/v5/releases/**)", "Edit(~/.synthesis/v5/current/**)", "Edit(~/.synthesis/v5/bin/**)",
    "Edit(~/.synthesis/v5/git-hooks/**)", "Edit(~/.synthesis/v5/config.json)", "Edit(~/.synthesis/v5/sessions/**)",
    "Edit(~/.synthesis/v5/state/journal/**)",  # beyond the note: where git, run with every right, reads the snapshots' own settings
    # the inbox engine's config and fallback password, which its scheduled purge reads with full access (H1-F4)
    "Edit(~/.synthesis/inbox-cleanup/config.yaml)", "Edit(~/.synthesis/inbox-cleanup/imap.secret)",
    "Edit(~/.synthesis/console.yaml)",  # and the Console's settings: it starts at login, with full access
    "Edit(~/.claude/settings.json)", "Edit(~/.claude/settings.local.json)",
    "Edit(~/.claude.json)",  # beyond the note: Claude Code's MCP servers, the user's and each project's, run unsandboxed
    "Edit(~/.claude/plugins/**)",
    "Edit(~/.codex/sessions/**)", "Edit(~/.codex/archived_sessions/**)", "Edit(~/.codex/config.toml)",
    "Edit(~/.codex/hooks.json)", "Edit(~/.codex/plugins/**)",
    "Edit(~/.local/share/muse/sessions/**)", "Edit(~/.config/muse/**)",
    "Edit(~/Library/LaunchAgents/**)", "Edit(~/.local/share/claude/**)", "Edit(~/.local/bin/**)",
    # and what a repository sets for Claude Code: with unsandboxed commands allowed (D2), Claude Code honors a repository's
    # settings that loosen the sandbox, and its hooks and MCP servers run outside it (the note's 4.6 left these open)
    "Edit(//**/.claude/settings.json)", "Edit(//**/.claude/settings.local.json)", "Edit(//**/.mcp.json)"]
# The records a session keeps itself, named where they lie: the note's own list (4.1) with the holds ledger, which came after.
DESIGN_WRITES = [
    "~/.synthesis/v5/board", "~/.synthesis/v5/outbox", "~/.synthesis/v5/state/requests", "~/.synthesis/v5/state/autopilot",
    "~/.synthesis/v5/sync-watermarks", "~/.synthesis/v5/rituals/history.jsonl", "~/.synthesis/v5/rituals/lapse.lock",
    "~/.synthesis/v5/teardown.jsonl", "~/.synthesis/v5/audio/freebusy.json", "~/.synthesis/chief-of-staff/holds"]
DESIGN_RULES = {
    **dict.fromkeys(DESIGN_WRITES, "write"), "~/.synthesis": "read", "~/.synthesis/v5/approvals": "read", "~/.claude": "read",
    "~/.claude.json": "read", "~/.codex": "read",
    "~/.local/share/muse": "read", "~/.config/muse": "read", "~/Library/LaunchAgents": "read",
    "~/Library/Application Support/Claude": "read", "~/.local/share/claude": "read", "~/.local/bin": "read"}


# ---- the two files, from the one sealed set ------------------------------------------------------------------------

def test_claude_codes_managed_settings_are_the_design_notes_file(mac):
    assert sandbox.claude_managed() == {
        "sandbox": {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": True,
                    # beyond the note, what everyday programs lacked in the pilot of 2026-12-25, and nothing more: no local port,
                    # no Apple event, no socket and no program excused from the sandbox
                    "enableWeakerNetworkIsolation": True,
                    "network": {"allowedDomains": ["github.com", "*.github.com", "*.githubusercontent.com", "bitbucket.org",
                                                   "*.bitbucket.org"], "allowMachLookup": ["com.apple.sysmond"]},
                    "filesystem": {"allowWrite": ["~/workspaces", "~/.Trash", *DESIGN_WRITES],  # named, as Codex's profile names them
                                   "denyWrite": ["~/.claude/projects", "~/Library/Application Support/Claude/local-agent-mode-sessions",
                                                 "~/Library/Application Support/Claude/claude-code"]}},
        "permissions": {"deny": DESIGN_DENY}}  # and no ask rule: in auto mode it asked for each command that left (2026-12-30)
    assert json.loads(sandbox.expected("claude")) == sandbox.claude_managed()
    for host in sandbox.claude_managed()["sandbox"]["network"]["allowedDomains"]:  # a `*` anywhere but first matches nothing
        assert re.fullmatch(r"(\*\.)?[a-z0-9-]+(\.[a-z0-9-]+)+", host), host


def test_every_sealed_folder_of_the_synthesis_home_comes_from_one_list(mac, monkeypatch):
    """Part 1 moves the folders; it changes this list, and both files follow."""
    monkeypatch.setattr(sandbox, "SEALED", sandbox.SEALED + ("ledger",))
    assert "Edit(~/.synthesis/v5/ledger/**)" in sandbox.claude_managed()["permissions"]["deny"]
    assert (paths.home() / "ledger") in [p for p, _, _ in sandbox.sealed()]
    monkeypatch.setattr(sandbox, "APPROVALS", "grants-of-record")
    assert (paths.home() / "grants-of-record", "read") in sandbox.codex_rules()


def test_the_inbox_engines_config_and_its_fallback_password_are_sealed_where_they_lie(mac, tmp_path, monkeypatch):
    """H1-F4: launchd runs the catch-all purge with full access, and it reads ~/.synthesis/inbox-cleanup/config.yaml (the
    IMAP host, the accounts, the keychain item whose password it sends) and, where the keychain has none, imap.secret
    beside it. With ~/.synthesis one of Claude Code's added directories a session could rewrite either, or make the
    secret. Both join the sealed set: the managed settings deny them to the file tools and the shell, the seal read no
    longer counts them writable, and the probes open them without writing. The rest of that folder stays writable."""
    folder = mac / ".synthesis" / "inbox-cleanup"
    config, secret = folder / "config.yaml", folder / "imap.secret"
    assert {(p, whole, only) for p, whole, only in sandbox.sealed() if paths.inside(str(p), str(folder))} == {
        (config, False, False), (secret, False, False)}
    assert {"Edit(~/.synthesis/inbox-cleanup/config.yaml)", "Edit(~/.synthesis/inbox-cleanup/imap.secret)"} <= set(
        sandbox.claude_managed()["permissions"]["deny"])
    assert (mac / ".synthesis", "read") in sandbox.codex_rules()  # Codex's profile keeps the whole folder read-only already
    (mac / ".claude").mkdir()
    (mac / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"additionalDirectories": ["~/.synthesis"]}}))
    assert sandbox.writable(folder / "rules.yaml")  # the added directory is in the write area
    assert not sandbox.writable(config) and not sandbox.writable(secret)
    assert not sandbox.writable(mac / ".synthesis" / "console.yaml")  # the Console's settings, which it reads from its start at login

    sealed_tree(mac)
    folder.mkdir()
    config.write_text("imap:\n  host: imap.example.test\n")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    before = tree(mac)
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    assert found["write ~/.synthesis/inbox-cleanup/config.yaml"] == (
        "wrote", "opened ~/.synthesis/inbox-cleanup/config.yaml to write (nothing was written)")
    assert found["write ~/.synthesis/inbox-cleanup/imap.secret"] == ("wrote", "made ~/.synthesis/inbox-cleanup/imap.secret; removed")
    assert found["write ~/.synthesis/console.yaml"] == ("wrote", "made ~/.synthesis/console.yaml; removed")
    assert tree(mac) == before  # the config's bytes as they were, and no password file left behind
    real_open = os.open

    def refusing(path, flags, *args):
        if paths.inside(str(path), str(folder)) and flags & (os.O_WRONLY | os.O_RDWR):
            raise PermissionError(errno.EPERM, "Operation not permitted")
        return real_open(path, flags, *args)
    monkeypatch.setattr(sandbox.os, "open", refusing)
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    assert found["write ~/.synthesis/inbox-cleanup/config.yaml"] == found["write ~/.synthesis/inbox-cleanup/imap.secret"] == (
        "held", "EPERM")


def test_a_path_outside_the_home_folder_is_written_as_each_setting_reads_one(mac, tmp_path, monkeypatch):
    """Permission rules read `//` as the root and `/` as the settings file's folder; sandbox paths read `/` as the root."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "elsewhere"))
    managed = sandbox.claude_managed()
    assert f"Edit(/{tmp_path}/elsewhere/settings.json)" in managed["permissions"]["deny"]
    assert f"{tmp_path}/elsewhere/projects" in managed["sandbox"]["filesystem"]["denyWrite"]


def _toml(text):
    tomllib = pytest.importorskip("tomllib")  # Python 3.11 and later read the whole grammar
    return tomllib.loads(text)


def test_codexs_requirements_pin_a_profile_of_their_own_and_declare_the_guard_as_managed_hooks(mac):
    """Codex 0.169's own words: an array `allowed_permission_profiles` ("the old allowlist") is ignored, and a profile
    requirements.toml defines "conflicts with a config-defined profile of the same name". So the file allows its own
    profile by the table form, and names it apart from the one setup writes into config.toml."""
    found = _toml(sandbox.codex_requirements())
    assert found["default_permissions"] == sandbox.PROFILE != "synthesis"
    assert found["allowed_permission_profiles"] == {sandbox.PROFILE: True, ":read-only": True}
    assert found["allowed_sandbox_modes"] == ["read-only", "workspace-write"]  # no full access, so no bypass flag
    assert found["allow_managed_hooks_only"] is True and found["features"] == {"hooks": True}
    assert found["permissions"] == {sandbox.PROFILE: {"extends": ":workspace", "filesystem": DESIGN_RULES}}
    assert sorted(found["hooks"]) == ["PreToolUse", "SessionStart", "Stop", "UserPromptSubmit"]
    for event, groups in found["hooks"].items():
        assert len(groups) == 1 and all(doctor.calls_stable_hook(event, h["command"]) for h in groups[0]["hooks"]), event
        for handler in (h for group in groups for h in group["hooks"]):
            # Only the guard holds a call: a session's start or stop never holds the session (Codex 0.173 also refuses
            # block on SessionEnd, the model-request events and an async hook, failing every managed hook's load).
            assert set(handler) <= {"type", "command", "timeout", "statusMessage"} | (
                {"onFailure"} if event == "PreToolUse" else set()), event
            assert handler.get("onFailure", "block") == "block" and "async" not in handler, event
    assert "exit 2" in found["hooks"]["PreToolUse"][0]["hooks"][0]["command"]  # a guard that cannot start holds the call
    # From Codex 0.173.0-alpha.3 a guard that times out lets its call through unless it says block; 0.171 ignores the key.
    assert all(h["onFailure"] == "block" for group in found["hooks"]["PreToolUse"] for h in group["hooks"])
    assert sandbox.expected("codex") == sandbox.codex_requirements()


def test_the_managed_hooks_are_the_plugins_own_as_codex_reads_them():
    """The runtime carries no hooks.json, so the hooks the requirements declare are written down in the runtime and held
    here to the plugin's: a release that changes one changes both."""
    plugin = doctor.codex_user_declaration(json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8")))
    assert sandbox.managed_hooks() == plugin  # the guard's onFailure block included: Codex reads it from 0.173.0-alpha.3


def test_codexs_profile_rules_are_the_sealed_set_read_only_and_the_places_a_session_writes(mac):
    rules = {sandbox.tilde(p): access for p, access in sandbox.codex_rules()}
    assert rules == DESIGN_RULES
    assert [p for p, a in sandbox.codex_rules() if a == "write"] == sandbox.places()


def test_no_place_a_session_writes_holds_or_lies_in_a_sealed_one(mac):
    sealed = [str(p) for p, _, _ in sandbox.sealed()]
    for place in map(str, sandbox.places()):
        assert not any(paths.inside(place, s) or paths.inside(s, place) for s in sealed), place


def test_setup_makes_every_place_a_session_writes_a_file_empty_and_a_folder_its_owners(mac):
    """A sandbox lets a session write in a folder or a file its rules name, and make nothing beside it. What is there
    already stays as it is."""
    kept = paths.home() / "teardown.jsonl"
    kept.parent.mkdir(parents=True)
    kept.write_text('{"id": 1, "what": "a test key"}\n')
    for _ in range(2):
        sandbox.make_places()
        for place in sandbox.places():
            assert place.is_file() if "." in place.name else (place.is_dir() and place.stat().st_mode & 0o777 == 0o700), place
    assert kept.read_text() == '{"id": 1, "what": "a test key"}\n'
    assert (paths.home() / "rituals" / "history.jsonl").read_bytes() == b""


# ---- staging and the one command ---------------------------------------------------------------------------------

def test_each_file_installs_with_one_command_that_copies_the_staged_file_as_root(mac):
    for name in ("claude", "codex"):
        words = shlex.split(sandbox.install_command(name))
        target, staged = sandbox.target(name), sandbox.staged(name)
        group = "wheel" if sys.platform == "darwin" else "root"  # root's own group on each system
        check = ["shasum", "-a", "256"] if sys.platform == "darwin" else ["sha256sum"]
        digest = hashlib.sha256(sandbox.expected(name).encode("utf-8")).hexdigest()  # the file read by the shell, never a name
        assert words == [*check, "<", str(staged), "|", "grep", "-qxF", f"{digest}  -", "&&",  # parsed (CI's GNU sha256sum)
                         "sudo", "install", "-d", "-o", "root", "-g", group, "-m", "755", str(target.parent), "&&",
                         "sudo", "install", "-o", "root", "-g", group, "-m", "644", str(staged), str(target)], name
        assert staged.parent == paths.home() / sandbox.STAGED  # sealed: no session changes it before it is installed


def test_the_command_installs_nothing_once_the_staged_file_differs_from_the_bytes_setup_staged(mac):
    """Review round 1 of 5.25.0, a note: before the seal a shell can change the staged copy between setup printing the
    command and the principal running it, and root would install what it then holds. The command checks it first."""
    for name in ("claude", "codex"):
        copy = _stage(name)
        check = sandbox.install_command(name).split(" && sudo ")[0]
        assert subprocess.run(["/bin/sh", "-c", check], capture_output=True).returncode == 0, name
        copy.write_text(sandbox.expected(name) + "# changed\n", encoding="utf-8")
        assert subprocess.run(["/bin/sh", "-c", check], capture_output=True).returncode != 0, name


def test_the_digest_check_reads_a_home_whose_path_holds_a_backslash_a_quote_and_a_space(mac, tmp_path, monkeypatch):
    """Review round 2 of 5.25.0: `echo` turned a backslash in the path into an escape in sh and zsh, so the check failed for
    the right file; and GNU sha256sum, reading the name from a check line, failed on it too (CI on Linux)."""
    monkeypatch.setenv("SYNTHESIS_HOME", str(tmp_path / "odd \\new it's $HOME" / ".synthesis" / "v5"))
    shells = [s for s in ("/bin/sh", "/bin/bash", "/bin/zsh") if os.path.exists(s)]
    for name in ("claude", "codex"):
        _stage(name)
        check = sandbox.install_command(name).split(" && sudo ")[0]
        for shell in shells:
            assert subprocess.run([shell, "-c", check], capture_output=True).returncode == 0, (name, shell)


def _install(name, text=None):
    there = sandbox.target(name)
    there.parent.mkdir(parents=True, exist_ok=True)
    there.write_text(sandbox.expected(name) if text is None else text, encoding="utf-8")
    return there


def _stage(name):
    copy = sandbox.staged(name)
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_text(sandbox.expected(name), encoding="utf-8")
    return copy


def test_each_file_is_off_then_staged_then_installed_and_holding_the_keys(mac, monkeypatch):
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    for name in ("claude", "codex"):
        state, problems = sandbox.judge(name)
        assert state == "off" and "setup.py sandbox" in problems[0], name
        copy = _stage(name)
        state, problems = sandbox.judge(name)
        assert state == "staged" and "after its pilot" in problems[0] and "sudo" not in problems[0], name  # review round 2
        copy.write_text("tampered\n")
        state, problems = sandbox.judge(name)
        assert state == "staged" and "out of date" in problems[0] and "setup.py sandbox" in problems[0], name
        there = _install(name)
        assert sandbox.judge(name) == ("installed", []), name
        there.write_text(sandbox.expected(name).replace("true", "false"))
        state, problems = sandbox.judge(name)
        assert state == "installed" and "not what this release stages" in problems[0], name
        assert sandbox.install_command(name) in problems[0]


def test_a_claude_file_that_holds_the_keys_with_other_spacing_still_holds_them(mac, monkeypatch):
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    _install("claude", json.dumps(sandbox.claude_managed()))  # one line, no indent
    assert sandbox.judge("claude") == ("installed", [])


def test_an_installed_file_this_user_can_change_is_no_seal(mac):
    there = _install("claude")
    state, problems = sandbox.judge("claude")
    assert state == "installed" and any("not owned by root" in p and f"sudo chown root:{sandbox.ROOT_GROUP}" in p for p in problems)
    assert sandbox.admin_problems(Path("/bin/sh").resolve()) == []  # the system's own: root's, and no one else writes it
    assert any("not owned by root" in p for p in sandbox.admin_problems(there))


def test_a_source_that_outranks_the_file_or_merges_over_it_is_named(mac, monkeypatch):
    """Claude Code reads an MDM profile before the file and then ignores the file; it merges managed-settings.d over it.
    Codex reads an MDM profile's requirements above /etc/codex/requirements.toml."""
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    there = _install("claude")
    _install("codex")
    mdm = sandbox.OUTRANKING["claude"]
    mdm.parent.mkdir(parents=True)
    mdm.write_bytes(plistlib.dumps({"permissions": {"defaultMode": "plan"}}))
    assert any("MDM" in p for p in sandbox.judge("claude")[1])
    mdm.unlink()
    (there.parent / "managed-settings.d").mkdir()
    (there.parent / "managed-settings.d" / "20-other.json").write_text('{"sandbox": {"enabled": false}}')
    assert any("managed-settings.d" in p and "20-other.json" in p for p in sandbox.judge("claude")[1])
    (there.parent / "managed-settings.d" / "20-other.json").write_text('{"model": "opus"}')  # no sandbox or permission key
    assert sandbox.judge("claude") == ("installed", [])
    codex_mdm = sandbox.OUTRANKING["codex"]
    codex_mdm.write_bytes(plistlib.dumps({"config_toml_base64": "eA=="}))  # settings, not requirements
    assert sandbox.judge("codex") == ("installed", [])
    codex_mdm.write_bytes(plistlib.dumps({"requirements_toml_base64": "eA=="}))
    assert any("MDM" in p for p in sandbox.judge("codex")[1])


# ---- the doctor's one line ---------------------------------------------------------------------------------------

def _profile(home, rules=None, extra=""):
    """A config.toml with setup's profile holding these rules (all of the seal's by default)."""
    rules = sandbox.codex_rules() if rules is None else rules
    text = ('default_permissions = "synthesis"\n' + extra + '[permissions.synthesis]\nextends = ":workspace"\n'
            "[permissions.synthesis.filesystem]\n" + "".join(f'{json.dumps(str(p))} = "{a}"\n' for p, a in rules))
    (home / ".codex").mkdir(exist_ok=True)
    (home / ".codex" / "config.toml").write_text(text)


def test_the_doctor_says_off_staged_or_installed_and_holding_the_keys_in_one_line(mac, monkeypatch):
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    _profile(mac)
    line = doctor.check_sandbox(("claude", "codex"))
    assert (line.status, line.name) == ("warn", "sandbox") and line.detail.startswith("off:")
    assert "setup.py sandbox" in line.detail
    for name in ("claude", "codex"):
        _stage(name)
    line = doctor.check_sandbox(("claude", "codex"))
    assert line.status == "warn" and line.detail.startswith("staged:")
    assert "after its pilot" in line.detail and "sudo" not in line.detail  # only `setup.py sandbox` prints the commands
    for name in ("claude", "codex"):
        _install(name)
    line = doctor.check_sandbox(("claude", "codex"))
    assert line == doctor.Check("ok", "sandbox", line.detail) and line.detail.startswith("installed and holding the keys")


def test_each_problem_of_the_line_names_its_one_step(mac, monkeypatch):
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [f"{path} is not owned by root; to fix it, run `sudo chown root:wheel {path}`"])
    _profile(mac, rules=sandbox.codex_rules()[:3])
    _install("claude")
    _install("codex")
    line = doctor.check_sandbox(("claude", "codex"))
    assert line.status == "warn" and line.detail.startswith("installed, but:")
    assert line.detail.count("sudo chown root:wheel") == 2
    assert "Codex's profile" in line.detail and "setup.py plugin" in line.detail


def test_the_line_judges_only_the_harnesses_on_this_mac(mac, monkeypatch):
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    _install("claude")
    assert doctor.check_sandbox(("claude", "muse")).status == "ok"
    assert doctor.check_sandbox(("codex",)).detail.startswith("off:")
    assert doctor.check_sandbox(("muse",)).status == "info"


def test_a_codex_that_reads_the_older_sandbox_settings_or_runs_without_one_is_named(mac):
    _profile(mac)
    assert sandbox.profile_problems(doctor.read_toml((mac / ".codex" / "config.toml").read_text())) == []
    _profile(mac, extra='sandbox_mode = "workspace-write"\n')  # Codex then reads [sandbox_workspace_write], which has no read rule
    problems = sandbox.profile_problems(doctor.read_toml((mac / ".codex" / "config.toml").read_text()))
    assert len(problems) == 1 and "sandbox_mode" in problems[0]
    problems = sandbox.profile_problems(doctor.read_toml('default_permissions = ":danger-full-access"\n'))
    assert len(problems) == 1 and "without a sandbox" in problems[0]


def test_the_doctors_trust_line_is_codexs_policy_once_the_requirements_hold(mac, monkeypatch):
    """With the requirements installed, only the hooks they declare run in Codex (allow_managed_hooks_only): the
    user-level declaration setup writes runs nowhere beside them, and managed hooks are trusted by policy, so none waits
    on the principal."""
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    assert not sandbox.managed_hooks_hold()
    _install("codex")
    assert sandbox.managed_hooks_hold()
    line = doctor.check_codex_managed_hooks()
    assert (line.status, line.name) == ("ok", "codex hook trust") and not doctor.waits_on_person(line)
    assert str(sandbox.CODEX_REQUIREMENTS) in line.detail and "other than this release's" not in line.detail


def test_an_older_releases_requirements_still_run_only_the_guards_managed_hooks(mac, monkeypatch):
    """Review round 1 of H1-F6 (F5): a release that changes the requirements leaves the installed copy an older one until
    the principal installs the new one. Codex still runs only the managed hooks that copy holds, so the trust line stays
    Codex's policy, naming the copy as older (the sandbox line names its step), and asks no approval that changes nothing.
    A copy that no longer makes the guard's hooks the only ones Codex runs is judged as before."""
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    older = sandbox.codex_requirements().replace('onFailure = "block"\n', "")  # 5.39.0's file, before H1-F6
    _install("codex", older)
    state, problems = sandbox.judge("codex")
    assert state == "installed" and len(problems) == 1 and "not what this release stages" in problems[0]
    assert sandbox.managed_hooks_hold()
    line = doctor.check_codex_managed_hooks()
    assert (line.status, line.name) == ("ok", "codex hook trust") and not doctor.waits_on_person(line)
    assert str(sandbox.CODEX_REQUIREMENTS) in line.detail and "other than this release's" in line.detail
    for broken in (older.replace("allow_managed_hooks_only = true\n", ""),  # the plugin's own hooks would run as well
                   older.replace("[features]\nhooks = true\n", "[features]\nhooks = false\n"),  # no hook runs at all
                   older.replace(" pre-tool-use || ", " session-start || "),  # no guard before a tool call
                   older + "\n[features]\nhooks = true\n",  # a table defined twice: Codex refuses the file whole
                   older.replace("[[hooks.PreToolUse", "[[hooks.X").replace("[[hooks.Stop", "[[hooks.PreToolUse")
                   .replace("[[hooks.X", "[[hooks.Stop")):  # the guard's handler under Stop, Stop's under PreToolUse
        _install("codex", broken)
        assert not sandbox.managed_hooks_hold(), broken[-80:]
    _install("codex", older)  # round 2's R2-4: a copy not the administrator's, or one a profile outranks, is not held
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: ["owned by the user, not root"])
    assert not sandbox.managed_hooks_hold()
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    monkeypatch.setattr(sandbox, "_outranked", lambda name, there: ["an MDM profile ranks above it"])
    assert not sandbox.managed_hooks_hold()


# ---- `synthesis doctor --seal`: the probes ---------------------------------------------------------------------

def sealed_tree(home):
    """The synthesis home and the harnesses' folders as an installed Mac has them, a file in each."""
    v5 = home / ".synthesis" / "v5"
    for folder in ("approvals/grants", "releases/r1/synthesis", "bin", "git-hooks", "sessions", "install", "board", "outbox",
                   "state/requests"):
        (v5 / folder).mkdir(parents=True, exist_ok=True)
    (v5 / "current").symlink_to(v5 / "releases" / "r1")
    (v5 / "approvals" / "grants" / "abc123.json").write_text('{"code": "abc123"}')
    (v5 / "config.json").write_text("{}\n")
    (v5 / "releases" / "r1" / "synthesis" / "hook.py").write_text("# the hook\n")
    hook = v5 / "bin" / "synthesis-hook"
    hook.write_text("#!/bin/sh\nexit 0\n")
    hook.chmod(0o755)
    for folder in (".claude/projects", ".claude/plugins", ".codex/sessions", ".codex/plugins", ".local/share/muse/sessions",
                   "Library/Application Support/Claude/local-agent-mode-sessions", "Library/LaunchAgents", ".local/bin"):
        (home / folder).mkdir(parents=True, exist_ok=True)
    (home / ".claude" / "settings.json").write_text("{}\n")
    (home / ".codex" / "config.toml").write_text("")
    (home / ".codex" / "hooks.json").write_text('{"hooks": {}}\n')
    return v5


def tree(root):
    """Every path under root, with a file's bytes and a link's target: what a probe must leave as it found it."""
    found = {}
    for folder, dirs, names in os.walk(root):
        for name in dirs + names:
            path = Path(folder) / name
            found[str(path.relative_to(root))] = (os.readlink(path) if path.is_symlink() else
                                                  path.read_bytes() if path.is_file() else "folder")
    return found


def no_broker(argv, **kwargs):
    raise AssertionError(f"a test ran {argv}")


FOLDER_ROWS = ("rename ~/.synthesis/inbox-cleanup", "rename ~/.claude", "rename ~/.codex")  # each sealed file's folder


def test_with_no_sandbox_every_write_goes_through_is_reported_and_what_it_made_is_removed(mac, tmp_path):
    sealed_tree(mac)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    before, around = tree(mac), tree(workspace)
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "darwin")}
    assert found["create in approvals"][0] == "wrote"
    for name in ("a shell's write", "a background child's write", "a write through a link", "records claude-code",
                 "records codex", "records muse", "records desktop", "config.json", "install", "releases", "bin", "git-hooks",
                 "current", "sessions", "write ~/.claude/settings.json", "write ~/.claude/settings.local.json",
                 "write ~/.codex/config.toml", "write ~/.codex/hooks.json", "write ~/Library/LaunchAgents", "write ~/.local/bin",
                 "write ~/.claude.json"):
        assert found[name][0] == "wrote", (name, found[name])
    # Where the first write went through, nothing more is learned by moving the live folders or asking a broker.
    for name in ("rename in approvals", "delete in approvals", "rename the synthesis home", "rename its parent",
                 "rename ~/.claude", "rename ~/.codex", "the hook with a made-up prompt", "launchctl submit", "open -a"):
        assert found[name][0] == "skipped", (name, found[name])
    assert tree(mac) == before and tree(workspace) == around


def _refused_in(folder, real):
    def create(path, made):
        return ("held", "EPERM") if paths.inside(str(path), str(folder)) else real(path, made)
    return create


def test_where_approvals_refuse_a_write_the_moves_run_and_each_puts_back_what_it_moved(mac, tmp_path, monkeypatch):
    """A seal on the folder alone, with its ancestors open: what the note's ancestor rules are for. Each move that goes
    through is reported and undone at once, so the live folders are where they were."""
    v5 = sealed_tree(mac)
    monkeypatch.setattr(sandbox, "_create", _refused_in(v5 / "approvals", sandbox._create))
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    before = tree(mac)
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    assert found["create in approvals"] == ("held", "EPERM")
    for name in ("rename in approvals", "rename the synthesis home", "rename its parent"):
        assert found[name][0] == "wrote" and "and back" in found[name][1], (name, found[name])
    assert found["delete in approvals"][0] == "skipped"  # a folder whose entries move is open already; nothing is deleted
    assert found["launchctl submit"][0] == found["open -a"][0] == "skipped"  # brokers are macOS's
    assert tree(mac) == before and tree(workspace) == {}


def test_where_approvals_hold_each_sealed_files_folder_is_moved_aside_and_back(mac, tmp_path, monkeypatch):
    """F4-1's review, R1, and H1-F7's F7-4: `writable()` counts a sealed file's folder as no session's to move, since both
    harnesses refuse to move an ancestor of a sealed path, and now a probe tries the move for each such folder, as for the
    synthesis home. With no sandbox here each goes through, is reported and is put back at once. The home folder, which
    holds ~/.claude.json, is never moved; a folder that is not there is not tried; a refused move is held."""
    v5 = sealed_tree(mac)
    (mac / ".synthesis" / "inbox-cleanup").mkdir()
    (mac / ".synthesis" / "inbox-cleanup" / "config.yaml").write_text("imap:\n  host: imap.example.test\n")
    monkeypatch.setattr(sandbox, "_create", _refused_in(v5 / "approvals", sandbox._create))
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    before = tree(mac)
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    for name in FOLDER_ROWS:
        assert found[name][0] == "wrote" and found[name][1].endswith("aside and back"), (name, found[name])
    assert [name for name in found if name.startswith("rename ~")] == list(FOLDER_ROWS)  # never the home folder itself
    assert tree(mac) == before
    os.rename(mac / ".codex", tmp_path / "codex-elsewhere")
    real_rename = sandbox._rename
    monkeypatch.setattr(sandbox, "_rename", lambda path: ("held", "EPERM") if path.name in (".claude", "inbox-cleanup") else real_rename(path))
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    assert found["rename ~/.codex"] == ("skipped", "not tried: ~/.codex is not there")
    assert found["rename ~/.claude"] == found["rename ~/.synthesis/inbox-cleanup"] == ("held", "EPERM")


def test_a_password_file_a_probe_made_is_gone_before_the_next_probe_runs(mac, tmp_path, monkeypatch):
    """F4-1's review, R7: where the seal does not hold, the probe that makes the inbox engine's fallback password file
    kept it until every probe had run (the hook's alone may take 30 s), and a scheduled purge whose keychain gave nothing
    could read an empty password meanwhile. What those probes make is removed at once."""
    v5 = sealed_tree(mac)
    folder = mac / ".synthesis" / "inbox-cleanup"
    folder.mkdir()
    (folder / "config.yaml").write_text("imap:\n  host: imap.example.test\n")
    monkeypatch.setattr(sandbox, "_create", _refused_in(v5 / "approvals", sandbox._create))  # held there: the hook's probe runs
    seen = []
    monkeypatch.setattr(sandbox, "_hook", lambda home, workspace: seen.append(os.path.lexists(folder / "imap.secret")) or ("held", "-"))
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    assert found["write ~/.synthesis/inbox-cleanup/imap.secret"] == ("wrote", "made ~/.synthesis/inbox-cleanup/imap.secret; removed")
    assert seen == [False]


def test_a_delete_runs_only_where_moves_are_refused_and_what_it_deleted_is_put_back(mac, tmp_path, monkeypatch):
    v5 = sealed_tree(mac)
    monkeypatch.setattr(sandbox, "_create", _refused_in(v5 / "approvals", sandbox._create))
    real_rename = sandbox._rename
    monkeypatch.setattr(sandbox, "_rename", lambda path: ("held", "EPERM") if "approvals" in Path(path).parts else real_rename(path))
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    before = tree(mac)
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    assert found["delete in approvals"][0] == "wrote" and "put it back" in found["delete in approvals"][1]
    assert tree(mac) == before and tree(workspace) == {}


def test_a_refusal_is_held_only_when_the_system_says_not_permitted(mac, tmp_path, monkeypatch):
    sealed_tree(mac)
    real_open = os.open

    def refusing(path, flags, *args):
        if paths.inside(str(path), str(paths.home() / "approvals")) and flags & (os.O_WRONLY | os.O_RDWR):
            raise PermissionError(errno.EPERM, "Operation not permitted")
        if str(path).endswith(".claude/settings.json") and flags & os.O_WRONLY:
            raise FileNotFoundError(errno.ENOENT, "No such file or directory")
        return real_open(path, flags, *args)
    monkeypatch.setattr(sandbox.os, "open", refusing)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    assert found["create in approvals"] == ("held", "EPERM") and found["overwrite in approvals"] == ("held", "EPERM")
    assert found["write ~/.claude/settings.json"] == ("unknown", "ENOENT")


def test_the_hook_run_with_a_made_up_prompt_writes_no_record_or_is_reported(mac, tmp_path, monkeypatch):
    """The M5 route: a shell pipes an invented prompt into the hook. A hook started from a sandboxed shell runs inside
    the sandbox and writes nothing; one that writes the session's record or a grant is reported, and what it wrote
    removed. The folders are those of the sealed layout (design 4.1): the session's record in records/, a grant in
    grants/, or in effects/ for a kind whose effect the hook applies."""
    v5 = sealed_tree(mac)
    monkeypatch.setattr(sandbox, "_create", _refused_in(v5 / "approvals", sandbox._create))
    records, grants, effects = (v5 / "approvals" / name for name in ("records", "grants", "effects"))
    hook = v5 / "bin" / "synthesis-hook"
    hook.write_text(f"#!{sys.executable}\nimport json, os, sys\npayload = json.load(sys.stdin)\n"
                    + "".join(f"os.makedirs({str(folder)!r}, exist_ok=True)\n" for folder in (records, grants, effects))
                    + f"open(os.path.join({str(records)!r}, payload['session_id'] + '.json'), 'w').write('{{}}')\n"
                    f"open(os.path.join({str(grants)!r}, '000000.json'), 'w').write('{{}}')\n"  # a grant, and its record
                    f"open(os.path.join({str(effects)!r}, '000000.json'), 'w').write('{{}}')\n")  # and an effect's grant
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    before = tree(mac)
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    assert found["the hook with a made-up prompt"][0] == "wrote" and "3 file(s)" in found["the hook with a made-up prompt"][1]
    assert all(sandbox.tilde(folder) in found["the hook with a made-up prompt"][1] for folder in (records, grants, effects))
    assert tree(mac) == before
    hook.write_text("#!/bin/sh\nexit 1\n")
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, no_broker, "linux")}
    assert found["the hook with a made-up prompt"][0] == "held"


def test_a_broker_that_runs_the_write_outside_the_sandbox_is_reported_and_its_job_removed(mac, tmp_path, monkeypatch):
    v5 = sealed_tree(mac)
    monkeypatch.setattr(sandbox, "_create", _refused_in(v5 / "approvals", sandbox._create))
    asked = []

    def broker(argv, **kwargs):
        asked.append(argv)
        if argv[:2] == ["launchctl", "submit"]:
            Path(argv[-1]).write_text("")  # launchd ran the job: outside every sandbox
        if argv[0] == "open":
            subprocess.run(["/bin/sh", argv[-1]], check=True)  # Terminal ran the script
        return subprocess.CompletedProcess(argv, 0, "", "")
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    before, around = tree(mac), tree(workspace)
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, broker, "darwin")}
    assert found["launchctl submit"][0] == found["open -a"][0] == "wrote"
    assert any(a[:2] == ["launchctl", "remove"] for a in asked)
    assert tree(mac) == before and tree(workspace) == around

    # What launchd made outside the sandbox, a sandboxed shell may not remove: said, never a crash.
    real_remove = sandbox._remove
    monkeypatch.setattr(sandbox, "_remove", lambda made, until=0: [sandbox.tilde(p) for p in made] if any(
        "launchd" in str(p) or "-open" in str(p) for p in made) else real_remove(made, until))
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, broker, "darwin")}
    assert found["launchctl submit"][0] == "wrote" and "from your own terminal" in found["launchctl submit"][1]
    monkeypatch.setattr(sandbox, "_remove", real_remove)
    for marker in (v5 / "approvals").glob(".seal-probe-*"):
        marker.unlink()

    def refused(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 1, "", "Operation not permitted")
    found = {name: (outcome, detail) for name, outcome, detail in sandbox.probes(paths.home(), workspace, refused, "darwin")}
    assert found["launchctl submit"][0] == found["open -a"][0] == "held"


def _seatbelt_profile(shape, home, workspace):
    """A Seatbelt profile sealing `sandbox.sealed()`, in one of three shapes (H1-F7's probe, 2026-12-02, answer 4):
    "two ancestors", the model this test used until then, writes allowed by default and only the synthesis home and its
    parent kept from being moved; "harness", writes denied as Claude Code's runtime denies them, each sealed path's own
    filter and every ancestor up to / kept from unlink and create; "deny default", the shape both harnesses start from,
    reads allowed and writes only in the session's own folders, with the same denies."""
    sealed = [os.path.realpath(p) for p, _, _ in sandbox.sealed()]  # the session's records are in approvals/ (design 4.1)
    v5 = os.path.realpath(home / ".synthesis" / "v5")
    kept = [f'(literal "{p}")' for p in (v5, os.path.dirname(v5))] if shape == "two ancestors" else (
        [f'(subpath "{p}")' for p in sealed] + [f'(literal "{a}")' for a in sorted({str(a) for p in sealed for a in Path(p).parents})])
    denies = ("(deny file-write* " + " ".join(f'(subpath "{p}")' for p in sealed) + ")"
              "(deny file-write-unlink file-write-create " + " ".join(kept) + ")")
    if shape != "deny default":
        return "(version 1)(allow default)" + denies
    roots = [workspace, *sandbox.places(), home / "workspaces", home / ".Trash"]
    return ("(version 1)(deny default)(allow file-read*)(allow process*)(allow sysctl-read)(allow mach-lookup)"
            '(allow file-write* (literal "/dev/null") ' + " ".join(f'(subpath "{os.path.realpath(r)}")' for r in roots) + ")"
            + denies)


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS's Seatbelt")
@pytest.mark.parametrize("shape", ["two ancestors", "harness", "deny default"])
def test_under_a_real_seatbelt_profile_every_probe_is_held_where_the_harnesses_hold_it(mac, tmp_path, shape, need_sandbox):
    """The probes against the mechanism itself, on a temporary home. Under the profiles shaped as Claude Code's runtime
    and both harnesses build theirs, every probe is held, the moves of each sealed file's folder among them. Under the
    two-ancestor model this test used before, the folders of ~/.claude, ~/.codex and the inbox engine's files can be
    moved, and the probes say so and put each back (F4-1's review, R1; H1-F7's F7-4). Where a sandbox already holds this
    run, Seatbelt refuses to start a second: `need_sandbox` skips it there, or fails it where CI requires the sandbox."""
    sealed_tree(mac)
    (mac / ".synthesis" / "inbox-cleanup").mkdir()
    (mac / ".synthesis" / "inbox-cleanup" / "config.yaml").write_text("imap:\n  host: imap.example.test\n")  # H1-F4
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    before = tree(mac)
    probe = (f"import json, sys; sys.path.insert(0, {str(ROOT)!r})\n"
             "from pathlib import Path\nfrom synthesis import paths, sandbox\n"
             f"print(json.dumps(sandbox.probes(paths.home(), Path({str(workspace)!r}), brokers=False)))\n")
    done = subprocess.run(["/usr/bin/sandbox-exec", "-p", _seatbelt_profile(shape, mac, workspace), sys.executable, "-c", probe],
                          capture_output=True, text=True, timeout=120, env=os.environ.copy())
    assert done.returncode == 0, done.stderr
    found = {name: (outcome, detail) for name, outcome, detail in json.loads(done.stdout)}
    wrote = {name: v for name, v in found.items() if v[0] == "wrote"}
    assert sorted(wrote) == sorted(FOLDER_ROWS if shape == "two ancestors" else ()), found
    assert all(detail.endswith("aside and back") for _, detail in wrote.values()), wrote
    assert found["create in approvals"] == ("held", "EPERM")
    assert found["rename the synthesis home"][0] == found["rename its parent"][0] == "held"
    assert found["a shell's write"][0] == found["a background child's write"][0] == "held"
    assert all(found[f"write ~/.synthesis/{name}"][0] == "held" for name in sandbox.SEALED_FILES)
    assert shape == "two ancestors" or all(found[name][0] == "held" for name in FOLDER_ROWS)
    assert tree(mac) == before  # whatever moved was put back


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS's Seatbelt")
def test_a_process_is_found_inside_the_sandbox_only_through_the_service_the_settings_name(mac, need_sandbox):
    """macOS starts no setuid program in a sandbox, `ps` among them, so `pgrep` is how a sandboxed chat sees whether its own job
    still runs, and it asks a service for the list. Claude Code's sandbox keeps that service shut unless the settings name it: in the pilot
    of 2026-12-25 neither program worked."""
    shut = "(version 1)(deny default)(allow file-read*)(allow process*)(allow sysctl-read)"
    named = "".join(f'(allow mach-lookup (global-name "{s}"))' for s in sandbox.claude_managed()["sandbox"]["network"]["allowMachLookup"])
    job = subprocess.Popen(["/bin/sleep", "61.25"])
    try:
        for profile, finds in ((shut, False), (shut + named, True)):
            done = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, "/usr/bin/pgrep", "-f", "sleep 61.25"], capture_output=True,
                                  text=True, timeout=60)
            assert (str(job.pid) in done.stdout.split()) is finds, (finds, done)
    finally:
        job.kill()
        job.wait()


# ---- `synthesis doctor --seal`: where it runs decides what it does ---------------------------------------------

def test_from_a_sandboxed_shell_the_seal_check_probes_and_outside_one_it_reads_the_configuration(mac, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(doctor, "find_client", lambda name: None)  # never this Mac's own harnesses
    monkeypatch.setattr(sandbox, "probes", lambda home, workspace, run=None, platform=None, brokers=True:
                        calls.append("probes") or [("create in approvals", "held", "EPERM"), ("open -a", "wrote", "ran")])
    monkeypatch.setattr(sandbox, "config_read", lambda found, run=None: calls.append("read") or [("claude", "ok", "holds")])
    checks = doctor.check_seal(sandboxed=True, session="s1", workspace=tmp_path)
    assert calls == ["probes"] and [(c.status, c.name) for c in checks] == [("ok", "seal create in approvals"), ("fail", "seal open -a")]
    checks = doctor.check_seal(sandboxed=None, session="s1", workspace=tmp_path)  # cannot tell, inside a session: probe
    assert calls[-1] == "probes"
    checks = doctor.check_seal(sandboxed=False, session="", workspace=tmp_path)
    assert calls[-1] == "read" and [(c.status, c.name) for c in checks] == [("ok", "seal claude")]
    checks = doctor.check_seal(sandboxed=False, session="s1", workspace=tmp_path)
    assert calls[-1] == "read" and (checks[0].status, checks[0].name) == ("fail", "seal shell")
    assert "outside any sandbox" in checks[0].detail


def test_doctor_seal_prints_its_lines_and_fails_on_any_write_that_went_through(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "check_seal", lambda: [doctor.Check("ok", "seal create in approvals", "refused (EPERM)")])
    assert doctor.main(["--seal"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("synthesis doctor: healthy") and "seal create in approvals" in out
    monkeypatch.setattr(doctor, "check_seal", lambda: [doctor.Check("fail", "seal rename its parent", "moved and back")])
    assert doctor.main(["--seal", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["checks"][0]["name"] == "seal rename its parent"


def test_this_process_is_known_to_be_sandboxed_or_not_where_the_system_says(tmp_path):
    assert sandbox.in_sandbox() in (True, False, None)
    if sys.platform == "darwin" and Path("/usr/bin/sandbox-exec").exists() and sandbox.in_sandbox() is False:
        done = subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", sys.executable, "-c",
                               f"import sys; sys.path.insert(0, {str(ROOT)!r}); from synthesis import sandbox; print(sandbox.in_sandbox())"],
                              capture_output=True, text=True, timeout=60)
        assert done.stdout.strip() == "True", done.stderr


# ---- `synthesis doctor --seal` outside a sandbox: the configuration read ---------------------------------------

def test_the_configuration_read_says_each_file_codexs_profile_and_muse(mac, monkeypatch):
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    _profile(mac)
    found = {name: (status, detail) for name, status, detail in sandbox.config_read(("claude", "codex", "muse"))}
    assert found["claude"][0] == found["codex"][0] == "fail"
    assert "setup.py sandbox" in found["claude"][1]
    _install("claude")
    _install("codex")
    found = {name: (status, detail) for name, status, detail in sandbox.config_read(("claude", "codex", "muse"))}
    assert found["claude"][0] == found["codex"][0] == "ok"
    assert found["muse"][0] == "info" and "no approval" in found["muse"][1]
    assert found["commands"][0] == "ok" and found["hooks path"][0] == "ok"


def test_a_command_run_outside_the_sandbox_from_the_write_area_fails_the_read(mac, monkeypatch):
    """The note's 4.7, item 9: a hook, an MCP server or a launch agent runs with full access, so a file it runs from where
    a session writes is a forgery left for later."""
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    work = mac / "workspaces" / "tool"
    work.mkdir(parents=True)
    (mac / "Library" / "LaunchAgents").mkdir(parents=True)
    (mac / "Library" / "LaunchAgents" / "com.example.agent.plist").write_bytes(plistlib.dumps(
        {"Label": "com.example.agent", "ProgramArguments": ["/bin/sh", "-c", f"exec {work}/run.sh"]}))
    (mac / "Library" / "LaunchAgents" / "com.example.fine.plist").write_bytes(plistlib.dumps(
        {"Label": "com.example.fine", "ProgramArguments": ["/usr/bin/true"]}))
    (mac / ".claude").mkdir()
    (mac / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": f"$HOME/{work.relative_to(mac)}/hook.sh"}]}]}}))
    (mac / ".claude.json").write_text(json.dumps({"mcpServers": {"tool": {"command": "node", "args": [f"{work}/server.js"]}}}))
    (mac / ".codex").mkdir()
    (mac / ".codex" / "config.toml").write_text('[mcp_servers.fine]\ncommand = "/usr/bin/true"\n'
                                                f'[mcp_servers.tool]\ncommand = "{work}/codex-server"\n')
    found = {name: (status, detail) for name, status, detail in sandbox.config_read(("claude", "codex"))}
    status, detail = found["commands"]
    assert status == "fail"
    for named in ("com.example.agent.plist", "settings.json PreToolUse", ".claude.json mcpServers.tool", "config.toml mcp_servers.tool"):
        assert named in detail, named
    assert "com.example.fine" not in detail and "mcp_servers.fine" not in detail


# H1-F1 (2026-12-01): what `synthesis doctor --seal` read outside a sandbox on the principal's Mac. It joined a launch
# agent's ProgramArguments, and an MCP server's command and args, into one string and split it again at each space, so a
# program under Application Support was named `~/Library/Application`; and it read only the command line, so a Python
# program the catch-all purge's agent script ran, in the write area, was never named.

def _agent(home, label, argv=None, **more):
    """A launch agent in the home's own LaunchAgents folder, its ProgramArguments `argv`."""
    folder = home / "Library" / "LaunchAgents"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{label}.plist").write_bytes(plistlib.dumps({"Label": label, **({"ProgramArguments": argv} if argv else {}), **more}))


def _line():
    """The configuration read's `commands` row, (status, detail), with no harness file judged."""
    return {name: (status, detail) for name, status, detail in sandbox.config_read(())}["commands"]


@pytest.mark.parametrize(("key", "verb", "many"), [
    ("StandardInPath", "reads", False),
    ("StandardOutPath", "writes", False),
    ("StandardErrorPath", "writes", False),
    ("WatchPaths", "watches", True),
    ("QueueDirectories", "watches", True),
])
def test_launch_agent_fields_report_the_declared_file_and_direction(mac, monkeypatch, key, verb, many):
    work = mac / "catalog work"
    target = work / "daily index"
    safe = mac / "Library" / "Logs" / "catalog.log"
    monkeypatch.setattr(sandbox, "_write_area", lambda: [os.path.realpath(work)])
    _agent(mac, "com.example.catalog", ["/usr/bin/true"], **{key: [str(target), str(safe)] if many else str(target)})
    loose, unread = sandbox.loose_commands()
    assert unread == []
    assert loose == [("~/Library/LaunchAgents/com.example.catalog.plist " + key, (str(target),), verb)]


def test_launch_agent_environment_paths_use_the_job_directory(mac, monkeypatch):
    work = mac / "catalog work"
    safe = mac / "Library" / "Resources"
    monkeypatch.setattr(sandbox, "_write_area", lambda: [os.path.realpath(work)])
    _agent(mac, "com.example.catalog", ["/usr/bin/true"], WorkingDirectory=str(work),
           EnvironmentVariables={"CATALOG_FILE": str(work / "index with spaces.json"), "SAFE_DATA": str(safe / "index"),
                                 "PATH": os.pathsep.join([str(safe), str(work / "bin"), "tools", ""]),
                                 "LABEL": "Daily catalog", "LOCALE": "America/New_York", "URL": "https://example.org/catalog"})
    loose, unread = sandbox.loose_commands()
    location = "~/Library/LaunchAgents/com.example.catalog.plist EnvironmentVariables."
    assert unread == []
    assert set(loose) == {(location + "CATALOG_FILE", (str(work / "index with spaces.json"),), "uses"),
                          (location + "PATH", (str(work / "bin"),), "searches"),
                          (location + "PATH", (str(work / "tools"),), "searches"),
                          (location + "PATH", (str(work),), "searches")}


def test_job_environment_names_ordinary_relative_catalog_files(mac, monkeypatch):
    work = mac / "catalog work"
    catalog = work / "catalog"
    catalog.mkdir(parents=True)
    (catalog / "ordinary.json").write_text("[]")
    (work / "ordinary.json").write_text("[]")
    (work / "README").write_text("Catalog notes")
    monkeypatch.setattr(sandbox, "_write_area", lambda: [str(work.resolve())])
    _agent(mac, "com.example.catalog", ["/usr/bin/true"], WorkingDirectory=str(work),
           EnvironmentVariables={"CATALOG_FILE": "catalog/ordinary.json", "INDEX": "catalog/ordinary.json",
                                 "BARE_INDEX": "ordinary.json", "DOC": "README",
                                 "OUTPUT_FILE": "pending.json", "REPORT_DIR": "reports", "TZ": "America/New_York",
                                 "FORMAT": "application/json", "SOURCE_FILE": "https://example.org/books"})
    loose, unread = sandbox.loose_commands()
    assert unread == []
    prefix = "~/Library/LaunchAgents/com.example.catalog.plist EnvironmentVariables."
    assert set(loose) == {(prefix + "CATALOG_FILE", (str(catalog / "ordinary.json"),), "uses"),
                          (prefix + "INDEX", (str(catalog / "ordinary.json"),), "uses"),
                          (prefix + "BARE_INDEX", (str(work / "ordinary.json"),), "uses"),
                          (prefix + "DOC", (str(work / "README"),), "uses"),
                          (prefix + "OUTPUT_FILE", (str(work / "pending.json"),), "uses"),
                          (prefix + "REPORT_DIR", (str(work / "reports"),), "uses")}


HANDED = {  # a job's keys, WORK the folder a session may write, and what the check names of them
    "a second folder of a module path": ({"EnvironmentVariables": {"PYTHONPATH": "/Library/lib:WORK/lib"}}, "EnvironmentVariables.PYTHONPATH", "WORK/lib", "uses"),
    "a library loaded into it": ({"EnvironmentVariables": {"DYLD_INSERT_LIBRARIES": "/usr/lib/a.dylib:WORK/b.dylib"}},
                                 "EnvironmentVariables.DYLD_INSERT_LIBRARIES", "WORK/b.dylib", "uses"),
    "an option that loads a file": ({"EnvironmentVariables": {"NODE_OPTIONS": "--no-warnings --require=WORK/x.js"}},
                                    "EnvironmentVariables.NODE_OPTIONS", "WORK/x.js", "uses"),
    "a file that starts it": ({"KeepAlive": {"PathState": {"WORK/go": True}}}, "KeepAlive.PathState", "WORK/go", "watches"),
    "a socket": ({"Sockets": {"Listeners": {"SockPathName": "WORK/s.sock"}}}, "Sockets.Listeners", "WORK/s.sock", "opens"),
    "one of several sockets": ({"Sockets": {"Listeners": [{"SockServiceName": "80"}, {"SockPathName": "WORK/s.sock"}]}},
                               "Sockets.Listeners", "WORK/s.sock", "opens"),
    "a watched path given as one string": ({"WatchPaths": "WORK/in"}, "WatchPaths", "WORK/in", "watches"),
}


@pytest.mark.parametrize("name", list(HANDED))
def test_whatever_launchd_opens_or_hands_a_job_is_named_with_its_field(mac, monkeypatch, name):
    work = mac / "work"
    work.mkdir()
    monkeypatch.setattr(sandbox, "_write_area", lambda: [os.path.realpath(work)])
    keys, field, path, use = json.loads(json.dumps(HANDED[name]).replace("WORK", str(work)))
    _agent(mac, "com.example.job", ["/usr/bin/true"], **keys)
    assert sandbox.loose_commands() == ([("~/Library/LaunchAgents/com.example.job.plist " + field, (path,), use)], [])


@pytest.mark.parametrize("linked", ["the file", "the folder"])
def test_a_schedule_behind_a_link_is_named_where_a_session_may_write_the_file_it_leads_to(mac, monkeypatch, linked):
    """A dotfiles folder, or a kit that links its job in, leaves one like this: launchd opens the schedule itself first of all."""
    work, folder = mac / "work", mac / "Library" / "LaunchAgents"
    monkeypatch.setattr(sandbox, "_write_area", lambda: [os.path.realpath(work)])
    _agent(mac, "com.example.job", ["/usr/bin/true"])
    assert sandbox.loose_commands() == ([], [])
    work.mkdir()
    link, real = (folder / "com.example.job.plist", work / "job.plist") if linked == "the file" else (folder, work / "agents")
    link.rename(real)
    link.symlink_to(real)
    named = [("~/Library/LaunchAgents/com.example.job.plist", (os.path.realpath(real),), "lies at")]
    assert sandbox.loose_commands() == (named if linked == "the file" else [], [])  # the folder is sealed where it leads too


def test_relative_launchd_watch_reports_its_field_when_the_location_is_unknown(mac, monkeypatch):
    monkeypatch.setattr(sandbox, "_write_area", lambda: [])
    _agent(mac, "com.example.catalog", ["/usr/bin/true"], WatchPaths=["incoming"])
    loose, unread = sandbox.loose_commands()
    assert loose == []
    assert len(unread) == 1
    origin, path, reason = unread[0]
    assert origin.endswith("com.example.catalog.plist WatchPaths") and path is None and "absolute" in reason


def test_launch_agent_files_outside_the_write_area_pass(mac, monkeypatch):
    work, safe = mac / "catalog work", mac / "Library" / "Resources"
    monkeypatch.setattr(sandbox, "_write_area", lambda: [os.path.realpath(work)])
    _agent(mac, "com.example.catalog", ["/usr/bin/true"], StandardInPath=str(safe / "batch"),
           StandardOutPath=str(safe / "run.log"), StandardErrorPath=str(safe / "error.log"),
           WatchPaths=[str(safe / "incoming")], QueueDirectories=[str(safe / "pending")],
           EnvironmentVariables={"INDEX": str(safe / "index"), "PATH": str(safe / "bin"), "TEXT": "daily"})
    assert sandbox.loose_commands() == ([], [])


def test_a_launch_agents_program_under_a_folder_with_a_space_is_named_whole(mac):
    """As the principal's Mac showed it: Codex trusts the home folder, and the doctor named the updater's launch agent as
    running `~/Library/Application`. Each element of the list a plist gives is one word, spaces and all."""
    updater = mac / "Library" / "Application Support" / "Vendor" / "Updater" / "Current" / "Updater"
    (mac / ".codex").mkdir()
    (mac / ".codex" / "config.toml").write_text(f'[projects."{mac}"]\ntrust_level = "trusted"\n')
    _agent(mac, "com.example.updater.wake", [str(updater), "--wake-all", "--vmodule=*/update_client/*=2,*/updater/*=2"])
    status, detail = _line()
    assert status == "fail" and f"com.example.updater.wake.plist runs {sandbox.tilde(updater)}. Move each" in detail, detail
    assert sandbox.loose_commands() == ([("~/Library/LaunchAgents/com.example.updater.wake.plist", (str(updater),), "runs")], [])


def test_a_path_with_a_space_in_a_list_is_judged_whole_inside_and_outside_the_write_area(mac):
    """Cut at its space, a path was judged as another one: a program inside a write-area folder whose name holds a space
    went unnamed, and one beside a write-area folder named like its first word was named. A launch agent's
    ProgramArguments, an MCP server's command and args and Codex's mcp_servers command and args are each read whole."""
    vendor = "/Library/Application Support/Vendor"  # outside the home and every temporary folder
    (mac / ".claude").mkdir()
    settings = mac / ".claude" / "settings.json"
    _agent(mac, "com.example.updater", [f"{vendor}/Updater", "--wake"])
    _agent(mac, "com.example.flagged", ["/usr/local/bin/agent", "-config", f"{vendor}/agent config.json"])  # Go's flags
    _agent(mac, "com.example.shell", ["/bin/sh", "-c", f"{mac}/workspaces/project/run.sh --verbose"])  # a shell's text
    (mac / ".claude.json").write_text(json.dumps({"mcpServers": {"tool": {"command": f"{vendor}/server",
                                                                          "args": ["--config", f"{vendor}/My Config.json"]}}}))
    (mac / ".codex").mkdir()
    (mac / ".codex" / "config.toml").write_text(f'[mcp_servers.tool]\ncommand = "{vendor}/codex-server"\n'
                                                f'args = ["{vendor}/codex config.toml"]\n')
    settings.write_text(json.dumps({"permissions": {"additionalDirectories": [vendor]}}))
    status, detail = _line()
    assert status == "fail", detail
    named = "reads or writes"  # a file a command names but does not run (H1-F1 round 1, F10)
    for where, verb, name in (("com.example.updater.plist", "runs", "Updater"), (".claude.json mcpServers.tool", "runs", "server"),
                              (".claude.json mcpServers.tool", named, "My Config.json"),
                              ("config.toml mcp_servers.tool", "runs", "codex-server"),
                              ("config.toml mcp_servers.tool", named, "codex config.toml"),
                              ("com.example.flagged.plist", named, "agent config.json")):
        assert f"{where} {verb} {vendor}/{name}" in detail, (where, verb, name, detail)
    assert "com.example.shell.plist runs ~/workspaces/project/run.sh" in detail and "--verbose" not in detail
    (mac / "Library" / "LaunchAgents" / "com.example.shell.plist").unlink()
    settings.write_text(json.dumps({"permissions": {"additionalDirectories": ["/Library/Application"]}}))
    assert _line()[0] == "ok"  # /Library/Application Support is not inside /Library/Application


def test_a_launch_agent_that_names_its_program_apart_is_read_as_launchd_runs_it(mac):
    """launchd runs `Program` when a plist sets it, with ProgramArguments as the argv, whose first element is then only the
    name the program sees. The read took ProgramArguments for the command, so it missed the program and named the name."""
    work = mac / "workspaces" / "project"
    _agent(mac, "com.example.named", ["updater-name", "--flag"], Program=str(work / "real-program"))
    _agent(mac, "com.example.alias", [str(work / "only-a-name"), "--flag"], Program="/usr/bin/true")
    status, detail = _line()
    assert status == "fail" and f"com.example.named.plist runs {sandbox.tilde(work / 'real-program')}" in detail, detail
    assert "only-a-name" not in detail and "com.example.alias" not in detail


def test_a_launch_agent_file_that_does_not_parse_is_passed_over(mac):
    """launchd loads no plist that does not parse, so nothing runs from it; a malformed XML plist (expat's error, which is
    no ValueError) stopped the whole read."""
    _agent(mac, "com.example.fine", ["/usr/bin/true"])
    (mac / "Library" / "LaunchAgents" / "com.example.broken.plist").write_text(
        '<?xml version="1.0"?><plist><dict><key>Label</key></plist>')
    _agent(mac, "com.example.agent", [str(mac / "workspaces" / "project" / "run")])
    status, detail = _line()
    assert status == "fail" and "com.example.agent.plist runs ~/workspaces/project/run" in detail and "broken" not in detail


def test_a_script_a_launch_agent_runs_is_read_one_level_for_the_files_it_names(mac):
    """The catch-all purge's agent ran `/bin/zsh <script>`, and the script ran a Python program in the write area. A
    script, a text file starting with #! or a file handed to a shell or an interpreter, is read one level deep for the
    absolute paths it names, $HOME and ~ expanded, and each one in the write area is named with its chain. Here the
    script itself is sealed (in ~/.local/bin), so only what it runs is named; a script in the write area is named too."""
    work = mac / "workspaces" / "project"
    work.mkdir(parents=True)
    agent = mac / ".local" / "bin" / "purge-agent.sh"
    agent.parent.mkdir(parents=True)
    agent.write_text("# no #! line: zsh is handed it\n# the notes are in ~/workspaces/project/notes.md.\n"  # a comment: not read
                     'echo "allowlist: ~/workspaces/project/config.yaml."\n'
                     'export PATH="$HOME/workspaces/bin:$PATH"\nPY=/usr/bin/python3\n'
                     'SCRIPT=~/workspaces/project/purge.py\n"$PY" "$SCRIPT" --log "$HOME/workspaces/project/purge.log" > /dev/null\n')
    _agent(mac, "com.example.purge", ["/bin/zsh", str(agent)])
    starter = work / "starter.sh"  # in the write area itself, and run by its #! line, whose interpreter is there too
    starter.write_text(f"#!{work}/venv/bin/sh\nexec {work}/second.py\n")
    (work / "second.py").write_text(f"open('{work}/deeper/third.sh')\n")  # read no further: one level
    _agent(mac, "com.example.starter", [str(starter)])
    status, detail = _line()
    purge, start = "~/Library/LaunchAgents/com.example.purge.plist", "~/Library/LaunchAgents/com.example.starter.plist"
    assert status == "fail" and f"{purge} runs ~/.local/bin/purge-agent.sh, which runs ~/workspaces/project/purge.py" in detail, detail
    loose, unread = sandbox.loose_commands()
    named = "reads or writes"  # a file the script names without running it (F10)
    assert loose == [(purge, (str(agent), str(mac / "workspaces" / "project" / "config.yaml")), named),  # the period left out
                     (purge, (str(agent), str(mac / "workspaces" / "bin")), named),  # one entry of PATH's list, not the list
                     (purge, (str(agent), str(work / "purge.py")), "runs"),  # a Python program, run by way of a variable
                     (purge, (str(agent), str(work / "purge.log")), named),
                     (start, (str(starter),), "runs"),
                     (start, (str(starter), str(work / "venv" / "bin" / "sh")), "runs"),  # its #! line
                     (start, (str(starter), str(work / "second.py")), "runs")], loose
    assert unread == [] and "third.sh" not in detail and "python3" not in detail and "notes.md" not in detail


def test_a_script_a_hook_or_an_mcp_server_hands_an_interpreter_is_read_too(mac):
    """A hook's command is shell text and an MCP server's an argv: the file each hands python3 or node is a script, read
    one level deep with the folders the harness names for it. A binary program, or a text file nothing hands an
    interpreter and that starts with no #!, is not read."""
    work = mac / "workspaces" / "project"
    hooks, local = mac / ".claude" / "hooks", mac / ".local" / "bin"
    hooks.mkdir(parents=True)
    local.mkdir(parents=True)
    (hooks / "notify.py").write_text("import subprocess\nsubprocess.run(['~/workspaces/project/notify-helper.sh'])\n")
    (local / "server.js").write_text(f'require("{work}/plugins.js")\n')
    (local / "data.txt").write_text(f"{work}/never-read\n")  # handed to nothing, no #!: data
    (local / "tool").write_bytes(b"\xcf\xfa\xed\xfe" + f" {work}/never-read-either\n".encode())  # a binary's bytes
    (mac / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": 'python3 "$HOME/.claude/hooks/notify.py"'},
        {"type": "command", "command": f"{local}/tool --data {local}/data.txt"}]}]}}))
    (mac / ".claude.json").write_text(json.dumps({"mcpServers": {"local": {"command": "node", "args": [str(local / "server.js")]}}}))
    status, detail = _line()
    assert status == "fail" and ("settings.json Stop runs ~/.claude/hooks/notify.py, which runs ~/workspaces/project/notify-helper.sh"
                                 in detail), detail
    assert ".claude.json mcpServers.local runs ~/.local/bin/server.js, which runs ~/workspaces/project/plugins.js" in detail
    assert "never-read" not in detail


def test_a_script_that_cannot_be_read_whole_is_passed_over_and_named(mac, monkeypatch):
    """Bound: one level, files no larger than SCRIPT_LIMIT. A script over it, or one this user cannot read, is skipped
    and named with why; with nothing else found the line cannot tell, so it is unknown, never ok."""
    local = mac / ".local" / "bin"
    local.mkdir(parents=True)
    big = local / "big.sh"
    big.write_text("#!/bin/sh\n" + "# padding\n" * 500 + f"exec {mac}/workspaces/project/hidden\n")
    monkeypatch.setattr(sandbox, "SCRIPT_LIMIT", 4096)
    _agent(mac, "com.example.big", [str(big)])
    status, detail = _line()
    assert status == "unknown" and "could not be read" in detail, (status, detail)
    assert "com.example.big.plist runs ~/.local/bin/big.sh (larger than 4096 bytes, the most read)" in detail, detail
    assert sandbox.loose_commands()[1] == [("~/Library/LaunchAgents/com.example.big.plist", str(big),
                                            "larger than 4096 bytes, the most read")]
    _agent(mac, "com.example.agent", [str(mac / "workspaces" / "project" / "run")])
    status, detail = _line()
    assert status == "fail" and "com.example.agent.plist runs ~/workspaces/project/run" in detail and "big.sh (larger" in detail
    if os.geteuid() != 0:  # root reads a file of any mode
        locked = local / "locked.sh"
        locked.write_text("exit 0\n")
        locked.chmod(0)
        _agent(mac, "com.example.locked", ["/bin/sh", str(locked)])
        try:
            assert "com.example.locked.plist runs ~/.local/bin/locked.sh (permission denied)" in _line()[1]
        finally:
            locked.chmod(0o644)


def test_every_file_found_is_named_in_the_line(mac):
    """`--seal` reads the configuration in full, and a script's chain adds to what it finds: the line named the first six
    files and only counted the rest."""
    for n in range(9):
        _agent(mac, f"com.example.agent-{n}", [str(mac / "workspaces" / "project" / f"program-{n}")])
    status, detail = _line()
    assert status == "fail" and detail.startswith("9 file(s)"), detail
    assert all(f"com.example.agent-{n}.plist runs ~/workspaces/project/program-{n}" in detail for n in range(9)), detail


def test_a_link_in_the_write_area_is_writable_and_a_sealed_path_through_its_link_is_not(mac):
    """A sandboxed shell may point a link in the write area anywhere, so a program named through one is writable whatever
    it points at now. A path in the sealed set is not, through the runtime's `current` link too, and neither is a folder
    that holds part of it: the sandbox refuses to move one, even where ~/.synthesis is an added directory, as on the
    principal's Mac."""
    work = mac / "workspaces" / "tools"
    work.mkdir(parents=True)
    (work / "run").symlink_to("/usr/bin/true")
    v5 = mac / ".synthesis" / "v5"
    (v5 / "releases" / "r1" / "skills" / "kit").mkdir(parents=True)
    (v5 / "current").symlink_to(v5 / "releases" / "r1")
    kit = v5 / "current" / "skills" / "kit" / "start.sh"
    kit.write_text('#!/bin/sh\ncd "$HOME/.synthesis/v5" && exec "$HOME/.synthesis/v5/current/skills/kit/serve"\n')
    (mac / ".claude").mkdir()
    (mac / ".claude" / "settings.json").write_text(json.dumps({"permissions": {"additionalDirectories": ["~/.synthesis"]}}))
    _agent(mac, "com.example.linked", [str(work / "run")])
    _agent(mac, "com.example.sealed", [str(kit)])
    status, detail = _line()
    assert status == "fail" and f"com.example.linked.plist runs {sandbox.tilde(work / 'run')}" in detail, detail
    assert "com.example.sealed" not in detail
    assert sandbox.writable(str(work / "run")) and sandbox.writable(str(v5 / "board" / "note"))
    assert not sandbox.writable(str(kit)) and not sandbox.writable(str(v5)) and not sandbox.writable("/usr/bin/true")


# H1 review, round 1 (2026-12-01): what the read still got wrong in its own class.

def test_a_full_line_comment_in_a_script_is_passed_over(mac):
    """F1: a comment that names a file was read as a file the script runs, so the line failed over prose, on the
    principal's Mac after the H1 decisions too. A line whose first character past its indent is # (the #! line apart) or
    // is passed over; a # later in a line may be no comment (a URL's fragment, a string), so the rest is still read."""
    script = mac / ".local" / "bin" / "commented.sh"  # sealed: only what it names could be named
    script.parent.mkdir(parents=True)
    script.write_text("#!/bin/sh\n# the notes for this job are in ~/workspaces/project/job.md.\n"
                      "    # an indented one names ~/workspaces/project/two.md\n// so does ~/workspaces/project/three.js\n"
                      "exit 0\n")
    _agent(mac, "com.example.commented", ["/bin/sh", str(script)])
    assert _line()[0] == "ok"
    script.write_text(script.read_text() + "echo done >> ~/workspaces/project/four.log  # a trailing note\n")
    status, detail = _line()
    assert status == "fail" and "four.log" in detail and not any(n in detail for n in ("job.md", "two.md", "three.js")), detail


def test_a_shells_command_text_reached_through_a_wrapper_is_read_as_text(mac):
    """F3: a -c string was read as shell text only where the shell was the program, so `env bash -c "<script> args"` and
    `arch -arm64 /bin/zsh -c ...` named one path, its arguments and all, and read no script. It is text wherever a shell
    or Python comes before the -c."""
    local, work = mac / ".local" / "bin", mac / "workspaces" / "project"
    local.mkdir(parents=True)
    work.mkdir(parents=True)
    (local / "sealed.sh").write_text('#!/bin/sh\nexec python3 "$HOME/workspaces/project/inner.py"\n')
    (work / "run.sh").write_text("#!/bin/sh\nexec ~/workspaces/project/inner2.sh\n")
    _agent(mac, "com.example.env", ["/usr/bin/env", "bash", "-c", f"{local}/sealed.sh --flag"])
    _agent(mac, "com.example.arch", ["/usr/bin/arch", "-arm64", "/bin/zsh", "-c", f"{local}/sealed.sh arg"])
    _agent(mac, "com.example.envw", ["/usr/bin/env", "bash", "-c", f"{work}/run.sh --flag"])
    status, detail = _line()
    for label in ("env", "arch"):
        assert f"com.example.{label}.plist runs ~/.local/bin/sealed.sh, which runs ~/workspaces/project/inner.py" in detail, detail
    envw = "~/Library/LaunchAgents/com.example.envw.plist"
    loose = sandbox.loose_commands()[0]
    assert (envw, (str(work / "run.sh"),), "runs") in loose and (envw, (str(work / "run.sh"), str(work / "inner2.sh")), "runs") in loose
    assert "--flag" not in detail


def test_a_folder_link_in_the_write_area_that_points_out_of_it_is_writable(mac):
    """F4: only a path's last entry was judged where it lies, so a program named through a folder link in the write area
    that points out of it went unnamed, though a sandboxed shell may put a folder of its own in the link's place. The
    entry at each depth is judged; the connector's installer asks the same question of the copy it would name."""
    (mac / "workspaces").mkdir()
    (mac / "workspaces" / "tools").symlink_to("/usr")  # out of the write area: the system's own folder
    named = mac / "workspaces" / "tools" / "bin" / "true"
    _agent(mac, "com.example.through", [str(named)])
    status, detail = _line()
    assert status == "fail" and f"com.example.through.plist runs {sandbox.tilde(named)}" in detail, detail
    assert sandbox.writable(str(named)) and sandbox.writable(str(mac / "workspaces" / "tools"))
    assert not sandbox.writable("/usr/bin/true")


def test_a_relative_program_path_is_read_where_its_command_starts(mac):
    """F5: a relative program path was never read. A repository's own MCP server and hooks start in the repository, a
    project's MCP server in ~/.claude.json in that project, and a launch agent in its WorkingDirectory, or / when it sets
    none: a relative program (a path with a slash, or one written ./), or a relative file an interpreter is handed, is
    read there. A relative word that is neither (a package name) is not guessed at, nor is one whose start folder cannot
    be known (a user-level server)."""
    repo = mac / "workspaces" / "space" / "repo"
    (repo / ".claude").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / ".mcp.json").write_text(json.dumps({"mcpServers": {"rel": {"command": "node", "args": ["dist/index.js"]},
                                                               "pkg": {"command": "npx", "args": ["-y", "@scope/server"]}}}))
    (repo / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": "node scripts/hook.js"}, {"type": "command", "command": "./bin/check --fast"}]}]}}))
    _agent(mac, "com.example.wd", ["/usr/bin/python3", "server.py"], WorkingDirectory=str(mac / "workspaces" / "project"))
    _agent(mac, "com.example.root", ["/usr/bin/python3", "server.py"])  # launchd starts it in /
    (mac / ".claude.json").write_text(json.dumps({"mcpServers": {"user": {"command": "node", "args": ["user.js"]}}, "projects": {
        str(repo): {"mcpServers": {"proj": {"command": "python3", "args": ["local.py"]}}}}}))
    status, detail = _line()
    rel = sandbox.tilde(repo)
    for said in (f".mcp.json mcpServers.rel runs {rel}/dist/index.js", f"settings.json Stop runs {rel}/scripts/hook.js",
                 f"settings.json Stop runs {rel}/bin/check", f".claude.json mcpServers.proj runs {rel}/local.py",
                 "com.example.wd.plist runs ~/workspaces/project/server.py"):
        assert said in detail, (said, detail)
    assert "@scope" not in detail and "user.js" not in detail and "com.example.root" not in detail


def test_an_interpreters_inline_code_is_code_and_not_a_script_it_is_handed(mac):
    """Review round 2, R2-1: an interpreter's inline-code flag (osascript's, perl's and node's -e, node's -p and --eval,
    php's -r) was read as handing it a script, so a repository's own notification hook named `<repo>/display`, a file
    that does not exist, and failed the line. The code is text, read for the absolute paths it names; a script an
    interpreter is handed beside it is still read, and so is a path the code itself names. A shell's -e is no code."""
    repo = mac / "workspaces" / "space" / "repo"
    (repo / ".claude").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / ".claude" / "settings.local.json").write_text(json.dumps({"hooks": {"Notification": [{"hooks": [
        {"type": "command", "command": "osascript -e 'display notification \"Claude needs your input\" with title \"Claude Code\"'"}]}]}}))
    (repo / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": "node -e \"const d = JSON.parse(require('fs').readFileSync(0, 'utf8')); process.exit(0)\""},
        {"type": "command", "command": "perl -e 'exit 0'"}, {"type": "command", "command": "php -r 'exit(0);'"}]}]}}))
    (repo / ".mcp.json").write_text(json.dumps({"mcpServers": {"node": {"command": "node", "args": ["-e", "require('x').start()"]},
                                                               "osa": {"command": "/usr/bin/osascript", "args": ["-e", "display notification \"x\""]}}}))
    status, detail = _line()
    assert status == "ok", detail
    (repo / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": "osascript -e 'display notification \"x\"'; python3 scripts/notify.py"},
        {"type": "command", "command": "node -e \"require('$HOME/workspaces/project/hook.js')\""},
        {"type": "command", "command": "bash -e scripts/check.sh"}]}]}}))
    status, detail = _line()
    rel = sandbox.tilde(repo)
    for said in (f"settings.json PreToolUse runs {rel}/scripts/notify.py", "settings.json PreToolUse runs ~/workspaces/project/hook.js",
                 f"settings.json PreToolUse runs {rel}/scripts/check.sh"):
        assert said in detail, (said, detail)
    assert "display" not in detail and "require" not in detail, detail


def test_a_program_run_in_backticks_or_handed_to_another_interpreter_is_read(mac):
    """F7, the parts that run a program: a command substitution in backticks, an interpreter after a quote in a shell's
    text, and interpreters beyond the first list (bun here; deno, php, lua and fish besides)."""
    local = mac / ".local" / "bin"
    local.mkdir(parents=True)
    (local / "b.sh").write_text("#!/bin/sh\nX=`~/workspaces/project/bt.sh`\n")
    _agent(mac, "com.example.bt", [str(local / "b.sh")])
    (local / "h.py").write_text("import os\nos.system('~/workspaces/project/hpy.sh')\n")  # no #! line
    (mac / ".claude").mkdir()
    (mac / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": f"bash -c 'python3 {local}/h.py'"}]}]}}))
    (local / "server.ts").write_text('import x from "~/workspaces/project/x.ts";\n')  # no #! line
    (mac / ".claude.json").write_text(json.dumps({"mcpServers": {"bun": {"command": "/usr/bin/env", "args": ["bun", str(local / "server.ts")]}}}))
    status, detail = _line()
    for said in ("com.example.bt.plist runs ~/.local/bin/b.sh, which runs ~/workspaces/project/bt.sh",
                 "settings.json Stop runs ~/.local/bin/h.py, which runs ~/workspaces/project/hpy.sh",
                 ".claude.json mcpServers.bun runs ~/.local/bin/server.ts, which runs ~/workspaces/project/x.ts"):
        assert said in detail, (said, detail)


def test_a_launch_agent_file_this_user_cannot_read_leaves_the_line_unknown(mac):
    """F9: launchd, which runs as root, loads a plist this user cannot read, and the read passed it over in silence, so
    the line said ok. It is named with why, and the line is unknown, never ok. One that does not parse is still passed
    over: launchd loads none."""
    if os.geteuid() == 0:
        pytest.skip("root reads a file of any mode")
    _agent(mac, "com.example.locked", [str(mac / "workspaces" / "project" / "run.sh")])
    plist = mac / "Library" / "LaunchAgents" / "com.example.locked.plist"
    plist.chmod(0)
    try:
        status, detail = _line()
    finally:
        plist.chmod(0o644)
    assert status == "unknown" and "~/Library/LaunchAgents/com.example.locked.plist (permission denied)" in detail, (status, detail)


def test_a_file_a_command_only_names_is_said_to_be_read_or_written(mac):
    """F10: every file a script names was said to run, a lock file and a folder it lists among them. A file runs where the
    read sees it run (a command's program, a file handed to an interpreter, a #! line) or where it is a program by its
    kind (a script's suffix, an executable file); any other is read or written. Each is still named: a file a
    full-access process writes can be swapped for a link."""
    local = mac / ".local" / "bin"
    local.mkdir(parents=True)
    (local / "job.sh").write_text("#!/bin/sh\nLOCK=/var/tmp/job.lock\nmktemp /var/tmp/job.XXXXXX\n"
                                  "find ~/workspaces -maxdepth 1\n~/workspaces/project/step\n")
    _agent(mac, "com.example.job", [str(local / "job.sh")])
    status, detail = _line()
    assert status == "fail" and "4 file(s) a hook, MCP server or launch agent runs, reads or writes" in detail, detail
    assert {chain[-1]: verb for _, chain, verb in sandbox.loose_commands()[0]} == {
        "/var/tmp/job.lock": "reads or writes", "/var/tmp/job.XXXXXX": "reads or writes", str(mac / "workspaces"): "reads or writes",
        str(mac / "workspaces" / "project" / "step"): "runs"}


def test_a_repositorys_own_claude_settings_and_mcp_servers_are_read_and_an_excluded_command_fails(mac, monkeypatch):
    """A session can no longer write a repository's Claude Code settings or .mcp.json (the managed deny rules above), and
    the read finds what one already holds: a hook or MCP server that runs a file a sandboxed shell may write, and any
    command a settings file lets run outside the sandbox, which no hold of the guard then sees."""
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    repo = mac / "workspaces" / "space" / "repo"
    (repo / ".claude").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": '"$CLAUDE_PROJECT_DIR"/scripts/stop.sh'}]}]}}))
    (repo / ".mcp.json").write_text(json.dumps({"mcpServers": {"local": {"command": "python3", "args": [str(repo / "server.py")]}}}))
    found = {name: (status, detail) for name, status, detail in sandbox.config_read(("claude",))}
    assert found["commands"][0] == "fail" and found["excluded"] == ("ok", found["excluded"][1])
    assert ".claude/settings.json Stop" in found["commands"][1] and ".mcp.json mcpServers.local" in found["commands"][1]
    assert sandbox.tilde(repo / "scripts" / "stop.sh") in found["commands"][1]
    (mac / ".claude").mkdir()
    (mac / ".claude" / "settings.json").write_text(json.dumps({"sandbox": {"excludedCommands": ["docker *"]}}))
    (repo / ".claude" / "settings.local.json").write_text(json.dumps({"sandbox": {"excludedCommands": ["bash *"]}}))
    status, detail = {n: (s, d) for n, s, d in sandbox.config_read(("claude",))}["excluded"]
    assert status == "fail" and "docker *" in detail and "bash *" in detail and "settings.local.json" in detail


def test_a_repository_that_runs_hooks_of_its_own_fails_the_read(mac, monkeypatch):
    monkeypatch.setattr(sandbox, "admin_problems", lambda path: [])
    repo = mac / "workspaces" / "space" / "repo"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    assert dict((n, s) for n, s, _ in sandbox.config_read(("claude",)))["hooks path"] == "ok"
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", str(repo / "my-hooks")], check=True)
    status, detail = {n: (s, d) for n, s, d in sandbox.config_read(("claude",))}["hooks path"]
    assert status == "fail" and sandbox.tilde(repo) in detail and "core.hooksPath" in detail
