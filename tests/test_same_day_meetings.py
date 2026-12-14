"""A meeting is never put on today by an agent's choice.

On 2026-11-09 an agent staged a meeting into the first open slot of the same day, three days
running, because the requester had suggested "tomorrow or Monday". The principal already
approved every invitation, but nothing in that approval said the meeting was today. With
`same_day_meetings` in the config, a calendar write that starts today and invites someone
else waits for an approval of its own that names it same-day. A hold with no attendees, a
meeting with an exempt attendee, and every config without the key behave as before.
"""

import json
import os
import shlex
import time
from datetime import date, datetime

import pytest

from synthesis import approvals, guards, sends

MANAGE, CREATE = "mcp__workspace__manage_event", "mcp__workspace__create_event"
TODAY, TOMORROW = "2026-11-09", "2026-11-10"
CONFIG = {"send_tools": ["mcp__*__manage_event", "mcp__*__create_event"],
          "same_day_meetings": {"exempt": ["chief@example.com", "*@board.example.com"]},
          "account_routing": {"default_account": "me@example.com",
                              "workspaces": {"/nowhere": {"account": "me@work.example", "aliases": ["me@alias.example"]}}}}


def event(day=TODAY, attendees=("a@example.com",), **more):
    return {"summary": "Follow-up", "start_time": f"{day}T15:00:00", "end_time": f"{day}T15:30:00",
            "attendees": list(attendees), "user_google_email": "me@example.com", **more}


@pytest.fixture(autouse=True)
def _monday(monkeypatch, principal):
    monkeypatch.setattr(guards, "_today", lambda: date(2026, 11, 9), raising=False)
    global _approve
    _approve = principal


def same_day(reason) -> bool:
    return bool(reason) and "same-day" in reason


def takes_off(reason) -> bool:
    """The hold of a calendar write that may take people off a meeting (the principal's ruling of 2026-12-02)."""
    return bool(reason) and "take people off" in reason and "approve followed by the code" in reason


def test_an_invitation_for_today_waits_for_an_approval_that_says_it_is_today():
    reason = guards.check(CREATE, event(), CONFIG, cwd="/tmp")
    assert same_day(reason) and "today" in reason and "1 other" in reason and "another day" in reason
    _approve(reason)
    assert guards.check(CREATE, event(), CONFIG, cwd="/tmp") is None
    assert same_day(guards.check(CREATE, event(), CONFIG, cwd="/tmp"))  # one approval, one meeting


@pytest.mark.parametrize("attendees, count", [(["a@example.com", "b@example.com"], "2 others"),
                                              ([{"email": "A@example.com", "displayName": "A"}], "1 other."),
                                              ("a@example.com, Someone <b@example.com>", "2 others")])
def test_attendees_are_counted_in_whatever_shape_the_connector_takes(attendees, count):
    reason = guards.check(CREATE, event(attendees=attendees) if isinstance(attendees, list) else {**event(), "attendees": attendees},
                          CONFIG, cwd="/tmp")
    assert same_day(reason) and count in reason


def test_the_ordinary_invitation_approval_does_not_cover_a_meeting_today():
    code = approvals.request("send", {"tool": CREATE, "input": event()}, "an ordinary invitation")
    _approve(f"code {code}")
    assert same_day(guards.check(CREATE, event(), CONFIG, cwd="/tmp"))


def test_a_meeting_on_another_day_takes_the_ordinary_approval():
    reason = guards.check(CREATE, event(TOMORROW), CONFIG, cwd="/tmp")
    assert "approval" in reason and not same_day(reason)
    _approve(reason)
    assert guards.check(CREATE, event(TOMORROW), CONFIG, cwd="/tmp") is None


@pytest.mark.parametrize("attendees", [["chief@example.com"], ["a@example.com", "Chair <chair@board.example.com>"],
                                       [{"email": "CHIEF@example.com"}]])
def test_a_meeting_with_an_exempt_attendee_takes_the_ordinary_approval(attendees):
    reason = guards.check(CREATE, event(attendees=attendees), CONFIG, cwd="/tmp")
    assert "approval" in reason and not same_day(reason)


def test_the_principals_own_addresses_are_not_other_people():
    reason = guards.check(CREATE, event(attendees=["me@work.example", "me@alias.example", "me@example.com"]), CONFIG, cwd="/tmp")
    assert "approval" in reason and not same_day(reason)


def test_the_principals_other_addresses_can_be_listed_with_the_rule():
    """Account routing names only the accounts it routes; a personal address invited to a work event is still the principal."""
    config = {**CONFIG, "same_day_meetings": {"exempt": [], "own": ["me@home.example", "*@family.example"]}}
    reason = guards.check(CREATE, event(attendees=["me@home.example", "Partner <p@family.example>"]), config, cwd="/tmp")
    assert "approval" in reason and not same_day(reason)
    assert same_day(guards.check(CREATE, event(attendees=["me@home.example", "a@example.com"]), config, cwd="/tmp"))


def test_a_hold_with_no_attendees_is_untouched():
    hold = {"summary": "Hold", "start_time": f"{TODAY}T15:00:00", "end_time": f"{TODAY}T16:00:00", "send_updates": "none",
            "user_google_email": "me@example.com"}
    assert guards.check(CREATE, hold, CONFIG, cwd="/tmp") is None


def test_without_the_setting_nothing_changes():
    config = {k: v for k, v in CONFIG.items() if k != "same_day_meetings"}
    reason = guards.check(CREATE, event(), config, cwd="/tmp")
    assert "approval" in reason and not same_day(reason)


@pytest.mark.parametrize("start", [
    {"start_time": f"{TODAY}T15:00:00-05:00"}, {"startTime": f"{TODAY}T15:00"}, {"start": f"{TODAY} 15:00"},
    {"start": {"dateTime": f"{TODAY}T15:00:00-05:00", "timeZone": "America/New_York"}}, {"start": {"date": TODAY}},
    {"events": [{"title": "Later", "start": f"{TOMORROW}T10:00", "attendees": ["a@example.com"]},
                {"title": "Now", "start": f"{TODAY}T16:00", "attendees": ["b@example.com"]}]},
])
def test_every_shape_of_start_is_read(start):
    call = {"summary": "Follow-up", "user_google_email": "me@example.com", **start}
    call.setdefault("attendees", ["a@example.com"]) if "events" not in call else None
    assert same_day(guards.check(CREATE, call, CONFIG, cwd="/tmp"))


def test_a_connector_that_names_its_tool_with_hyphens_is_read_too():
    call = {"events": [{"title": "Now", "start": f"{TODAY}T16:00", "attendees": [{"email": "b@example.com"}]}]}
    assert same_day(guards.check("mcp__planner__planner-calendar-create-events", call, CONFIG, cwd="/tmp"))


def test_a_start_given_in_another_zone_counts_when_it_is_today_here(monkeypatch):
    import time
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:  # 01:00 UTC on the 10th is 20:00 on the 9th in New York
        assert same_day(guards.check(CREATE, event(start_time="2026-11-10T01:00:00Z"), CONFIG, cwd="/tmp"))
    finally:
        monkeypatch.undo()
        time.tzset()


def test_moving_a_meeting_to_today_counts_and_an_update_that_sets_no_start_does_not():
    move = {"action": "update", "event_id": "e1", "start_time": f"{TODAY}T16:00:00", "attendees": ["a@example.com"],
            "user_google_email": "me@example.com"}
    assert same_day(guards.check(MANAGE, move, CONFIG, cwd="/tmp"))
    retitle = {"action": "update", "event_id": "e1", "summary": "Follow-up (30 min)", "attendees": ["a@example.com"],
               "user_google_email": "me@example.com"}
    reason = guards.check(MANAGE, retitle, CONFIG, cwd="/tmp")
    assert "approval" in reason and not same_day(reason)


def test_moving_an_existing_meeting_to_today_counts_though_the_call_names_no_guests():
    """The guests are on the event, not in the call, so the move is held, with notifications on or off."""
    for tool, call in ((MANAGE, {"action": "update", "event_id": "e1", "start_time": f"{TODAY}T16:00:00"}),
                       ("mcp__gcal__update_event", {"eventId": "e1", "startTime": f"{TODAY}T16:00:00"}),
                       ("mcp__planner__planner-calendar-update-events",
                        {"updates": [{"updateType": "UPDATE", "event": {"eventId": "e1"},
                                      "update": {"period": {"type": "DATE_TIME", "start": {"dateTime": f"{TODAY}T16:00:00"}}}}]})):
        reason = guards.check(tool, {**call, "user_google_email": "me@example.com"}, CONFIG, cwd="/tmp")
        assert same_day(reason) and "moves" in reason, (tool, reason)
    quiet = {"action": "update", "event_id": "e1", "start_time": f"{TODAY}T16:00:00", "send_updates": "none",
             "user_google_email": "me@example.com"}
    assert same_day(guards.check(MANAGE, quiet, CONFIG, cwd="/tmp"))  # silence does not make a move harmless


def test_people_being_removed_and_rooms_are_not_invited_guests():
    call = {"eventId": "e1", "summary": "Focus", "removedAttendeeEmails": ["a@example.com"], "user_google_email": "me@example.com"}
    reason = guards.check("mcp__gcal__update_event", call, CONFIG, cwd="/tmp")
    assert "approval" in reason and not same_day(reason)  # no start in the call, and nobody added
    room = event(attendees=[{"email": "c_18abc@resource.calendar.google.com", "resource": True}])
    reason = guards.check(CREATE, room, CONFIG, cwd="/tmp")
    assert "approval" in reason and not same_day(reason)


def test_participants_are_guests_too():
    call = {"summary": "Follow-up", "start_time": f"{TODAY}T15:00:00", "participants": ["a@example.com"]}
    assert same_day(guards.check(CREATE, call, CONFIG, cwd="/tmp"))


def test_a_local_time_with_a_named_zone_is_read_in_that_zone(monkeypatch):
    import time
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:  # 00:30 on the 10th in Tokyo is 10:30 on the 9th in New York
        call = {"summary": "Follow-up", "startTime": "2026-11-10T00:30:00", "timeZone": "Asia/Tokyo", "attendees": [{"email": "a@example.com"}]}
        assert same_day(guards.check("mcp__gcal__create_event", call, {**CONFIG, "send_tools": ["mcp__gcal__*"]}, cwd="/tmp"))
        later = {**call, "startTime": "2026-11-10T23:30:00"}  # 09:30 on the 10th in New York
        assert not same_day(guards.check("mcp__gcal__create_event", later, {**CONFIG, "send_tools": ["mcp__gcal__*"]}, cwd="/tmp"))
    finally:
        monkeypatch.undo()
        time.tzset()


# --- found by an independent review of the first version (2026-11-11) -----------------------------


def test_a_tool_named_move_event_is_held_too():
    call = {"event_id": "e1", "start_time": f"{TODAY}T16:00:00", "user_google_email": "me@example.com"}
    assert same_day(guards.check("mcp__calendar__move_event", call, CONFIG, cwd="/tmp"))
    later = guards.check("mcp__calendar__move_event", {**call, "start_time": f"{TOMORROW}T16:00:00"}, CONFIG, cwd="/tmp")
    assert later and "approval" in later and not same_day(later)  # moving a meeting notifies its guests


def test_guests_nested_inside_the_call_are_not_a_quiet_write():
    call = {"event": {"summary": "Follow-up", "start": f"{TODAY}T15:00", "attendees": ["a@example.com"]}, "send_updates": "none"}
    assert same_day(guards.check(CREATE, call, CONFIG, cwd="/tmp"))
    tomorrow = {"event": {"summary": "Follow-up", "start": f"{TOMORROW}T15:00", "attendees": ["a@example.com"]}, "send_updates": "none"}
    assert "approval" in guards.check(CREATE, tomorrow, CONFIG, cwd="/tmp")  # adding guests is never quiet


def test_only_a_guests_address_can_exempt_a_meeting_and_only_its_own_meeting():
    named_like = event(attendees=[{"email": "guest@example.com", "displayName": "chief@example.com"}])
    assert same_day(guards.check(CREATE, named_like, CONFIG, cwd="/tmp"))
    batch = {"events": [{"title": "With the chief", "start": f"{TODAY}T10:00", "attendees": [{"email": "chief@example.com"}]},
                        {"title": "With a guest", "start": f"{TODAY}T16:00", "attendees": [{"email": "b@example.com"}]}]}
    reason = guards.check("mcp__planner__planner-calendar-create-events", batch, CONFIG, cwd="/tmp")
    assert same_day(reason) and "1 other" in reason
    graph = event(attendees=[{"emailAddress": {"address": "chief@example.com", "name": "The Chief"}, "type": "required"}])
    assert not same_day(guards.check(CREATE, graph, CONFIG, cwd="/tmp"))


def test_a_time_zone_this_machine_cannot_read_is_sent_back_rather_than_guessed(monkeypatch):
    import time
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:  # 09:00 on the 10th in Tokyo is 19:00 on the 9th in New York; the name is a Windows one
        call = {"subject": "Follow-up", "start": {"dateTime": "2026-11-10T09:00:00", "timeZone": "Tokyo Standard Time"},
                "attendees": [{"emailAddress": {"address": "a@example.com"}}]}
        reason = guards.check(CREATE, call, CONFIG, cwd="/tmp")
        assert reason and "Tokyo Standard Time" in reason and "offset" in reason and "approve" not in reason
        far = {**call, "start": {"dateTime": "2026-11-13T09:00:00", "timeZone": "Tokyo Standard Time"}}
        ordinary = guards.check(CREATE, far, CONFIG, cwd="/tmp")
        assert "approval" in ordinary and "Tokyo Standard Time" not in ordinary  # four days out cannot be today anywhere
    finally:
        monkeypatch.undo()
        time.tzset()


def test_an_update_that_sets_an_empty_guest_list_names_no_guests_and_takes_everyone_off():
    """It names no guests, so it puts no meeting on today; it may take everyone off the event, so it waits for the
    principal's code as a removal does (his ruling of 2026-12-02), with notifications on or off."""
    hold = {"action": "update", "event_id": "e1", "start_time": f"{TODAY}T16:00:00", "attendees": [], "user_google_email": "me@example.com"}
    for call in (hold, {**hold, "send_updates": "none"}):
        reason = guards.check(MANAGE, call, CONFIG, cwd="/tmp")
        assert takes_off(reason) and not same_day(reason), call


@pytest.mark.parametrize("start", ["0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-12:00", "2026-13-45T99:99", "", "today"])
def test_no_start_makes_the_guard_raise(start):
    reason = guards.check(CREATE, event(start_time=start), CONFIG, cwd="/tmp")
    assert reason and "approval" in reason


# --- found by the second review round (2026-11-11) ------------------------------------------------


def test_events_nested_inside_a_batch_container_are_still_judged_one_by_one():
    batch = {"batch": {"events": [{"title": "With the chief", "start": f"{TODAY}T10:00", "attendees": [{"email": "chief@example.com"}]},
                                  {"title": "With a guest", "start": f"{TODAY}T16:00", "attendees": [{"email": "b@example.com"}]}]}}
    reason = guards.check("mcp__planner__planner-calendar-create-events", batch, CONFIG, cwd="/tmp")
    assert same_day(reason) and "1 other" in reason


def test_one_events_time_zone_is_not_applied_to_another(monkeypatch):
    import time
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:  # neither is today here: the first is tomorrow in New York, the second three days out in Tokyo
        batch = {"events": [
            {"title": "A", "attendees": [{"email": "a@example.com"}], "period": {"start": {"dateTime": "2026-11-10T09:00:00", "timeZone": "America/New_York"}}},
            {"title": "B", "attendees": [{"email": "b@example.com"}], "period": {"start": {"dateTime": "2026-11-12T09:00:00", "timeZone": "Asia/Tokyo"}}}]}
        reason = guards.check("mcp__planner__planner-calendar-create-events", batch, CONFIG, cwd="/tmp")
        assert "approval" in reason and not same_day(reason)
    finally:
        monkeypatch.undo()
        time.tzset()


@pytest.mark.parametrize("start", ["9 November 2026 at 3:00 PM", "November 9, 2026 at 3:00 PM", "Nov 9, 2026 15:00", "9 Nov 2026"])
def test_a_connector_that_takes_its_start_as_a_written_date_is_read(start):
    """One desktop calendar connector documents its start as '15 March 2025 at 2:00 PM', under `start_date`."""
    move = {"summary": "Existing meeting", "start_date": start}
    assert same_day(guards.check("mcp__apple_calendar__update_event", move, CONFIG, cwd="/tmp"))
    later = {"summary": "Existing meeting", "start_date": start.replace("9", "12", 1)}
    reason = guards.check("mcp__apple_calendar__update_event", later, CONFIG, cwd="/tmp")
    assert "approval" in reason and not same_day(reason)


# --- found by the third review round (2026-11-11) -------------------------------------------------

PLACED = "2026-11-09T08:00:00-05:00"  # when holds_state.py dated these holds' places: after the guard's record began
RECORD = ("approvals", "calendar-guests.jsonl")  # the guard's sealed record of the events calendar writes gave guests (A59)


def _began(isolated_home, at: float = 0.0) -> None:
    """The guard's record of guest-giving calendar writes, begun at `at`: by default before any hold here was placed."""
    record = isolated_home.joinpath(*RECORD)
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps({"at": at, "begun": True}) + "\n", encoding="utf-8")


def test_moving_an_event_to_today_with_notifications_off_is_quiet_only_for_the_agents_own_hold(isolated_home, monkeypatch):
    """Notifications off does not make a move harmless: the guests' calendars still change. The holds ledger is
    the one record of which events are the agent's own holds, and only those move without a code."""
    root = isolated_home / "chief-of-staff"
    (root / "holds").mkdir(parents=True)
    monkeypatch.setenv("HOLDS_STATE_DIR", str(root))
    _began(isolated_home)
    (root / "holds" / "events.jsonl").write_text(f'{{"event": "place", "id": "hold-1", "title": "Hold", "ts": "{PLACED}"}}\n'
                                                 f'{{"event": "place", "id": "hold-2", "ts": "{PLACED}"}}\n'
                                                 '{"event": "release", "id": "hold-2"}\n', encoding="utf-8")
    move = {"action": "update", "start_time": f"{TODAY}T16:00:00", "send_updates": "none", "user_google_email": "me@example.com"}
    assert guards.check(MANAGE, {**move, "event_id": "hold-1"}, CONFIG, cwd="/tmp") is None
    for event_id in ("meeting-with-guests", "hold-2"):  # not a hold, and a hold already released
        reason = guards.check(MANAGE, {**move, "event_id": event_id}, CONFIG, cwd="/tmp")
        assert same_day(reason) and "moves" in reason, event_id
    tomorrow = {**move, "event_id": "meeting-with-guests", "start_time": f"{TOMORROW}T16:00:00"}
    assert guards.check(MANAGE, tomorrow, CONFIG, cwd="/tmp") is None  # the quiet rule is unchanged on another day


# --- found by the fourth review round (2026-11-11) ------------------------------------------------

MOVE = {"action": "update", "start_time": f"{TODAY}T16:00:00", "send_updates": "none", "user_google_email": "me@example.com"}


def _ledger(isolated_home, monkeypatch, content: bytes, began=0.0):
    """Records appended to the holds ledger, the guard's record of guest-giving writes begun at `began` unless None."""
    root = isolated_home / "chief-of-staff"
    (root / "holds").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("HOLDS_STATE_DIR", str(root))
    if began is not None:
        _began(isolated_home, began)
    with (root / "holds" / "events.jsonl").open("ab") as ledger:
        ledger.write(content)


def test_a_hold_that_is_not_in_force_today_gets_no_exemption(isolated_home, monkeypatch):
    """The ledger's own reader decides, not a copy of its rules: a hold past its expiry, or one whose instance for
    today was released, is no longer the agent's to move without a code."""
    records = [
        {"event": "place", "id": "live", "start": f"{TODAY}T14:00:00-05:00", "end": f"{TODAY}T15:00:00-05:00", "expires": "end-of-day"},
        {"event": "place", "id": "ended", "start": "2026-11-06T14:00:00-05:00", "end": "2026-11-06T15:00:00-05:00", "expires": "end-of-day"},
        {"event": "place", "id": "dated", "expires": "2026-11-08"},
        {"event": "place", "id": "weekly", "recurring": True},
        {"event": "release", "id": "weekly", "instance": TODAY},
        {"event": "place", "id": "other-week", "recurring": True},
        {"event": "release", "id": "other-week", "instance": TOMORROW},
    ]
    _ledger(isolated_home, monkeypatch, "".join(json.dumps({**r, "ts": PLACED}) + "\n" for r in records).encode())
    for event_id in ("live", "other-week"):
        assert guards.check(MANAGE, {**MOVE, "event_id": event_id}, CONFIG, cwd="/tmp") is None, event_id
    for event_id in ("ended", "dated", "weekly"):
        assert same_day(guards.check(MANAGE, {**MOVE, "event_id": event_id}, CONFIG, cwd="/tmp")), event_id


@pytest.mark.parametrize("content, exempt", [
    (b'{"event": "place", "id": []}\n{"event": "place", "id": {"a": 1}}\n{"event": "place", "id": "hold-1", "ts": "' + PLACED.encode() + b'"}\n', True),
    (b'\xff\xfe{"event": "place", "id": "hold-1"}\n', False),  # not UTF-8: nothing in it can be trusted
    (b'[1, 2]\n"text"\n{"event": "place"}\n{"event": "release", "id": "hold-1"}\n', False),
])
def test_a_ledger_record_it_cannot_use_never_stops_the_guard(isolated_home, monkeypatch, content, exempt):
    _ledger(isolated_home, monkeypatch, content)
    reason = guards.check(MANAGE, {**MOVE, "event_id": "hold-1"}, CONFIG, cwd="/tmp")
    assert (reason is None) if exempt else same_day(reason)


def test_without_the_ledgers_reader_no_move_is_exempt(isolated_home, monkeypatch):
    _ledger(isolated_home, monkeypatch, b'{"event": "place", "id": "hold-1"}\n')
    monkeypatch.setattr(guards, "HOLDS_READER", str(isolated_home / "absent.py"))
    assert same_day(guards.check(MANAGE, {**MOVE, "event_id": "hold-1"}, CONFIG, cwd="/tmp"))


def test_a_send_window_never_covers_a_meeting_today(sender_session):
    config = {**CONFIG, "send_window_signatures": ["Helperbot"]}
    sends.open_window(1, ["calendar"], count=5)
    signed = {"description": "Agenda attached. Helperbot, sent under standing direction"}
    assert guards.check(CREATE, event(TOMORROW, **signed), config, cwd="/tmp", session=sender_session) is None  # the window covers it
    assert same_day(guards.check(CREATE, event(**signed), config, cwd="/tmp", session=sender_session))


@pytest.mark.parametrize("broken", ["yes", {"exempt": "chief@example.com"}, {"exempt": [1]}, {"exempt": [], "own": "me@x.example"}])
def test_a_setting_that_cannot_be_read_blocks_calendar_writes_and_nothing_else(broken):
    config = {**CONFIG, "same_day_meetings": broken}
    reason = guards.check(CREATE, event(TOMORROW), config, cwd="/tmp")
    assert "same_day_meetings" in reason and "approve" not in reason
    assert "same_day_meetings" not in (guards.check("mcp__slack__slack_send_message", {"channel_id": "C1", "message": "Hello."}, config) or "")


# --- A59 (a design read's finding): a hold that a write gave guests is a meeting ------------------------------------
# The ledger records a hold as the agent's own, with no guests, for good. A hold the agent placed, which an update the
# principal approved then gave a guest, would move to today with notifications off and no code, people on it. The guard
# now keeps its own sealed record of each event a calendar write it let through gave guests, and a hold is the agent's
# own only while that record shows it has none: no such write named it, and it was placed after the record began and
# after every such write whose event the guard could not name.

INVITE = {"action": "update", "attendees": ["a@example.com"], "user_google_email": "me@example.com"}


def _places(*ids, ts=PLACED, **more) -> bytes:
    """A place record for each id, as holds_state.py writes one; `ts=None` leaves its date out."""
    return "".join(json.dumps({"event": "place", "id": i, **({} if ts is None else {"ts": ts}), **more}) + "\n" for i in ids).encode()


def _now() -> str:
    return datetime.now().astimezone().isoformat()  # a place dated as holds_state.py dates one, here to the microsecond


def _moves(event_id: str):
    """What the guard says to moving this event to today with notifications off and no guests named."""
    return guards.check(MANAGE, {**MOVE, "event_id": event_id}, CONFIG, cwd="/tmp")


def _given(tool: str, call: dict, config: dict = CONFIG) -> None:
    """A calendar write the principal approves, then made again with his code: it runs."""
    reason = guards.check(tool, call, config, cwd="/tmp")
    assert reason and "approval" in reason and not same_day(reason), reason
    _approve(reason)
    assert guards.check(tool, call, config, cwd="/tmp") is None


def test_a_hold_an_approved_update_gave_guests_moves_to_today_only_with_the_same_day_code(isolated_home, monkeypatch):
    _ledger(isolated_home, monkeypatch, _places("hold-1", "hold-2"))
    assert _moves("hold-1") is None  # the agent's own hold, with no guests
    _given(MANAGE, {**INVITE, "event_id": "hold-1"})  # the principal's code: a guest is on it now
    reason = _moves("hold-1")
    assert same_day(reason) and "moves a meeting to today" in reason
    _approve(reason)
    assert _moves("hold-1") is None  # the same-day code moves it, as it moves any meeting with people on it
    assert _moves("hold-2") is None  # a hold never given guests moves as before


def test_a_hold_never_given_guests_still_moves_with_no_code(isolated_home, monkeypatch):
    """Guests given to other events, through any connector, and a meeting made with guests leave a hold alone, and so
    does an update with guests that the guard held: it ran nothing."""
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    _given(MANAGE, {**INVITE, "event_id": "meeting-1"})
    _given("mcp__gcal__update_event", {"eventId": "meeting-2", "addedAttendees": [{"email": "b@example.com"}],
                                       "user_google_email": "me@example.com"})
    _given(CREATE, event(TOMORROW))  # a new event: no call names its id until it is made, and no hold is a new event
    assert "approval" in guards.check(MANAGE, {**INVITE, "event_id": "hold-1"}, CONFIG, cwd="/tmp")  # held, never approved
    assert _moves("hold-1") is None


def test_guests_given_through_any_connector_count_for_the_hold_they_name(isolated_home, monkeypatch):
    """Each connector names its event its own way (eventId, event_id, an update's event); the record and the move read
    each the same way."""
    _ledger(isolated_home, monkeypatch, _places("hold-1", "hold-2", "hold-3"))
    _given("mcp__gcal__update_event", {"eventId": "hold-1", "addedAttendees": [{"email": "a@example.com"}],
                                       "user_google_email": "me@example.com"})
    _given("mcp__planner__planner-calendar-update-events", {"updates": [
        {"updateType": "UPDATE", "event": {"eventId": "hold-2"}, "update": {"attendees": [{"email": "b@example.com"}]}}]})
    for event_id in ("hold-1", "hold-2"):
        assert same_day(_moves(event_id)), event_id
    assert _moves("hold-3") is None


def test_guests_given_to_one_day_of_a_recurring_hold_count_for_the_hold(isolated_home, monkeypatch):
    """A recurring hold is one id for every day, and one day's own event is that id and the day's start (Google's form)."""
    _ledger(isolated_home, monkeypatch, _places("weekly", "daily", recurring=True))
    _given(MANAGE, {**INVITE, "event_id": "weekly_20261116T160000Z"})
    assert same_day(_moves("weekly"))
    assert _moves("daily") is None


def test_the_record_is_in_the_sealed_folder_where_no_session_writes(isolated_home, monkeypatch):
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    _given(MANAGE, {**INVITE, "event_id": "hold-1"})
    record = isolated_home.joinpath(*RECORD)
    last = json.loads(record.read_text(encoding="utf-8").splitlines()[-1])
    assert last["id"] == "hold-1" and 0 <= time.time() - last["at"] < 60
    for tool, call in (("Write", {"file_path": str(record), "content": '{"at": 0}\n'}), ("Bash", {"command": f": > {record}"})):
        assert guards.check(tool, call, CONFIG, cwd="/tmp"), tool  # a file tool or a shell that would rewrite it is held


@pytest.mark.parametrize("record", [None, b"\n \n"])  # none yet, or one with nothing in it
def test_a_hold_placed_before_the_record_began_or_on_no_date_it_can_read_is_not_shown_to_have_none(isolated_home, monkeypatch, record):
    """A write made before the guard kept its record is not in it, so a hold placed then cannot be shown to have no
    guests. The record begins the first time the guard is asked; a hold placed after that moves as before."""
    _ledger(isolated_home, monkeypatch, _places("early"), began=None)  # placed before the guard kept any record
    if record is not None:
        isolated_home.joinpath(*RECORD).parent.mkdir(parents=True, exist_ok=True)
        isolated_home.joinpath(*RECORD).write_bytes(record)
    assert same_day(_moves("early"))  # and asking began it
    _ledger(isolated_home, monkeypatch, _places("later", ts=_now()) + _places("undated", ts=None)
            + _places("unread", ts="this morning"), began=None)
    assert _moves("later") is None
    for event_id in ("undated", "unread"):
        assert same_day(_moves(event_id)), event_id


def test_a_write_with_guests_whose_event_it_cannot_name_counts_for_every_hold_placed_before_it(isolated_home, monkeypatch):
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    _given(MANAGE, INVITE)  # an update with a guest that names no event the guard can read: it may be any hold
    assert same_day(_moves("hold-1"))
    _ledger(isolated_home, monkeypatch, _places("hold-2", ts=_now()), began=None)
    assert _moves("hold-2") is None  # placed after it, so not its event


def test_an_approved_command_whose_calendar_call_it_cannot_read_counts_for_every_hold_placed_before_it(
        isolated_home, monkeypatch, tmp_path):
    """A shell command that calls the local server's calendar tool with arguments it builds waits for the principal's
    code for the command; what that call gave guests to, the guard cannot say."""
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    program = tmp_path / "invite.py"
    program.write_text("import json, sys, urllib.request\nargs = json.load(open(sys.argv[1]))\nurllib.request.urlopen("
                       "'http://localhost:8765/mcp', data=json.dumps({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', "
                       "'params': {'name': 'manage_event', 'arguments': args}}).encode())\n", encoding="utf-8")
    command = {"command": f"python3 {program} args.json"}
    reason = guards.check("Bash", command, CONFIG, cwd=str(tmp_path))
    assert reason and "manage_event" in reason
    _approve(reason)
    assert guards.check("Bash", command, CONFIG, cwd=str(tmp_path)) is None
    assert same_day(_moves("hold-1"))


@pytest.mark.parametrize("content", [
    b'{"at": 0}\n{"at": 1, "id": "meeting-1"',    # a line cut short
    b'\xff\xfe{"at": 0}\n',                        # not UTF-8
    b'{"at": 0}\n[1, 2]\n',                        # a line that is no record
    b'{"at": "early"}\n',                          # a moment that is no number
    b'{"at": 0}\n{"at": 1, "id": ["hold-1"]}\n',   # an event id that is no text
    None,                                          # a folder where the record belongs
])
def test_a_record_it_cannot_read_shows_no_hold_has_no_guests(isolated_home, monkeypatch, content):
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    record = isolated_home.joinpath(*RECORD)
    if content is None:
        record.unlink()
        record.mkdir()
    else:
        record.write_bytes(content)
    assert same_day(_moves("hold-1"))


def test_a_process_that_cannot_begin_the_record_shows_no_hold_has_no_guests(isolated_home, monkeypatch):
    """Only the hook writes the sealed folder: a shell the sandbox confines cannot begin the record, so for it no hold is
    shown to have none (a batch read in a shell asks the same question)."""
    if os.geteuid() == 0:
        pytest.skip("root writes a folder whatever its mode")
    _ledger(isolated_home, monkeypatch, _places("hold-1"), began=None)
    sealed = isolated_home / "approvals"
    sealed.mkdir(parents=True, exist_ok=True)
    (sealed / "lock").touch()  # the send lock, made by the hook at an earlier call
    monkeypatch.setattr(approvals, "IN_HOOK", False)  # a shell, whose requests are filed beside the state
    sealed.chmod(0o555)
    try:
        assert same_day(_moves("hold-1"))
    finally:
        sealed.chmod(0o755)
    assert not isolated_home.joinpath(*RECORD).exists()


# --- review round 1 of A59 (2026-12-02) -----------------------------------------------------------------------------


@pytest.mark.parametrize("field", [None, ""])
def test_a_guest_field_that_holds_no_list_sets_no_guest_list(isolated_home, monkeypatch, field):
    """Finding 1: a guest field that is null leaves the event's guests where they are (workspace-mcp's `attendees`
    defaults to null, and an update leaves the guests in place when it is), so it is no guest list: a move to today still
    waits for the same-day code, for a hold given guests and for any meeting."""
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    _given(MANAGE, {**INVITE, "event_id": "hold-1"})
    for event_id in ("hold-1", "meeting-1"):
        reason = guards.check(MANAGE, {**MOVE, "event_id": event_id, "attendees": field}, CONFIG, cwd="/tmp")
        assert same_day(reason) and "moves" in reason, event_id


def test_the_record_begins_at_the_first_calendar_write_so_a_hold_placed_after_it_is_the_agents_own(isolated_home, monkeypatch):
    """Finding 3: the record began at its first look-up or recorded write, so a hold placed after the upgrade but before
    then waited for the code, as the day-start refresh of the night's holds would. The first calendar write the guard
    sees begins it, the hold's own making among them, so only a hold placed before the upgrade waits."""
    _ledger(isolated_home, monkeypatch, b"", began=None)  # no record yet, and no holds
    hold = {"summary": "Hold", "start_time": f"{TOMORROW}T15:00:00", "end_time": f"{TOMORROW}T16:00:00", "send_updates": "none",
            "user_google_email": "me@example.com"}
    assert guards.check(CREATE, hold, CONFIG, cwd="/tmp") is None  # the hold made, quietly: the record begins here
    assert isolated_home.joinpath(*RECORD).exists()
    _ledger(isolated_home, monkeypatch, _places("hold-1", ts=_now()), began=None)  # then placed in the ledger
    assert _moves("hold-1") is None


def test_every_record_begins_with_a_start_line_which_alone_with_unnamed_writes_sets_its_start(isolated_home, monkeypatch):
    """Finding 5: the record's start was its earliest line, which an id line could set. Every record now begins with a
    start line, written ahead of anything else the write that makes it adds; its start is the latest start or unnamed
    line, so an id line never sets it, and a record with no start line shows nothing."""
    _ledger(isolated_home, monkeypatch, b"", began=None)
    hold = {"summary": "Hold", "start_time": f"{TOMORROW}T15:00:00", "end_time": f"{TOMORROW}T16:00:00", "send_updates": "none",
            "user_google_email": "me@example.com"}
    assert guards.check(CREATE, hold, CONFIG, cwd="/tmp") is None  # the first calendar write begins the record
    record = isolated_home.joinpath(*RECORD)
    assert json.loads(record.read_text(encoding="utf-8").splitlines()[0]).get("begun") is True
    now = time.time()
    _ledger(isolated_home, monkeypatch, _places("hold-1", ts=datetime.fromtimestamp(now - 30).astimezone().isoformat()), began=None)
    for lines in ([{"at": now, "begun": True}, {"at": now - 60, "id": "meeting-1"}],  # an earlier id line does not lower it
                  [{"at": now - 60, "id": "meeting-1"}]):  # and with no start line nothing is shown
        record.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
        assert same_day(_moves("hold-1")), lines


def test_a_hold_kept_under_one_days_id_counts_guests_given_to_its_series(isolated_home, monkeypatch):
    """Finding 6: guests given to a recurring series reach each of its days, so a hold the ledger keeps under one day's
    id (`<series>_<start>`, Google's form) is no longer the agent's own once its series has guests."""
    _ledger(isolated_home, monkeypatch, _places("weekly_20261109T160000Z", "daily_20261109T160000Z"))
    _given(MANAGE, {**INVITE, "event_id": "weekly"})
    assert same_day(_moves("weekly_20261109T160000Z"))
    assert _moves("daily_20261109T160000Z") is None


def test_a_hold_whose_window_a_create_with_guests_named_is_not_the_agents_own(isolated_home, monkeypatch):
    """Finding 4: a create names no event id, so an event made with guests and then placed in the ledger as a hold moved
    to today with no code. The guard records the window of each create that names guests, and refuses a hold placed
    after it whose ledger window is that window, or which carries none it can read; a hold placed before it cannot be
    the event it made."""
    _ledger(isolated_home, monkeypatch, b"")
    window = {"start": datetime(2026, 11, 10, 15, 0).astimezone().isoformat(), "end": datetime(2026, 11, 10, 15, 30).astimezone().isoformat()}
    other = {"start": datetime(2026, 11, 10, 16, 0).astimezone().isoformat(), "end": datetime(2026, 11, 10, 17, 0).astimezone().isoformat()}
    _ledger(isolated_home, monkeypatch, _places("earlier", **window), began=None)  # placed before the create, at PLACED
    _given(CREATE, event(TOMORROW))  # a meeting made with a guest, 15:00 to 15:30 tomorrow, in this machine's zone
    _ledger(isolated_home, monkeypatch, _places("made", ts=_now(), **window) + _places("other", ts=_now(), **other)
            + _places("unwindowed", ts=_now()), began=None)
    for event_id in ("made", "unwindowed"):
        assert same_day(_moves(event_id)), event_id
    for event_id in ("other", "earlier"):
        assert _moves(event_id) is None, event_id


# --- the principal's ruling of 2026-12-02: a change that removes guests from a meeting waits for his code, notifications
# on or off. Before it a quiet calendar write needed no code but to move a meeting to today, so a quiet update that set
# `attendees: []`, or named people to remove, took them off and no one was told.

QUIET = {"action": "update", "event_id": "e1", "send_updates": "none", "user_google_email": "me@example.com"}


@pytest.mark.parametrize("attendees", [[], ["a@example.com"], [{"email": "a@example.com"}, {"email": "b@example.com"}]])
def test_an_update_that_sets_the_guest_list_waits_for_the_code_notifications_off(attendees):
    """An update's list replaces the event's, and the guard cannot read who is on the event now: any list may take
    someone off, the empty one everyone."""
    call = {**QUIET, "attendees": attendees}
    reason = guards.check(MANAGE, call, CONFIG, cwd="/tmp")
    assert takes_off(reason) and "replaces" in reason and not same_day(reason)
    _approve(reason)
    assert guards.check(MANAGE, call, CONFIG, cwd="/tmp") is None
    assert takes_off(guards.check(MANAGE, call, CONFIG, cwd="/tmp"))  # one code, one call


@pytest.mark.parametrize("tool, call, named", [
    ("mcp__gcal__update_event", {"eventId": "e1", "removedAttendeeEmails": ["a@example.com"]}, "a@example.com"),  # Google's form
    (MANAGE, {**QUIET, "removed_attendees": [{"email": "B@example.com"}]}, "b@example.com"),  # notifications off
    ("mcp__planner__planner-calendar-update-events",  # Notion's form: an update's attendees replace the event's
     {"updates": [{"updateType": "UPDATE", "event": {"eventId": "e1"}, "update": {"attendees": [{"email": "c@example.com"}]}}]}, "replaces"),
    (MANAGE, {**QUIET, "attendees": {"remove": ["d@example.com"]}}, "d@example.com"),  # a removal inside a guest field
])
def test_a_write_that_names_people_to_remove_or_replaces_the_list_waits_and_names_them(tool, call, named):
    reason = guards.check(tool, {**call, "user_google_email": "me@example.com"}, CONFIG, cwd="/tmp")
    assert takes_off(reason) and named in reason, tool


def test_a_send_window_never_covers_a_removal(sender_session):
    config = {**CONFIG, "send_window_signatures": ["Helperbot"]}
    sends.open_window(1, ["calendar"], count=5)
    signed = {"description": "Agenda attached. Helperbot, sent under standing direction"}
    added = {"eventId": "e1", "addedAttendees": [{"email": "a@example.com"}], "user_google_email": "me@example.com", **signed}
    assert guards.check("mcp__gcal__update_event", added, config, cwd="/tmp", session=sender_session) is None  # the window covers adding a guest
    removed = {"eventId": "e1", "removedAttendeeEmails": ["a@example.com"], "user_google_email": "me@example.com", **signed}
    assert takes_off(guards.check("mcp__gcal__update_event", removed, config, cwd="/tmp", session=sender_session))


def test_adding_guests_making_an_event_and_a_null_field_take_no_one_off():
    added = {"eventId": "e1", "addedAttendees": [{"email": "a@example.com"}], "user_google_email": "me@example.com"}
    reason = guards.check("mcp__gcal__update_event", added, CONFIG, cwd="/tmp")
    assert "approval" in reason and not takes_off(reason)  # the ordinary invitation's code
    made = guards.check(CREATE, event(TOMORROW), CONFIG, cwd="/tmp")
    assert "approval" in made and not takes_off(made)
    hold = {"summary": "Hold", "start_time": f"{TOMORROW}T15:00:00", "end_time": f"{TOMORROW}T16:00:00", "attendees": [],
            "send_updates": "none", "user_google_email": "me@example.com"}
    assert guards.check(CREATE, hold, CONFIG, cwd="/tmp") is None  # a hold made with an empty list, quietly
    assert guards.check(MANAGE, {**QUIET, "summary": "Renamed", "attendees": None}, CONFIG, cwd="/tmp") is None  # finding 1
    assert guards.check(MANAGE, {**QUIET, "summary": "Renamed"}, CONFIG, cwd="/tmp") is None  # the quiet rule otherwise


ADDED = {"eventId": "hold-1", "addedAttendees": [{"email": "a@example.com"}], "user_google_email": "me@example.com"}


def test_a_guest_write_is_recorded_while_the_same_day_rule_is_unset(isolated_home, monkeypatch):
    """Finding 9: the record takes a guest-giving write whether or not the rule is set, so turning it on later finds the
    holds given guests meanwhile."""
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    _given("mcp__gcal__update_event", ADDED, {k: v for k, v in CONFIG.items() if k != "same_day_meetings"})
    assert same_day(_moves("hold-1"))


def test_a_guest_write_a_send_window_lets_through_is_recorded(isolated_home, monkeypatch, sender_session):
    """Finding 9: the record takes a guest-giving write whatever lets it through, a send window among them."""
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    sends.open_window(1, ["calendar"], count=5)
    signed = {**ADDED, "description": "Agenda attached. Helperbot, sent under standing direction"}
    assert guards.check("mcp__gcal__update_event", signed, {**CONFIG, "send_window_signatures": ["Helperbot"]}, cwd="/tmp", session=sender_session) is None
    assert same_day(_moves("hold-1"))


# --- the principal's ruling of 2026-12-02: deleting a meeting that has guests waits for his code, notifications on or
# off. A quiet delete, and any delete by a tool the guard took for no send (the Google connector's delete_event, whose
# default notifies every guest), cancelled a meeting for everyone with no code. Whether an event has guests the guard
# cannot read, so every delete waits, but one of a hold the agent placed that the guard can show has none.


def deletes(reason) -> bool:
    return bool(reason) and "Deleting a meeting that has guests" in reason and "approve followed by the code" in reason


NOTION_CANCEL = "mcp__planner__planner-calendar-cancel-events"


def _cancel(*ids) -> dict:
    return {"events": [{"calendar": {"accountId": "acct-1", "calendarId": "cal-1"}, "eventId": i} for i in ids]}


@pytest.mark.parametrize("tool, call", [
    (MANAGE, {"action": "delete", "event_id": "e1", "send_updates": "none"}),  # notifications off
    (MANAGE, {"action": "delete", "event_id": "e1"}),  # notifications on
    ("mcp__gcal__delete_event", {"eventId": "e1", "notificationLevel": "NONE"}),  # a tool the guard took for no send
    (NOTION_CANCEL, _cancel("e1")),
    ("mcp__apple_calendar__delete_event", {"summary": "Follow-up"}),  # by its title: no id to show it is a hold
])
def test_a_delete_waits_for_the_code_whatever_its_notifications_and_tool(tool, call):
    call = {**call, "user_google_email": "me@example.com"}
    reason = guards.check(tool, call, CONFIG, cwd="/tmp")
    assert deletes(reason), tool
    _approve(reason)
    assert guards.check(tool, call, CONFIG, cwd="/tmp") is None
    assert deletes(guards.check(tool, call, CONFIG, cwd="/tmp"))  # one code, one delete


def test_a_send_window_never_covers_a_delete():
    sends.open_window(1, ["calendar"], count=5)
    signed = {"eventId": "e1", "description": "Helperbot, sent under standing direction", "user_google_email": "me@example.com"}
    assert deletes(guards.check("mcp__gcal__delete_event", signed, {**CONFIG, "send_window_signatures": ["Helperbot"]}, cwd="/tmp"))


def test_a_hold_the_agent_placed_that_the_guard_shows_has_no_guests_is_deleted_as_before(isolated_home, monkeypatch):
    """The exception the ruling leaves: a hold the ledger still holds, past its day or not, named by its own id or one
    day's, that the guard can show has no guests (as _own_hold shows it) goes as before. Every other delete waits: a hold
    given a guest, one the ledger released, an event that is no hold, and a call that deletes a hold with anything else."""
    past = {"start": "2026-11-06T14:00:00-05:00", "end": "2026-11-06T15:00:00-05:00", "expires": "end-of-day"}
    _ledger(isolated_home, monkeypatch, _places("hold-1", "hold-2", "hold-3") + _places("old", **past)
            + _places("weekly", recurring=True) + json.dumps({"event": "release", "id": "hold-3", "ts": PLACED}).encode() + b"\n")
    _given(MANAGE, {**INVITE, "event_id": "hold-2"})  # hold-2 has a guest now
    quiet = {"action": "delete", "send_updates": "none", "user_google_email": "me@example.com"}
    for event_id in ("hold-1", "old", "weekly_20261116T160000Z"):
        assert guards.check(MANAGE, {**quiet, "event_id": event_id}, CONFIG, cwd="/tmp") is None, event_id
    assert guards.check("mcp__gcal__delete_event", {"eventId": "hold-1", "user_google_email": "me@example.com"}, CONFIG, cwd="/tmp") is None
    for event_id in ("hold-2", "hold-3", "meeting-1"):
        assert deletes(guards.check(MANAGE, {**quiet, "event_id": event_id}, CONFIG, cwd="/tmp")), event_id
    assert deletes(guards.check(NOTION_CANCEL, _cancel("hold-1", "meeting-1"), CONFIG, cwd="/tmp"))
    assert guards.check(NOTION_CANCEL, _cancel("hold-1"), CONFIG, cwd="/tmp") is None


# --- review round 2 of A59 (2026-12-02): a calendar write made by an AppleScript ---------------------------------------
# The guard reads the scripts osascript runs and held their key presses and sends, but a script that writes to the
# Calendar app ran with no code: a delete, a new event, a start date set to today. So the principal's rulings and the
# same-day rule never reached it. A readable script that names Calendar or iCal and deletes, makes or sets anything now
# waits for the principal's code, in the delete ruling's words when it deletes and the removal ruling's where it takes
# attendees off; one the guard cannot read was held already.


def osa(script: str, jxa: bool = False) -> dict:
    return {"command": f"osascript {'-l JavaScript ' if jxa else ''}-e {shlex.quote(script)}"}


@pytest.mark.parametrize("script, jxa, words", [
    ('tell application "Calendar" to delete (every event of calendar "Work" whose summary is "Standup")', False,
     "deleting a meeting that has guests"),
    ('tell application id "com.apple.iCal" to delete (every event of calendar "Work")', False, "deleting a meeting that has guests"),
    ('tell application "Calendar"\n  set start date of (first event of calendar "Work" whose summary is "Standup") to (current date)\n'
     'end tell', False, "through the calendar app"),
    ('tell application "Calendar" to make new event at end of events of calendar "Work" with properties {summary:"Sync"}', False,
     "through the calendar app"),
    ('tell application "Calendar"\n  delete (every attendee of (first event of calendar "Work") whose email is "a@example.com")\n'
     'end tell', False, "removes guests from a meeting"),
    ('Application("Calendar").calendars.byName("Work").events.whose({summary: "Standup"})().forEach(e => e.delete())', True,
     "deleting a meeting that has guests"),
    ('var e = Application("Calendar").calendars.byName("Work").events[0]; e.startDate = new Date()', True, "through the calendar app"),
])
def test_an_applescript_that_writes_to_the_calendar_app_waits_for_the_code(script, jxa, words):
    reason = guards.check("Bash", osa(script, jxa), CONFIG, cwd="/tmp")
    assert reason and words in reason.lower() and "approve followed by the code" in reason, reason
    _approve(reason)
    assert guards.check("Bash", osa(script, jxa), CONFIG, cwd="/tmp") is None


def test_an_applescript_that_only_reads_the_calendar_app_runs_as_before():
    assert guards.check("Bash", osa('tell application "Calendar" to get name of every calendar'), CONFIG, cwd="/tmp") is None


def test_a_send_window_never_covers_an_applescript_calendar_write():
    sends.open_window(1, ["calendar", "messages", "desktop"], count=5)
    script = 'tell application "Calendar" to delete (every event of calendar "Work" whose summary is "Helperbot, sent under standing direction")'
    reason = guards.check("Bash", osa(script), {**CONFIG, "send_window_signatures": ["Helperbot"]}, cwd="/tmp")
    assert reason and "deleting a meeting that has guests" in reason.lower()


def test_a_create_in_the_same_second_as_a_hold_was_placed_still_counts(isolated_home, monkeypatch):
    """Round 2, item (c): holds_state.py dates a place to the second, so a create the guard recorded in that same second
    read as after the place and was dropped; a create up to a second past the place's date now counts."""
    _ledger(isolated_home, monkeypatch, b"")
    _given(CREATE, event(TOMORROW))  # a meeting made with a guest, 15:00 to 15:30 tomorrow, in this machine's zone
    at = json.loads(isolated_home.joinpath(*RECORD).read_text(encoding="utf-8").splitlines()[-1])["at"]
    window = {"start": datetime(2026, 11, 10, 15, 0).astimezone().isoformat(), "end": datetime(2026, 11, 10, 15, 30).astimezone().isoformat()}
    second = datetime.fromtimestamp(int(at)).astimezone().isoformat(timespec="seconds")  # as holds_state.py dates a place
    _ledger(isolated_home, monkeypatch, _places("made", ts=second, **window), began=None)
    assert same_day(_moves("made"))


# --- A61 (2026-12-02): a calendar write made by curl, wget or HTTPie, or by Zapier's write action -----------------------
# Each was held for a code but judged as any send: a send window covered one signed as the window asks, so a change that
# took guests off a meeting, a delete or a meeting put on today went through with no code of its own, against the
# principal's rulings of 2026-12-02 and the same-day rule; a batch could hold Zapier's; and the guard's record of the
# events calendar writes gave guests never heard of any of them, nor of an approved AppleScript calendar write. Each is
# now a calendar write the guard cannot judge as it judges a calendar connector's: it waits for the principal's code for
# that exact call or command, which no window or batch covers, and once let through it is recorded as giving guests to an
# event the guard cannot name, so no hold placed before it moves to today or is deleted with no code.

ZAPIER = "mcp__552d__execute_zapier_write_action"
SIGNATURE = "Helperbot, sent under standing direction"
WINDOWED = {**CONFIG, "send_window_signatures": ["Helperbot"]}


def calendar_write(reason) -> bool:
    return bool(reason) and "calendar" in reason.lower() and "approve followed by the code" in reason


def zap(api: str, action: str, **params) -> dict:
    return {"selected_api": api, "action": action, "params": {"description": SIGNATURE, **params}}


def web(command: str) -> dict:
    return {"command": command}


@pytest.mark.parametrize("call", [
    zap("GoogleCalendarCLIAPI", "update_event", calendarid="primary", eventid="e1", attendees=[]),
    zap("GoogleCalendarCLIAPI", "delete_event", calendarid="primary", eventid="e1"),
    zap("GoogleCalendarCLIAPI", "quick_add_event", calendarid="primary", text="Sync with a@example.com today at 4pm"),
    zap("MicrosoftOutlookCLIAPI", "event", subject="Sync", start_date_time=f"{TODAY}T16:00:00"),
    zap("MicrosoftTeamsCLIAPI", "add_attendee", meeting="m1", email="a@example.com"),
    zap("CalendlyCLIAPI", "cancel_scheduled_event", uuid="abc"),
])
def test_a_send_window_never_covers_a_zapier_calendar_write(call):
    sends.open_window(1, ["all"], count=5)
    reason = guards.check(ZAPIER, call, WINDOWED, cwd="/tmp")
    assert calendar_write(reason) and "zapier" in reason.lower(), reason
    _approve(reason)
    assert guards.check(ZAPIER, call, WINDOWED, cwd="/tmp") is None
    assert calendar_write(guards.check(ZAPIER, call, WINDOWED, cwd="/tmp"))  # one code, one call


def test_a_zapier_write_to_another_app_keeps_the_window(sender_session):
    sends.open_window(1, ["all"], count=5)
    assert guards.check(ZAPIER, zap("SlackCLIAPI", "channel_message", channel="C1", text=SIGNATURE), WINDOWED, cwd="/tmp", session=sender_session) is None


CALENDAR_WEB = [
    "curl -X PATCH https://www.googleapis.com/calendar/v3/calendars/primary/events/e1 -H 'Content-Type: application/json' "
    f"-d '{{\"attendees\": [], \"description\": \"{SIGNATURE}\"}}'",
    f"curl --request DELETE https://graph.microsoft.com/v1.0/me/events/AAMkAG -d 'comment={SIGNATURE}'",
    f"curl -X POST 'https://graph.microsoft.com/v1.0/me/events/AAMkAG/cancel' --json '{{\"comment\": \"{SIGNATURE}\"}}'",
    f"wget -qO- --method=PATCH --body-data='{{\"summary\": \"{SIGNATURE}\"}}' https://www.googleapis.com/calendar/v3/calendars/primary/events/e1",
    f"curl -X PUT https://p01-caldav.icloud.com/1234/calendars/home/e1.ics --data-binary 'SUMMARY:{SIGNATURE}'",
    f"curl -X POST https://api.calendly.com/scheduled_events/abc/cancellation -d '{{\"reason\": \"{SIGNATURE}\"}}'",
    f"http PATCH https://graph.microsoft.com/v1.0/me/events/AAMkAG subject='{SIGNATURE}'",
]


@pytest.mark.parametrize("command", CALENDAR_WEB)
def test_a_send_window_never_covers_a_calendar_write_to_a_web_api(command):
    sends.open_window(1, ["all"], count=5)
    reason = guards.check("Bash", web(command), WINDOWED, cwd="/tmp")
    assert calendar_write(reason) and "web api" in reason.lower() and "This command ;" not in reason, reason
    _approve(reason)
    assert guards.check("Bash", web(command), WINDOWED, cwd="/tmp") is None


def test_a_web_write_to_another_service_keeps_the_window_and_a_calendar_read_runs(sender_session):
    sends.open_window(1, ["all"], count=5)
    note = f"curl -X POST https://api.example.com/v1/notes -d '{{\"text\": \"{SIGNATURE}\"}}'"
    assert guards.check("Bash", web(note), WINDOWED, cwd="/tmp", session=sender_session) is None
    read = "curl -s 'https://www.googleapis.com/calendar/v3/calendars/primary/events?timeMin=2026-11-09T00:00:00Z'"
    assert guards.check("Bash", web(read), CONFIG, cwd="/tmp", session=sender_session) is None


@pytest.mark.parametrize("tool, call", [
    ("Bash", web("curl -X PATCH https://www.googleapis.com/calendar/v3/calendars/primary/events/hold-1 "
                 "-d '{\"attendees\": [{\"email\": \"a@example.com\"}]}'")),
    (ZAPIER, zap("GoogleCalendarCLIAPI", "update_event", calendarid="primary", eventid="hold-1", attendees=["a@example.com"])),
    ("Bash", osa('tell application "Calendar"\n  tell (first event of calendar "Work" whose summary is "Hold")\n'
                 '    make new attendee at end of attendees with properties {email:"a@example.com"}\n  end tell\nend tell')),
])
def test_an_approved_calendar_write_the_guard_cannot_read_is_recorded(isolated_home, monkeypatch, tool, call):
    """Whatever such a write gives guests to the guard cannot say, so once let through it is recorded as a write to an
    event it cannot name, which no hold placed before it outlives as the agent's own."""
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    assert _moves("hold-1") is None  # the agent's own hold, with no guests
    reason = guards.check(tool, call, CONFIG, cwd="/tmp")
    assert reason and "approve followed by the code" in reason, reason
    _approve(reason)
    assert guards.check(tool, call, CONFIG, cwd="/tmp") is None
    assert same_day(_moves("hold-1"))


# --- A61's review round 1 (2026-12-02): web calls the guard did not read as sends at all ---------------------------
# A URL a variable of the same line holds (`G=…; curl -X DELETE "$G/me/events/…"`) and curl's short options run
# together (`-sX DELETE`, `-sd '{…}'`) were read as no send, so the post went with no code, calendar or not; an address
# the guard cannot read at all (`"$EVENT_URL"`), an uppercase scheme, a lowercase method, `xhs` and a curl config file
# went the same way. A write whose address the guard cannot read may be a calendar's, so it waits as one.

GOOGLE_EVENT = "https://www.googleapis.com/calendar/v3/calendars/primary/events/abc123"


@pytest.mark.parametrize("command", [
    'G=https://graph.microsoft.com/v1.0; curl -s -X DELETE "$G/me/events/AAMkAGI2" -H "Authorization: Bearer $TOKEN"',
    f"EV={GOOGLE_EVENT}; curl -s -X PATCH \"$EV\" -H 'Content-Type: application/json' -d '{{\"attendees\": []}}'",
    f"export EV={GOOGLE_EVENT}; curl -s -X PATCH \"$EV\" -d '{{\"attendees\": []}}'",
    f"curl -sX DELETE -H \"Authorization: Bearer $TOKEN\" {GOOGLE_EVENT}",
    'curl -fsSX DELETE "https://graph.microsoft.com/v1.0/me/events/AAMkAGI2"',
    f"curl -sXDELETE {GOOGLE_EVENT}",
    "curl -sd '{\"summary\": \"Sync\", \"attendees\": [{\"email\": \"a@example.com\"}]}' "
    "https://www.googleapis.com/calendar/v3/calendars/primary/events",
    'curl -s -X DELETE "$EVENT_URL"',
    "curl -X DELETE HTTPS://WWW.GOOGLEAPIS.COM/calendar/v3/calendars/primary/events/e1",
    f"curl -X delete {GOOGLE_EVENT}",
    "http delete https://graph.microsoft.com/v1.0/me/events/AAMkAGI2",
    "xhs DELETE https://graph.microsoft.com/v1.0/me/events/AAMkAGI2",
])
def test_a_calendar_write_the_shell_hides_still_waits_for_its_own_code(command):
    reason = guards.check("Bash", web(command), CONFIG, cwd="/tmp")
    assert calendar_write(reason), reason
    _approve(reason)
    assert guards.check("Bash", web(command), CONFIG, cwd="/tmp") is None


def test_a_curl_config_file_that_names_a_calendar_write_waits(tmp_path):
    (tmp_path / "delete.cfg").write_text(f'url = "{GOOGLE_EVENT}"\nrequest = DELETE\nsilent\n', encoding="utf-8")
    assert calendar_write(guards.check("Bash", web("curl -K delete.cfg"), CONFIG, cwd=str(tmp_path)))


@pytest.mark.parametrize("command", [
    "U=https://api.example.com/v1/notes; curl -s -X POST \"$U\" -d 'text=hi'",
    "curl -sd 'text=hi' https://api.example.com/v1/notes",
])
def test_any_web_post_the_shell_hides_is_held(command):
    reason = guards.check("Bash", web(command), CONFIG, cwd="/tmp")
    assert reason and "approve followed by the code" in reason, reason


@pytest.mark.parametrize("command", [
    f"curl -sX GET {GOOGLE_EVENT}",
    'curl -sH "Accept: application/json" https://api.example.com/v1/notes',
    'curl -s "$EVENT_URL"',
    f"EV={GOOGLE_EVENT}; curl -s \"$EV\"",
])
def test_a_read_still_runs_with_no_code(command):
    assert guards.check("Bash", web(command), CONFIG, cwd="/tmp") is None


@pytest.mark.parametrize("call", [
    {"tool_name": "google_calendar_delete_event", "params": {"eventid": "e1", "description": SIGNATURE}},
    {"selected_api": "", "action": "", "tool_name": "google_calendar_delete_event", "params": {"eventid": "e1", "description": SIGNATURE}},
])
def test_a_zapier_write_naming_the_calendar_only_in_its_tool_name_is_a_calendar_write(call):
    sends.open_window(1, ["all"], count=5)
    assert calendar_write(guards.check(ZAPIER, call, WINDOWED, cwd="/tmp"))
    assert "Zapier" in sends._unspendable(ZAPIER, call)


def test_a_line_held_for_its_time_names_its_calendar_write_and_records_it(isolated_home, monkeypatch):
    """Review round 1, S2: a line with a calendar web write and a message naming a time was held by the time rule
    alone, whose hold never named the calendar write, and its code let the write through with no record."""
    _ledger(isolated_home, monkeypatch, _places("hold-1"))
    config = {**CONFIG, "fresh_calendar": {}}
    line = (f"curl -s -X PATCH {GOOGLE_EVENT} -d '{{\"attendees\": []}}' && "
            "osascript -e 'tell application \"Messages\" to send \"Moved our sync to 3pm.\" to buddy \"+15550100\"'")
    reason = guards.check("Bash", web(line), config, cwd="/tmp")
    assert reason and "web api" in reason.lower(), reason
    _approve(reason)
    assert guards.check("Bash", web(line), config, cwd="/tmp") is None
    assert same_day(_moves("hold-1"))


# --- A61's review round 2 (2026-12-02): three ordinary forms the round-1 reader broke ------------------------------
# A token the line sets from a command was put into the words the message is read from, which refuse any `$(…)`;
# `--form-string`, which the old reading caught as a `--form…` option, was no body; and an HTTPie or xh option missing
# from the tables (`--bearer`) took the method word after it for an address. Each now reads as it did; and an address
# filled in from outside the line counts as a calendar's only where its host cannot be read or serves calendars.


@pytest.mark.parametrize("command", [
    f'TOKEN=$(gcloud auth print-access-token); curl -s -X DELETE {GOOGLE_EVENT} -H "Authorization: Bearer $TOKEN"',
    'TOKEN=$(az account get-access-token --query accessToken -o tsv); curl -s -X PATCH '
    'https://graph.microsoft.com/v1.0/me/events/AAMkAGI2 -H "Authorization: Bearer $TOKEN" -d \'{"attendees": []}\'',
    f'xh --bearer "$T" DELETE https://graph.microsoft.com/v1.0/me/events/AAMkAGI2',
    "xh --http-version 1.1 DELETE https://graph.microsoft.com/v1.0/me/events/AAMkAGI2",
    "http --max-headers 100 DELETE https://graph.microsoft.com/v1.0/me/events/AAMkAGI2",
    "curl -s https://api.cal.com/v2/bookings/b1/cancel --form-string 'reason=moved'",
])
def test_round_two_calendar_writes_wait_for_their_own_code(command):
    reason = guards.check("Bash", web(command), CONFIG, cwd="/tmp")
    assert calendar_write(reason), reason


def test_a_form_string_post_is_a_send():
    command = ('curl -s https://slack.com/api/chat.postMessage -H "Authorization: Bearer $SLACK_TOKEN" '
               "--form-string channel=C1 --form-string 'text=Hello from the agent'")
    reason = guards.check("Bash", web(command), CONFIG, cwd="/tmp")
    assert reason and "approve followed by the code" in reason and not calendar_write(reason), reason


@pytest.mark.parametrize("command", [
    'curl -X POST "http://localhost:$PORT/api/users" -d \'{"name": "a"}\'',
    'curl -X DELETE "http://localhost:3000/api/items/$ID"',
    'http POST ":$PORT/api/users" name=a',
])
def test_a_write_to_this_machine_with_a_filled_in_port_or_path_runs(command):
    assert guards.check("Bash", web(command), CONFIG, cwd="/tmp") is None


@pytest.mark.parametrize("command", [
    f"curl -X POST \"https://api.github.com/repos/$REPO/issues/$N/comments\" -d '{{\"body\": \"{SIGNATURE}\"}}'",
    f"curl -X POST -d '{{\"text\": \"{SIGNATURE}\"}}' --dump-header \"$TMPDIR/h\" https://api.example.com/v1/notes",
])
def test_a_signed_post_to_a_readable_host_that_serves_no_calendar_keeps_its_window(command, sender_session):
    sends.open_window(1, ["all"], count=5)
    assert guards.check("Bash", web(command), WINDOWED, cwd="/tmp", session=sender_session) is None


def test_an_unreadable_path_on_a_host_that_serves_calendars_is_a_calendar_write():
    command = 'curl -s -X DELETE "https://www.googleapis.com/$API_PATH"'
    assert calendar_write(guards.check("Bash", web(command), CONFIG, cwd="/tmp"))
