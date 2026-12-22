"""C9: how a DeepSeek Harness (dsh) chat asks the principal for a code, and what it is told when a code comes too late.

dsh's sandbox lets a session's shells write only inside its workspace, so `synthesis approvals prepare`, which writes a
staged draft under the synthesis state folder, cannot run there. In a dsh chat the guard's hold is the ask: the start-up
note tells the model to make the call it was asked for and let the guard decide, that a hold and its code exist only in the
tool result the guard returns and are never its own to write, and to make that hold its reply as it stands (the exact command
or message, the code, both typed choices and the deadline) with nothing run in between; the hold says the same of itself.
dsh records the principal's prompt only after the prompt hook has read it, so a code that reaches the hook past its
deadline was typed late: it expires there, and the note says so and says how to get a fresh code. In the session's own
shell, `synthesis approvals` lists what waits in its chat, and where it cannot read the approval state it says so, never
that nothing waits. Every identifier here is made up.
"""

import errno
import json
import os
import re
import subprocess
import sys
import time

import pytest

from synthesis import approvals, board, cli, decisions, guards, hook, paths, rituals
from test_dsh_record import CALL, ROOT, SID, SLACK, Log, _code, _hook, dsh_home, payload, typed  # noqa: F401 (dsh_home: fixture)

DEADLINE = r" Reply by \d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d{4}\.$"


def _context(out: str) -> str:
    return json.loads(out)["hookSpecificOutput"]["additionalContext"]


def _denial(out: str) -> str:
    return json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]


def _typed_by_the_principal(code: str) -> dict:
    """What the adapter hands the prompt hook for a message the principal typed at the composer."""
    return payload(messages=[{"source": {"kind": "user", "rpcId": "rpc-1"}, "text": f"approve {code}"}])


def _age(code: str, seconds: float) -> None:
    """The hold of `code` as it stands that many seconds after the guard filed it."""
    file = paths.approvals() / "requests" / f"{code}.json"
    data = paths.read_json(file)
    paths.write_json(file, {**data, "at": data["at"] - seconds})


# ---- the start-up note ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("bound", [False, True])
def test_a_dsh_session_start_tells_the_model_to_ask_with_the_hold_alone(dsh_home, tmp_path, monkeypatch, capsys, bound):
    monkeypatch.setattr(rituals, "session_line", lambda cwd: "")
    if bound:
        board.touch(SID, project="sample-project", harness="dsh")
    folder = tmp_path / "workspace"
    folder.mkdir()
    assert hook.session_start({"session_id": SID, "cwd": str(folder), "source": "startup"}) == 0
    note = _context(capsys.readouterr().out)
    assert decisions.DSH_GUIDE in note and decisions.GUIDE not in note
    assert "the exact command or message, the code, both typed choices" in note and "reply deadline" in note
    assert "Make that hold your reply as it stands" in note
    assert "Run nothing between the hold and that reply, synthesis approvals prepare included" in note
    assert "use synthesis approvals prepare with a private JSON file" not in note
    for name in ("DSH_SESSION_ID", "DSH_PROFILE"):  # a Claude Code session on the same Mac keeps the preparation guide
        monkeypatch.delenv(name)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "S-claude")
    assert hook.session_start({"session_id": "S-claude", "cwd": str(folder)}) == 0
    note = _context(capsys.readouterr().out)
    assert decisions.GUIDE in note and "DeepSeek" not in note


def test_the_dsh_guide_puts_the_call_first_and_leaves_the_code_to_the_tool_result():
    """2026-12-21, a live run: told "Run no command first", a DeepSeek model asked for one guarded command made no call
    and wrote a hold of its own, with a code and a deadline that did not exist; a child agent did the same. The note now
    puts the call first, says a hold, its code and its deadline exist only in the guard's tool result and are never the
    model's to write, and keeps every obligation the hold's reply had: all four parts as they stand, the three sentences,
    nothing run between the hold and the reply (the preparation included, and why), no preliminary yes."""
    note = decisions.DSH_GUIDE
    assert note.startswith("Ask once. In this DeepSeek chat, make the call the principal asked for and let the guard "
                           "decide whether it needs a code.")
    assert ("A hold, its code and its deadline exist only in the tool result the guard returns to that call: never write "
            "a hold, a code or a deadline of your own.") in note
    four = ("the exact command or message, the code, both typed choices (approve or reject followed by the code) and the "
            "reply deadline. Make that hold your reply as it stands, with all four,")
    assert four in note
    for sentence in ("'I recommend approving/rejecting because …'", "'If you approve …'", "'If you reject …'"):
        assert sentence in note
    assert ("Run nothing between the hold and that reply, synthesis approvals prepare included: DeepSeek's sandbox refuses "
            "the write it makes.") in note and note.endswith(" No preliminary yes.")
    order = [note.index(part) for part in ("make the call", "exist only in the tool result", "never write a hold",
                                           "Make that hold your reply", "Run nothing between the hold and that reply")]
    assert order == sorted(order)  # the call, then the hold it returns, then the reply, with nothing run in between
    assert not re.search(r"\b(?:run|make) no (?:command|call)\b[^.]*\bfirst\b", note, re.I), note  # the wording that held the call back
    assert "Never run an action to find out whether it needs a code" not in note  # the other harnesses' rule, not this one


def test_in_dsh_a_reply_that_asks_too_early_is_sent_back_with_the_dsh_guide(dsh_home):
    said = decisions.reply_problem("May I send this message to the channel?", payload())
    assert decisions.DSH_GUIDE in said and decisions.GUIDE not in said


def test_in_dsh_a_hold_the_model_wrote_itself_is_sent_back_with_the_call_first(dsh_home, tmp_path, monkeypatch):
    """The reply the live run gave: a hold in the shape the guard's would have, with a code no call returned. The turn-end
    check sends it back with the dsh guide, which puts the call first; outside dsh the send-back is as it was."""
    made_up = ("To run it, type approve 7c0ffe or reject 7c0ffe. Reply by 2026-12-21 18:00:00 +0000. I recommend approving "
               "because the command only lists the folder. If you approve, it runs once. If you reject, nothing runs.")
    said = decisions.reply_problem(made_up, payload())
    assert said.startswith("Check the outstanding decision in this chat. A code shown has no current reply window here. ")
    assert said.endswith(decisions.DSH_GUIDE) and "make the call the principal asked for" in said
    real = _code(guards.check(SLACK, CALL, {}, session=payload()))
    relayed = made_up.replace("7c0ffe", real)  # the hold a call returned, relayed with its own code: nothing to send back
    assert decisions.reply_problem(relayed, payload()) == ""
    for name in ("DSH_SESSION_ID", "DSH_PROFILE"):
        monkeypatch.delenv(name)
    other = {"session_id": "S-other", "transcript_path": "", "cwd": str(tmp_path)}
    assert decisions.reply_problem(made_up, other) == ("Check the outstanding decision in this chat. A code shown has no "
                                                        "current reply window here.")


# ---- the hold ------------------------------------------------------------------------------------------------------

ASK = ("In this DeepSeek chat, make this hold your reply now, as it stands: the exact command or message it holds, the code, "
       "both typed choices and the deadline. Run no command before it, `synthesis approvals prepare` included")


@pytest.mark.parametrize("tool, given", [("bash", {"command": "dsh web --no-open"}), (SLACK, CALL)])  # a command, a message
def test_a_dsh_hold_tells_the_model_to_make_it_its_reply_and_to_run_nothing_first(dsh_home, tmp_path, tool, given):
    reason = _denial(_hook("pre-tool-use", payload(tool_name=tool, tool_input=given)).stdout)
    code = _code(reason)
    assert f"approve followed by the code {code}" in reason and "Reply by 20" in reason, reason
    assert "Ask once with both typed choices, approve and reject followed by the same code." in reason
    assert ASK in reason
    if tool == "bash":  # where the deadline ends the hold, it still does
        assert re.search(DEADLINE, reason) and reason.index(ASK) < reason.rindex(" Reply by "), reason
    env = {k: v for k, v in os.environ.items() if not k.startswith("DSH_")}  # a hold outside dsh says nothing of it
    body = {"session_id": "S-other", "transcript_path": "", "cwd": str(tmp_path), "tool_name": SLACK, "tool_input": CALL}
    done = subprocess.run([sys.executable, "-m", "synthesis.hook", "pre-tool-use"], input=json.dumps(body), capture_output=True,
                          text=True, cwd=ROOT, env=env, timeout=120)
    other = _denial(done.stdout)
    assert "approve followed by the code" in other and "DeepSeek" not in other


# ---- a code that comes late ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("past", [approvals.REPLY_SECONDS + 60, approvals.REPLY_SECONDS + approvals.START_SECONDS + 60])  # late, and lapsed
def test_a_late_code_in_dsh_expires_unused_and_the_identical_call_gets_a_fresh_code(dsh_home, past):
    session = payload()
    first = _code(guards.check(SLACK, CALL, {}, session=session))
    _age(first, past)
    note = _context(_hook("user-prompt-submit", _typed_by_the_principal(first)).stdout)
    assert (f"Code {first} expired and was not used: it reached this chat after its reply deadline, and a late code "
            "approves nothing.") in note
    assert "run the identical call once more, and only once: the guard holds it again with a fresh code and a fresh deadline" in note
    assert "Make that new hold your reply, as it stands." in note
    assert "Approved by the principal" not in note and "awaiting the native submission record" not in note
    assert "A new preview is required" not in note
    log = Log(dsh_home).add(typed(f"approve {first}"))  # dsh records the prompt after its hook has read it
    assert first not in approvals.pending()

    again = guards.check(SLACK, CALL, {}, session=session)  # the identical call, once more
    fresh = _code(again)
    assert fresh != first and f"approve followed by the code {fresh}" in again and "Reply by 20" in again
    asked = paths.read_json(paths.approvals() / "requests" / f"{fresh}.json")["at"]
    assert abs(asked - time.time()) < 60 and approvals.reply_deadline(fresh, SID)  # a whole reply window from now

    retyped = _context(_hook("user-prompt-submit", _typed_by_the_principal(first)).stdout)  # the late code, again
    assert f"no pending request has the code {first}" in retyped and "Approved by the principal" not in retyped
    assert "Check whether the action ran; if it did not, run the identical call once more" in retyped
    assert "requesting a new preview" not in retyped
    assert _code(guards.check(SLACK, CALL, {}, session=session)) == fresh  # the late code let nothing through

    log.add(typed(f"approve {fresh}"))
    assert "Approved by the principal" in _context(_hook("user-prompt-submit", _typed_by_the_principal(fresh)).stdout)
    assert guards.check(SLACK, CALL, {}, session=session) is None  # the fresh code, typed in time, lets the call through once
    assert "approve followed by the code" in guards.check(SLACK, CALL, {}, session=session)


# ---- `synthesis approvals` in the session's own shell -------------------------------------------------------------

@pytest.fixture
def dsh_shell(dsh_home, monkeypatch):
    """The variables dsh's shell environment sets for a model's shell call: DSH_SHELL, and the session's id."""
    monkeypatch.setenv("DSH_SHELL", "1")
    monkeypatch.setenv("DSH_SESSION_ID", SID)
    return dsh_home


def test_synthesis_approvals_in_a_dsh_shell_lists_the_chats_hold_and_says_when_it_cannot_read_the_state(dsh_shell, capsys,
                                                                                                      monkeypatch):
    code = _code(guards.check(SLACK, CALL, {}, session=payload()))
    assert cli.main(["approvals"]) == 0
    listed = capsys.readouterr()
    assert re.search(rf"(?m)^{code}  Reply by  \d{{4}}-", listed.out) and "No outstanding approvals" not in listed.out

    sealed, listdir = str(paths.approvals()), os.listdir

    def refused(folder):  # what the operating system's sandbox answers a shell it keeps out of the folder
        if str(folder).startswith(sealed):
            raise PermissionError(errno.EPERM, "Operation not permitted", str(folder))
        return listdir(folder)
    monkeypatch.setattr(os, "listdir", refused)
    assert cli.main(["approvals"]) == 1
    said = capsys.readouterr()
    assert "No outstanding approvals" not in said.out + said.err and code not in said.out
    assert "synthesis cannot read its approval state from inside this sandbox" in said.err
    assert "Operation not permitted" in said.err and "whether a hold waits in this chat is not known here" in said.err


def test_synthesis_approvals_never_says_nothing_waits_when_a_record_cannot_be_read(dsh_shell, capsys):
    if os.geteuid() == 0:
        pytest.skip("root reads a file whatever its mode")
    code = _code(guards.check(SLACK, CALL, {}, session=payload()))
    record = paths.approvals() / "requests" / f"{code}.json"
    record.chmod(0)
    try:
        assert cli.main(["approvals"]) == 1
    finally:
        record.chmod(0o600)
    said = capsys.readouterr()
    assert "No outstanding approvals" not in said.out + said.err
    assert "cannot read its approval state" in said.err and str(record) in said.err


def test_synthesis_approvals_in_a_shell_that_names_no_chat_says_it_cannot_tell(dsh_shell, monkeypatch, capsys):
    guards.check(SLACK, CALL, {}, session=payload())
    monkeypatch.delenv("DSH_SESSION_ID")
    assert cli.main(["approvals"]) == 1
    said = capsys.readouterr()
    assert "No outstanding approvals" not in said.out + said.err
    assert "This shell names no chat, so which approvals are its chat's is not known here." in said.err


def test_synthesis_approvals_prepare_in_a_dsh_shell_prepares_nothing_and_names_the_route(dsh_shell, tmp_path, capsys):
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps({"tool": SLACK, "input": CALL, "recommend": "approve", "why": "the channel expects it.",
                                    "if_approved": "the message goes out.", "if_rejected": "nothing is sent."}))
    assert cli.main(["approvals", "prepare", str(proposal)]) == 1
    said = capsys.readouterr()
    assert "Nothing ran. A DeepSeek chat prepares nothing: make the call the principal asked for, and when the guard holds it, "\
           "make that hold your reply as it stands." in said.err
    assert not list(paths.requests().glob("*.send-draft")) and "approvals review" not in said.out
