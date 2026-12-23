"""What waits for the principal in other chats, and what became of each ask. Every chat and message here is invented."""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from synthesis import approvals, board, cli, guards, hook, paths


def chat(name, harness="claude-code"):
    record = paths.transcript_roots()[harness] / f"{name}.jsonl"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.touch()
    session = {"session_id": name, "transcript_path": str(record)}
    hook.user_prompt_submit({**session, "prompt": "begin"})  # the prompt hook notes where the chat's record is
    return session


def write(session, line, ago=0):
    with open(session["transcript_path"], "a", encoding="utf-8") as out:
        out.write(json.dumps({"timestamp": datetime.fromtimestamp(time.time() - ago, timezone.utc).isoformat(), **line}) + "\n")


def say(session, text, ago=0):
    """The agent's message in the chat's record, as if written `ago` seconds back."""
    write(session, {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}, ago)


def held(session, message="Receipt one"):
    reason = guards.check("mcp__stubslack__slack_send_message", {"channel_id": "fixture", "message": message}, {}, session=session)
    assert reason and "the code " in reason, reason
    code = reason.split("the code ")[1][:6]
    write(session, {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": reason}]}})
    return code


def context(capsys, session, prompt="carry on"):
    capsys.readouterr()
    hook.user_prompt_submit({**session, "prompt": prompt})
    out = capsys.readouterr().out.strip()
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def outcomes():
    """The rows of asks settled; test_ask_windows.py holds the rows of the states before and after."""
    path = paths.approvals() / "outcomes.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    return [row for row in rows if row["outcome"] not in ("asked", "told", "used", "returned")]


def later(monkeypatch):
    """Past every window: the next request filed drops the ones before it."""
    ahead = time.time() + approvals.REPLY_SECONDS + approvals.START_SECONDS + 60
    monkeypatch.setattr(approvals, "time", SimpleNamespace(time=lambda: ahead))


def test_an_ask_in_another_chat_is_named_where_the_principal_is_typing_until_it_is_answered(capsys, compiled_runtime):
    asker, other = chat("asker"), chat("elsewhere")
    code = held(asker)
    assert approvals.waiting("elsewhere") == [] and "waiting in other chats" not in context(capsys, other)  # held, not yet asked
    say(asker, f"This send waits for you. Please type approve {code}.", ago=130)
    (row,) = approvals.waiting("elsewhere")
    assert row[0] == "asker" and row[1] == ["send"] and row[3] > 0 and row[4] == row[2] + approvals.REPLY_SECONDS
    said = context(capsys, other)
    assert "approval asks waiting in other chats" in said and "1 ask(s)" in said and "23 h left" in said
    assert code not in said and "Receipt one" not in said  # the code and the text stay in the chat that asked
    assert "waiting in other chats" not in context(capsys, asker)  # its own ask is no news there
    write(asker, {"type": "user", "sessionId": "asker", "origin": {"kind": "human"},
                  "message": {"role": "user", "content": f"approve {code}"}})
    assert "Approved by the principal" in context(capsys, asker, f"approve {code}")
    assert approvals.waiting("elsewhere") == [] and "waiting in other chats" not in context(capsys, other)
    (settled,) = outcomes()
    assert settled["outcome"] == "granted" and settled["kinds"] == ["send"] and settled["told"] > 0 and settled["typed"] > 0
    assert code not in json.dumps(settled) and "Receipt" not in json.dumps(settled)


def test_the_list_names_the_chat_the_kind_and_the_time_never_the_code_or_the_text(capsys, compiled_runtime):
    asker = chat("asker")
    assert cli.main(["approvals", "waiting"]) == 0 and "No approval ask is waiting in any chat." in capsys.readouterr().out
    code = held(asker)
    say(asker, f"Please type approve {code}.")
    assert cli.main(["approvals", "waiting"]) == 0
    out = capsys.readouterr().out
    assert "send" in out and "reply by" in out and "answered in the chat that asked" in out
    assert code not in out and "Receipt one" not in out


def test_an_ask_that_ran_out_of_time_is_counted_and_a_hold_answered_another_way_is_not(capsys, monkeypatch, compiled_runtime):
    asker = chat("asker")
    asked = held(asker, "Receipt one")
    say(asker, f"Please type approve {asked}.")
    held(asker, "Receipt two")  # the agent took another route: the principal was never told of this one
    later(monkeypatch)
    held(asker, "Receipt three")
    rows = outcomes()
    assert sorted((row["outcome"], bool(row["told"])) for row in rows) == [("expired", False), ("expired", True)]
    assert cli.main(["approvals", "stats"]) == 0
    out = capsys.readouterr().out
    assert "The principal was asked 1; 1 hold(s) show no ask in the chat's record." in out
    assert "Ran out of time: 1 of 1 (100%)." in out and "send: asked 1, ran out of time 1" in out


def test_a_rejection_is_an_outcome_of_its_own(capsys, compiled_runtime):
    asker = chat("asker")
    code = held(asker)
    say(asker, f"Please type approve {code}.")
    write(asker, {"type": "user", "sessionId": "asker", "origin": {"kind": "human"},
                  "message": {"role": "user", "content": f"reject {code}"}})
    assert "Rejected" in context(capsys, asker, f"reject {code}")
    assert [row["outcome"] for row in outcomes()] == ["rejected"]


def codex_desk(name):
    record = paths.transcript_roots()["codex"] / f"rollout-{name}.jsonl"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.touch()
    session = {"session_id": name, "transcript_path": str(record)}
    approvals.remember(name, str(record))
    return session, {"session": name, "record_end": 0, "at": time.time()}


def test_a_codex_message_to_the_principal_tells_and_no_other_line_does(compiled_runtime):
    session, data = codex_desk("codex-desk")
    write(session, {"type": "response_item", "payload": {"type": "function_call_output", "output": "type approve 0abcde"}})
    write(session, {"type": "response_item", "payload": {"type": "agent_message", "content": [{"type": "input_text", "text": "approve 0abcde"}]}})
    write(session, {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "approve 0abcde"}]}})
    write(session, {"type": "assistant", "isSidechain": True, "message": {"content": [{"type": "text", "text": "approve 0abcde"}]}})
    assert approvals.told("0abcde", data) == 0.0  # a tool's output, a message between agents, a prompt, a subagent
    write(session, {"type": "response_item", "payload": {"type": "message", "role": "assistant", "phase": "commentary",
                                                         "content": [{"type": "output_text", "text": "Please type approve 0abcde."}]}})
    assert approvals.told("0abcde", data) > 0
    assert approvals.told("0abcde", {**data, "record_end": Path(session["transcript_path"]).stat().st_size}) == 0.0  # only what follows the filing
    assert approvals.told("0abcde", {**data, "session": "unknown-desk"}) == 0.0 and approvals.told("0abcde", {"session": "codex-desk"}) == 0.0


def test_a_question_card_tells_in_either_harness(compiled_runtime):
    session, data = codex_desk("card-desk")
    write(session, {"type": "response_item", "payload": {"type": "function_call", "name": "request_user_input_async", "call_id": "c1",
                                                         "arguments": json.dumps({"questions": [{"question": "Type approve 0abcde"}]})}})
    assert approvals.told("0abcde", data) > 0
    write(session, {"type": "response_item", "payload": {"type": "function_call", "name": "send_message_to_user_async", "call_id": "c2",
                                                         "arguments": json.dumps({"message": "Please type approve 3abcde"})}})
    write(session, {"type": "response_item", "payload": {"type": "function_call", "name": "exec", "call_id": "c3",
                                                         "arguments": json.dumps({"cmd": "echo approve 4abcde"})}})
    assert approvals.told("3abcde", data) > 0 and approvals.told("4abcde", data) == 0.0  # its message to them tells; a command does not
    asker = chat("card-asker")
    write(asker, {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "name": "Bash", "input": {"command": "echo approve 1abcde"}},
        {"type": "tool_use", "name": "AskUserQuestion", "input": {"questions": [{"question": "Type approve 2abcde"}]}}]}})
    mine = {"session": "card-asker", "record_end": 0, "at": time.time()}
    assert approvals.told("2abcde", mine) > 0 and approvals.told("1abcde", mine) == 0.0  # a command that names a code asks no one


def test_an_ask_two_minutes_old_is_named_once_and_never_to_the_chat_its_thread_works_in(capsys, compiled_runtime):
    asker, other, parent, third = chat("asker"), chat("elsewhere"), chat("parent"), chat("third")
    fresh = held(asker, "Receipt fresh")
    say(asker, f"Please type approve {fresh}.")
    assert "waiting in other chats" not in context(capsys, other) and len(approvals.waiting("elsewhere")) == 1  # listed, not yet said
    code = held(asker)
    say(asker, f"Please type approve {code}.", ago=130)
    assert "(1 ask(s)" in context(capsys, other) and "waiting in other chats" not in context(capsys, other)  # once for each change
    board.touch("asker", root="parent", project="fixture", harness="codex")
    assert "waiting in other chats" not in context(capsys, parent)  # its own thread asks through it
    assert "fixture in codex (1 ask(s)" in context(capsys, third)  # not told yet

def test_a_prompt_the_principal_did_not_type_is_not_told_and_uses_no_telling_up(capsys, compiled_runtime):
    asker, other = chat("asker"), chat("elsewhere")
    code = held(asker)
    say(asker, f"Please type approve {code}.", ago=130)
    wake = board.AUTOPILOT_WAKE + "/plans/run.md. Read that plan before anything else."
    report = "<task-notification>\n<summary>A helper finished its run.</summary>\n</task-notification>"
    for prompt in (wake, "\n  " + wake, report, report + "\n" + report):
        assert "waiting in other chats" not in context(capsys, other, prompt), prompt
    assert "(1 ask(s)" in context(capsys, other)  # the first prompt he types is told, once
    assert "waiting in other chats" not in context(capsys, other)


def test_a_board_wake_shows_its_mail_and_is_not_told(capsys, compiled_runtime):
    asker, other = chat("asker"), chat("elsewhere")
    board.touch("asker", project="fixture", harness="claude-code")
    board.touch("elsewhere", project="fixture", harness="claude-code")
    code = held(asker)
    say(asker, f"Please type approve {code}.", ago=130)
    board.message("elsewhere", "asker", "synthetic mail")
    said = context(capsys, other, board.NUDGE)
    assert "synthetic mail" in said and "waiting in other chats" not in said
    assert "(1 ask(s)" in context(capsys, other)
