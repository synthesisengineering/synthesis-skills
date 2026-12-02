"""A message that names a clock time goes out on a fresh read of the calendar.

2026-11-12: a meeting request offered a time that a new invitation, arrived half an hour earlier, overlapped. The
calendar had been read when the message was drafted, and the draft then waited for its approval. Every send waits
for one, so every offer of a time has that window. The guard cannot know that a message proposes a meeting; it can
know that its words name a clock time and when this session last read a calendar. Replayed over recorded messages
(2026-11-13): of 451 distinct messages sent to people on 76 days, 143 named a clock time, and the session had read a
calendar in the ten minutes before for 54 of them; of the 37 with words of offering beside the time, for 20.
"""

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone

import pytest

from synthesis import guards, sends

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
def _session(principal):
    global _approve, RECORD, SESSION
    _approve, RECORD = principal, principal.transcript
    RECORD.touch()
    SESSION = {"transcript_path": str(RECORD), "session_id": "S-principal"}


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


def test_in_a_harness_whose_record_the_guard_does_not_read_the_hold_says_so(tmp_path, monkeypatch):
    """In Muse the read is never seen, so the hold asked for a read that could not clear it. (Codex's is read since R14's
    follow-up: see its section below.)"""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    log = tmp_path / "data" / "muse" / "sessions" / "2026" / "11" / "13" / "S-principal" / "session.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"recorded_at": int(time.time() * 1e6), "payload_type": "runtime.session", "payload": {}}) + "\n",
                   encoding="utf-8")
    held = guards.check(MAIL, mail(), CONFIG, cwd="/tmp", session={"transcript_path": str(log), "session_id": "S-principal"})
    assert stale(held) and "cannot see" in held and "as it is" in held and "make this identical call again:" not in held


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
    assert stale(held) and "`4 pm`" in held and "2:33" not in held, held


def test_the_quoted_messages_own_words_still_name_their_time():
    held = ask(given=forward(quoted_words="<p>Would Friday at 3 pm suit you?</p>"))
    assert stale(held) and "`3 pm`" in held and "2:33" not in held, held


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
    "a date the guard cannot read, of this year": ("Sent: 11/18/2026 9:05 AM", True),
    "a date the guard cannot read, of a year before": ("Sent: 11/18/2025 9:05 AM", False),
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
    assert stale(held) and "`4 pm`" in held and "2:33" not in held, held
    held = ask(OUTLOOK_REPLY, {"message_id": "m1", "body": outlook_reply(quoted="Would Friday at 3 pm suit you?")})
    assert stale(held) and "`3 pm`" in held and "2:33" not in held, held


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
