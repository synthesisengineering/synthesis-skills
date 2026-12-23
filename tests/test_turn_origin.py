"""A39 (2026-12-01): in Codex a typed approval counts only in a turn the principal began.

A code typed as a plain approval counted in any Codex turn, and neither the prompt hook nor the record's check at the
spend looked at what began the turn. Codex begins turns for more than the principal's typing: `codex queue` run from
any shell, `codex exec`'s command line, an automation's heartbeat, an app's tool, a plugin's suggestion, Codex's own
reviewer and another agent each begin one, and an agent can set the words of several of them. A client id on the
message proves nothing: `codex queue` gives its message one too. The rule, decided: only the principal's own typed
prompt grants, so a typed approval counts only in a turn the principal began.

Codex records what began each turn before the prompt hook runs: the turn's `task_started` event carries
`turn_attribution`, whose `turn_trigger` names it, with the parent turn and the agent of a turn another agent began.
Read on the principal's Mac (2026-12-01: 3,014 rollouts of Codex 0.142 to 0.171, each turn counted once):

- the principal's typing: `composer` (the Codex app, 221 turns), `remote_ios` (its iPhone app, 40) and
  `send_user_message_async_question` (a card's answer given after its turn ended, 14);
- `queue` (19): the app's follow-up typed while the agent worked, and `codex queue` run from a shell alike. Two of
  synthesis's own wake-up messages began such turns, one 12 ms after the turn before it ended, as a follow-up does,
  with a client id and the user's provenance on the message;
- `exec` (37): every one in a session `codex exec` ran, none from an interactive command line (the four sessions the
  interactive one recorded here predate the trigger);
- `guardian_review` (4,640): Codex's reviewer, under a parent turn, whose opening message is its own review prompt,
  quoting the conversation it reviews; `automation_heartbeat_scheduled` (1), `app_tool_send_message` (5) and
  `plugin_suggestion_connected` (1) open with no message at all: their instructions and notes are developer messages,
  the tool's result a function's output;
- 21 turns name a trigger together with the parent turn and the agent that began them (13 `composer`, 3 `remote_ios`,
  3 `exec`, 2 `queue`): an agent's message to the agent it spawned, under its root turn's trigger;
- 21,643 turns, recorded before 2026-10-09 by an older Codex, name no trigger.

Of the 551 messages there carrying a code after the word approve, the principal's turns held 74 typed and 31 in a
card's answer; `queue` turns 6 (five with the iPhone app's client id, which proves nothing), an `exec` turn 1, a turn
with no trigger 1, and the reviewer's prompts 438. A typed approval now counts only in a turn whose start names
`composer`, `remote_ios` or a card's answer, and neither a parent turn nor an agent; a card's answer keeps its own rule
(R12); anything else, a start that names no trigger and a turn whose start the record does not show grant nothing, and
the hooks say why. Claude Code and Muse are unchanged: Claude Code's record marks each automation's prompt or wraps it
whole in a tag, and Muse grants nothing.
"""

from __future__ import annotations

import contextlib
import io
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from synthesis import approvals, guards, hook

SLACK = "mcp__stubslack__slack_send_message"
CALL = {"channel_id": "C0EXAMPLE", "message": "Probe for the turn rule."}
SID = "0a1b2c3d-0000-4000-8000-0000000a3900"
TURN, EARLIER, ROOT = ("01a00000-0000-7000-8000-0000000000b1", "01a00000-0000-7000-8000-0000000000b0",
                       "01a00000-0000-7000-8000-0000000000bf")
SHAPES = [json.loads(line) for line in (Path(__file__).parent / "fixtures" / "codex_turn_starts.jsonl")
          .read_text(encoding="utf-8").splitlines()]


def _iso(when):
    return datetime.fromtimestamp(when, timezone.utc).isoformat().replace("+00:00", "Z")


def started(turn=TURN, trigger="composer", parent=None, agent=None, when=None):
    """A turn's start as Codex 0.171 records it: what began it, and the parent turn and the agent of one that another
    agent began."""
    at = time.time() if when is None else when
    return {"timestamp": _iso(at), "type": "event_msg", "payload": {
        "type": "task_started", "turn_id": turn, "root_turn_id": parent or turn, "started_at": int(at),
        "turn_attribution": {"turn_id": turn, "turn_trigger": trigger, "parent_turn_id": parent,
                             "initiating_agent_path": agent, "root_turn_id": parent or turn}}}


def unattributed(turn=TURN):
    """A turn's start as an older Codex recorded it (to 2026-10-09 here): nothing in it names what began the turn."""
    return {"timestamp": _iso(time.time()), "type": "event_msg", "payload": {
        "type": "task_started", "turn_id": turn, "started_at": int(time.time()), "model_context_window": 258400,
        "collaboration_mode_kind": "default"}}


def written(prompt, turn=TURN, client="b99e5d3f-0000-4000-8000-000000000001"):
    """What Codex writes once its prompt hook has run: the model's copy of the message, then the message item, in the
    turn it came in, with the id its client gave it."""
    when = _iso(time.time() + 0.01)
    return ({"timestamp": when, "type": "response_item", "payload": {
                "type": "message", "role": "user", "content": [{"type": "input_text", "text": prompt}],
                "internal_chat_message_metadata_passthrough": {"turn_id": turn, "content_item_kinds": ["user.text"],
                                                               "content_item_metadata": [{"provenance": {"type": "user"}}]}}},
            {"timestamp": when, "type": "event_msg", "payload": {"type": "item_completed", "turn_id": turn, "item": {
                "type": "UserMessage", "id": "01a00000-0000-7000-8000-0000000000c1", **({"client_id": client} if client else {}),
                "content": [{"type": "text", "text": prompt}]}}})


def output(n, size=200):
    """A tool's output in the record, standing between a turn's start and what is typed later in it."""
    return {"timestamp": _iso(time.time()), "type": "response_item", "payload": {
        "type": "function_call_output", "call_id": f"call_{n:06}", "output": "x" * size}}


def rollout(tmp_path, *lines):
    path = tmp_path / "rollout-2026-12-01T10-00-00-01a00000-0000-7000-8000-0000000000aa.jsonl"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines if line), encoding="utf-8")
    return str(path)


def _append(path, *lines):
    with open(path, "a", encoding="utf-8") as handle:
        handle.writelines(json.dumps(line) + "\n" for line in lines)


def held_code():
    return guards.check(SLACK, CALL, {}).split("the code ")[1][:6]


def prompt_hook(path, prompt, turn=TURN, session=SID):
    """What the prompt hook said, given a prompt as Codex hands it one (its payload names the turn)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        hook.user_prompt_submit({"session_id": session, "transcript_path": path, "prompt": prompt, **({"turn_id": turn} if turn else {})})
    return out.getvalue()


def pre_tool_use(path, session=SID):
    """The identical call at the spend: what the hook printed, empty where it let the call through."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        hook.pre_tool_use({"session_id": session, "transcript_path": path, "tool_name": SLACK, "tool_input": CALL})
    return out.getvalue()


# --- each trigger, at both hooks --------------------------------------------------------------------------------------

CASES = {  # how the turn began: (its start as the record shows it, whether a typed code grants, what the note says)
    "typed in the Codex app": (lambda: started(trigger="composer"), True, ""),
    "typed in its iPhone app": (lambda: started(trigger="remote_ios"), True, ""),
    "a card's answer after its turn ended": (lambda: started(trigger="send_user_message_async_question"), True, ""),
    "a queued message": (lambda: started(trigger="queue"), False, "`codex queue`"),
    "codex exec": (lambda: started(trigger="exec"), False, "`codex exec`"),
    "an automation's heartbeat": (lambda: started(trigger="automation_heartbeat_scheduled"), False, "automation's heartbeat"),
    "an app's tool": (lambda: started(trigger="app_tool_send_message", parent=EARLIER), False, "app's tool"),
    "a plugin's suggestion": (lambda: started(trigger="plugin_suggestion_connected"), False, "plugin's suggestion"),
    "Codex's reviewer": (lambda: started(trigger="guardian_review", parent=EARLIER), False, "Codex's reviewer"),
    "a trigger synthesis does not know": (lambda: started(trigger="voice_dictation_beta"), False, "`voice_dictation_beta`"),
    "a start that names no trigger": (lambda: started(trigger=None), False, "nothing the record shows"),
    "a start an older Codex recorded": (unattributed, False, "nothing the record shows"),
    "no start of the turn in the record": (lambda: None, False, "nothing the record shows"),
    "the app's trigger on a turn another agent began": (lambda: started(trigger="composer", parent=EARLIER, agent="/root"),
                                                        False, "another agent"),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_a_typed_approval_counts_at_both_hooks_only_in_a_turn_the_principal_began(tmp_path, case):
    """The prompt hook reads the turn's start, which Codex records before it runs, and the check at the spend reads the
    turn the record gives the message: both judge the one rule, and a code that does not count is said aloud."""
    begin, grants, why = CASES[case]
    code = held_code()
    path = rollout(tmp_path, started(EARLIER, "composer", when=time.time() - 60), begin())
    said = prompt_hook(path, f"approve {code}")
    _append(path, *written(f"approve {code}"))
    if grants:
        assert "Approved by the principal" in said and code not in approvals.pending()
        assert pre_tool_use(path) == ""
        assert "approve followed by the code" in pre_tool_use(path)  # one call, then spent
    else:
        assert "Approved by the principal" not in said and code in approvals.pending()
        assert f"the pending code {code} was typed in a turn" in said and why in said and "(A39)" in said
        held = pre_tool_use(path)
        assert '"permissionDecision": "deny"' in held and f"the code {code}" in held


def test_the_check_at_the_spend_says_why_a_code_typed_in_another_turn_backs_no_grant(tmp_path):
    """The M5 route (2026-10-05): a made-up prompt fed to the prompt hook, naming a turn the principal began. The record
    shows the code typed only in a turn a queued message began, so the spend refuses the grant and says why."""
    code = held_code()
    path = rollout(tmp_path, started(EARLIER, "composer", when=time.time() - 60))
    assert approvals.grant_from_prompt(f"approve {code}", path, SID, EARLIER, codex=True)
    _append(path, started(TURN, "queue"), *written(f"approve {code}"))
    with pytest.raises(approvals.Unverified, match=r"begun by a queued message.*\(A39\)"):
        guards.check(SLACK, CALL, {}, session={"session_id": SID, "transcript_path": path})
    assert "approve followed by the code" in pre_tool_use(path)  # filed again: the principal is asked anew


@pytest.mark.parametrize("shape", SHAPES, ids=[
    (s["line"]["payload"].get("turn_attribution") or {}).get("turn_trigger", "no attribution")
    + (" begun by an agent" if (s["line"]["payload"].get("turn_attribution") or {}).get("initiating_agent_path")
       else " under a parent turn" if (s["line"]["payload"].get("turn_attribution") or {}).get("parent_turn_id")
       else " with its root" if "root_turn_id" in s["line"]["payload"] else "") for s in SHAPES])
def test_a_replay_of_each_turn_start_this_macs_codex_recorded(tmp_path, shape):
    """Each shape of turn start the principal's Mac recorded, anonymized (no message text, every id made up), with the
    number of turns that began so: a typed approval in that turn grants at both hooks exactly where the principal
    began it."""
    line = json.loads(json.dumps(shape["line"]).replace("{TURN}", TURN).replace("{ROOT}", ROOT).replace("{PARENT}", EARLIER))
    line["timestamp"] = _iso(time.time())
    code = held_code()
    path = rollout(tmp_path, line)
    granted = "Approved by the principal" in prompt_hook(path, f"approve {code}")
    _append(path, *written(f"approve {code}"))
    assert granted is shape["grants"] and (pre_tool_use(path) == "") is shape["grants"]


def test_the_replay_holds_every_turn_counted_and_the_principals_are_the_ones_that_grant():
    assert sum(s["turns"] for s in SHAPES) == 26_642 and sum(s["turns"] for s in SHAPES if s["grants"]) == 275
    assert sorted(s["line"]["payload"]["turn_attribution"]["turn_trigger"] for s in SHAPES if s["grants"]) == [
        "composer", "remote_ios", "send_user_message_async_question"]


# --- what still grants --------------------------------------------------------------------------------------------------

def test_a_genuine_typed_approval_and_a_genuine_card_answer_still_grant_end_to_end(tmp_path):
    code = held_code()
    path = rollout(tmp_path, started(TURN, "composer"))
    assert "Approved by the principal" in prompt_hook(path, f"approve {code}")
    _append(path, *written(f"approve {code}"))
    assert pre_tool_use(path) == ""
    code, ask = held_code(), "call_0123456789abcdef0123456789abcd39"  # a card the same turn asks keeps its own rule (R12)
    _append(path, {"timestamp": _iso(time.time()), "type": "response_item", "payload": {
        "type": "function_call", "status": "completed", "name": "request_user_input_async", "call_id": ask,
        "arguments": json.dumps({"questions": [{"title": "Type the code to send it."}]}),
        "internal_chat_message_metadata_passthrough": {"turn_id": TURN}}})
    card = (f"<{approvals.CARD}>\n" + json.dumps([{"questionItemId": json.dumps(["request_user_input_async", ask, 0]),
                                                   "question": "Type the code to send it.", "answer": f"approve {code}"}])
            + f"\n</{approvals.CARD}>\n")
    assert "Approved by the principal" in prompt_hook(path, card)
    _append(path, *written(card, client=None))
    assert pre_tool_use(path) == ""


def test_a_code_typed_into_the_principals_running_turn_counts(tmp_path):
    """A message the principal types while the agent works lands in the turn that is running: it counts in a turn the
    principal began, however far into it."""
    code = held_code()
    path = rollout(tmp_path, started(TURN, "remote_ios"), *written("Please send the probe."), *[output(n) for n in range(20)])
    assert "Approved by the principal" in prompt_hook(path, f"approve {code}")
    _append(path, *written(f"approve {code}"))
    assert pre_tool_use(path) == ""


def test_busy_recovery_offers_only_current_previews_and_preserves_late_evidence(tmp_path, monkeypatch):
    path = rollout(tmp_path, started(TURN, "queue"))
    session = {"session_id": SID, "transcript_path": path}
    now = time.time()
    monkeypatch.setattr(approvals.time, "time", lambda: now)
    first = guards.check(SLACK, CALL, {}, session=session).split("the code ")[1][:6]
    saved = approvals._request_file(first).read_bytes()
    now += 24 * 3600 - 280
    second = guards.check(SLACK, {**CALL, "message": "Second note."}, {}, session=session).split("the code ")[1][:6]
    deadline = datetime.fromtimestamp(now + 24 * 3600).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
    now += 300
    assert "confirmation card" not in prompt_hook(path, f"approve {first}")
    note = prompt_hook(path, f"approve {first} {second}")
    assert f"{second} (reply by {deadline})" in note and "one confirmation card" in note
    assert f"{first} (reply by" not in note and "Do not re-enter" in note
    assert "Approved by the principal" not in note and approvals._request_file(first).read_bytes() == saved
    assert set(approvals.pending()) == {first, second}
    for message in (f"approve {first}", f"Can I approve {first}?", f"<{approvals.CARD}>approve {first}</{approvals.CARD}>"):
        note = prompt_hook(path, message)
        assert "Do not re-enter" in note and "confirmation card" not in note and "ask them to type" not in note.lower()
    elsewhere = prompt_hook(path, f"approve {second}", session="another-chat")
    assert deadline not in elsewhere and "confirmation card" not in elsewhere


def test_two_approvals_in_a_busy_chat_keep_their_previews_and_can_be_answered_together(tmp_path):
    path = rollout(tmp_path, started(TURN, "queue"))
    session = {"session_id": SID, "transcript_path": path}
    second = {"channel_id": "C0SECOND", "message": "File the second receipt."}
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        hook.pre_tool_use({**session, "turn_id": TURN, "tool_name": SLACK, "tool_input": CALL})
    assert "confirmation card with an empty answer field" in output.getvalue()
    first_code, second_code = [guards.check(SLACK, call, {}, session=session).split("the code ")[1][:6]
                               for call in (CALL, second)]
    answer = f"approve {first_code} {second_code}"
    note = prompt_hook(path, answer)
    assert "one confirmation card" in note and "empty answer field" in note
    assert first_code in note and second_code in note and "Approved by the principal" not in note
    _append(path, *written(answer))
    title = f"Send {CALL['message']} to {CALL['channel_id']} ({first_code}) and {second['message']} to {second['channel_id']} ({second_code})?"
    ask = "call_two_receipts"
    _append(path, {"timestamp": _iso(time.time()), "type": "response_item", "payload": {
        "type": "function_call", "name": "request_user_input_async", "call_id": ask,
        "arguments": json.dumps({"questions": [{"title": title}]}), "internal_chat_message_metadata_passthrough": {"turn_id": TURN}}})
    card = (f"<{approvals.CARD}>" + json.dumps([{"questionItemId": json.dumps(["request_user_input_async", ask, 0]),
                                                 "question": title, "answer": answer}]) + f"</{approvals.CARD}>")
    result = prompt_hook(path, card)
    assert result.count("Approved by the principal:") == 2 and all(f"(code {c})" in result for c in (first_code, second_code))
    _append(path, *written(card, client=None))
    assert guards.check(SLACK, {**second, "channel_id": "C0CHANGED"}, {}, session=session) is not None
    assert guards.check(SLACK, CALL, {}, session=session) is None
    assert guards.check(SLACK, second, {}, session=session) is None
    assert guards.check(SLACK, second, {}, session=session) is not None


def test_claude_code_is_told_no_turn_and_its_typed_approval_grants_as_before(tmp_path, principal):
    """Claude Code records no turn and hands its prompt hook none: a typed approval there is judged as before. Its record
    marks an automation's prompt (a task notification, another session's message) or wraps it whole in a tag, which
    never counts; a Muse session grants nothing."""
    code = held_code()
    principal(f"the code {code}", grant=False)  # the principal's prompt, as Claude Code records it before the hook runs
    session = {"session_id": "S-principal", "transcript_path": str(principal.transcript)}
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        hook.user_prompt_submit({**session, "prompt": f"approve {code}"})
    assert "Approved by the principal" in said.getvalue()
    assert guards.check(SLACK, CALL, {}, session=session) is None


# --- failing closed -------------------------------------------------------------------------------------------------

def test_a_codex_prompt_whose_payload_names_no_turn_counts_for_nothing(tmp_path):
    """The hook knows Codex by its rollout; told no turn, it cannot find what began one, and grants nothing."""
    code = held_code()
    path = rollout(tmp_path, started(TURN, "composer"))
    said = prompt_hook(path, f"approve {code}", turn="")
    assert "Approved by the principal" not in said and "nothing the record shows" in said and code in approvals.pending()


def test_a_turn_whose_start_lies_beyond_the_records_reach_counts_for_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(approvals, "CARD_REACH", 4096)
    code = held_code()
    path = rollout(tmp_path, started(TURN, "composer"), *[output(n) for n in range(40)])
    said = prompt_hook(path, f"approve {code}")
    assert "Approved by the principal" not in said and "nothing the record shows" in said


def test_reading_a_long_turns_start_stays_within_the_hooks_time(tmp_path, pace):
    """The start of a turn the agent has worked in for long lies behind megabytes of its output: it is read back once,
    at each hook."""
    code = held_code()
    path = rollout(tmp_path, started(TURN, "composer"))
    _append(path, *[output(n, 4000) for n in range(5000)])  # about 20 MB
    began = time.perf_counter()
    assert "Approved by the principal" in prompt_hook(path, f"approve {code}")
    _append(path, *written(f"approve {code}"))
    assert pre_tool_use(path) == ""
    assert time.perf_counter() - began < 1.5 * pace
