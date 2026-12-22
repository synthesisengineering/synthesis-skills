"""A message between the principal's own chats needs no code and is reviewed; what a chat attaches to its own thread is no
send; and one banner counts the asks waiting. Every chat, id and message here is invented."""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from synthesis import approvals, banner, decisions, guards, hook, paths
from test_waiting_asks import chat, codex_desk, held, say, write

CODEX, APP = "mcp__codex_app__send_message_to_thread", "mcp__ccd_session_mgmt__send_message"
WAITS = "approve followed by the code "


def judged(tool, given, session, config=None):
    return guards.check(tool, given, config or {}, session=session)


@pytest.fixture
def desk(compiled_runtime):
    codex_desk("codex-peer")
    chat("claude-peer")
    return chat("asker")


MINE = [(CODEX, {"threadId": "codex-peer", "prompt": "Check the fixtures."}),
        (CODEX, {"threadId": "codex-peer", "prompt": "Check the fixtures.", "hostId": ""}),
        ("SendMessage", {"to": "claude-peer", "message": "Check the fixtures.", "summary": "Fixtures"}),
        (APP, {"session_id": "local_peer", "message": "Check the fixtures."})]


@pytest.mark.parametrize("tool, given", MINE)
def test_a_message_to_a_chat_of_his_on_this_machine_needs_no_code(tool, given, desk):
    assert judged(tool, given, desk) is None and not approvals.pending()


@pytest.mark.parametrize("tool, given", [
    (CODEX, {"threadId": "codex-peer", "prompt": "Hello.", "hostId": "peer"}),       # a host, which may be another machine
    (CODEX, {"threadId": "codex-peer", "prompt": "Hello.", "hostId": 0}),
    (CODEX, {"threadId": "unknown", "prompt": "Hello."}),
    (CODEX, {"threadId": "claude-peer", "prompt": "Hello."}),                       # another harness's chat is no Codex thread
    (CODEX, {"threadId": "../records/codex-peer", "prompt": "Hello."}),
    (CODEX, {"threadId": ["codex-peer"], "prompt": "Hello."}),
    (CODEX, {"prompt": "Hello."}),
    (CODEX, {"threadId": "codex-peer", "prompt": "Hello.", "email": "a@example.com"}),  # an argument nothing here knows
    ("SendMessage", {"to": "helper", "message": "Go on."}),                         # a name: a sub-agent's, or another machine's
    ("SendMessage", {"to": "agent-7", "message": "Go on."}),
    ("SendMessage", {"to": "local_peer", "message": "Go on."}),
    ("SendMessage", {"to": "codex-peer", "message": "Go on."}),
    ("SendMessage", {"to": "claude-peer", "message": "Go on.", "channel": "C1"}),
    ("mcp__other__send_message_to_thread", {"threadId": "codex-peer", "prompt": "Hello."}),
])
def test_any_other_target_waits_for_his_code(tool, given, desk):
    assert WAITS in judged(tool, given, desk)


def test_a_chat_the_board_alone_knows_is_not_established(desk):
    """The board is a shell's to write, so a row there proves no chat of his."""
    from synthesis import board
    board.touch("board-only", harness="codex", project="fixture")
    assert WAITS in judged(CODEX, {"threadId": "board-only", "prompt": "Hello."}, desk)


def test_a_chat_whose_record_is_gone_or_unreadable_waits(desk):
    note = paths.approvals() / "records" / "codex-peer.json"
    record = json.loads(note.read_text())
    note.write_text("{")
    assert WAITS in judged(*MINE[0], desk)
    note.write_text(json.dumps({**record, "path": record["path"] + ".gone"}))
    assert WAITS in judged(*MINE[0], desk)


@pytest.mark.parametrize("tool, given", MINE)
def test_no_message_between_chats_carries_an_approval(tool, given, desk):
    code = held(desk)
    key = "prompt" if tool == CODEX else "message"
    for text in (f"The code is {code}.", f"the code is {code.upper()}", f"approve {code}", "Approve 3abcde", "reject\n3abcde", "withdraw 3abcde"):
        said = judged(tool, {**given, key: text}, desk)
        assert said.startswith("Refused: this message to another chat carries an approval code") and code not in said, text
    assert judged(tool, {**given, key: "Did he approve it?"}, desk) is None
    assert approvals.pending() == [code]


def test_a_summary_is_reviewed_as_the_message_is(desk):
    assert "Refused" in judged("SendMessage", {"to": "claude-peer", "message": "Go on.", "summary": "approve 3abcde"}, desk)


@pytest.mark.parametrize("tool, given", MINE)
def test_a_message_is_held_while_the_asks_cannot_be_read(tool, given, desk, monkeypatch):
    monkeypatch.setattr(approvals, "unreadable", lambda: "pending: Permission denied")
    assert "is held" in judged(tool, given, desk)


def test_settings_that_name_the_tool_as_a_send_keep_it_waiting(desk):
    for tool, given in (*MINE[:1], MINE[2], ("SendUserFile", {"files": ["report.md"]})):
        assert WAITS in judged(tool, given, desk, {"send_tools": [tool]})


def test_settings_that_exempt_the_tool_do_not_exempt_its_text(desk):
    assert "Refused" in judged("SendMessage", {"to": "claude-peer", "message": "approve 3abcde"}, desk, {"not_send_tools": ["SendMessage"]})


@pytest.mark.parametrize("tool, given", [
    ("mcp__codex_app__attach_pull_request", {"url": "https://example.com/pull/1"}),
    ("mcp__codex_app__create_attachment", {"attachment_type": "link", "url": "https://example.com/a"}),
    ("mcp__codex_app__create_attachment", {"attachment_type": "file", "path": "{file}"}),
    ("mcp__codex_app__attach_worktree", {"path": "{folder}"}),
    ("mcp__codex_app__remove_attachment", {"attachment_id": "a1"}),
    ("mcp__ccd_pr__bind_pr", {"url": "https://example.com/pull/1"}),
    ("SendUserFile", {"files": ["{file}"], "caption": "Here.", "status": "normal"}),
])
def test_what_a_chat_attaches_to_its_own_thread_is_no_send(tool, given, desk, tmp_path):
    file = tmp_path / "work" / "report.md"
    file.parent.mkdir()
    file.write_text("A fixture.\n")
    fill = lambda v: [fill(x) for x in v] if isinstance(v, list) else v.replace("{file}", str(file)).replace("{folder}", str(file.parent))  # noqa: E731
    given = {key: fill(value) for key, value in given.items()}
    assert judged(tool, given, desk) is None
    if tool in guards.OWN_THREAD:  # an argument nothing here knows may name another place
        assert WAITS in judged(tool, {**given, "threadId": "codex-peer"}, desk)


@pytest.mark.parametrize("tool, given", [
    ("mcp__other__attach_file", {"path": "{file}"}),
    ("mcp__other__create_attachment", {"attachment_type": "file", "path": "{file}"}),
    ("mcp__stubslack__slack_upload_file", {"channel_id": "C1", "path": "{file}"}),
])
def test_a_file_handed_to_a_service_others_read_is_an_upload_still(tool, given, desk, tmp_path):
    file = tmp_path / "report.md"
    file.write_text("A fixture.\n")
    assert WAITS in judged(tool, {k: v.replace("{file}", str(file)) for k, v in given.items()}, desk)


def test_an_unreadable_config_holds_each_of_these_tools():
    for tool in (*guards.CHAT_MESSAGES, *guards.OWN_THREAD, APP):
        assert guards.guarded(tool, {}), tool
    assert guards.guarded("SendMessage", {"to": "claude-peer", "message": "Go on."})


def previewed(tmp_path, session, tool, given):
    source = tmp_path / "draft.json"
    source.write_text(json.dumps({"tool": tool, "input": given, "recommend": "approve", "why": "the peer can check its copy.",
                                  "if_approved": "the peer reads one request.", "if_rejected": "nothing is sent."}))
    return guards.check("Bash", {"command": decisions.prepare(source, session)}, {}, session=session)


def test_a_harness_s_own_message_tool_can_be_previewed(desk, tmp_path):
    """The preview says what the live call meets: the hook is not called for these tools, so it files no ask."""
    none = "No Synthesis code required: this hook is not called for "
    for tool, given in (MINE[2], ("SendMessage", {"to": "helper", "message": "Go on."}), ("SendUserFile", {"files": []})):
        assert previewed(tmp_path, desk, tool, given).startswith(none + tool)
    for to in ("claude-peer", "helper"):
        said = previewed(tmp_path, desk, "SendMessage", {"to": to, "message": "approve 3abcde"})
        assert said.startswith("No action taken. Refused")
    for tool, given in (MINE[0], MINE[3]):
        assert previewed(tmp_path, desk, tool, given).startswith("No Synthesis code required by this hook. Nothing ran.")
    assert not approvals.pending()


def test_the_registered_hook_is_called_for_the_connector_tools_and_not_for_claude_code_s_own_two():
    """A change of the matcher changes what the two meet, and makes Codex ask its trust in the hook again."""
    (group,) = json.loads((Path(__file__).resolve().parents[1] / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
    for tool in (CODEX, APP, "mcp__ccd_pr__bind_pr", *guards.OWN_THREAD):
        assert bool(re.search(group["matcher"], tool)) == (tool not in guards.HARNESS_SENDS), tool
    assert not re.search(group["matcher"], "SendMessage")


# --- the banner ---------------------------------------------------------------------------------------------------------

@pytest.fixture
def posted(monkeypatch):
    calls = []
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(subprocess, "Popen", lambda command, **options: calls.append((command, options)))
    return calls


def look(again=True):
    """A look at the end of a hook event; `again` as if the last look were long past."""
    state = paths.approvals() / "banner.json"
    if again and state.exists() and state.stat().st_size:
        state.write_text(json.dumps({**json.loads(state.read_text()), "looked": 0}))
    banner.look(time.monotonic())


def test_the_banner_counts_what_has_waited_two_minutes_once_for_each_change(compiled_runtime, posted):
    first, second = chat("first"), chat("second")
    look()
    assert not posted and not (paths.approvals() / "banner.json").exists()  # nothing pending: nothing read or written
    one = held(first)
    look()
    assert not posted  # held, and not asked
    say(first, f"Please type approve {one}.", ago=100)
    look()
    assert not posted  # asked, and not yet two minutes ago
    two = held(second, "Receipt two")
    say(second, f"Please type approve {two}.", ago=130)
    look()
    ((command, options),) = posted
    assert command == ["/usr/bin/osascript", "-e", 'display notification "1 approval ask waiting" with title "Synthesis"']
    assert options["start_new_session"] and options["stdout"] == options["stderr"] == options["stdin"] == subprocess.DEVNULL
    look()
    look(again=False)
    assert len(posted) == 1  # the same asks: no second banner
    write(second, {"type": "user", "sessionId": "second", "origin": {"kind": "human"}, "message": {"role": "user", "content": f"reject {two}"}})
    hook.user_prompt_submit({**second, "prompt": f"reject {two}"})
    look()
    assert len(posted) == 1  # none left that has waited: nothing to count
    third = held(second, "Receipt three")
    say(second, f"Please type approve {third}.", ago=130)
    look()
    assert len(posted) == 2
    kept = (paths.approvals() / "banner.json").read_text()
    assert not any(word in kept + str(posted) for word in (one, two, third, "Receipt", "second"))


def test_two_hooks_at_once_post_one_banner(compiled_runtime, posted):
    import fcntl
    asker = chat("asker")
    say(asker, f"Please type approve {held(asker)}.", ago=130)
    with open(paths.approvals() / "banner.json", "a+") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        look(again=False)
        assert not posted  # another hook is looking: this one waits for nothing
    look()
    look()
    assert len(posted) == 1


def test_the_mute_flag_silences_a_sound_and_this_banner_has_none(compiled_runtime, posted, monkeypatch, tmp_path):
    from synthesis import audio
    flag = tmp_path / "quiet-audio"
    flag.touch()
    monkeypatch.setattr(audio, "mute_flag", lambda: flag)
    asker = chat("asker")
    say(asker, f"Please type approve {held(asker)}.", ago=130)
    look()
    assert len(posted) == 1 and "sound" not in posted[0][0][-1] and "say" not in posted[0][0]


def test_a_banner_never_costs_a_hook_its_answer(compiled_runtime, monkeypatch, posted):
    asker = chat("asker")
    say(asker, f"Please type approve {held(asker)}.", ago=130)
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(OSError("no such program")))
    look()
    monkeypatch.setattr(approvals, "waiting", lambda *a: time.sleep(5))
    began = time.monotonic()
    look()
    assert time.monotonic() - began < 2  # its own deadline
    monkeypatch.setattr(banner, "_changed", lambda codes: pytest.fail("a late hook looks at nothing"))
    banner.look(time.monotonic() - 2)
    monkeypatch.setattr(sys, "platform", "linux")
    banner.look(time.monotonic())


def test_a_look_with_nothing_waiting_costs_a_hook_next_to_nothing(compiled_runtime, posted, monkeypatch):
    chat("asker")
    monkeypatch.setattr(banner, "_changed", lambda codes: pytest.fail("nothing is pending, so nothing is read"))
    runs = []
    for _ in range(500):
        began = time.perf_counter()
        banner.look(time.monotonic())
        runs.append(time.perf_counter() - began)
    middle = sorted(runs)[250]
    print(f"a look with nothing waiting: {middle * 1e6:.0f} microseconds")
    assert middle < 0.005 and not posted


def test_every_hook_event_ends_with_a_look(isolated_home, monkeypatch):
    import io
    looked = []
    monkeypatch.setattr(banner, "look", looked.append)
    for event in ("session-start", "user-prompt-submit", "pre-tool-use", "stop"):
        monkeypatch.setattr(hook, event.replace("-", "_"), lambda *given: 0)
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "asker"}'))
        assert hook.main(["hook.py", event]) == 0
    assert looked == [hook.BEGAN] * 4
