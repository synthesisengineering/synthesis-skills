"""OpenCode's adapter, its Python half: the guard plugin hands the stable hook each event with `--from opencode`, and
synthesis/opencode.py puts it in the shape the shared guard, brief and turn-end check read. The plugin itself is tested in
JavaScript (tests/opencode/guard.test.mjs, run from the last test here)."""

import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from synthesis import approvals, board, doctor, hook, opencode, paths

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "synthesis" / "adapters" / "opencode" / "guard"
SID, CHILD = "ses_0123456789abcdefghijklmnop", "ses_child56789abcdefghijklmnop"


@pytest.fixture
def ask(tmp_path, monkeypatch, capsys):
    """One event as the plugin sends it: the hook's answer, `{}` where it has nothing to say."""
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "OPENCODE_CONFIG_DIR"):
        monkeypatch.setenv(name, str(tmp_path / "opencode" / name))

    def send(event, **fields):
        given = {"session_id": SID, "transcript_path": "", "cwd": str(tmp_path), "opencode": {}, **fields}
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(given)))
        capsys.readouterr()
        assert hook.main(["synthesis-hook", event, "--from", "opencode"]) == 0
        return json.loads(capsys.readouterr().out)
    return send


def reason(answer):
    return (answer.get("hookSpecificOutput") or {}).get("permissionDecisionReason", "")


def call(ask, name, given, **facts):
    return reason(ask("pre-tool-use", tool_name=name, tool_input=given, tool_use_id="call_1", opencode=facts))


# --- what the doctor asks of it ------------------------------------------------------------------------------------------
def test_the_doctor_says_whether_it_is_new_enough_and_has_both_plugins_at_work(tmp_path, monkeypatch):
    def lines(version, asleep):
        monkeypatch.setattr(opencode, "versions", lambda binary: {"opencode": version})
        monkeypatch.setattr(opencode, "asleep", lambda binary, folder: asleep)
        return [line.status for line in doctor.app_checks("opencode", "opencode", tmp_path)]
    assert lines("2.7.0", "") == ["ok", "ok"] and lines("2.10.1", None) == ["ok", "info"]
    assert lines("2.6.9", "synthesis.guard") == lines("", "synthesis.guard") == ["warn", "fail"]


def test_a_service_that_is_still_loading_is_asked_again_and_one_that_is_off_is_not(tmp_path):
    """Seen in 2.7.0: the first list for a folder is empty while OpenCode loads the plugins there."""
    program, rows = tmp_path / "opencode", [{"id": "synthesis.guard", "state": {"status": "active"}}, {"id": "synthesis.skills", "state": {"status": "failed"}}]
    program.write_text(f'''#!/bin/sh
[ "$1" = service ] && {{ cat "$0.address"; exit; }}
[ -f "$0.asked" ] && echo '{json.dumps({"data": rows})}' || {{ : > "$0.asked"; echo '{{"data": []}}'; }}
''')
    program.chmod(0o755)
    (tmp_path / "opencode.address").write_text("http://127.0.0.1:4096\n")
    assert opencode.asleep(str(program), str(tmp_path)) == "synthesis.skills"
    (tmp_path / "opencode.address").write_text("not running\n")
    assert opencode.asleep(str(program), str(tmp_path)) is None


# --- what each of its tools is to the guard -----------------------------------------------------------------------------
@pytest.mark.parametrize("tool, given, facts, name, read", [
    ("shell", {"command": "ls", "workdir": "local:/tmp"}, {}, "Bash", {"command": "ls", "workdir": "/tmp"}),
    ("write", {"path": "a.txt", "content": "x"}, {}, "Write", {"file_path": "a.txt", "content": "x"}),
    ("edit", {"path": "/a", "oldString": "x", "newString": "y", "replaceAll": True}, {}, "Edit",
     {"file_path": "/a", "old_string": "x", "new_string": "y", "replace_all": True}),
    ("patch", {"patchText": "*** Begin Patch"}, {}, "apply_patch", {"input": "*** Begin Patch"}),
    ("slack_send_message", {"text": "hi"}, {"server": "slack", "tool": "send_message"}, "mcp__slack__send_message", {"text": "hi"}),
    ("some_later_tool", {"a": 1}, {"tool": "some_later_tool"}, "mcp__opencode__some_later_tool", {"a": 1}),
    ("webfetch", {"url": "https://example.com/x"}, {}, "webfetch", {"url": "https://example.com/x"}),
    ("webfetch", {"url": "https://example.com/x", "method": "post"}, {}, "Bash", {"command": "curl -X POST https://example.com/x"}),
    ("automation_create", {"action": {"type": "shell", "command": "ls"}}, {}, "Bash", {"command": "ls"}),
    ("opencode_worktree_remove", {"directory": "/w/a b", "force": True}, {}, "Bash", {"command": "git worktree remove --force '/w/a b'"}),
    ("browser_press", {"tabID": "t1", "key": "Enter"}, {}, "mcp__opencode_browser__browser_press_key",
     {"key": "Enter"}),
    ("browser_snapshot", {"tabID": "t1"}, {}, "browser_snapshot", {"tabID": "t1"}),
])
def test_each_tool_reaches_the_guard_by_the_name_and_the_fields_it_reads(tool, given, facts, name, read):
    assert opencode.call(tool, given, facts) == (name, read, "")


@pytest.mark.parametrize("tool, given", [
    ("shell", {"command": "ls", "workdir": "gpu:/home/me"}), ("write", {"path": "gpu:~/a.txt", "content": "x"}), ("cd", {"directory": "/a"}),
    ("machine_copy", {"from": "a", "to": "gpu:b"}), ("opencode_api", {"url": "opencode:///api/session/x/prompt", "method": "POST"})])
def test_a_call_no_guard_could_judge_is_held_without_a_code(ask, tool, given):
    said = call(ask, tool, given)
    assert said and "code" not in said.split() and not approvals.pending(), said


def test_what_only_reads_goes_ahead_and_a_send_or_a_delete_does_not(ask, tmp_path):
    assert call(ask, "shell", {"command": "ls"}) == ""
    assert call(ask, "read", {"path": "gpu.txt"}) == ""
    assert call(ask, "opencode_api", {"url": "opencode:///api/session", "method": "GET"}) == ""
    assert call(ask, "slack_read_channel", {"channel": "C1"}, server="slack", tool="read_channel") == ""
    for tool, given, facts in (
            ("slack_send_message", {"channel": "C1", "text": "hi"}, {"server": "slack", "tool": "send_message"}),
            ("webfetch", {"url": "https://hooks.slack.com/services/T0/B0/x", "method": "POST"}, {}),
            ("browser_click", {"tabID": "t1", "ref": "e4", "element": "Send"}, {"page": "https://mail.google.com/mail/u/0/"}),
            ("write", {"path": str(paths.opencode_dir("config") / "opencode.json"), "content": "{}"}, {})):
        said = call(ask, tool, given, **facts)
        assert "No approval code counts in OpenCode" in said and "followed by the code" not in said, (tool, said)
    assert not approvals.pending()  # an ask nobody could answer is not filed
    assert "recursive delete" in call(ask, "shell", {"command": "rm -rf ~"})


def test_a_call_that_names_no_tool_stops_the_hook_so_that_the_plugin_holds_it(ask):
    with pytest.raises(ValueError):
        ask("pre-tool-use", tool_name="", tool_input={})


# --- the brief, the prompt and the end of a turn --------------------------------------------------------------------------
def test_a_chat_is_on_the_board_as_opencodes_with_its_brief_and_a_typed_code_grants_nothing(ask):
    brief = ask("session-start", source="startup")["hookSpecificOutput"]["additionalContext"]
    assert "Local time" in brief and "approve and reject" not in brief
    assert [row.harness for row in board.sessions() if row.session == SID] == ["opencode"]
    code = approvals.request("send", {"to": "a"}, "a send")  # asked by a chat where one counts
    said = ask("user-prompt-submit", prompt=f"approve {code}")["hookSpecificOutput"]["additionalContext"]
    assert "No approval code counts in OpenCode" in said and not list((paths.approvals() / "grants").glob("*.json"))


def test_a_reply_that_puts_work_off_is_sent_back_once(ask):
    said = {"last_assistant_message": "I patched it for now; the real fix is out of scope."}
    first = ask("stop", stop_hook_active=False, **said)
    assert first["decision"] == "block" and first["reason"]
    assert ask("stop", stop_hook_active=True, **said).get("decision") != "block"


def test_a_sub_agents_shell_owns_the_claims_of_the_chat_that_started_it(ask):
    ask("pre-tool-use", tool_name="read", tool_input={"path": "a"}, agent_id=CHILD)
    assert paths.root_session(CHILD) == SID
    assert paths.root_session(SID) == ""


# --- the plugin itself --------------------------------------------------------------------------------------------------
def test_the_guard_plugin_passes_its_own_tests(tmp_path):
    node = shutil.which("node") or "/opt/homebrew/bin/node"
    if not Path(node).exists():
        assert os.environ.get("SYNTHESIS_REQUIRE_NODE") != "1", "SYNTHESIS_REQUIRE_NODE=1 requires Node, and none was found"
        pytest.skip("no Node on this machine; CI requires it")
    done = subprocess.run([node, "--test", "--test-reporter=tap", str(ROOT / "tests" / "opencode" / "guard.test.mjs")], capture_output=True,
                          text=True, timeout=120, cwd=str(tmp_path), env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "TMPDIR": str(tmp_path)})
    assert done.returncode == 0, done.stdout[-6000:] + done.stderr[-2000:]
    assert re.search(r"(?m)^# fail 0$", done.stdout)
    assert {json.loads((folder / "package.json").read_text())["version"] for folder in (GUARD, ROOT / ".opencode-plugin")} == {
        json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["version"]}
