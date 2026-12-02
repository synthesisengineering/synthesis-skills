"""A41 (2026-12-01): a plugin copy of a hook switched on in Codex's panel stands down while the user-level copy judges.

With setup's `--codex-user-hooks`, Codex runs synthesis's four hooks from its own hooks.json, trusted by their
declaration, and setup switches the plugin's own copies off in config.toml. Codex's Hooks panel shows those
switched-off copies as something to turn on, and the principal turned them on twice in one day: after an upgrade, and
again at 16:58, when the Codex app's own log shows five config/batchWrite calls. Each hook then ran twice: the doctor
failed `codex hook trust`, and a call both copies judged stayed held once approved, since one copy spent the approval
and the other asked again.

So a copy turned on there is harmless. Only the plugin's own copy names its folder after its event, so a copy knows
which it is. In Codex (that folder in Codex's plugin cache, the session's record in Codex's own sessions folder), while
the user-level copy of the same event is declared as the plugin declares it, enabled, and trusted under the hash Codex
computes for it now, the plugin's copy exits 0 with no output and judges nothing. Anything else (no user-level copy;
one unapproved, approved for another declaration or switched off; a config that cannot be read) and it judges as
before: two judgments are a nuisance, none is a hole. Claude Code, Muse and DeepSeek Harness are unchanged. The
doctor's line for copies left on is a warning while the stand-down is proven, and a failure where it is not.
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import pytest

from synthesis import board, doctor, hook, paths

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_HOOKS = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
SID = "0a1b2c3d-0000-4000-8000-0000000a4100"  # the seat's session (conftest's codex_seat)
TURN = "01a00000-0000-7000-8000-0000000a4101"
SLACK = "mcp__stubslack__slack_send_message"
CALL = {"channel_id": "C0EXAMPLE", "message": "Probe for the stand-down."}
EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "Stop")
JUDGED = {"SessionStart": "Local time:", "UserPromptSubmit": "the build is green", "PreToolUse": '"permissionDecision": "deny"',
          "Stop": "quotes not found"}  # what each hook prints where it judges the payload below


def payload(seat, event, **given):
    """What Codex hands each hook in the seat's session: a start; a prompt; the guard's own self-test, which the guard
    always holds; a reply that quotes words no tool surfaced, which the turn's end sends back."""
    asked = {"SessionStart": {"source": "startup"}, "UserPromptSubmit": {"prompt": "carry on", "turn_id": TURN},
             "PreToolUse": {"tool_name": "Bash", "tool_input": {"command": "rm -rf ~"}, "tool_use_id": "call_a41", "turn_id": TURN},
             "Stop": {"last_assistant_message": 'The reviewer said: "ship the stand-down to every harness before the release"',
                      "stop_hook_active": False, "turn_id": TURN}}[event]
    return {"session_id": SID, "transcript_path": str(seat.record), "hook_event_name": event, **asked, **given}


def run(event, data, folder=None):
    """One copy of a hook as its command hands it over: the plugin's names its folder after the event, the user
    level's names none. (exit code, what it printed)."""
    out = io.StringIO()
    with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(data))), contextlib.redirect_stdout(out):
        code = hook.main(["hook.py", doctor.EVENTS[event], *([str(folder)] if folder is not None else [])])
    return code, out.getvalue()


def peer_says(text="the build is green"):
    """A board message waiting for the session: the prompt hook that judges delivers it, once."""
    board.touch(SID)
    board.message(SID, "S-peer", text)


# ---- in Codex ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("event", EVENTS)
def test_the_plugins_copy_stands_down_and_the_user_level_copy_judges_once(codex_seat, tmp_path, event):
    peer_says()
    data = payload(codex_seat, event, cwd=str(tmp_path))
    assert run(event, data, codex_seat.folder) == (0, "")  # the plugin's copy, switched on in Codex's panel: nothing
    code, said = run(event, data)                          # the user-level copy, from Codex's own hooks.json
    assert code == 0 and JUDGED[event] in said


def _unapproved(seat):
    for key in seat.user:
        del seat.state[key]
    seat.restate()


def _approved_otherwise(seat):  # an approval of another declaration: Codex runs none of it until approved again
    for key in seat.user:
        seat.state[key] = {"trusted_hash": "sha256:" + "0" * 64}
    seat.restate()


def _switched_off(seat):
    for key in seat.user:
        seat.state[key] = {**seat.state[key], "enabled": False}
    seat.restate()


def _not_declared(seat):
    (seat.home / "hooks.json").unlink()


def _declared_otherwise(seat):  # each group unlike the plugin's (another timeout), approved as it stands
    declared = json.loads(json.dumps(seat.declared))
    for groups in declared.values():
        for group in groups:
            for hook_ in group["hooks"]:
                hook_["timeout"] = hook_.get("timeout", 600) + 1
    (seat.home / "hooks.json").write_text(json.dumps({"hooks": declared}), encoding="utf-8")
    seat.state.update(seat.keyed(declared, f"{os.path.realpath(seat.home)}{os.sep}hooks.json"))
    seat.restate()


def _hooks_file_codex_skips(seat):  # a hook of a type Codex does not know: it reads none of the file
    data = json.loads((seat.home / "hooks.json").read_text(encoding="utf-8"))
    data["hooks"]["Notification"] = [{"hooks": [{"type": "http", "url": "https://hooks.example/notify"}]}]
    (seat.home / "hooks.json").write_text(json.dumps(data), encoding="utf-8")


def _config_unparsed(seat):  # a table defined twice: Codex refuses such a file whole, and so does the strict reading
    seat.extra = "\n[features]\nhooks = true\n"
    seat.restate()


def _config_unreadable(seat):
    (seat.home / "config.toml").unlink()
    (seat.home / "config.toml").mkdir()


UNPROVEN = {"the user-level copy unapproved": _unapproved, "approved for another declaration": _approved_otherwise,
            "switched off in the panel": _switched_off, "no user-level declaration": _not_declared,
            "declared otherwise": _declared_otherwise, "a hooks.json Codex reads none of": _hooks_file_codex_skips,
            "a config.toml that does not parse": _config_unparsed, "a config.toml that cannot be read": _config_unreadable}


@pytest.mark.parametrize("case", UNPROVEN)
@pytest.mark.parametrize("event", EVENTS)
def test_where_the_user_level_copy_is_not_proven_to_judge_the_plugins_copy_judges(codex_seat, tmp_path, event, case):
    UNPROVEN[case](codex_seat)
    peer_says()
    code, said = run(event, payload(codex_seat, event, cwd=str(tmp_path)), codex_seat.folder)
    assert code == 0 and JUDGED[event] in said


def test_in_codex_without_a_user_level_synthesis_hook_the_plugins_copy_asks_nothing_more(codex_seat, monkeypatch):
    """A Codex home whose hooks.json holds only the person's own hooks, or none, as for anyone without setup's option,
    where the plugin's copies are the only ones: each judges, and the proof is never asked, so a guarded call there costs
    a look at that file and nothing more."""
    from synthesis import codex
    asked = []
    monkeypatch.setattr(codex, "stands_down", lambda *given: asked.append(given) or True)
    (codex_seat.home / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": "/usr/local/bin/notify"}]}]}}), encoding="utf-8")
    assert [hook._stands_down(doctor.EVENTS[e], str(codex_seat.folder), payload(codex_seat, e)) for e in EVENTS] == [False] * 4
    (codex_seat.home / "hooks.json").unlink()                                    # no hooks.json at all
    assert [hook._stands_down(doctor.EVENTS[e], str(codex_seat.folder), payload(codex_seat, e)) for e in EVENTS] == [False] * 4
    assert asked == []


def test_the_proof_reads_config_toml_only_where_a_user_level_copy_runs_as_the_plugins(codex_seat, monkeypatch):
    """Where nothing in Codex's hooks.json runs as the plugin's declaration of an event, no approval could prove the
    stand-down, so config.toml, the longest file the proof reads, is not read at all."""
    from synthesis import codex
    read = []
    real = codex.read_toml
    monkeypatch.setattr(codex, "read_toml", lambda *given, **how: read.append(given) or real(*given, **how))
    _declared_otherwise(codex_seat)
    assert [codex.stands_down(codex_seat.home, codex_seat.hooks, e, "0.171.0") for e in EVENTS] == [False] * 4 and read == []
    (codex_seat.home / "hooks.json").write_text(json.dumps({"hooks": codex_seat.declared}), encoding="utf-8")
    assert [codex.stands_down(codex_seat.home, codex_seat.hooks, e, "0.171.0") for e in EVENTS] == [False] * 4 and len(read) == 4
    codex_seat.state.update(codex_seat.user)                                     # approved again as declared now
    codex_seat.restate()
    assert all(codex.stands_down(codex_seat.home, codex_seat.hooks, e, "0.171.0") for e in EVENTS)


def test_a_session_of_a_codex_that_hashes_the_guards_setting_judges_where_its_approval_is_older(codex_seat, tmp_path):
    """A54: the copy stands down only while the user-level copy is trusted under the hash the Codex running the session
    computes, the one its rollout names. Codex 0.173.0 hashes the guard's onFailure, so the approvals given under 0.171
    leave its guard skipped there: the plugin's copy of the guard judges, and the other three, whose hashes are the same
    on both sides, stand down."""
    meta = {"type": "session_meta", "payload": {"id": codex_seat.session, "cli_version": "0.173.0"}}
    codex_seat.record.write_text(json.dumps(meta) + "\n", encoding="utf-8")
    peer_says()
    for event in EVENTS:
        code, said = run(event, payload(codex_seat, event, cwd=str(tmp_path)), codex_seat.folder)
        assert code == 0 and ((JUDGED[event] in said) if event == "PreToolUse" else said == ""), event
    codex_seat.state.update(codex_seat.keyed(codex_seat.declared, f"{os.path.realpath(codex_seat.home)}{os.sep}hooks.json",
                                             "0.173.0"))  # approved again in Codex 0.173.0
    codex_seat.restate()
    assert run("PreToolUse", payload(codex_seat, "PreToolUse", cwd=str(tmp_path)), codex_seat.folder) == (0, "")


def typed(prompt):
    """The principal's prompt as Codex 0.171 records it before the prompt hook runs: the turn's start, which names the
    Codex app as what began it (A39), then the message in that turn."""
    def at(offset):
        return datetime.fromtimestamp(time.time() + offset, timezone.utc).isoformat().replace("+00:00", "Z")
    return [{"timestamp": at(0), "type": "event_msg", "payload": {
                "type": "task_started", "turn_id": TURN, "root_turn_id": TURN, "started_at": int(time.time()),
                "turn_attribution": {"turn_id": TURN, "turn_trigger": "composer", "parent_turn_id": None,
                                     "initiating_agent_path": None, "root_turn_id": TURN}}},
            {"timestamp": at(0.01), "type": "response_item", "payload": {
                "type": "message", "role": "user", "content": [{"type": "input_text", "text": prompt}],
                "internal_chat_message_metadata_passthrough": {"turn_id": TURN, "content_item_kinds": ["user.text"],
                                                               "content_item_metadata": [{"provenance": {"type": "user"}}]}}},
            {"timestamp": at(0.01), "type": "event_msg", "payload": {"type": "item_completed", "turn_id": TURN, "item": {
                "type": "UserMessage", "id": "01a00000-0000-7000-8000-0000000a41c1", "content": [{"type": "text", "text": prompt}]}}}]


@pytest.mark.parametrize("plugin_first", [True, False], ids=["the plugin's copy first", "the user-level copy first"])
def test_a_guarded_call_approved_once_passes_once(codex_seat, tmp_path, plugin_first):
    """Before A41 both copies judged the call, and whichever ran second asked again for the approval the first had spent,
    so a call approved once stayed held. Codex runs the two copies in no order a hook can count on."""
    call = payload(codex_seat, "PreToolUse", tool_name=SLACK, tool_input=CALL, cwd=str(tmp_path))

    def both(event, data):
        order = [codex_seat.folder, None] if plugin_first else [None, codex_seat.folder]
        said = {folder: run(event, data, folder) for folder in order}
        assert said[codex_seat.folder] == (0, ""), event  # the plugin's copy stands down at every event
        return said[None][1]
    held = json.loads(both("PreToolUse", call))["hookSpecificOutput"]["permissionDecisionReason"]
    code = re.search(r"\bcode ([a-z0-9]{6})\b", held).group(1)
    with codex_seat.record.open("a", encoding="utf-8") as handle:
        handle.writelines(json.dumps(line) + "\n" for line in typed(f"approve {code}"))
    prompt = payload(codex_seat, "UserPromptSubmit", prompt=f"approve {code}", cwd=str(tmp_path))
    assert "Approved by the principal" in both("UserPromptSubmit", prompt)
    assert both("PreToolUse", call) == ""                                 # it passes, once
    assert "approve followed by the code" in both("PreToolUse", call)    # and the next one asks again


def test_as_codex_runs_them_through_the_installed_runtime(codex_seat, compiled_runtime, tmp_path):
    """Both copies' commands as Codex runs them: sh, the stable hook installed from this tree, and for the plugin's own
    its folder in CLAUDE_PLUGIN_ROOT. At every event the plugin's prints nothing and the user level's judges."""
    home = tmp_path / "home"
    (home / ".synthesis").mkdir(parents=True)
    (home / ".synthesis" / "v5").symlink_to(compiled_runtime.parent)  # `$HOME/.synthesis/v5` is the test's synthesis home
    peer_says()
    env = {key: value for key, value in os.environ.items() if key != "CLAUDE_PLUGIN_ROOT"}
    for event in EVENTS:
        data = json.dumps(payload(codex_seat, event, cwd=str(tmp_path)))
        plugin = subprocess.run(["/bin/sh", "-c", PLUGIN_HOOKS["hooks"][event][0]["hooks"][0]["command"]], input=data,
                                capture_output=True, text=True, timeout=60,
                                env={**env, "HOME": str(home), "CLAUDE_PLUGIN_ROOT": str(codex_seat.folder)})
        assert (plugin.returncode, plugin.stdout, plugin.stderr) == (0, "", ""), event
        user = subprocess.run(["/bin/sh", "-c", codex_seat.declared[event][0]["hooks"][0]["command"]], input=data,
                              capture_output=True, text=True, timeout=60, env={**env, "HOME": str(home)})
        assert user.returncode == 0 and JUDGED[event] in user.stdout, (event, user.stderr)


# ---- Claude Code, Muse and DeepSeek Harness, unchanged -----------------------------------------------------------

@pytest.mark.parametrize("where", ["Claude Code's plugin cache", "Codex's plugin cache, given to Claude Code by hand"])
@pytest.mark.parametrize("event", EVENTS)
def test_in_claude_code_the_plugins_copy_judges_as_before(codex_seat, tmp_path, event, where):
    """Claude Code reads the plugin's hooks.json too and runs no hook of Codex's: its copy judges every call, though
    Codex's home holds the user-level declaration, approved, and though its folder may be Codex's own copy."""
    claude = Path(os.environ["CLAUDE_CONFIG_DIR"])
    folder = claude / "plugins" / "cache" / "synthesis-engineering" / "synthesis-skills" / "5.35.0"
    if where.startswith("Codex's"):
        folder = codex_seat.folder
    else:
        shutil.copytree(codex_seat.folder, folder)
    record = claude / "projects" / "-work" / f"{SID}.jsonl"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({"type": "user", "sessionId": SID, "message": {"role": "user", "content": "carry on"}}) + "\n",
                      encoding="utf-8")
    peer_says()
    data = {key: value for key, value in payload(codex_seat, event, transcript_path=str(record), cwd=str(tmp_path)).items()
            if key != "turn_id"}
    code, said = run(event, data, folder)
    assert code == 0 and JUDGED[event] in said


@pytest.mark.parametrize("event", EVENTS)
def test_in_muse_each_hook_judges_as_before(codex_seat, tmp_path, event):
    """Muse runs its own scripts, never hooks.json: its session start names Muse's folder, the other three name none,
    and Muse hands its hooks no record. Each judges, though Codex's home holds the user-level declaration, approved.
    With no record, the turn's end shows it ran by the end it records."""
    folder = tmp_path / "muse" / "plugins" / "synthesis-skills"
    folder.mkdir(parents=True)
    peer_says()
    data = {key: value for key, value in payload(codex_seat, event, cwd=str(tmp_path)).items()
            if key not in ("transcript_path", "turn_id")}
    before = board.load(SID).ended
    code, said = run(event, data, folder if event == "SessionStart" else None)
    assert code == 0 and (board.load(SID).ended > before if event == "Stop" else JUDGED[event] in said)


def test_in_dsh_the_adapter_names_no_folder_and_each_hook_judges_as_before(codex_seat, tmp_path, monkeypatch):
    """DeepSeek Harness runs synthesis's adapter, which hands the stable hook its event alone and no record (C9): no copy
    there can take itself for the plugin's, and each hook judges, though Codex's home holds the user-level declaration,
    approved."""
    assert re.findall(r"launch\(hook, (\[[^\]]*\])", (ROOT / ".dsh-plugin" / "index.js").read_text(encoding="utf-8")) == ["[event]"]
    monkeypatch.setenv("DSH_SESSION_ID", SID)
    peer_says()
    for event in EVENTS:
        data = {key: value for key, value in payload(codex_seat, event, cwd=str(tmp_path)).items() if key != "turn_id"}
        before = board.load(SID).ended
        code, said = run(event, {**data, "transcript_path": ""})
        assert code == 0 and (board.load(SID).ended > before if event == "Stop" else JUDGED[event] in said), event


# ---- the commands each copy runs ---------------------------------------------------------------------------------

def test_only_the_plugins_own_copy_names_its_folder_after_its_event(tmp_path):
    """Each command as a harness runs it, with a stand-in stable hook that prints the words it is given. The plugin's
    four hand it the plugin's folder after the event: Claude Code and Codex set CLAUDE_PLUGIN_ROOT for a plugin's hooks
    (Codex 0.171's hook runner names it). The user-level declaration's hand it none, and Muse's scripts are as they
    were: its session start names Muse's folder, the other three none."""
    home = tmp_path / "home"
    stand_in = home / ".synthesis" / "v5" / "bin" / "synthesis-hook"
    stand_in.parent.mkdir(parents=True)
    stand_in.write_text('#!/bin/sh\ncat >/dev/null\nfor word in "$@"; do echo "$word"; done\n', encoding="utf-8")
    stand_in.chmod(0o755)
    folder = tmp_path / "the plugin's folder"  # a space and a quote, as a home's name may hold them
    env = {**os.environ, "HOME": str(home), "CLAUDE_PLUGIN_ROOT": str(folder), "MUSE_PLUGIN_ROOT": str(folder)}

    def words(argv):
        done = subprocess.run(argv, input="{}", capture_output=True, text=True, env=env, timeout=20)
        assert done.returncode == 0, done.stderr
        return done.stdout.splitlines()
    declared = doctor.codex_user_declaration(PLUGIN_HOOKS)
    for event in EVENTS:
        arg = doctor.EVENTS[event]
        assert words(["/bin/sh", "-c", PLUGIN_HOOKS["hooks"][event][0]["hooks"][0]["command"]]) == [arg, str(folder)], event
        assert words(["/bin/sh", "-c", declared[event][0]["hooks"][0]["command"]]) == [arg], event
        muse = ROOT / ".muse-plugin" / "hooks" / f"{arg}.sh"
        assert words(["/bin/sh", str(muse)]) == [arg] + [str(folder)] * (event == "SessionStart"), event


def test_the_user_level_declaration_is_the_one_setup_wrote_before_so_codex_keeps_its_approval():
    """Only the plugin's own copy names its folder: the user-level declaration made from this hooks.json is, hook for
    hook, the one setup wrote from 5.34.0's, so each approval Codex holds for it stays through this release."""
    stable = '"$HOME/.synthesis/v5/bin/synthesis-hook"'
    declared = doctor.codex_user_declaration(PLUGIN_HOOKS)
    assert {event: [hook_["command"] for group in groups for hook_ in group["hooks"]] for event, groups in declared.items()} == {
        "SessionStart": [f"{stable} session-start"], "UserPromptSubmit": [f"{stable} user-prompt-submit"],
        "PreToolUse": [stable + ' pre-tool-use || { echo "synthesis guard could not run, so the call is held: run synthesis '
                                'doctor" >&2; exit 2; }'],
        "Stop": [f"{stable} stop"]}


# ---- the doctor's line -------------------------------------------------------------------------------------------

def trust(seat, hooks=None):
    """The doctor's `codex hook trust` line for the seat, config.toml read from its file as the doctor reads it."""
    config = doctor.read_toml((seat.home / "config.toml").read_text(encoding="utf-8"))
    return doctor.check_codex_trust(hooks or seat.hooks, config, "synthesis-skills@synthesis-engineering", seat.folder, seat.home,
                                    version="0.171.0")


def test_the_doctor_warns_of_copies_switched_on_in_the_panel_while_they_stand_down(codex_seat):
    check = trust(codex_seat)
    assert check == doctor.Check("warn", "codex hook trust", "session_start:0:0, user_prompt_submit:0:0, pre_tool_use:0:0, "
                                 "stop:0:0 switched on in Codex's panel; they stand down while the user-level hooks are trusted")
    assert not doctor.waits_on_person(check)
    for key in codex_seat.plugin:
        codex_seat.state[key]["enabled"] = ":pre_tool_use:" in key  # the guard's copy left on there, the rest off again
    codex_seat.restate()
    assert trust(codex_seat).detail == ("pre_tool_use:0:0 switched on in Codex's panel; it stands down while the user-level "
                                        "hook is trusted")
    for key in codex_seat.plugin:
        codex_seat.state[key]["enabled"] = False
    codex_seat.restate()
    assert trust(codex_seat).status == "ok"


@pytest.mark.parametrize("case", ["the user-level copy unapproved", "approved for another declaration", "switched off in the panel",
                                  "a config.toml that does not parse"])
def test_the_doctor_fails_copies_switched_on_where_the_stand_down_is_not_proven(codex_seat, case):
    UNPROVEN[case](codex_seat)
    check = trust(codex_seat)
    assert check.status == "fail" and not doctor.waits_on_person(check)
    assert "pre_tool_use:0:0 is not switched off, so it runs beside the user-level PreToolUse once approved" in check.detail


def test_the_doctor_fails_copies_switched_on_from_a_plugin_whose_copies_name_no_folder(codex_seat):
    """A plugin from before A41 names its folder only in its session start, so the other three copies, switched on,
    cannot know themselves and run beside the user-level copies."""
    older = json.loads(json.dumps(codex_seat.hooks))
    for event in ("UserPromptSubmit", "PreToolUse", "Stop"):
        for hook_ in older["hooks"][event][0]["hooks"]:
            hook_["command"] = hook_["command"].replace(' "${CLAUDE_PLUGIN_ROOT}"', "")
    (codex_seat.folder / "hooks" / "hooks.json").write_text(json.dumps(older), encoding="utf-8")
    check = trust(codex_seat, older)
    assert check.status == "fail" and "pre_tool_use:0:0 is not switched off" in check.detail
    assert "session_start:0:0 is not switched off" not in check.detail  # its start names its folder, and stands down


def test_copies_that_stand_down_leave_no_hook_waiting(codex_seat, isolated_home):
    """The doctor's note for a session's start: the warning names no hook that is not running, since the user-level
    copies run all four."""
    doctor._note_waits(isolated_home, [trust(codex_seat), doctor.Check("ok", "codex plugin", "installed")], time.time())
    seen = paths.waits(isolated_home)["codex hook trust"]
    assert (seen["waiting"], seen["untold"]) == ([], False)
