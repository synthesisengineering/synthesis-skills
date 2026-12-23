"""A message that names a clock time goes out on a fresh read of the calendar.

2026-11-12: a meeting request offered a time that a new invitation, arrived half an hour earlier, overlapped. The
calendar had been read when the message was drafted, and the draft then waited for its approval. Every send waits
for one, so every offer of a time has that window. The guard cannot know that a message proposes a meeting; it can
know that its words name a clock time and when this session last read a calendar. Replayed over recorded messages
(2026-11-13): of 451 distinct messages sent to people on 76 days, 143 named a clock time, and the session had read a
calendar in the ten minutes before for 54 of them; of the 37 with words of offering beside the time, for 20.
"""

import itertools
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from synthesis import guards, paths, sends

MAIL, SLACK, DRAFT, EVENT = ("mcp__workspace__send_gmail_message", "mcp__slack__slack_send_message",
                             "mcp__workspace__draft_gmail_message", "mcp__workspace__manage_event")
CONFIG = {"send_tools": ["mcp__*__send_gmail_message", "mcp__*__slack_send_message", "mcp__*__draft_gmail_message", "mcp__*__manage_event"],
          "fresh_calendar": {},
          "account_routing": {"default_account": "me@example.com",
                              "workspaces": {"/nowhere": {"account": "me@work.example", "aliases": ["me@alias.example"]}}}}
OFFER = "Would Tuesday at 2:00 pm work for you? I can also do 3:30."


def mail(body=OFFER, **more):
    return {"to": "a@example.com", "subject": "A time to meet", "body": f"<p>{body}</p>", "body_format": "html",
            "user_google_email": "me@example.com", **more}


@pytest.fixture(autouse=True)
def _session(principal, sender_session):
    global _approve, RECORD, SESSION
    _approve, RECORD, SESSION = principal, principal.transcript, sender_session


def read_calendar(minutes_ago=1.0, tool="mcp__workspace__get_events", error=False, result=True, stamp=None, given=None):
    at = stamp or (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")
    ident = f"toolu_{time.time_ns()}"
    with RECORD.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"type": "assistant", "timestamp": at, "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": ident, "name": tool, "input": {"time_min": "2026-11-17"} if given is None else given}]}}) + "\n")
        if result:
            handle.write(json.dumps({"type": "user", "timestamp": at, "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": ident, "is_error": error, "content": "[]"}]}}) + "\n")


def age_reads(minutes):
    """Every calendar read in the record, moved that much further back."""
    lines = []
    for line in RECORD.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        if any(isinstance(part, dict) and part.get("type") in ("tool_use", "tool_result") for part in entry["message"].get("content") or []
               if isinstance(entry["message"].get("content"), list)):
            then = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")) - timedelta(minutes=minutes)
            entry["timestamp"] = then.isoformat().replace("+00:00", "Z")
        lines.append(json.dumps(entry))
    RECORD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ask(tool=MAIL, given=None, config=CONFIG):
    return guards.check(tool, mail() if given is None else given, config, cwd="/tmp", session=SESSION)


def stale(reason) -> bool:
    return bool(reason) and "names a time" in reason and "calendar" in reason


def ordinary(reason) -> bool:
    return bool(reason) and "approval of this exact message" in reason and "names a time" not in reason


def test_the_rule_is_off_unless_the_config_turns_it_on():
    off = {key: value for key, value in CONFIG.items() if key != "fresh_calendar"}
    assert ordinary(ask(config=off)) and ordinary(ask(config={**CONFIG, "fresh_calendar": False}))


def test_a_message_that_names_a_time_waits_for_a_calendar_read_before_any_code_is_asked():
    reason = ask()
    assert stale(reason) and "2:00 pm" in reason and "identical call again" in reason
    assert "has not read a calendar" in reason and "10 minutes" in reason
    read_calendar(minutes_ago=2)
    reason = ask()
    assert ordinary(reason)                                              # now he is shown a text the check will not change
    _approve(reason)
    assert ask() is None


def test_the_question_is_asked_again_when_the_approved_message_goes_and_the_approval_stands():
    """The incident's window: the read was fresh at the draft and half an hour old at the send."""
    read_calendar(minutes_ago=1)
    reason = ask()
    assert ordinary(reason)
    _approve(reason)
    age_reads(30)
    held = ask()
    assert stale(held) and "31 minutes ago" in held or "30 minutes ago" in held
    assert "stands" in held                                              # the code he typed is not spent by this hold
    read_calendar(minutes_ago=0.1)
    assert ask() is None                                                 # the same approval, after the read


def test_a_code_of_its_own_releases_a_message_whose_time_is_no_calendars():
    """A status note that says when a release went out, or a session with no calendar to read: the principal can
    approve the message as it is, by a code whose request says what it waives."""
    body = "The release went out at 03:38 and every harness is on it."
    held = ask(given=mail(body))
    assert stale(held) and "03:38" in held and "as it is" in held
    _approve(held)
    assert ask(given=mail(body)) is None                                 # no calendar read, and no second code
    assert stale(ask(given=mail(body)))                                  # one approval, one message
    assert stale(ask(given=mail(body + " See you at 4:00 pm.")))         # and it covered that text alone


def test_the_ordinary_approval_does_not_waive_the_read():
    read_calendar(minutes_ago=1)
    _approve(ask())
    age_reads(45)
    assert stale(ask())
    assert stale(ask())                                                  # asked as often as it is tried, and never spent


@pytest.mark.parametrize("how", ["failed", "no result yet", "a write", "too old"])
def test_only_a_calendar_read_that_succeeded_inside_the_ten_minutes_counts(how):
    if how == "failed":
        read_calendar(error=True)
    elif how == "no result yet":
        read_calendar(result=False)
    elif how == "a write":
        read_calendar(tool="mcp__workspace__manage_event")
    else:
        read_calendar(minutes_ago=11)
    assert stale(ask())
    read_calendar(minutes_ago=9)
    assert ordinary(ask())


@pytest.mark.parametrize("tool", ["mcp__workspace__get_events", "mcp__apple-calendar__list_events", "mcp__apple-calendar__search_events",
                                  "mcp__apple-calendar__list_all_events", "mcp__gcal__get_event", "mcp__workspace__query_freebusy",
                                  "mcp__gcal__suggest_time", "mcp__notion__notion-calendar-list-events"])
def test_each_way_of_reading_a_calendar_is_known(tool):
    read_calendar(tool=tool)
    assert ordinary(ask())


def test_a_list_of_some_sessions_events_is_no_calendar():
    """A tool that lists a session's events ends as a calendar read does, and is none."""
    read_calendar(tool="mcp__ccd_session_mgmt__list_events")
    read_calendar(tool="mcp__notes__notion-list-session-events")
    assert stale(ask())


def test_the_config_names_more_tools_that_read_a_calendar():
    read_calendar(tool="mcp__cal__agenda_for_day")
    assert stale(ask())
    assert ordinary(ask(config={**CONFIG, "fresh_calendar": {"reads": ["agenda_for_day"]}}))


@pytest.mark.parametrize("body", ["Does 3:30 suit you?", "Let's say 15:30 on Thursday.", "I'm free at 3 pm.", "How about 11am?",
                                  "Thursday, 3:30 p.m. Eastern.", "The call is at 9:05.", "Shall we say 7.30 pm?", "Jeudi 15h30 ?",
                                  "I can do 3:30p.", "Um 14:00h.", "Around 3PMish."])
def test_a_clock_time_in_any_common_form_is_one(body):
    assert stale(ask(given=mail(body)))


@pytest.mark.parametrize("body", ["I'll send the three items on Thursday.", "Version 2.10 is out.", "It costs $15 a seat.",
                                  "Due 2026-11-17.", "The ratio is 16:9 on that screen.", "Thursday afternoon suits me.",
                                  "See section 3 of the plan, pm me if it is unclear.", "The run took 1:23:45 in all.",
                                  "It is at https://example.com/watch?t=1:30 on the page.",
                                  "The job logged 2026-11-13T10:20:00-05:00 and stopped."])
def test_what_names_no_clock_time_is_not_held_for_one(body):
    assert ordinary(ask(given=mail(body, subject="A note")))


def test_mail_a_draft_and_a_chat_message_are_held_and_a_calendar_write_is_not_this_rules():
    assert stale(ask(SLACK, {"channel_id": "C1", "message": OFFER}))
    assert stale(ask(DRAFT, mail()))
    event = {"action": "create", "summary": "Sync at 2:00 pm", "start_time": "2030-01-08T14:00:00", "end_time": "2030-01-08T14:30:00",
             "attendees": ["a@example.com"], "user_google_email": "me@example.com"}
    reason = ask(EVENT, event)
    assert reason and "names a time" not in reason                       # an event states its own time: the calendar rules judge it


def test_a_send_window_does_not_waive_the_read():
    config = {**CONFIG, "send_window_signatures": [r"I wrote this with my assistant"]}
    signed = {"channel_id": "C1", "message": OFFER + " I wrote this with my assistant."}
    sends.open_window(1, ["slack"], count=3)
    try:
        assert stale(ask(SLACK, signed, config))
        read_calendar()
        assert ask(SLACK, signed, config) is None                        # the window covers it once the calendar is read
    finally:
        sends.close_window()


@pytest.mark.parametrize("minutes, fresh", [(30, True), (5, False)])
def test_the_minutes_are_a_setting(minutes, fresh):
    read_calendar(minutes_ago=20 if fresh else 7)
    reason = ask(config={**CONFIG, "fresh_calendar": {"minutes": minutes}})
    assert ordinary(reason) if fresh else stale(reason) and f"{minutes} minutes" in reason


@pytest.mark.parametrize("wrong", [None, True, 1, "on", [], {"minutes": 0}, {"minutes": 61}, {"minutes": "ten"}, {"minutes": True},
                                   {"reads": "get_events"}, {"reads": [7]}, {"window": 10}])
def test_a_setting_of_another_shape_refuses_the_send_and_says_why(wrong):
    reason = ask(config={**CONFIG, "fresh_calendar": wrong})
    assert reason and "fresh_calendar" in reason and "approval of this exact message" not in reason


def test_a_session_with_no_record_to_read_is_held_and_can_be_released_by_the_code():
    held = guards.check(MAIL, mail(), CONFIG, cwd="/tmp", session={"transcript_path": "/nowhere/at/all.jsonl", "session_id": "S-principal"})
    assert stale(held) and "as it is" in held



# --- after a review round (2026-11-13) ------------------------------------------------------------------------------

ID_NAMED = "mcp__0a1b2c3d-0000-4000-8000-000000000000__"


@pytest.mark.parametrize("tool, given", [
    (ID_NAMED + "reply", {"messageId": "m1", "htmlBody": "<p>Would 3:30 pm work?</p>"}),
    (ID_NAMED + "update_draft", {"draftId": "d1", "htmlBody": "<p>Would 3:30 pm work?</p>"}),
    ("messages_send", {"to": "+15550100", "text": "See you at 3:30 pm"}),
])
def test_a_message_by_a_connector_the_guard_has_no_name_for_is_a_message_too(tool, given):
    """The mail connector's server is named by an id, and its reply names no recipient: the rule had no channel for
    it, so the incident's own kind of message asked only the ordinary code."""
    assert stale(ask(tool, given))


def test_a_calendar_write_and_a_harnesss_own_tool_are_none_of_this_rules(monkeypatch):
    """A mail product's calendar tool has `mail` in its name and was held as a message; the code of its own then
    released a meeting on today without the code a same-day meeting has."""
    from datetime import date
    monkeypatch.setattr(guards, "_today", lambda: date(2026, 11, 9), raising=False)
    config = {**CONFIG, "send_tools": CONFIG["send_tools"] + ["mcp__*__create_event"], "same_day_meetings": {"exempt": []}}
    event = {"summary": "Sync at 2:00 pm", "start_time": "2026-11-09T14:00:00", "end_time": "2026-11-09T14:30:00",
             "attendees": ["a@example.com"], "user_google_email": "me@example.com"}
    reason = ask("mcp__fastmail__create_event", event, config)
    assert "same-day" in reason and "names a time" not in reason
    assert "names a time" not in (ask("SendUserFile", {"files": ["plan.md"], "caption": "The call is at 3:30 pm."}) or "")


def test_a_message_that_went_on_one_code_spends_the_other():
    """With the ordinary code typed and the read grown old, the code of its own released the message, and the
    ordinary grant stayed live: an identical call after a fresh read went a second time on it."""
    read_calendar(minutes_ago=1)
    first = ask()
    assert ordinary(first)
    _approve(first)
    age_reads(30)
    held = ask()
    assert stale(held)
    _approve(held)
    assert ask() is None
    read_calendar(minutes_ago=0.1)
    assert ordinary(ask())                                               # a second copy asks again
    other = mail("Would 4:15 pm on Thursday work for you?")
    age_reads(30)
    held = ask(given=other)                                              # the code of its own is asked for and not typed
    assert stale(held)
    read_calendar(minutes_ago=0.1)
    again = ask(given=other)
    assert ordinary(again)
    _approve(again)
    assert ask(given=other) is None
    age_reads(30)
    waiting = _approve(held, grant=False)                                # the earlier request went with the message: its code opens nothing
    from synthesis import approvals
    assert waiting not in approvals.pending()


def test_the_code_of_its_own_releases_the_message_whatever_the_read_then_is():
    held = ask()
    _approve(held)
    read_calendar(minutes_ago=0.1)
    assert ask() is None                                                 # he approved this text as it is
    age_reads(30)
    assert stale(ask())


def test_each_call_reads_the_record_anew_though_a_rewrite_kept_its_size_and_its_time():
    """The record's lines were kept by the file's size and time stamp. Where time stamps tick every few milliseconds,
    a record rewritten in place within one tick keeps both, and the next call judged the lines it had kept
    (2026-11-13: in a Linux container, a different one of this file's tests failed on each run)."""
    read_calendar(minutes_ago=0.1)
    before = os.stat(RECORD)
    assert ordinary(ask())
    age_reads(30)
    os.utime(RECORD, ns=(before.st_atime_ns, before.st_mtime_ns))
    after = os.stat(RECORD)
    assert (after.st_size, after.st_mtime_ns) == (before.st_size, before.st_mtime_ns)
    assert stale(ask())


@pytest.mark.parametrize("tool", ["mcp__sentry__search_events", "mcp__github__list_events", ID_NAMED + "list_events"])
def test_a_tool_that_only_ends_like_a_calendar_read_is_none(tool):
    """Any name that ended in `list_events` or `search_events` counted, an error tracker's and a repository's
    among them. A calendar's tool says so in its name, or the setting names it."""
    read_calendar(tool=tool)
    assert stale(ask())


@pytest.mark.parametrize("reads", [[ID_NAMED + "list_events"], ["mcp__0a1b2c3d-*__list_events"], ["list_events"]])
def test_the_setting_names_a_calendar_tool_by_its_whole_name_a_pattern_or_its_end(reads):
    read_calendar(tool=ID_NAMED + "list_events")
    assert ordinary(ask(config={**CONFIG, "fresh_calendar": {"reads": reads}}))


def test_a_read_dated_ahead_of_the_clock_is_no_read_of_the_last_minutes_and_a_time_with_no_zone_is_universal():
    read_calendar(minutes_ago=-120)
    assert stale(ask())
    read_calendar(stamp=(datetime.now(timezone.utc) - timedelta(minutes=2)).replace(tzinfo=None).isoformat())
    assert ordinary(ask())


def test_many_reads_that_failed_cost_one_look_at_the_record(pace):
    with RECORD.open("a", encoding="utf-8") as handle:
        for n in range(3000):
            handle.write(json.dumps({"type": "assistant", "timestamp": "2026-11-13T09:00:00.000Z", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": f"toolu_{n:05}", "name": "mcp__workspace__get_events", "input": {}}]}}) + "\n")
            handle.write(json.dumps({"type": "user", "timestamp": "2026-11-13T09:00:01.000Z", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": f"toolu_{n:05}", "is_error": n % 2 == 0, "content": "x" * 600}]}}) + "\n")
    begun = time.perf_counter()
    assert stale(ask())
    assert time.perf_counter() - begun < 0.6 * pace


def test_a_text_sent_from_the_shell_that_names_a_time_is_held():
    command = """osascript -e 'tell application "Messages" to send "See you at 3:30 pm" to buddy "+15550100"'"""
    held = guards.check("Bash", {"command": command}, CONFIG, cwd="/tmp", session=SESSION)
    assert stale(held) and "3:30 pm" in held
    read_calendar(minutes_ago=0.1)
    reason = guards.check("Bash", {"command": command}, CONFIG, cwd="/tmp", session=SESSION)
    assert reason and "posts to messages" in reason and "names a time" not in reason
    quiet = """osascript -e 'tell application "Messages" to send "On my way" to buddy "+15550100"'"""
    assert "names a time" not in guards.check("Bash", {"command": quiet}, CONFIG, cwd="/tmp", session=SESSION)


# --- from the second review of 5.11.0 (2026-11-13) ---------------------------------------------------------------------

@pytest.mark.parametrize("body", ["Does 2-3pm work?", "Free 10-11am.", "I can do 9-10 am.", "Tuesday, 2 - 3 pm?",
                                  "Either 10-11am or, otherwise, 2-3pm.", "From 1:30-2pm."])
def test_a_range_of_hours_written_with_a_hyphen_names_a_time(body):
    """The usual way to offer a slot went out with no calendar read: the hyphen before the hour was shut out with the
    minus of an offset (`-05:00`), which only the form with a colon needs."""
    assert stale(ask(given=mail(body)))


@pytest.mark.parametrize("body", ["See https://example.com/watch#10:30 for the clip.", "The offset there is -05:00.",
                                  "Sizes 2-3 and 10-11 are in stock.", "Run 4-5 of the suite failed."])
def test_a_fragment_of_an_address_an_offset_and_a_range_of_numbers_name_none(body):
    assert ordinary(ask(given=mail(body, subject="A note")))


@pytest.mark.parametrize("reads", [["mcp__acme-cal__*"], ["mcp__acme-*"], ["*agenda*"], ["mcp__acme-cal__agend?"], ["mcp__acme-cal__[a]genda"], ["*"]])
def test_a_pattern_over_a_whole_server_names_its_reads(reads):
    """The record's lines were first sifted by the last word of each entry, and a pattern that ends in `*` has none:
    the tool counted as a calendar's, and its read was never found in the record."""
    read_calendar(tool="mcp__acme-cal__agenda")
    assert stale(ask())
    assert ordinary(ask(config={**CONFIG, "fresh_calendar": {"reads": reads}}))


def test_a_calendar_write_is_no_read_whatever_pattern_names_its_server():
    read_calendar(tool="mcp__acme-cal__create_event")
    read_calendar(tool="mcp__acme-cal__manage_event")
    assert stale(ask(config={**CONFIG, "fresh_calendar": {"reads": ["mcp__acme-cal__*"]}}))


def test_a_server_that_only_has_workspace_in_its_name_is_no_calendars():
    read_calendar(tool="mcp__my-workspace-sentry__search_events")
    read_calendar(tool="mcp__workspace_notes__list_events")
    assert stale(ask())
    for tool in ("mcp__workspace-mcp__get_events", "mcp__google_workspace__list_events", "mcp__google-workspace__get_events", "mcp__workspace__search_events"):
        read_calendar(tool=tool)
        assert ordinary(ask()), tool
        age_reads(30)


def test_a_sender_that_passes_no_session_is_judged_by_the_record_its_session_id_finds():
    """The local-messaging sender asks the guard from a script, with no hook's payload. The hold said the session
    had read no calendar whatever it had read, and told the agent to read again, which could never clear it."""
    text = {"to": "+15550100", "text": "See you at 3:30 pm on Tuesday?", "service": "iMessage"}
    assert stale(guards.check_send("messages_send", text, CONFIG))
    read_calendar(minutes_ago=1)
    assert ordinary(guards.check_send("messages_send", text, CONFIG))


@pytest.mark.parametrize("tool, given", [
    ("mcp__workspace-mcp__create_reaction", {"message_id": "m1", "emoji_reaction": "at 3:30 pm"}),
    ("mcp__workspace-mcp__manage_out_of_office", {"message": "Back at 3:30 pm on Monday.", "action": "create"}),
    ("mcp__zap__execute_zapier_write_action", {"instructions": "Post that we meet at 3:30 pm"}),
    ("mcp__box__create_file_comment", {"file_id": "f1", "message": "Reviewed at 3:30 pm."}),
    ("mcp__slack__slack_create_canvas", {"title": "Notes", "content": "Standup is at 3:30 pm."}),
    (ID_NAMED + "share_file", {"fileId": "f1", "emailAddress": "a@example.com", "message": "For the 3:30 pm call."}),
    ("mcp__github__add_issue_comment", {"owner": "o", "repo": "r", "issue_number": 1, "body": "Deployed at 3:30 pm."}),
])
def test_what_is_no_message_to_a_person_is_none_of_this_rules(tool, given):
    """A reaction, an out-of-office note, a canvas, a comment on a file and a share were each taken for a message:
    any call on a channel the guard had no name for counted. A message is a call whose name says it sends, replies,
    forwards or drafts one."""
    assert not guards.to_a_person(tool, given, {**CONFIG, "send_tools": ["mcp__*"]})
    assert "names a time" not in (ask(tool, given, config={**CONFIG, "send_tools": ["mcp__*"]}) or "")


@pytest.mark.parametrize("tool, given", [
    ("mcp__eventbrite__send_message", {"to": "a@example.com", "text": "Doors open at 3:30 pm."}),
    ("mcp__sign__sendReminder", {"envelopeId": "e1"}),
    ("mcp__slack__slack_schedule_message", {"channel_id": "C1", "text": "Standup is at 3:30 pm.", "post_at": 1}),
    ("mcp__acme__reply_to_thread", {"thread": "t1", "text": "At 3:30 pm then."}),
    ("mcp__acme__forward", {"messageId": "m1", "to": "a@example.com", "body": "<p>See below.</p>", "body_format": "html"}),
])
def test_a_call_whose_name_says_it_sends_a_message_is_one_whatever_its_server(tool, given):
    assert guards.to_a_person(tool, given, {**CONFIG, "send_tools": ["mcp__*"]})


def test_a_mail_sent_from_the_shell_is_held_as_a_text_is():
    """The documents said a text or a mail from the shell; only the channel named `messages` was held."""
    using = {**CONFIG, "send_commands": [["email", r"mutt\b"], ["messages", r"imsg\s+send\b"], ["slack", r"slackcat\b"]]}
    for command in ("mutt --subject 'Would 3:30 pm work?' a@example.com", "imsg send +15550100 --text 'See you at 3:30 pm'", "slackcat -c team --message 'Standup at 3:30 pm'"):
        held = guards.check("Bash", {"command": command}, using, cwd="/tmp", session=SESSION)
        assert stale(held), command
    assert "names a time" not in guards.check("Bash", {"command": "gh pr comment 7 -b 'Deployed at 3:30 pm'"}, using, cwd="/tmp", session=SESSION)


def test_a_sub_agents_send_is_told_that_its_own_reads_are_not_seen():
    """A sub-agent's calls and results are kept apart from the session's, so its own calendar read never counted
    for its own send, and the hold told it to read and try again."""
    held = guards.check(MAIL, mail(), CONFIG, cwd="/tmp", session={**SESSION, "agent_id": "a1", "agent_type": "general-purpose"})
    assert held and "names a time" in held and "sub-agent" in held and "make this identical call again" not in held
    assert re.search(r"\bcode [a-z0-9]{6}\b", held)


def test_two_identical_calls_at_once_cannot_each_go_on_one_of_the_two_codes(monkeypatch):
    """With both codes typed, a second identical call judged between the first call's use of one code and its
    spending of the other went on that other code: two copies."""
    import threading
    from synthesis import approvals
    read_calendar(minutes_ago=1)
    _approve(ask())                                                      # the ordinary code, typed and not yet used
    age_reads(30)
    _approve(ask())                                                      # the code of its own, typed as well
    read_calendar(minutes_ago=0.1)                                       # the second call would see a fresh read
    second, real, began = [], approvals.void, threading.Event()

    def other():
        began.set()
        second.append(ask())

    def slow(kind, subject):
        if not second and not began.is_set():
            worker = threading.Thread(target=other)
            worker.start()
            began.wait(2)
            worker.join(0.3)                                             # it waits for the first call to finish
            assert not second
            slow.worker = worker
        return real(kind, subject)
    monkeypatch.setattr(approvals, "void", slow)
    assert ask() is None
    slow.worker.join(5)
    assert len(second) == 1 and second[0] is not None                    # one message, one release


# --- A10: a quoted header (2026-11-18) ---------------------------------------------------------------------------------
# A Codex session forwarded a message and the guard held it for `2:33 PM`, the time in the quoted header's Date line:
# when the forwarded message was sent. The header a mail client writes over a forwarded or replied-to message is that
# message's own, and a time there proposes no meeting. The new words of the message, and the quoted message's own words,
# still name what they name.

QUOTED = ("<p>---------- Forwarded message ---------</p><p>From: A Sender &lt;a@example.com&gt;</p>"
          "<p>Date: Tue, Nov 17, 2026 at 2:33 PM EST</p><p>Subject: Notes from the review</p><p>To: B Reader &lt;b@example.com&gt;</p>")
COVER = "<p>Hi Pat,</p><p>Here is the note from yesterday, as background for your conversation.</p>"


def forward(cover=COVER, quoted_words="<p>Thanks for the notes. Could you share a few days that suit you?</p>"):
    return {"to": "c@example.com", "subject": "Fwd: Notes from the review", "body_format": "html", "user_google_email": "me@example.com",
            "body": f"{cover}<div>{QUOTED}<blockquote>{quoted_words}</blockquote></div>"}


def test_a_forward_whose_only_time_is_in_its_quoted_header_waits_only_for_the_ordinary_approval():
    reason = ask(given=forward())
    assert ordinary(reason), reason
    _approve(reason)
    assert ask(given=forward()) is None                                  # no calendar read asked for


def test_a_forward_whose_own_new_words_propose_a_time_is_still_held_for_that_time():
    held = ask(given=forward(cover="<p>Hi Pat,</p><p>Could we talk it over on Thursday at 4 pm?</p>"))
    assert stale(held) and "`4 pm`" in held and "`2:33" not in held, held


def test_the_quoted_messages_own_words_still_name_their_time():
    held = ask(given=forward(quoted_words="<p>Would Friday at 3 pm suit you?</p>"))
    assert stale(held) and "`3 pm`" in held and "`2:33" not in held, held


HEADERS = {  # each mail client's header over a quoted message, with the earlier message's time in it
    "Gmail's forward": ("Please see below.\n\n---------- Forwarded message ---------\nFrom: A Sender <a@example.com>\n"
                        "Date: Tue, Nov 17, 2026 at 2:33 PM\nSubject: Notes\nTo: B Reader <b@example.com>\n\nThe notes."),
    "Outlook's original message": ("See below.\n\n-----Original Message-----\nFrom: A Sender <a@example.com>\n"
                                   "Sent: Tuesday, November 17, 2026 2:33 PM\nTo: B Reader\nSubject: Notes\n\nThe notes."),
    "Outlook's rule": ("<p>See below.</p><hr><p>From: A Sender</p><p>Sent: Tuesday, November 17, 2026 2:33 PM</p><p>To: B Reader</p>"
                       "<p>Subject: Notes</p><p>The notes.</p>"),
    "Apple Mail's forward": ("FYI.\n\nBegin forwarded message:\n\nFrom: A Sender <a@example.com>\nSubject: Notes\n"
                             "Date: November 17, 2026 at 2:33 PM EST\nTo: B Reader <b@example.com>\n\nThe notes."),
    "Thunderbird's forward": ("FYI.\n\n-------- Forwarded Message --------\nSubject: Notes\nDate: Tue, 17 Nov 2026 14:33:05 -0500\n"
                              "From: A Sender <a@example.com>\nTo: B Reader <b@example.com>\n\nThe notes."),
    "a header quoted in a reply": ("Thanks.\n\n> From: A Sender <a@example.com>\n> Sent: Tuesday, November 17, 2026 2:33 PM\n> To: B Reader\n"
                                   "> The notes."),
    "a reply's attribution": "Thanks, that works.\n\nOn Tue, Nov 17, 2026 at 2:33 PM A Sender <a@example.com> wrote:\n> The notes.",
    "an attribution a client wrapped": "Thanks.\n\nOn Tue, Nov 17, 2026 at 2:33 PM A Sender <\na@example.com> wrote:\n> The notes.",
    "an attribution in HTML": ("<p>Thanks.</p><div><p>On Tue, Nov 17, 2026 at 2:33 PM A Sender &lt;a@example.com&gt; wrote:</p>"
                               "<blockquote><p>The notes.</p></blockquote></div>"),
}


@pytest.mark.parametrize("name", list(HEADERS))
def test_a_time_in_a_quoted_header_is_the_earlier_messages_in_each_clients_shape(name):
    assert guards._time_without_calendar([HEADERS[name]], CONFIG, SESSION) is None, name
    assert stale(guards._time_without_calendar([HEADERS[name] + "\n\nCould we talk at 4 pm?"], CONFIG, SESSION)), name


PROPOSALS = {  # a new message's words, shaped like a header or not: each proposes the time it names
    "an offer": "Could we meet Thursday at 2:30 PM?",
    "a memo's date line": "Date: Thursday, November 19 at 2:30 PM\nPlace: the small room",
    "a from, a date and a subject with no year": "From: me\nDate: Thursday at 2:30 PM\nSubject: our meeting",
    "a dated line with no sender": "Date: Thursday, November 19, 2026 at 2:30 PM\nSubject: our meeting\nTo: you",
    "an attribution with no date": "On Thursday at 2:30 PM, Dana wrote:\n> the room is free",
    "a marker in the middle of a line": "As the forwarded message said, could we meet at 2:30 PM?",
    "a header of its own with no mark": "Hi all,\n\nFrom: the planning team\nDate: Thursday, November 19, 2026 at 2:30 PM\nSubject: offsite",
    "a slot's from and to under a rule": "The slot I can offer:\n________________\nFrom: 2:30 PM\nTo: 3:30 PM",
}


@pytest.mark.parametrize("name", list(PROPOSALS))
def test_a_new_message_that_proposes_a_time_is_still_held(name):
    held = guards._time_without_calendar([PROPOSALS[name]], CONFIG, SESSION)
    assert stale(held) and "2:30" in held, (name, held)


# --- H3 and H4: a header dated ahead of now, and Outlook's top border (guard hardening, from 5.25.1's review) ----------
# Review round 1 of 5.25.1 (2026-11-18) found the A10 rule misreading two headers. A message's own invite block under a
# rule, From then a Date naming a day ahead, lost its proposed time, so the message went with no calendar read (H3).
# Outlook writes a reply's header under a block whose top border it draws, with no <hr> and no marker, so the header kept
# its Sent time and the reply waited for a read (H4). When an earlier message was sent is never ahead of now: a header
# whose Date or Sent names a later moment is the message's own. A top border drawn over a dated header is its rule.

REVIEWED = datetime(2026, 11, 18, 17, 1)  # when the review ran, in this machine's zone: the guard's clock for the cases below
INVITE = ("From: A Sender", "Date: Thursday, November 20, 2026 3:00 PM", "Subject: Quarterly review")
BORDER = '<div style="border:none;border-top:solid #E1E1E1 1.0pt;padding:3.0pt 0in 0in 0in">'  # Outlook's, as it writes it


@pytest.fixture
def at_review(monkeypatch):
    monkeypatch.setattr(guards, "_today", lambda: REVIEWED.date())
    monkeypatch.setattr(guards.time, "time", lambda: REVIEWED.timestamp())


REVIEW_CASES = {  # the review's probe, its names and addresses replaced, and the times each keeps for the calendar rule
    "an invite block of the message's own under a rule": (
        "Here is the slot I propose:\n________________________________\nFrom: A Sender\n"
        "Date: Thursday, November 20, 2026 3:00 PM\nSubject: Quarterly review\n", ["3:00 PM"]),
    "Outlook's HTML reply header": (
        '<div>Sounds good.</div><div style="border:none;border-top:solid #E1E1E1 1.0pt;padding:3.0pt 0in 0in 0in">'
        '<p><b>From:</b> A Sender &lt;a@example.com&gt;<br><b>Sent:</b> Tuesday, November 18, 2026 9:05 AM<br>'
        '<b>To:</b> B Reader<br><b>Subject:</b> Plan</p></div><p>See you.</p>', []),
}


@pytest.mark.parametrize("name", list(REVIEW_CASES))
def test_the_reviews_two_cases_keep_the_invites_time_and_cut_outlooks_header(name, at_review):
    text, kept = REVIEW_CASES[name]
    assert [found.group(0) for found in guards.CLOCK.finditer(guards._quoted_headers_out(text))] == kept, name


MARKS = {  # each mark the A10 rule reads a quoted header under, over a block dated ahead of the review: the message's own
    "a line of underscores": "Here is the slot I propose:\n________________________________\n" + "\n".join(INVITE),
    "a rule in HTML": "<p>Here is the slot I propose:</p><hr>" + "".join(f"<p>{line}</p>" for line in INVITE),
    "a forward's marker": "Here is the slot.\n\n---------- Forwarded message ---------\n" + "\n".join(INVITE),
    "an original message's marker": "Here is the slot.\n\n-----Original Message-----\n" + "\n".join(INVITE).replace("Date:", "Sent:"),
    "Apple Mail's marker": "Here is the slot.\n\nBegin forwarded message:\n\n" + "\n".join(INVITE),
    "Outlook's top border": f"<div>Here is the slot I propose:</div>{BORDER}<p>{'<br>'.join(INVITE)}</p></div>",
    "quote marks": "Here is the slot.\n\n" + "\n".join(f"> {line}" for line in INVITE),
    "a reply's attribution": "Here is the slot.\n\nOn Thursday, November 20, 2026 at 3:00 PM, A Sender wrote:\n> the agenda",
}


@pytest.mark.parametrize("name", list(MARKS))
def test_a_block_dated_ahead_of_now_under_any_mark_is_the_messages_own_and_its_time_is_held(name, at_review):
    held = guards._time_without_calendar([MARKS[name]], CONFIG, SESSION)
    assert stale(held) and "`3:00 PM`" in held, (name, held)


def test_a_mail_whose_own_invite_block_names_a_day_ahead_waits_for_a_calendar_read():
    """End to end, on this machine's own clock: the day after tomorrow, under a line of underscores."""
    from datetime import date
    day = date.today() + timedelta(days=2)
    held = ask(given=mail(f"Here is the slot I propose:</p><p>{'_' * 32}</p><p>From: A Sender</p><p>Date: {day:%A, %B} {day.day}, "
                          f"{day.year} 3:00 PM"))
    assert stale(held) and "`3:00 PM`" in held, held


WHEN = {  # at the review's moment, whether a dated header under a marker is the message's own (held) or an earlier one's
    "later today": ("Date: Wednesday, November 18, 2026 6:30 PM", True),
    "earlier today": ("Date: Wednesday, November 18, 2026 9:05 AM", False),
    "earlier today, in 24 hours with no am or pm (its earliest reading)": ("Sent: 18 November 2026 09:05", False),
    "earlier today, with the seconds Apple Mail writes (the day's start)": ("Date: November 18, 2026 at 9:05:12 AM EST", False),
    "tomorrow, with no time": ("Date: Thursday, November 19, 2026", True),
    "tomorrow by this machine's clock, as a header written in a zone ahead is": ("Date: Thu, Nov 19, 2026 at 7:01 AM", True),
    "a numeric date, month first": ("Sent: 11/18/2026 9:05 AM", False),
    "a numeric date, day first": ("Sent: 18/11/2026 09:05", False),
    "a numeric date whose other reading is ahead (the later counts)": ("Sent: 12/11/2026 9:05 AM", True),
    "a date the guard cannot read, of this year": ("Sent: 18-Nov-2026 09:05", True),
    "a date the guard cannot read, of a year before": ("Sent: 18-Nov-2025 09:05", False),
    "a day of a year before": ("Date: Tue, Nov 18, 2025 at 9:05 AM", False),
}


@pytest.mark.parametrize("name", list(WHEN))
def test_a_header_is_an_earlier_messages_only_where_the_moment_it_names_can_be_past(name, at_review):
    line, held = WHEN[name]
    text = f"See below.\n\n-----Original Message-----\nFrom: A Sender\n{line}\nTo: B Reader\nSubject: Moved to 4 pm\n\nThe notes."
    reason = guards._time_without_calendar([text], CONFIG, SESSION)
    assert stale(reason) is held, (name, reason)


def outlook_reply(new="Thanks, Pat. Tuesday works for me.", quoted="Here are the notes. Could you share a few days that suit you?"):
    """A reply as Outlook for Windows writes it in HTML (a fixture, with no real name or address): the new words, then
    the earlier message's header in a block whose top border draws the rule, then that message's words."""
    return ('<html><head><meta http-equiv="Content-Type" content="text/html; charset=utf-8"><style><!--\n'
            'p.MsoNormal, li.MsoNormal, div.MsoNormal {margin:0in; font-size:11.0pt; font-family:"Calibri",sans-serif;}\n'
            '--></style></head>\n<body lang="EN-US" link="#0563C1" vlink="#954F72" style="word-wrap:break-word">\n'
            f'<div class="WordSection1">\n<p class="MsoNormal">{new}<o:p></o:p></p>\n<p class="MsoNormal"><o:p>&nbsp;</o:p></p>\n'
            f'<div>\n{BORDER}\n<p class="MsoNormal"><b>From:</b> A Sender &lt;a@example.com&gt; <br>\n'
            '<b>Sent:</b> Tuesday, November 17, 2026 2:33 PM<br>\n<b>To:</b> B Reader &lt;b@example.com&gt;<br>\n'
            '<b>Subject:</b> Notes from the review<o:p></o:p></p>\n</div>\n</div>\n<p class="MsoNormal"><o:p>&nbsp;</o:p></p>\n'
            f'<p class="MsoNormal">{quoted}<o:p></o:p></p>\n</div>\n</body>\n</html>\n')


OUTLOOK_REPLY = "mcp__outlook__reply_to_message"  # a mail connector the HTML rules for Gmail's tools do not read


def test_an_outlook_reply_whose_only_time_is_in_its_quoted_header_waits_only_for_the_ordinary_approval():
    reason = ask(OUTLOOK_REPLY, {"message_id": "m1", "body": outlook_reply()})
    assert ordinary(reason), reason
    _approve(reason)
    assert ask(OUTLOOK_REPLY, {"message_id": "m1", "body": outlook_reply()}) is None


def test_an_outlook_replys_new_words_and_its_quoted_words_still_name_their_times():
    held = ask(OUTLOOK_REPLY, {"message_id": "m1", "body": outlook_reply(new="Thanks, Pat. Could we talk it over on Thursday at 4 pm?")})
    assert stale(held) and "`4 pm`" in held and "`2:33" not in held, held
    held = ask(OUTLOOK_REPLY, {"message_id": "m1", "body": outlook_reply(quoted="Would Friday at 3 pm suit you?")})
    assert stale(held) and "`3 pm`" in held and "`2:33" not in held, held


HEADER = ("<b>From:</b> A Sender &lt;a@example.com&gt;<br><b>Sent:</b> Tuesday, November 17, 2026 2:33 PM<br>"
          "<b>To:</b> B Reader<br><b>Subject:</b> Notes")
TOP_BORDERS = {  # the top border Outlook draws over a reply's header, in its common forms
    "Outlook's own, in a div": BORDER,
    "an older Outlook's, its style in single quotes": "<div style='border:none;border-top:solid #B5C4DF 1.0pt;padding:3.0pt 0in 0in 0in'>",
    "as a browser writes it back": ('<div style="border-right: none; border-bottom: none; border-left: none; '
                                    'border-top: 1pt solid rgb(225, 225, 225); padding: 3pt 0in 0in;">'),
    "in capitals, as Outlook 2003 wrote it": '<DIV style="BORDER-RIGHT: medium none; BORDER-TOP: #b5c4df 1pt solid; PADDING-TOP: 3pt">',
    "on the header's own paragraph": '<p class="MsoNormal" style="border:none;border-top:solid #E1E1E1 1.0pt;padding:3.0pt 0in 0in 0in">',
}


@pytest.mark.parametrize("name", list(TOP_BORDERS))
def test_a_dated_header_under_a_top_border_outlook_draws_is_the_earlier_messages(name):
    opened = TOP_BORDERS[name]
    text = f"<p>Thanks, that works.</p>{opened}{HEADER}{'</p>' if opened.startswith('<p') else '</div>'}<p>The notes.</p>"
    assert guards._time_without_calendar([text], CONFIG, SESSION) is None, name
    assert stale(guards._time_without_calendar([text + "<p>Could we talk at 4 pm?</p>"], CONFIG, SESSION)), name


NO_RULE = {  # a border that draws no rule over the header, or a header that a rule alone does not make an earlier message's
    "a left border, Outlook's quoting": ('<div style="border:none;border-left:solid #1F497D 1.5pt;padding:0in 0in 0in 4.0pt">', HEADER),
    "a top border set to none": ('<div style="border-top:none;padding:3.0pt 0in 0in 0in">', HEADER),
    "words between the border and the header": (BORDER + "<p>Agenda for Tuesday</p>", HEADER),
    "a header with no year": (BORDER, HEADER.replace("Tuesday, November 17, 2026 2:33 PM", "Tuesday at 2:33 PM")),
    "a header with no sender": (BORDER, HEADER.replace("<b>From:</b> A Sender &lt;a@example.com&gt;<br>", "")),
}


@pytest.mark.parametrize("name", list(NO_RULE))
def test_a_border_alone_cuts_no_header_it_draws_no_rule_over_and_no_header_that_is_not_dated(name):
    opened, header = NO_RULE[name]
    held = guards._time_without_calendar([f"<p>Thanks.</p>{opened}{header}</div><p>The notes.</p>"], CONFIG, SESSION)
    assert stale(held) and "2:33" in held, (name, held)


def test_a_style_as_long_as_the_message_is_read_for_a_bounded_stretch(pace):
    """A block's opening tag can be as long as the message: about a megabyte of declarations over a dated header."""
    text = f"<p>See below.</p><div style=\"{'border-top: ' * 90000}\"><p>From: A Sender</p><p>Sent: Tuesday, November 17, 2026 2:33 PM</p></div>"
    began = time.perf_counter()
    assert "2:33" in guards._quoted_headers_out(text)
    assert time.perf_counter() - began < 0.5 * pace


# --- H3 and H4, review round 1 (2026-12-02) ---------------------------------------------------------------------------
# A numeric date (02/12/2026) was a date the guard could not read, so a real reply's attribution or header written so
# waited for a calendar read all year (F1): it is read both ways, day or month first, and the later reading counts,
# which is never earlier than the date meant. A whole attribution dated ahead, or with no day read, was joined to the
# next line, read three times a line and cut where the joined pair named a past day (F2): the first whole one decides.
# An invite block and a real quoted header after it, with only space between, are one run, which was judged by its last
# Date line alone (F3): each Date and Sent line now is judged by its own moment.

NUMERIC = {  # a real reply's or forward's header with its date in numbers, at the review's moment: the only time in each
    "Thunderbird's British attribution": "Thanks, that works.\n\nOn 18/11/2026 08:05, A Sender wrote:\n> The notes.",
    "the same, from last week": "Thanks, that works.\n\nOn 11/11/2026 14:05, A Sender wrote:\n> The notes.",
    "month first, with a four-digit year": "Thanks, that works.\n\nOn 11/17/2026 2:05 PM, A Sender wrote:\n> The notes.",
    "an Android forward in British English": ("FYI.\n\n-------- Original message --------\nFrom: A Sender <a@example.com>\n"
                                              "Date: 18/11/2026 08:05 (GMT-05:00)\nTo: B Reader\n\nThe notes."),
    "Outlook's short date": "See below.\n\n-----Original Message-----\nFrom: A Sender\nSent: 11/17/2026 4:45 PM\nTo: B Reader\n\nThe notes.",
}


@pytest.mark.parametrize("name", list(NUMERIC))
def test_a_numeric_date_is_read_both_ways_so_a_real_header_written_so_is_cut(name, at_review):
    assert guards._time_without_calendar([NUMERIC[name]], CONFIG, SESSION) is None, name
    assert stale(guards._time_without_calendar([NUMERIC[name] + "\n\nCould we talk at 4 pm?"], CONFIG, SESSION)), name


@pytest.mark.parametrize("name", list(MARKS))
def test_an_invite_whose_numeric_date_is_ahead_keeps_its_time_whatever_past_day_its_line_also_names(name, at_review):
    held = guards._time_without_calendar([MARKS[name].replace("Thursday, November 20, 2026", "Thursday 11/19/2026 (moved from Nov 17)")],
                                         CONFIG, SESSION)
    assert stale(held) and "`3:00 PM`" in held, (name, held)


JOINED = {  # a whole attribution the rule keeps, over a real one: it decides alone, never joined to the line after it
    "dated ahead in numbers": ("On 11/19/2026 at 3:00 PM, A Sender wrote:\n"
                               "On Tue, Nov 17, 2026 at 9:05 AM B Reader <b@example.com> wrote:\n> the agenda"),
    "with a year and no day": ("On Thursday at 3:00 PM for the 2026 plan, A Sender wrote:\n"
                               "On Tue, Nov 17, 2026 at 9:05 AM B Reader <b@example.com> wrote:\n> the agenda"),
}


@pytest.mark.parametrize("name", list(JOINED))
def test_the_first_whole_attribution_decides_and_is_never_joined_to_the_next(name, at_review):
    held = guards._time_without_calendar([JOINED[name]], CONFIG, SESSION)
    assert stale(held) and "`3:00 PM`" in held and "9:05" not in held, (name, held)


def test_each_whole_attribution_is_read_once(at_review, monkeypatch):
    """Two megabytes of attributions dated ahead took 2.35 s, each read three times with the lines after it."""
    reads, real = [], guards._sent_by_now
    monkeypatch.setattr(guards, "_sent_by_now", lambda said: reads.append(said) or real(said))
    guards._quoted_headers_out("\n".join(["On Thu, Nov 19, 2026 at 3:00 PM A Sender wrote:"] * 100))
    assert len(reads) == 100


SHARED = {  # an invite block of the message's own and a real quoted header after it, only space between: one run
    "in plain text": ("Here is the slot I propose:\n________________________________\nFrom: A Sender\n"
                      "Date: Thursday, November 19, 2026 3:00 PM\nSubject: Review\n\nFrom: B Reader\n"
                      "Date: Tue, Nov 17, 2026 at 9:05 AM\nSubject: Notes"),
    "in HTML, over Outlook for Mac's header": ("<p>Here is the slot I propose:</p><hr><p>From: A Sender</p><p>Date: Thursday, "
                                               f"November 19, 2026 3:00 PM</p><p>Subject: Review</p>{BORDER}<p><b>From:</b> B Reader"
                                               "<br><b>Date:</b> Tuesday, November 17, 2026 at 9:05 AM<br><b>Subject:</b> Notes</p></div>"),
}


@pytest.mark.parametrize("name", list(SHARED))
def test_an_invite_block_keeps_its_time_when_a_real_header_follows_it_in_one_run(name, at_review):
    """The run is kept where any Date or Sent line in it names a moment ahead, the quoted header's time with it: the
    error holds rather than passes."""
    held = guards._time_without_calendar([SHARED[name]], CONFIG, SESSION)
    assert stale(held) and "`3:00 PM`" in held, (name, held)


def test_a_forward_of_a_forward_is_still_cut_whole():
    text = ("FYI.\n\n---------- Forwarded message ---------\nFrom: A Sender <a@example.com>\nDate: Tue, Nov 17, 2026 at 2:33 PM\n"
            "Subject: Fwd: Notes\n\nFrom: B Reader <b@example.com>\nDate: Mon, Nov 16, 2026 at 4:00 PM\nSubject: Notes\n\nThe notes.")
    assert guards._time_without_calendar([text], CONFIG, SESSION) is None


# --- R14's follow-up (2026-12-01): a Codex session's own calendar read counts ----------------------------------------
# In a Codex session a detailed calendar read through the workspace server did not count, so an email stating a time
# already checked against it drew the code of its own. The rule read only a Claude Code transcript, and in Codex and Muse
# said it could not see a read. Codex records every call to an MCP tool, a script's and the model's own alike, as one
# `item_completed` event carrying the call, its result, its status and when it completed (`McpToolCall`); on the
# principal's Mac each of the 35 calendar reads in November's and December's rollouts was a script's `get_events` through
# `workspace-mcp`, asking for a range (`time_min`, `time_max`). Such a read now counts as Claude Code's does: this
# session's own, completed with no error, within the minutes, and holding the times the message names. In both harnesses
# a read whose call asks for a range holds only the times inside it, on a day the message names (written with its
# month's name, or as a date) where it names one, else on any day of the range; a read that asks for none holds any.

THREAD, OTHER = "01a00000-0000-7000-8000-00000000ca1e", "01a00000-0000-7000-8000-00000000ca1f"
CONFIRM = "Confirming Thursday, December 3, 2026 at 2:00 pm, as the calendar shows."
DAY = ("2026-12-03T00:00:00-05:00", "2026-12-04T00:00:00-05:00")


def codex_read(minutes_ago=1.0, span=DAY, status="completed", error=False, thread=THREAD, server="workspace-mcp",
               tool="get_events"):
    """A calendar read through the workspace server as Codex 0.171 records it, a script's call and the model's alike:
    one `item_completed` event with the call, its result and when it completed."""
    done = time.time() - minutes_ago * 60
    given = {"user_google_email": "me@example.com", "calendar_id": "primary", "detailed": True, "max_results": 100,
             **({"time_min": span[0], "time_max": span[1]} if span else {})}
    return {"timestamp": datetime.fromtimestamp(done, timezone.utc).isoformat().replace("+00:00", "Z"), "type": "event_msg",
            "payload": {"type": "item_completed", "thread_id": thread, "turn_id": "01a00000-0000-7000-8000-00000000ca11",
                        "started_at_ms": int(done * 1000) - 500, "completed_at_ms": int(done * 1000), "item": {
                            "type": "McpToolCall", "id": f"exec-{time.time_ns()}", "server": server, "tool": tool,
                            "status": status, "readOnlyHint": True, "arguments": given,
                            "result": {"content": [{"type": "text", "text": "[]"}], "isError": error}}}}


def codex_session(tmp_path, *lines, thread=THREAD):
    """A Codex session's rollout, its first line naming its own thread, as Codex writes it."""
    path = tmp_path / f"rollout-2026-12-01T10-00-00-{thread}.jsonl"
    meta = {"timestamp": datetime.now(timezone.utc).isoformat(), "type": "session_meta", "payload": {
        "id": thread, "session_id": thread, "originator": "Codex Desktop", "cli_version": "0.171.0"}}
    path.write_text("".join(json.dumps(line) + "\n" for line in (meta, *lines)), encoding="utf-8")
    return {"transcript_path": str(path), "session_id": thread}


def ask_codex(session, body=CONFIRM, config=CONFIG):
    return guards.check(MAIL, mail(body), config, cwd="/tmp", session=session)


def test_a_codex_sessions_own_calendar_read_through_the_workspace_server_clears_the_gate(tmp_path):
    """The report's case: the read is seen, and the email stating the time it checked asks only the ordinary code."""
    assert ordinary(ask_codex(codex_session(tmp_path, codex_read(minutes_ago=2))))


def test_a_codex_session_with_no_read_is_told_it_has_read_none_and_that_a_read_clears_it(tmp_path):
    held = ask_codex(codex_session(tmp_path))
    assert stale(held) and "has not read a calendar" in held and "make this identical call again" in held
    assert "cannot see" not in held


@pytest.mark.parametrize("how", ["read in another session", "another thread's read in this record", "stale",
                                 "of another day", "of other hours", "failed", "an error", "dated ahead of the clock"])
def test_a_codex_read_that_is_not_this_sessions_fresh_read_of_the_time_still_gates(tmp_path, how):
    reads = {"another thread's read in this record": [codex_read(thread=OTHER)], "stale": [codex_read(minutes_ago=30)],
             "of another day": [codex_read(span=("2026-12-04T00:00:00-05:00", "2026-12-05T00:00:00-05:00"))],
             "of other hours": [codex_read(span=("2026-12-03T09:00:00-05:00", "2026-12-03T12:00:00-05:00"))],
             "failed": [codex_read(status="failed")], "an error": [codex_read(error=True)],
             "dated ahead of the clock": [codex_read(minutes_ago=-120)]}.get(how, [])
    if how == "read in another session":
        codex_session(tmp_path, codex_read(thread=OTHER), thread=OTHER)  # another session's rollout, beside this one's
    held = ask_codex(codex_session(tmp_path, *reads))
    assert stale(held) and "cannot see" not in held, held
    assert ("do not cover it" in held) is how.startswith("of "), held


@pytest.mark.parametrize("body, span, holds", [
    ("See you at 2:00 pm.", ("2026-12-03T13:30:00-05:00", "2026-12-03T14:30:00-05:00"), True),   # a slot's own range
    ("See you at 2:00 pm.", ("2026-12-03T09:00:00-05:00", "2026-12-03T12:00:00-05:00"), False),  # the morning alone
    ("Does 3:30 suit you?", ("2026-12-03T15:00:00-05:00", "2026-12-03T16:00:00-05:00"), True),   # with no am or pm, either
    ("See you at 2:00 pm on 2026-12-03.", DAY, True),                                            # a day written as a date
    ("See you at 2:00 pm on 2026-12-04.", DAY, False),
    ("See you on 3 December 2026 at 2:00 pm.", DAY, True),
    ("Either Dec 3, 2026 at 2:00 pm or Dec 4, 2026 at 9:00 am.", DAY, True),                      # on a day the words name
    ("See you at 2:00 pm.", ("2026-11-30T00:00:00-05:00", "2026-12-07T00:00:00-05:00"), True),   # a week holds every hour
    ("See you at 2:00 pm.", ("2026-12-03", "2026-12-03"), True),                                  # a day by its date alone
    ("See you at 2:00 pm.", None, True),                                                         # a read that asks for no range
])
def test_a_read_holds_the_times_inside_the_range_it_asked_for(tmp_path, body, span, holds):
    reason = ask_codex(codex_session(tmp_path, codex_read(span=span)), body)
    assert ordinary(reason) if holds else stale(reason) and "do not cover it" in reason, reason


def test_a_day_written_without_its_year_is_the_nearest_such_day(tmp_path):
    from datetime import date, time as moment
    day = date.today() + timedelta(days=2)

    def on(when):
        return tuple(datetime.combine(when + timedelta(days=n), moment(0)).astimezone().isoformat() for n in (0, 1))
    body = f"See you on {day:%B} {day.day} at 2:00 pm."
    assert ordinary(ask_codex(codex_session(tmp_path, codex_read(span=on(day))), body))
    assert stale(ask_codex(codex_session(tmp_path, codex_read(span=on(day + timedelta(days=1)))), body))


def test_a_claude_code_read_holds_only_the_times_in_its_range_too():
    read_calendar(given={"timeMin": "2026-12-04T00:00:00-05:00", "timeMax": "2026-12-05T00:00:00-05:00"})
    held = ask(given=mail(CONFIRM))
    assert stale(held) and "do not cover it" in held
    read_calendar(given={"timeMin": DAY[0], "timeMax": DAY[1]})
    assert ordinary(ask(given=mail(CONFIRM)))


def test_a_codex_read_through_a_server_named_by_an_id_counts_where_the_setting_names_it(tmp_path):
    """Codex's hook writes the server's `-` as `_`; the setting names it as its server is named (A15)."""
    session = codex_session(tmp_path, codex_read(server=ID_NAMED[5:-2], tool="list_events"))
    assert stale(ask_codex(session))
    assert ordinary(ask_codex(session, config={**CONFIG, "fresh_calendar": {"reads": [ID_NAMED + "list_events"]}}))


def test_many_codex_reads_that_failed_cost_one_look_at_the_record(tmp_path, pace):
    session = codex_session(tmp_path, *[codex_read(minutes_ago=60 + n / 100, status="failed") for n in range(3000)])
    begun = time.perf_counter()
    assert stale(ask_codex(session))
    assert time.perf_counter() - begun < 0.6 * pace


# --- A45 (2026-12-01): a Muse session's own calendar read counts ------------------------------------------------------
# In Muse every message naming a time waited for the code of its own: the rule read a Claude Code transcript and a Codex
# rollout, and in Muse its hold said it could not see a read (the test that said so is replaced by this section; DeepSeek
# Harness's hold, which still says so, is in test_guards_dsh.py). Muse hands its hooks the session's id and no transcript
# (`transcript_path` is null), and keeps each session's record at <its sessions folder>/<year>/<month>/<day>/<the
# id>/session.jsonl, every line an event naming the session as its stream and when it was recorded, in microseconds. A
# tool call is the model's `assistant_tool_calls_committed` event (the call's id, the tool's name, its arguments as a JSON
# text); the task Muse runs for it (`proposed`, its kind `tool.<name>`, then `scheduled` by the call's id, `started` and
# its end); and the tool's effect, whose `tool_batch.effect.terminal` names the call and how it ended. On the principal's
# Mac (Muse 1.4.25) a headless session read free/busy through the workspace server (`mcp__workspace_mcp__query_freebusy`,
# asking for an hour) and its effect ended `completed`, its task `complete`; across that Mac's other Muse records a tool
# that failed ended `failed` with Muse's reason, and a shell that exited in an error ended `completed` with its task's
# terminal `failed`. Such a read now counts as the other harnesses' do: the session's own, found by its id in Muse's own
# sessions folder, ended completed, within the minutes, and holding the times the message names. The fixtures take the
# real record's shape; every value in them is invented.

MUSE, MUSE_OTHER = "01a00000-0000-7000-8000-00000000a045", "01a00000-0000-7000-8000-00000000a046"
FREEBUSY, MUSE_MAIL, MUSE_RUN = "mcp__workspace_mcp__query_freebusy", "mcp__workspace_mcp__send_gmail_message", "01a00000-0000-7000-8000-0000000000aa"
MUSE_ENDS = {  # how a tool's effect and then its task end, as Muse records each
    "completed": ({"kind": "completed", "task_completion": {"kind": "complete"}, "output_ref_count": 0}, {"kind": "completed"}),
    "completed by its task's terminal": ({"kind": "completed", "task_completion": {"kind": "terminal", "terminal": {"kind": "completed"}},
                                          "output_ref_count": 0}, {"kind": "completed"}),
    "failed": ({"kind": "failed", "reason": "the tool returned an error"}, {"kind": "failed", "reason": "the tool returned an error"}),
    "ended in an error": ({"kind": "completed", "task_completion": {"kind": "terminal", "terminal": {"kind": "failed", "reason": "the tool returned an error"}},
                           "output_ref_count": 0}, {"kind": "failed", "reason": "the tool returned an error"}),
    "timed out": ({"kind": "timed_out"}, {"kind": "timed_out"}),
    "cancelled": ({"kind": "cancelled", "reason": "main run completed"}, {"kind": "cancelled", "reason": "main run completed"}),
    "pending": ({"kind": "completed", "task_completion": {"kind": "pending"}, "output_ref_count": 0}, {"kind": "completed"}),  # 195 on the Mac, all shells
    "cancelled by its task's terminal": ({"kind": "completed", "task_completion": {"kind": "terminal", "terminal": {"kind": "cancelled",
                                          "reason": "terminated by bash_input"}}, "output_ref_count": 0}, {"kind": "cancelled", "reason": "terminated by bash_input"}),
}
_NUMBERS = itertools.count(1)


@pytest.fixture
def in_muse(monkeypatch):
    """What Muse gives its plugin's hooks: a payload with the session's id and no transcript, and the plugin's root named
    in the environment, by which the guard knows the harness."""
    monkeypatch.setenv("MUSE_PLUGIN_ROOT", "/nowhere/muse/plugins/synthesis-skills")


def muse_line(kind, payload, at, session=MUSE):
    """One line of a Muse session's record, as Muse 1.4.25 writes it."""
    n = next(_NUMBERS)
    return {"schema_version": 1, "id": f"01a00000-0000-7000-8000-{n:012x}", "stream": {"kind": "session", "id": session},
            "sequence": n, "recorded_at": at, "record_type": "event", "durability": "durable", "causation_id": None,
            "payload_type": kind, "payload_schema_version": 1, "payload": payload}


def muse_read(minutes_ago=1.0, span=DAY, end="completed", tool=FREEBUSY, session=MUSE, given=None, ident=None):
    """A calendar read as Muse 1.4.25 records it in its session's record, shaped as a free/busy read through the workspace
    server: the model's call (`ident` names its id), its arguments a JSON text; the task Muse runs for it and the hook's
    run, by the call's id; the tool's effect; and, as `end` says (a key of MUSE_ENDS, or None for none yet), the effect's
    end, the task's output and end, and the result handed back. The read's time is its effect's end."""
    done, n = int((time.time() - minutes_ago * 60) * 1e6), next(_NUMBERS)
    call, task = ident or f"call_01a00000{n:024x}", f"01a00000-0000-7000-9000-{n:012x}"
    asked = {"calendar_ids": ["primary"], "user_google_email": "me@example.com",
             **({"time_min": span[0], "time_max": span[1]} if span else {})} if given is None else given

    def run(event, at):
        return muse_line("runtime.session", {"kind": "run", "run_id": MUSE_RUN, "event": event}, at, session)

    def step(event, at):
        return muse_line("runtime.session", {"kind": "task", "run_id": MUSE_RUN, "task_id": task, "event": {"task_id": task, **event}}, at, session)

    def effect(record, at):
        return muse_line(f"tool_batch.effect.{record['kind']}", {"kind": "tool_batch_effect", "run_id": MUSE_RUN, "record": {
            "effect_id": task, "model_call_index": 0, "task_id": task, "task_stream": {"kind": "task", "id": task}, "call_id": call, **record}},
            at, session)
    hook = {"run_id": "plugin:synthesis-skills:synthesis-pre-tool-use:1", "hook_key": "plugin:synthesis-skills:synthesis-pre-tool-use",
            "event": "PreToolUse"}
    lines = [run({"kind": "assistant_tool_calls_committed", "message_id": f"m-{n}", "tool_calls": [
                 {"id": f"fc_{n}", "call_id": call, "name": tool, "args": json.dumps(asked) if isinstance(asked, dict) else asked}]}, done - 480_000),
             run({"kind": "task_stream_linked", "task_id": task, "task_stream": {"kind": "task", "id": task}, "execution_mode": "foreground"},
                 done - 470_000),
             step({"kind": "proposed", "task_kind": f"tool.{tool}"}, done - 460_000),
             run({"kind": "hook_run_started", **hook, "held_call": {"task_id": task, "tool_call_id": call}}, done - 450_000),
             run({"kind": "hook_run_terminal", **hook, "status": "completed", "exit_code": 0, "stdout": "", "stderr": "", "error": None}, done - 340_000),
             step({"kind": "accepted"}, done - 330_000),
             step({"kind": "scheduled", "idempotency_key": f"tool:{call}"}, done - 320_000),
             step({"kind": "side_effect_intent", "operation": f"tool:{tool}", "idempotency_key": f"tool:{call}",
                   "policy_decision": "allow:mcp_read_only_hint", "cancellation_handle": None, "parent_task_id": None}, done - 310_000),
             step({"kind": "started"}, done - 300_000),
             effect({"kind": "started", "tool_name": tool, "parallel_profile": {"kind": "remote_read_only"}}, done - 290_000)]
    if end is None:
        return lines
    outcome, finished = MUSE_ENDS[end]
    return lines + [effect({"kind": "terminal", "outcome": outcome}, done),
                    *([step({"kind": "output", "chunk": "Busy periods: 0", "final_result": True}, done + 6_000)] if finished["kind"] == "completed" else []),
                    step(finished, done + 10_000),
                    run({"kind": "tool_result_batch_committed", "batch_id": f"m-{n}", "results": [
                        {"tool_call_index": 0, "tool_call_id": call, "text": "Busy periods: 0"}]}, done + 19_000)]


def muse_call(ident, session=MUSE, tool=MUSE_MAIL):
    """The model's committed call of the tool the guard judges, as Muse records it before that call's hook runs (in the
    principal's record the call is sequence 94 and its hook's start 97)."""
    return muse_line("runtime.session", {"kind": "run", "run_id": MUSE_RUN, "event": {
        "kind": "assistant_tool_calls_committed", "message_id": f"m-{ident}", "tool_calls": [
            {"id": "fc_" + ident.partition("_")[2], "call_id": ident, "name": tool, "args": json.dumps(mail(CONFIRM))}]}},
        int(time.time() * 1e6) - 1_000, session)


def muse_session(*reads, session=MUSE, folder=None, day=("2026", "12", "01"), call=None, parent=None):
    """A Muse session's record in Muse's own sessions folder (`folder` names another; a sub-agent's lies in its `parent`'s
    folder, under subagent/), its opening lines as Muse writes them, each read's lines, and the model's committed call of
    the send the guard judges (`call`: its id, or False for none); and the payload that call's hook gets, which names the
    session by its id and the call by `tool_use_id`."""
    record = Path(folder or paths.transcript_roots()["muse"]).joinpath(*day, *((parent, "subagent") if parent else ()), session, "session.jsonl")
    ident = f"call_01a00000{next(_NUMBERS):024x}" if call is None else call
    at, opened = int((time.time() - 3600) * 1e6), record.exists()
    record.parent.mkdir(parents=True, exist_ok=True)
    head = [] if opened else [
        {"retained_frame": "session_permission_transaction", "frame_schema_version": 1, "outer_log_ordinal": 1, "children": []},
        muse_line("runtime.session.metadata", {"kind": "metadata", "record": {"provider_id": "example", "build": {"semver": "1.4.25"}}}, at, session),
        muse_line("session.opened.observed", {"kind": "session_opened", "record": {"schema_version": 1, "session_id": session, "resume": False}},
                  at + 5_000, session)]
    with record.open("a", encoding="utf-8") as handle:
        handle.write("".join(json.dumps(line) + "\n" for line in [*head, *(line for read in reads for line in read),
                                                                  *([muse_call(ident, session)] if ident else [])]))
    return {"session_id": session, "transcript_path": None, "hook_event_name": "PreToolUse", "tool_name": MUSE_MAIL,
            "cwd": "/tmp", **({"tool_use_id": ident} if ident else {})}


def ask_muse(session, body=CONFIRM, config=CONFIG):
    return guards.check(MUSE_MAIL, mail(body), config, cwd="/tmp", session=session)


@pytest.mark.parametrize("reported_tool", ["", "mcp__workspace_mcp__list_calendars"])
def test_a_muse_calendar_read_needs_the_native_tool_named_in_the_record(in_muse, reported_tool):
    session = muse_session(muse_read(minutes_ago=2))
    assert ordinary(ask_muse(session))
    assert stale(ask_muse({**session, "tool_name": reported_tool}))


def test_a_calendar_read_completed_on_another_muse_stream_does_not_cover_this_message(in_muse):
    reading = muse_read(minutes_ago=2)
    for line in reading:
        if line["payload_type"] == "tool_batch.effect.terminal":
            line["stream"]["id"] = MUSE_OTHER
    assert stale(ask_muse(muse_session(reading)))


def test_an_fc_id_on_another_muse_stream_does_not_identify_this_message(in_muse):
    call = "call_01a000000000000000000000000000fa"
    session = muse_session(muse_read(minutes_ago=2), [muse_call(call, session=MUSE_OTHER)], call=False)
    assert stale(ask_muse({**session, "tool_use_id": "fc_" + call.removeprefix("call_")}))


@pytest.mark.parametrize("draft_check", [False, True])
@pytest.mark.parametrize("case", ["own call", "two concurrent calls", "missing native call"])
def test_muse_local_sender_carries_its_own_calendar_check_to_message_review(in_muse, tmp_path, monkeypatch, case, draft_check):
    from synthesis import approvals

    account = tmp_path / "account"
    folder = account / ".local" / "share" / "muse" / "sessions"
    call = "call_01a000000000000000000000000000ac"
    session = muse_session(muse_read(minutes_ago=2), [muse_call(call, tool="exec_command")], call=False, folder=folder)
    session.update(tool_use_id=call, tool_name="exec_command")
    if case == "missing native call":
        del session["tool_use_id"]
    sender = tmp_path / "messages_send.py"
    sender.write_text("pass\n", encoding="utf-8")
    run = {"program": str(sender), "argv": ["--text-file", "weather.txt"], "cwd": str(tmp_path)}
    command = f"python3 {sender} --text-file weather.txt"
    if draft_check:
        run["argv"].append("--check-draft")
        command += " --check-draft"
    config = {**CONFIG, "send_tools": [*CONFIG["send_tools"], "imessage_send"]}
    monkeypatch.setattr(paths, "account_home", lambda: account)
    monkeypatch.setattr(sends, "_harness", lambda: [91, "fixture-start"])
    monkeypatch.setattr(sends, "_ancestors", lambda: {(91, "fixture-start")})
    monkeypatch.setattr(sends, "_own_line", lambda: command)
    assert guards.check("exec_command", {"cmd": command}, config, cwd=str(tmp_path), session=session) is None
    if case == "two concurrent calls":
        other = "call_01a000000000000000000000000000ad"
        muse_session([muse_call(other, tool="exec_command")], call=False, folder=folder)
        assert guards.check("exec_command", {"cmd": command}, config, cwd=str(tmp_path),
                            session={**session, "tool_use_id": other}) is None
    monkeypatch.setattr(approvals, "IN_HOOK", False)
    given = {"to": "+12025550100", "text": CONFIRM}
    if draft_check:
        import runpy
        sender_api = runpy.run_path(str(Path(__file__).resolve().parents[1] / "skills" / "synthesis-local-messaging" /
                                       "scripts" / "messages_send.py"))
        def check():
            return sender_api["_check_draft"](guards, config, "imessage_send", given, run)
        if case == "own call":
            assert check() == {"status": "draft-checked", "calendar": "verified", "sent": False, "authorized": False}
        else:
            with pytest.raises(sender_api["Refused"], match="calendar"):
                check()
    else:
        verdict = guards.check_send("imessage_send", given, config, run=run)
        assert (ordinary(verdict) if case == "own call" else stale(verdict)), verdict
    assert sends.ticket(run) is None


@pytest.mark.parametrize("end", ["completed", "completed by its task's terminal"])
def test_a_muse_sessions_own_calendar_read_clears_the_gate(in_muse, end):
    """The principal's case: a free/busy read of the hour the message names, through the workspace server, in the
    session's own record, found by its id; the message asks only the ordinary code."""
    span = ("2026-12-03T13:30:00-05:00", "2026-12-03T14:30:00-05:00")
    assert ordinary(ask_muse(muse_session(muse_read(minutes_ago=2, span=span, end=end))))


def test_a_detailed_muse_read_of_the_day_clears_it_too(in_muse):
    given = {"user_google_email": "me@example.com", "calendar_id": "primary", "detailed": True, "time_min": DAY[0], "time_max": DAY[1]}
    assert ordinary(ask_muse(muse_session(muse_read(tool="mcp__workspace_mcp__get_events", given=given))))


def test_a_muse_session_with_no_read_is_told_that_a_read_clears_it(in_muse):
    held = ask_muse(muse_session())
    assert stale(held) and "has not read a calendar" in held and "make this identical call again" in held
    assert "cannot see" not in held


@pytest.mark.parametrize("how", ["read in another session", "another session's lines in this record", "failed", "ended in an error",
                                 "timed out", "cancelled", "pending", "cancelled by its task's terminal", "not ended", "stale",
                                 "of another day", "of other hours", "dated ahead of the clock", "arguments that are no object"])
def test_a_muse_read_that_is_not_this_sessions_fresh_completed_read_of_the_time_still_gates(in_muse, how):
    reads = {"another session's lines in this record": [muse_read(session=MUSE_OTHER)], "failed": [muse_read(end="failed")],
             "ended in an error": [muse_read(end="ended in an error")], "timed out": [muse_read(end="timed out")],
             "cancelled": [muse_read(end="cancelled")], "pending": [muse_read(end="pending")],
             "cancelled by its task's terminal": [muse_read(end="cancelled by its task's terminal")],
             "not ended": [muse_read(end=None)], "stale": [muse_read(minutes_ago=30)],
             "of another day": [muse_read(span=("2026-12-04T00:00:00-05:00", "2026-12-05T00:00:00-05:00"))],
             "of other hours": [muse_read(span=("2026-12-03T09:00:00-05:00", "2026-12-03T12:00:00-05:00"))],
             "dated ahead of the clock": [muse_read(minutes_ago=-120)],
             "arguments that are no object": [muse_read(given="time_min=2026-12-03")]}.get(how, [])
    if how == "read in another session":
        muse_session(muse_read(session=MUSE_OTHER), session=MUSE_OTHER)  # another session's record, in its own folder
    held = ask_muse(muse_session(*reads))
    assert stale(held) and "cannot see" not in held, held
    assert ("do not cover it" in held) is how.startswith("of "), held


@pytest.mark.parametrize("tool", ["mcp__sentry__search_events", "mcp__github__list_events", "mcp__workspace_mcp__manage_event", "tool_search"])
def test_a_muse_tool_that_is_no_calendar_read_still_gates(in_muse, tool):
    """Read by `_reads_calendar`, as in the other harnesses: an error tracker's events, a repository's, a calendar write,
    and Muse's own search for tools, whose query named free/busy before the principal's session read it, are none."""
    given = {"limit": 10, "query": "workspace-mcp query_freebusy calendar freebusy"} if tool == "tool_search" else None
    assert stale(ask_muse(muse_session(muse_read(tool=tool, given=given))))


@pytest.mark.parametrize("how", ["an id that finds no record", "a payload that names a record elsewhere", "its folder a link out",
                                 "its record a link out", "its day a link out", "its folder a link to another session's",
                                 "two folders that hold its id", "an id that is a pattern"])
def test_only_the_record_in_its_own_folder_of_muses_sessions_folder_is_read(in_muse, tmp_path, how):
    """Muse's record is found by the session's id alone, the one file at <the sessions folder>/<year>/<month>/<day>/<the
    id>/session.jsonl, and read only where that is where it really is: a record anywhere else holds no read of this
    session's, however the payload or a link points at it."""
    root, outside, call = Path(paths.transcript_roots()["muse"]), tmp_path / "elsewhere", "call_01a00000000000000000000000000a45"
    day, session = root / "2026" / "12" / "01", {"session_id": MUSE, "transcript_path": None, "hook_event_name": "PreToolUse", "cwd": "/tmp",
                                                 "tool_use_id": call, "tool_name": MUSE_MAIL}  # committed in each record below
    if how == "a payload that names a record elsewhere":
        muse_session(muse_read(), folder=outside, call=call)
        session["transcript_path"] = str(outside / "2026" / "12" / "01" / MUSE / "session.jsonl")
    elif how == "its folder a link out":
        muse_session(muse_read(), folder=outside, call=call)
        day.mkdir(parents=True)
        (day / MUSE).symlink_to(outside / "2026" / "12" / "01" / MUSE, target_is_directory=True)
    elif how == "its record a link out":
        muse_session(muse_read(), folder=outside, call=call)
        (day / MUSE).mkdir(parents=True)
        (day / MUSE / "session.jsonl").symlink_to(outside / "2026" / "12" / "01" / MUSE / "session.jsonl")
    elif how == "its day a link out":
        muse_session(muse_read(), folder=outside, call=call)
        day.parent.mkdir(parents=True)
        day.symlink_to(outside / "2026" / "12" / "01", target_is_directory=True)
    elif how == "its folder a link to another session's":
        muse_session(muse_read(), [muse_call(call)], session=MUSE_OTHER, call=False)  # this session's lines, in another session's folder
        (day / MUSE).symlink_to(day / MUSE_OTHER, target_is_directory=True)
    elif how == "two folders that hold its id":
        muse_session(muse_read(), call=call)
        muse_session(muse_read(), day=("2026", "11", "30"), call=call)
    elif how == "an id that is a pattern":
        muse_session(muse_read(), call=call)
        session["session_id"] = MUSE[:-1] + "?"
    assert stale(ask_muse(session))
    if how == "a payload that names a record elsewhere":  # the same lines in the session's own folder clear it
        muse_session(muse_read(), call=call)
        assert ordinary(ask_muse(session))


# Review round 1 (2026-12-01): a read counts only for the call it is judged with. Muse 1.4.25's hook input names the session
# (`session_id`), its `agent_type` and the call (`tool_use_id`), and no `agent_id`, so a sub-agent was not told apart: one
# whose payload named its own id found no record and was told to read again, which no read could satisfy, and one whose
# payload named its parent's id was cleared by the parent's read (with a send window open it went out with no code). A
# sub-agent's record lies under its parent's folder, at <day>/<parent>/subagent/<its id>/session.jsonl. Now the payload's
# call must be one the session committed on its own stream in the record its id finds; any other is held, and a
# sub-agent's hold says its own reads are not seen.
CHILD = "01a00000-0000-7000-8000-00000000c0de"


def test_a_muse_sub_agent_whose_payload_names_its_own_id_is_told_its_own_reads_are_not_seen(in_muse):
    muse_session(muse_read(minutes_ago=2), call=False)  # the parent read the calendar too
    child = muse_session(muse_read(minutes_ago=2, session=CHILD), session=CHILD, parent=MUSE)
    held = ask_muse(child)
    assert stale(held) and "cannot see a calendar read in a sub-agent's own record" in held, held
    assert "make this identical call again" not in held


def test_a_muse_sub_agent_whose_payload_names_its_parents_id_is_not_cleared_by_the_parents_read(in_muse):
    """The blocker: the payload names the parent's id and an agent type, as Claude Code's does, and the call is the
    sub-agent's, committed in its own record. The parent needs its own fresh calendar read.
    Its outgoing message still requires approval when a send window is open."""
    parent = muse_session(muse_read(minutes_ago=2), call=False)
    child = muse_session(session=CHILD, parent=MUSE)
    asked = {**parent, "agent_type": "general-purpose", "tool_use_id": child["tool_use_id"]}
    held = ask_muse(asked)
    assert stale(held) and "cannot see a calendar read in a sub-agent's own record" in held, held
    config, body = {**CONFIG, "send_window_signatures": [r"sent by Ragbot"]}, CONFIRM + "\n\nsent by Ragbot"
    sends.open_window(1, ["all"], count=5)
    try:
        assert stale(ask_muse(asked, body=body, config=config))
        own = muse_session(call=None)  # the parent's own call, committed on its own stream
        assert ordinary(ask_muse({**own, "agent_type": "general-purpose"}, body=body, config=config))
    finally:
        sends.close_window()


def test_a_call_the_session_committed_on_its_own_stream_counts_whatever_agent_type_its_payload_names(in_muse):
    session = muse_session(muse_read(minutes_ago=2))
    assert ordinary(ask_muse({**session, "agent_type": "main"}))


@pytest.mark.parametrize("by", ["call_id", "id"])
def test_the_call_is_found_by_the_id_its_hook_names(in_muse, by):
    """Muse's hook names the call it holds by its `call_id` (`held_call.tool_call_id`); its `fc_` id is the same call's."""
    session = muse_session(muse_read(minutes_ago=2))
    assert ordinary(ask_muse({**session, "tool_use_id": session["tool_use_id"] if by == "call_id" else "fc_" + session["tool_use_id"][5:]}))


@pytest.mark.parametrize("how", ["no call named", "a call the record does not hold", "the call on another session's stream"])
def test_a_muse_call_the_sessions_record_does_not_hold_is_held_whatever_it_read(in_muse, how):
    call = "call_01a000000000000000000000000c0a11"
    lines = [muse_call(call, session=MUSE_OTHER)] if how == "the call on another session's stream" else []
    session = muse_session(muse_read(minutes_ago=2), lines, call=False)
    held = ask_muse({**session, "tool_use_id": call} if how != "no call named" else session)
    assert stale(held) and "cannot see a calendar read in a record that holds this call" in held, held
    assert "sub-agent" not in held


@pytest.mark.parametrize("how", ["the ticket's session", "the shell's environment", "the environment naming another session"])
def test_a_muse_message_judged_from_a_shell_names_no_call_and_is_held(in_muse, tmp_path, monkeypatch, how):
    """A ticket naming the session alone carries no native call, and a check with no
    session takes the id the command's environment names, which may be another session's. No read is tied to the call."""
    from synthesis import approvals
    monkeypatch.setattr(approvals, "IN_HOOK", False)
    monkeypatch.setattr(paths, "account_home", lambda: tmp_path / "account")
    monkeypatch.delenv("SYNTHESIS_SESSION", raising=False)
    folder = tmp_path / "account" / ".local" / "share" / "muse" / "sessions"
    muse_session(muse_read(minutes_ago=2), folder=folder)
    muse_session(muse_read(minutes_ago=2, session=MUSE_OTHER), session=MUSE_OTHER, folder=folder)
    monkeypatch.setenv("MUSE_SESSION_ID", MUSE_OTHER if how == "the environment naming another session" else MUSE)
    held = guards.check_send(MUSE_MAIL, mail(CONFIRM), CONFIG, session={"session_id": MUSE} if how == "the ticket's session" else None)
    assert stale(held) and "cannot see a calendar read in a record that holds this call" in held, held


def test_from_a_shell_the_record_is_looked_for_in_the_accounts_own_home_never_one_a_command_names(in_muse, tmp_path, monkeypatch):
    """A check from a script runs inside the agent's command, whose environment can name any folder as Muse's data: there
    the record is looked for only in the account's own home, as the user database names it (A9)."""
    from synthesis import approvals
    monkeypatch.setattr(approvals, "IN_HOOK", False)
    monkeypatch.setattr(paths, "account_home", lambda: tmp_path / "account")
    muse_session(muse_read())  # in the folder the environment's XDG_DATA_HOME names
    assert guards._muse_record(MUSE) == ("", False)
    muse_session(muse_read(), folder=tmp_path / "account" / ".local" / "share" / "muse" / "sessions")
    found = os.path.realpath(tmp_path / "account" / ".local" / "share" / "muse" / "sessions" / "2026" / "12" / "01" / MUSE / "session.jsonl")
    assert guards._muse_record(MUSE) == (found, False)


# Review round 1, item 3: a call's id can come back. An id stayed asked for good, and any later end naming it counted: a
# free/busy read that failed half an hour earlier, then a shell call that reused its id and ended a minute ago, cleared
# the message. An id is now dropped when a later call reuses it, and spent at its first end.
REUSED = "call_01a00000000000000000000000000001"


@pytest.mark.parametrize("how", ["a failed read's id reused by a shell call", "a stale read's id reused by a shell call",
                                 "a read's end recorded again"])
def test_a_reused_call_id_brings_no_read_back(in_muse, how):
    old = muse_read(minutes_ago=30, end="failed" if how.startswith("a failed") else "completed", ident=REUSED)
    later = ([line for line in muse_read(minutes_ago=1, ident=REUSED) if line["payload_type"] == "tool_batch.effect.terminal"]
             if how == "a read's end recorded again" else muse_read(minutes_ago=1, span=None, tool="bash", given={"command": "ls"}, ident=REUSED))
    assert stale(ask_muse(muse_session(old, later)))


def test_a_later_calendar_read_that_reuses_an_id_is_a_read_of_its_own(in_muse):
    assert ordinary(ask_muse(muse_session(muse_read(minutes_ago=30, end="failed", ident=REUSED), muse_read(minutes_ago=1, ident=REUSED))))


def test_a_muse_payload_that_names_no_session_finds_no_record_and_is_held(in_muse):
    """The id then comes from the environment, here a Claude Code session's, which finds no Muse record."""
    session = muse_session(muse_read(minutes_ago=2))
    held = ask_muse({key: value for key, value in session.items() if key != "session_id"})
    assert stale(held) and "cannot see a calendar read in a record that holds this call" in held, held


def test_a_muse_line_whose_time_is_too_large_to_read_is_malformed_and_holds(in_muse):
    """A time of four hundred digits overflowed its division into seconds outside the parser's guard, and the check raised."""
    read = muse_read(minutes_ago=2)
    for line in read:
        line["recorded_at"] = int("9" * 400) if line["payload_type"] == "tool_batch.effect.terminal" else line["recorded_at"]
    assert stale(ask_muse(muse_session(read)))


def test_many_muse_reads_that_failed_cost_one_look_at_the_record(in_muse, pace):
    session = muse_session(*[muse_read(minutes_ago=60 + n / 100, end="failed") for n in range(3000)])
    begun = time.perf_counter()
    assert stale(ask_muse(session))
    assert time.perf_counter() - begun < 0.6 * pace


@pytest.mark.parametrize("tool", ["messages_send", "imessage_send"])
def test_local_calendar_attribution_is_used_only_for_the_calendar_check(monkeypatch, tool):
    from synthesis import approvals

    calendar = {"tool_name": "calendar fixture"}
    seen = []

    def check_calendar(texts, config, session):
        seen.append(session)
        return None

    def cannot_spend(*args, **kwargs):
        pytest.fail("Calendar metadata reached a spending path")

    class RequestNeeded(Exception):
        pass

    def needs_request(kind, subject, summary, moment=False):
        assert kind == "send" and subject["tool"] == tool
        raise RequestNeeded

    monkeypatch.setattr(sends, "ticket", lambda run: calendar)
    monkeypatch.setattr(guards, "_time_without_calendar", check_calendar)
    monkeypatch.setattr(sends, "batch_spend", cannot_spend)
    monkeypatch.setattr(sends, "covered", cannot_spend)
    monkeypatch.setattr(approvals, "consume", cannot_spend)
    monkeypatch.setattr(approvals, "request", needs_request)
    with pytest.raises(RequestNeeded):
        guards.check_send(tool, {"to": "reader@example.invalid", "text": "Book club at noon."}, {"send_tools": [tool]})
    assert seen == [calendar]
