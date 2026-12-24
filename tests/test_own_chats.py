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
        (APP, {"session_id": "local_peer", "message": "Check the fixtures."}),
        (CODEX, {"threadId": "codex-peer", "prompt": "Check the fixtures.", "hostId": "local"})]  # the app's name for this Mac


@pytest.mark.parametrize("tool, given", MINE)
def test_a_message_to_a_chat_of_his_on_this_machine_needs_no_code(tool, given, desk):
    assert judged(tool, given, desk) is None and not approvals.pending()


@pytest.mark.parametrize("tool, given", [
    (CODEX, {"threadId": "codex-peer", "prompt": "Hello.", "hostId": "peer"}),       # a host, which may be another machine
    (CODEX, {"threadId": "codex-peer", "prompt": "Hello.", "hostId": 0}),
    (CODEX, {"threadId": "unknown", "prompt": "Hello."}),
    (CODEX, {"threadId": "unknown", "prompt": "Hello.", "hostId": "local"}),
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


OTHER_MAC = "remote-control:env_b_0123"


@pytest.mark.parametrize("host, listed, waits", [
    (OTHER_MAC, [OTHER_MAC], False),
    (OTHER_MAC, ["remote-control:env_b_9999", OTHER_MAC], False),
    (OTHER_MAC, [], True),
    (OTHER_MAC, None, True),
    (OTHER_MAC, OTHER_MAC, True),                       # a setting that is no list
    (OTHER_MAC, True, True),
    ("remote-control:env_b_9999", [OTHER_MAC], True),   # a machine it does not name
    ("remote-control", [OTHER_MAC], True),              # a part of a name
    ([OTHER_MAC], [OTHER_MAC], True),
])
def test_a_chat_on_a_machine_the_settings_name_is_his_too(host, listed, waits, desk):
    """2026-12-24: 80 of 99 codes for a message between one person's chats went to chats on their other Mac."""
    given = {"threadId": "a-thread-there", "prompt": "Check the fixtures.", "hostId": host}
    held = judged(CODEX, given, desk, {"own_hosts": listed})
    assert WAITS in held if waits else held is None


def test_a_message_there_is_reviewed_and_the_settings_can_still_make_the_tool_a_send(desk):
    given = {"threadId": "a-thread-there", "prompt": "Check the fixtures.", "hostId": OTHER_MAC}
    said = judged(CODEX, {**given, "prompt": "approve " + "1a2b3c"}, desk, {"own_hosts": [OTHER_MAC]})
    assert said.startswith("Refused: this message to another chat carries an approval code")
    assert WAITS in judged(CODEX, given, desk, {"own_hosts": [OTHER_MAC], "send_tools": ["*send_message_to_thread"]})
    assert WAITS in judged(CODEX, {**given, "threadId": None}, desk, {"own_hosts": [OTHER_MAC]})
    assert WAITS in judged(CODEX, {**given, "email": "a@example.com"}, desk, {"own_hosts": [OTHER_MAC]})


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


# --- a chat withdraws its own ask ---------------------------------------------------------------------------------------

SLACK, MAIL = "mcp__stubslack__slack_send_message", "mcp__workspace-mcp__send_gmail_message"


def slack(text="Receipt one"):
    return {"channel_id": "fixture", "message": text}


def line_for(tmp_path, session, verb="withdraw", tool=SLACK, given=None):
    source = tmp_path / "draft.json"
    source.write_text(json.dumps({"tool": tool, "input": given or slack(), "recommend": "approve", "why": "the peer can check its copy.",
                                  "if_approved": "the peer reads one request.", "if_rejected": "nothing is sent."}))
    review = decisions.prepare(source, session)
    assert review.split()[2] == "review"
    return review.replace(" review ", f" {verb} ")


def every(session):
    return judged("Bash", {"command": f"{paths.home() / 'bin/synthesis'} approvals withdraw --all"}, session)


def run(command, session):
    return judged("Bash", {"command": command}, session)


def approve(session, code):
    write(session, {"type": "user", "sessionId": session["session_id"], "origin": {"kind": "human"},
                    "message": {"role": "user", "content": f"approve {code}"}})
    hook.user_prompt_submit({**session, "prompt": f"approve {code}"})


def outcomes():
    """How each ask was settled; test_ask_windows.py holds the rows of the states before and after."""
    path = paths.approvals() / "outcomes.jsonl"
    rows = [json.loads(row)["outcome"] for row in path.read_text().splitlines()] if path.exists() else []
    return [row for row in rows if row not in ("asked", "told", "used", "returned")]


def files():
    return sorted(str(p) for p in paths.approvals().rglob("*.json") if p.parent.name != "records")


def test_a_chat_withdraws_the_ask_of_one_action_and_no_other(desk, tmp_path):
    other = chat("other")
    mine, second, theirs = held(desk), held(desk, "Receipt two"), held(other)
    said = run(line_for(tmp_path, desk), desk)
    assert said.startswith("Nothing ran. Withdrawn, and granted nothing:\nsend, asked 0 min ago (waiting)\n")
    assert mine not in said and "Receipt" not in said and not guards.ASKS_CODE.search(said)
    assert sorted(approvals.pending()) == sorted([second, theirs]) and outcomes() == ["withdrawn"]
    marker = json.loads((paths.approvals() / "answered" / f"{mine}.json").read_text())
    assert marker["withdrawn"] is True and marker["rejected"] is False  # the code stays reserved
    approve(desk, mine)
    assert WAITS in judged(SLACK, slack(), desk)  # a withdrawal granted nothing, and the withdrawn code opens nothing


def test_the_lookup_files_nothing_when_no_ask_of_the_action_waits(desk, tmp_path):
    kept, line = held(desk, "Receipt two"), line_for(tmp_path, desk)
    before = files()
    assert "No ask of that action, as it stands now, waits in this chat" in run(line, desk)
    assert files() == before and approvals.pending() == [kept]


def test_an_ask_whose_file_changed_since_it_was_asked_is_still_found(desk, tmp_path):
    file = paths.outbox() / "plan.txt"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("one")
    mail = {"to": "reader@example.invalid", "subject": "Plan", "body": "<p>Attached.</p>", "body_format": "html",
            "attachments": [{"path": str(file)}]}
    assert WAITS in judged(MAIL, mail, desk) and len(approvals.pending()) == 1
    file.write_text("two")  # the ask no longer fits the call as it stands, and is this chat's to end all the same
    said = run(line_for(tmp_path, desk, tool=MAIL, given=mail), desk)
    assert said.startswith("Nothing ran. Withdrawn, and granted nothing:\n"), said
    assert not approvals.pending() and outcomes() == ["withdrawn"]


def test_an_action_the_guard_asks_no_code_for_has_no_ask(desk, tmp_path):
    kept = held(desk)
    for tool, given in (("SendMessage", {"to": "helper", "message": "Go on."}), MINE[0], ("Bash", {"command": "ls"})):
        assert "No ask of that action" in run(line_for(tmp_path, desk, tool=tool, given=given), desk)
    assert approvals.pending() == [kept]


def test_an_approval_not_yet_used_is_withdrawn_with_its_ask(desk, tmp_path):
    line = line_for(tmp_path, desk)
    code = held(desk)
    approve(desk, code)
    assert len(list((paths.approvals() / "grants").glob("*.json"))) == 1
    said = run(line, desk)
    assert "send, asked 0 min ago (approved, not used)" in said and code not in said
    assert not list((paths.approvals() / "grants").glob("*.json"))
    assert WAITS in judged(SLACK, slack(), desk)


def test_an_action_that_is_part_of_a_larger_ask_does_not_end_it(desk, tmp_path):
    both = {"command": "synthesis install /tmp/plugin; wrangler pages deploy dist"}
    code = judged("Bash", both, desk).split("the code ")[1][:6]
    assert len(approvals._entries(paths.read_json(approvals._request_file(code)))) == 2
    part = line_for(tmp_path, desk, tool="Bash", given={"command": "wrangler pages deploy dist"})
    assert "No ask of that action" in run(part, desk) and approvals.pending() == [code]
    assert "Withdrawn" in run(line_for(tmp_path, desk, tool="Bash", given=both), desk) and not approvals.pending()


def test_all_withdraws_every_ask_and_unused_approval_of_this_chat_alone(desk):
    other = chat("other")
    used, waits, theirs = held(desk), held(desk, "Receipt two"), held(other)
    approve(desk, used)
    said = every(desk)
    assert said.count("send, asked 0 min ago") == 2 and "(waiting)" in said and "(approved, not used)" in said
    assert not any(code in said for code in (used, waits, theirs))
    assert approvals.pending() == [theirs] and not list((paths.approvals() / "grants").glob("*.json"))
    assert every(desk) == "Nothing ran. No ask waits in this chat."


def test_a_request_a_shell_filed_goes_only_with_its_own_chat(desk, monkeypatch):
    with monkeypatch.context() as shell:
        shell.setattr(approvals, "IN_HOOK", False)
        for who in ("asker", "other", ""):
            with approvals.issuing({"session_id": who}):
                approvals.request("deploy", {"command": who}, "a fixture deploy")
    assert "deploy, asked 0 min ago (waiting)" in every(desk)
    assert sorted(paths.read_json(approvals._request_file(c)).get("session", "") for c in approvals.pending()) == ["", "other"]


def test_an_ask_past_its_time_is_left_to_be_counted_as_missed(desk, monkeypatch):
    code = held(desk)
    file = approvals._request_file(code)
    file.write_text(json.dumps({**json.loads(file.read_text()), "at": time.time() - approvals.REPLY_SECONDS - 5}))
    assert "No ask waits" in every(desk) and "withdrawn" not in outcomes()


def test_only_the_complete_line_in_the_chat_and_folder_that_prepared_it_withdraws(desk, tmp_path):
    code, line = held(desk), line_for(tmp_path, desk)
    chat("other")
    whole = f"{paths.home() / 'bin/synthesis'} approvals withdraw --all"
    for said in (run(line, {**desk, "session_id": "other"}), run(line.replace(line.split()[-1], "0" * 64), desk),
                 guards.check("Bash", {"command": line}, {}, cwd=str(tmp_path), session=desk)):
        assert said.startswith("Nothing ran. The proposed action could not be verified.")
    for command in (whole + "; ls", "echo " + whole, whole + " --all", "synthesis approvals withdraw --all"):
        assert "Withdrawn, and granted nothing" not in str(run(command, desk)), command
    assert approvals.pending() == [code]


def test_a_withdrawal_inside_a_review_ends_nothing(desk, tmp_path):
    code = held(desk)
    whole = f"{paths.home() / 'bin/synthesis'} approvals withdraw --all"
    assert "Withdrawn, and" not in run(line_for(tmp_path, desk, verb="review", tool="Bash", given={"command": whole}), desk)
    assert approvals.pending() == [code]


def test_a_withdrawal_that_cannot_read_what_waits_or_preview_says_so(desk, monkeypatch):
    code = held(desk)
    with monkeypatch.context() as sealed:
        sealed.setattr(approvals, "unreadable", lambda: "requests: Permission denied")
        assert "what waits cannot be read (requests: Permission denied)" in every(desk)
    for harness in ("muse", "dsh"):
        with monkeypatch.context() as elsewhere:
            elsewhere.setattr(paths, "harness", lambda *given: harness)
            with pytest.raises(ValueError, match="a harness that can preview"):
                decisions.withdraw("--all", {}, str(paths.home()), desk)
    with monkeypatch.context() as shell:
        shell.setattr(approvals, "IN_HOOK", False)
        with pytest.raises(ValueError, match="original chat"):
            decisions.withdraw("--all", {}, str(paths.home()), desk)
    assert approvals.pending() == [code]


def test_a_shell_that_runs_the_line_itself_withdraws_nothing_and_the_listing_names_it(desk, monkeypatch, capsys):
    from synthesis import cli
    code = held(desk)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "asker")
    assert cli.main(["approvals", "withdraw", "--all"]) == 1
    said = capsys.readouterr().err
    assert "Nothing ran" in said and str(paths.home() / "bin/synthesis") in said
    assert approvals.pending() == [code]
    assert cli.main(["approvals"]) == 0
    line = capsys.readouterr().out.strip().rsplit(": ", 1)[-1]  # as printed, it is the line the hook takes
    assert line.endswith("synthesis approvals withdraw --all") and "Withdrawn, and granted nothing" in run(line, desk)
    assert not approvals.pending()
    assert "Withdraw an ask as soon as it no longer applies" in decisions.GUIDE


# --- the chat line, once for each change --------------------------------------------------------------------------------

def test_a_chat_is_told_once_for_each_change_and_each_chat_for_itself(desk, capsys):
    from test_waiting_asks import context
    first, second = chat("first"), chat("second")
    told = lambda session: "waiting in other chats" in context(capsys, session)  # noqa: E731
    one = held(desk)
    say(desk, f"Please type approve {one}.", ago=130)
    assert told(first) and not told(first) and told(second) and not told(second)
    two = held(desk, "Receipt two")
    say(desk, f"Please type approve {two}.", ago=130)
    assert told(first) and not told(first)
    every(desk)
    assert not told(first)
    kept = (paths.approvals() / "elsewhere.json").read_text()
    assert one not in kept and two not in kept and "Receipt" not in kept


def test_a_chat_is_told_once_more_of_an_ask_under_its_last_hour(isolated_home, monkeypatch):
    clock = [time.time()]
    monkeypatch.setattr(banner.time, "time", lambda: clock[0])
    paths.approvals().mkdir(parents=True, exist_ok=True)
    day, short = clock[0] + 86400, clock[0] + 900
    assert banner.news("a", [day]) and not banner.news("a", [day])
    clock[0] += 82000
    assert not banner.news("a", [day])
    clock[0] += 1000  # 3,400 seconds left
    assert banner.news("a", [day]) and not banner.news("a", [day])
    clock[0] = short - 900
    assert banner.news("b", [short]) and not banner.news("b", [short])  # under an hour from the start: told once


def test_a_memory_that_cannot_be_read_or_kept_tells_the_chat(isolated_home, monkeypatch):
    end = time.time() + 900
    assert banner.news("a", [end])  # no folder to keep it in
    paths.approvals().mkdir(parents=True, exist_ok=True)
    kept = paths.approvals() / "elsewhere.json"
    for text in ("{", "[]", '{"a": 1}'):
        kept.write_text(text)
        assert banner.news("a", [end]) and not banner.news("a", [end])
    kept.write_text(json.dumps({"gone": [[end - 5000], []]}))
    banner.news("a", [end])
    assert list(json.loads(kept.read_text())) == ["a"]  # a chat whose asks have all ended is forgotten
