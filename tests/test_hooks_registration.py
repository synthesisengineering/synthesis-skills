"""R8: hooks fire only where they protect something, and every send tool is matched.

2026-10-14: the matcher listed send-shaped connector names, so `createJiraIssue` and every other tool the guard
recognizes by what it does never reached it, and Edit and Write (which could write a send window by hand) were
never checked. Every connector tool and every file-edit tool now reaches the guard; built-in reads do not."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from synthesis import doctor, guards

ROOT = Path(__file__).resolve().parents[1]
HOOKS = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]
MUSE_HOOKS = json.loads((ROOT / ".muse-plugin" / "plugin.json").read_text())["capabilities"]["hooks"]


def test_only_the_four_needed_events_are_registered():
    assert set(HOOKS) == {"SessionStart", "UserPromptSubmit", "PreToolUse", "Stop"}


@pytest.mark.parametrize("tool", sorted(guards.SHELL_TOOLS) + ["mcp__slack__slack_send_message",
                                                                 "mcp__workspace-mcp__draft_gmail_message",
                                                                 "mcp__d01c6c5a__reply", "mcp__apple-mail__send_email",
                                                                 "mcp__apple-calendar__create_event",
                                                                 "mcp__workspace-mcp__manage_event",
                                                                 "mcp__3cd455d4__respond_to_event",
                                                                 "mcp__workspace-mcp__manage_out_of_office",
                                                                 "mcp__7512aea3__share_file",
                                                                 "mcp__workspace-mcp__set_drive_file_permissions",
                                                                 "mcp__85ff0050-6527__createJiraIssue",
                                                                 "mcp__atlassian__addCommentToJiraIssue",
                                                                 "mcp__github__create_pull_request",
                                                                 "mcp__c3621cad__notion-create-comment",
                                                                 "mcp__workspace-mcp__manage_document_comment",
                                                                 "mcp__computer-use__computer_batch",
                                                                 "mcp__computer-use__app_click",
                                                                 "mcp__claude-in-chrome__browser_batch"]
                         + sorted(guards.FILE_TOOLS) + sorted(guards.STDIN_TOOLS))
def test_guarded_tools_reach_the_hook(tool):
    assert re.fullmatch(HOOKS["PreToolUse"][0]["matcher"], tool)


@pytest.mark.parametrize("tool", ["Read", "Grep", "Glob", "LS", "WebFetch", "WebSearch", "TodoWrite"])
def test_built_in_reads_never_start_the_hook(tool):
    assert not re.fullmatch(HOOKS["PreToolUse"][0]["matcher"], tool)


# ---- a guard that cannot answer (5.21.0) ------------------------------------------------------------------------------
# Claude Code lets a call through when its PreToolUse hook times out, crashes, prints output it cannot read or cannot
# start (the stable hook missing), unless the handler sets "onFailure": "block", which it honors from 2.1.295. Each
# harness reads its hooks differently, so what each reads was probed in homes of their own on 2026-11-14 (Claude Code
# 2.1.316 and 2.1.293, Codex 0.167.0-alpha.4.1, Muse 1.4.20).

def test_in_claude_code_a_guard_that_cannot_answer_holds_the_call():
    handlers = [handler for group in HOOKS["PreToolUse"] for handler in group["hooks"]]
    assert handlers and all(handler.get("onFailure") == "block" for handler in handlers)


def test_no_other_event_blocks_on_a_hook_failure():
    """Holding a person's prompt or a session's start on a hook failure costs more than it protects, and Claude Code
    ignores the setting on Stop."""
    assert [event for event, groups in HOOKS.items() if event != "PreToolUse"
            for group in groups for handler in group["hooks"] if "onFailure" in handler] == []


def test_codex_reads_every_hook_of_the_shared_file_and_hashes_the_guards_setting_from_0_173():
    """Codex reads all of a hooks.json or none of it, and reads all four with the field. Before 0.173.0-alpha.3 its
    handler had no such field and ignored it (no deny_unknown_fields), so it hashed the guard as without it; from then
    it keeps the field in the handler it hashes (codex-rs PR 62831, A54), so the guard's hash changes with an upgrade
    across it, and the hooks without the field hash alike on both sides."""
    group = HOOKS["PreToolUse"][0]
    guard = group["hooks"][0]
    assert guard.get("onFailure") == "block" and doctor.codex_hooks_problem({"hooks": HOOKS}) == ""
    without = {key: value for key, value in guard.items() if key != "onFailure"}
    for before in ("0.171.0-alpha.13.2", "0.172.0", "0.173.0-alpha.2"):
        assert doctor.codex_hook_hash("PreToolUse", group["matcher"], guard, before) == \
            doctor.codex_hook_hash("PreToolUse", group["matcher"], without, before)
    for since in ("0.173.0-alpha.3", "0.173.0", "0.174.0-alpha.17"):
        assert doctor.codex_hook_hash("PreToolUse", group["matcher"], guard, since) != \
            doctor.codex_hook_hash("PreToolUse", group["matcher"], without, since)
    for event in ("SessionStart", "UserPromptSubmit", "Stop"):
        hook, matcher = HOOKS[event][0]["hooks"][0], HOOKS[event][0].get("matcher")
        assert doctor.codex_hook_hash(event, matcher, hook, "0.171.0") == doctor.codex_hook_hash(event, matcher, hook, "0.173.0")


def test_codex_loads_no_hook_of_the_plugins_own_while_claude_code_and_muse_read_theirs():
    """A47 (2026-12-02): Codex's Hooks panel listed the plugin's four copies, needing review and switched off, beside the
    user-level declaration that ran; a default install had only those copies, and every release broke their trust (Codex
    fingerprints the whole plugin folder), so the guard was off in Codex after each release until it was approved again.
    Codex reads one manifest, and a `hooks` there replaces its default reading of hooks/hooks.json: an inline object with
    no events gives no plugin hook at all, while null, [] and "" fall back to the file (codex-rs core-plugins
    manifest.rs, loader.rs, 0.150.0 to 0.173.0). So the Codex manifest says exactly `{}`, and the declaration setup
    writes in Codex's own hooks.json is the only copy there. Claude Code reads hooks/hooks.json by its place, and Muse
    its own manifest: neither reads the Codex one."""
    codex = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text())
    assert "hooks" in codex and type(codex["hooks"]) is dict and codex["hooks"] == {}
    assert "hooks" not in json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
    assert len(MUSE_HOOKS) == 4 and set(HOOKS) == set(doctor.EVENTS)


def test_only_the_session_start_hands_the_stable_hook_the_plugins_folder(tmp_path):
    """Each command as a harness runs it, with a stand-in stable hook that prints the words it is given. The plugin's
    session start hands it the plugin's folder, from which a first run installs the runtime; its other three hand their
    event alone, as the four of the user-level declaration do. (Each of the plugin's copies had named the folder so that
    a copy in Codex knew itself, A41; the copies are gone from Codex, A47, and the folder with them.)"""
    home = tmp_path / "home"
    stand_in = home / ".synthesis" / "v5" / "bin" / "synthesis-hook"
    stand_in.parent.mkdir(parents=True)
    stand_in.write_text('#!/bin/sh\ncat >/dev/null\nfor word in "$@"; do echo "$word"; done\n')
    stand_in.chmod(0o755)
    folder = tmp_path / "the plugin's folder"  # a space and a quote, as a home's name may hold them
    env = {**os.environ, "HOME": str(home), "CLAUDE_PLUGIN_ROOT": str(folder)}

    def words(command):
        done = subprocess.run(["/bin/sh", "-c", command], input="{}", capture_output=True, text=True, env=env, timeout=20)
        assert done.returncode == 0, done.stderr
        return done.stdout.splitlines()
    declared = doctor.codex_user_declaration({"hooks": HOOKS})
    for event, arg in doctor.EVENTS.items():
        assert words(HOOKS[event][0]["hooks"][0]["command"]) == [arg] + [str(folder)] * (event == "SessionStart"), event
        assert words(declared[event][0]["hooks"][0]["command"]) == [arg], event


def test_a_hook_given_a_folder_in_codexs_plugin_cache_judges_the_call(isolated_home, tmp_path, monkeypatch):
    """With no copy of the plugin's hooks in Codex (A47), nothing is left for a copy to stand down from (A41): a hook
    handed a folder in Codex's plugin cache, with a session recorded in Codex's own sessions folder and a user-level
    synthesis hook declared, judges the call as every hook does, whatever a proof of the user-level copy would say."""
    import contextlib
    import io
    from unittest import mock
    from synthesis import codex, hook
    home = Path(os.environ["CODEX_HOME"])
    folder = home / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.41.0"
    (folder / "hooks").mkdir(parents=True)
    (folder / "hooks" / "hooks.json").write_text(json.dumps({"hooks": HOOKS}))
    (home / "hooks.json").write_text(json.dumps({"hooks": doctor.codex_user_declaration({"hooks": HOOKS})}))
    record = home / "sessions" / "2026" / "12" / "02" / "rollout-2026-12-02T09-00-00-0a1b2c3d.jsonl"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"type": "session_meta", "payload": {"id": "0a1b2c3d", "cli_version": "0.171.0"}}) + "\n")
    monkeypatch.setattr(codex, "stands_down", lambda *given: True, raising=False)  # were there a proof, it would pass
    payload = {"session_id": "0a1b2c3d", "transcript_path": str(record), "hook_event_name": "PreToolUse", "cwd": str(tmp_path),
               "tool_name": "Bash", "tool_input": {"command": "rm -rf ~"}, "tool_use_id": "call_a47"}
    out = io.StringIO()
    with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), contextlib.redirect_stdout(out):
        assert hook.main(["hook.py", "pre-tool-use", str(folder)]) == 0
    assert json.loads(out.getvalue())["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_muse_reads_its_own_manifest_whose_hooks_carry_only_fields_it_accepts():
    """Muse reads .muse-plugin/plugin.json alone (it ignores the other manifests and hooks/hooks.json), and refuses the
    whole plugin for a hook field it does not support: `onFailure` there left it no hooks at all. It has no such
    setting; its pre-tool-use.sh turns a stable hook that cannot start or crashes into exit 2 with a reason, which it
    blocks on, and only a hook that times out lets the call through there."""
    assert len(MUSE_HOOKS) == 4 and all(set(hook) <= {"id", "event", "command", "timeoutMs", "statusMessage"} for hook in MUSE_HOOKS)


@pytest.mark.parametrize("reference", ["skills/synthesis-message-guard/references/config.md",
                                       "skills/synthesis-agent-guardrails/references/config.md", "docs/runtime-integration.md"])
def test_the_references_say_what_holds_when_the_guard_cannot_answer_in_each_harness(reference):
    text = " ".join((ROOT / reference).read_text(encoding="utf-8").split())
    assert all(said in text for said in ('"onFailure": "block"', "2.1.295", "times out", "Codex", "Muse")), reference


# ---- a guard that cannot start or crashes, in Codex and Muse too (5.21.0) ------------------------------------------
# Codex and Muse have no "onFailure", and let a call through when the hook's command exits with an error; both block
# on exit 2 with a reason (Muse's hook test, Codex's source). So the guard's own command turns any failure of the
# stable hook into exit 2 with one line of reason, and a deny the hook gives, which exits 0 with its JSON, keeps its own.

STAND_INS = {"missing": None,
             "crashes": "#!/bin/sh\necho 'Traceback (most recent call last): a stand-in that crashes' >&2\nexit 1\n",
             "denies": "#!/bin/sh\ncat >/dev/null\nprintf '%s' '{\"hookSpecificOutput\": {\"hookEventName\": \"PreToolUse\", "
                       "\"permissionDecision\": \"deny\", \"permissionDecisionReason\": \"held by the guard\"}}'\n",
             "allows": "#!/bin/sh\ncat >/dev/null\nexit 0\n"}
GUARDS = {"the plugin's hooks.json": ["/bin/sh", "-c", HOOKS["PreToolUse"][0]["hooks"][0]["command"]],
          "Muse's pre-tool-use.sh": ["/bin/sh", str(ROOT / ".muse-plugin" / "hooks" / "pre-tool-use.sh")],
          "the user-level declaration": ["/bin/sh", "-c", doctor.codex_user_declaration({"hooks": HOOKS})["PreToolUse"][0]["hooks"][0]["command"]]}


def run_guard(home, argv, stand_in):
    """The guard's command as a harness runs it, the call's JSON on its stdin, with a stand-in stable hook under a HOME
    of its own (None: no hook at all)."""
    hook = home / ".synthesis" / "v5" / "bin" / "synthesis-hook"
    if stand_in is not None:
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text(stand_in)
        hook.chmod(0o755)
    return subprocess.run(argv, input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "echo hi"}}),
                          capture_output=True, text=True, timeout=20, env={**os.environ, "HOME": str(home)})


@pytest.mark.parametrize("where", GUARDS)
def test_a_guard_that_cannot_start_or_crashes_holds_the_call_with_one_line_of_reason(tmp_path, where):
    for kind in ("missing", "crashes"):
        done = run_guard(tmp_path / kind, GUARDS[where], STAND_INS[kind])
        assert done.returncode == 2 and done.stdout == "", (where, kind, done.returncode)
        assert done.stderr.strip().splitlines()[-1].startswith("synthesis guard could not run"), (where, kind)


@pytest.mark.parametrize("where", GUARDS)
def test_a_deny_the_guard_gives_keeps_its_own_reason_and_exit_code_and_an_allow_stays_one(tmp_path, where):
    denied = run_guard(tmp_path / "denies", GUARDS[where], STAND_INS["denies"])
    assert denied.returncode == 0 and denied.stderr == ""
    assert json.loads(denied.stdout)["hookSpecificOutput"]["permissionDecisionReason"] == "held by the guard"
    allowed = run_guard(tmp_path / "allows", GUARDS[where], STAND_INS["allows"])
    assert (allowed.returncode, allowed.stdout, allowed.stderr) == (0, "", "")


def test_only_the_guard_holds_on_a_failure_and_every_hook_still_calls_the_stable_hook():
    commands = [(e, h["command"]) for e, _, h in doctor.hooks_json_entries({"hooks": HOOKS})]
    assert [e for e, c in commands if "exit 2" in c] == ["PreToolUse"]
    assert doctor.check_hooks_wired("codex", commands).status == "ok"
    declared = doctor.codex_user_declaration({"hooks": HOOKS})
    assert all(doctor.calls_stable_hook(e, h["command"]) for e, groups in declared.items() for g in groups for h in g["hooks"])

