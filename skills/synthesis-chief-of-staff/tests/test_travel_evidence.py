"""Evidence the principal keeps privately is travel, and an elapsed day is registered as what it was (A60).

On 2026-12-02 an operations seat could not register a real close or day-start: the travel check raised three conditions
on its real calendar reads that were false or could not be met. A walk block whose event held a 15-minute arrival
cushion said in its own Arrive line when the principal planned to arrive, and the check took the block's end as the
arrival. A host's lunch a short walk inside a meeting day already reserved had no way to record the principal's own
walk without editing the host's invitation. A host's dinner named only its restaurant, whose street address stood in the
principal's own return block, and only the host's location was read. And an elapsed day could be registered only by
writing past events again. Here the Arrive line that states its cushion gives the planned arrival, held to its block;
the principal's private cross-reference holds a walk there and back for an event, each way's minutes and place with the
principal's dated confirmation, which must fit beside the meetings around it; the principal's own block for the event
gives a venue's address; and an event whose travel is over is registered as planned, each fact with its evidence, with
what cannot be established named and no arrival or attendance claimed. Each has its cases that fail closed. The fixtures
are made up, shaped like the seat's redacted ones. Committed before the change to the script.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "travel_check.py"
ME, HOST = "me@example.com", "organizer@example.com"
CONFIG = {"timezone": "America/New_York",
          "travel_policy": {"block_title": "Travel", "arrive_early_minutes": 15, "local_minutes": 15,
                            "places": [{"label": "Office", "address": "200 Market St, Example City"}]}}
DAY, NEXT = "2026-12-07", "2026-12-08"


def at(day: str, clock: str) -> str:
    return f"{day}T{clock}:00-05:00"


def entry(key: str, summary: str, start: str, end: str, location: str = "", description: str = "", own: bool = False,
          day: str = DAY) -> dict:
    """One event as a calendar connector gives it: the principal's own block, or an organizer's invitation."""
    return {"id": key, "calendar": ME, "account": ME, "organizer": {"email": ME if own else HOST, "self": own},
            "summary": summary, "start": at(day, start), "end": at(day, end), "location": location, "description": description,
            "status": "confirmed", "transparency": "opaque",
            "attendees": [] if own else [{"email": ME, "self": True, "responseStatus": "accepted"}]}


def check(tmp_path, events, *args, cross=None, first=DAY, days=1, today=DAY, config=CONFIG, calendars=None, window=None):
    prefs, read = tmp_path / "preferences.json", tmp_path / "events.json"
    prefs.write_text(json.dumps(config), encoding="utf-8")
    through = (date.fromisoformat(first) + timedelta(days=days - 1)).isoformat()
    calendars = [{"id": ME, "account": ME, "read": True}] if calendars is None else calendars
    read.write_text(json.dumps({"window": window or {"from": first, "through": through}, "calendars": calendars,
                                "events": list(events)}), encoding="utf-8")
    extra = []
    if cross is not None:
        given = tmp_path / "arranged.json"
        given.write_text(json.dumps(cross), encoding="utf-8")
        extra = ["--arranged", str(given)]
    before = read.read_bytes()
    done = subprocess.run([sys.executable, str(SCRIPT), "--events", str(read), "--config", str(prefs), "--from", first,
                           "--days", str(days), "--today", today, "--json", *extra, *args], capture_output=True, text=True)
    assert read.read_bytes() == before                                  # the host's invitation and its copied fields are never written
    return done.returncode, (json.loads(done.stdout) if done.stdout.startswith("{") else done.stdout + done.stderr)


def found(report, event):
    return next(e for e in report["events"] if e["summary"] == event["summary"] and e["start"] == event["start"])


# --- 1. a walk block whose Arrive line gives the planned arrival and states the cushion its end holds ----------------

WALK_LINES = ("For: Review with the design board\nPaid by: business\nLeave: 08:20 from home\nRoute: on foot along Orchard Rd\n"
              "Arrive: 08:45 at Bell House, 58 Orchard Rd, Example City; 15 minutes before the meeting\n"
              "Backup: on foot by Mill St\nFare: none\nTicket: none")
WALK_IN = entry("walk-in", "Travel", "08:20", "09:00", description=WALK_LINES, own=True)
REVIEW = entry("review", "Review with the design board", "09:00", "10:00", "Bell House, 58 Orchard Rd, Example City",
               "Travel: blocks before and after")
WALK_BACK = entry("walk-back", "Travel", "10:00", "10:25", own=True,
                  description="For: Review with the design board\nPaid by: business\nLeave: 10:00 from Bell House\n"
                              "Route: on foot along Orchard Rd\nArrive: 10:25 at home\nBackup: on foot by Mill St\nFare: none\nTicket: none")


def arrive(line: str) -> dict:
    return dict(WALK_IN, description=re.sub(r"Arrive: [^\n]*", line, WALK_LINES))


def test_an_arrive_line_that_states_its_cushion_gives_the_planned_arrival(tmp_path):
    code, report = check(tmp_path, [WALK_IN, REVIEW, WALK_BACK])
    assert code == 0, report
    trip = found(report, REVIEW)
    assert trip["lacks"] == [] and (trip["leave"], trip["arrive"], trip["home"]) == ("08:20", "08:45", "10:25")
    plain = arrive("Arrive: 08:45 at Bell House, 58 Orchard Rd, Example City")    # no cushion stated: the end is the arrival
    code, report = check(tmp_path, [plain, REVIEW, WALK_BACK])
    assert code == 1 and found(report, REVIEW)["lacks"] == ["the block before arrives 09:00, 0 minutes before the start; the policy asks for 15"]
    cushion = arrive("Arrive: 08:45 at Bell House, 58 Orchard Rd (a 15-minute cushion)")
    assert check(tmp_path, [cushion, REVIEW, WALK_BACK])[0] == 0          # a cushion said another way, the same arithmetic


@pytest.mark.parametrize("line, why", [
    ("Arrive: 08:10 at Bell House, 58 Orchard Rd; 50 minutes before the meeting", "disagree"),       # outside the block
    ("Arrive: 08:45 at Bell House, 58 Orchard Rd; 10 minutes before the meeting", "disagree"),       # a cushion that does not add up
    ("Arrive: about 08:45 at Bell House; 15 minutes before the meeting", "no one time"),
    ("Arrive: 08:45ish at Bell House; 15 minutes before the meeting", "no one time"),
    ("Arrive: 08:45 or 08:50 at Bell House; 15 minutes before the meeting", "no one time"),
    ("Arrive: 08:45-08:50 at Bell House; a 15-minute cushion", "no one time"),
    # review round 1, item 3: an approximate word anywhere in the line, and a range written HH:MM-MM
    ("Arrive: approximately 08:45 at Bell House; 15 minutes before the meeting", "no one time"),
    ("Arrive: 08:45-50 at Bell House; 15 minutes before the meeting", "no one time"),
    ("Arrive: 08:45, give or take, at Bell House; 15 minutes before the meeting", "no one time"),
    ("Arrive: 08:45 or so at Bell House; 15 minutes before the meeting", "no one time"),
])
def test_an_arrive_line_that_contradicts_its_block_or_gives_no_one_time_satisfies_nothing(tmp_path, line, why):
    code, report = check(tmp_path, [arrive(line), REVIEW, WALK_BACK])
    assert code == 1, report
    trip = found(report, REVIEW)
    said = " | ".join(trip["lacks"])
    assert why in said and "Arrive line" in said, said
    assert "arrive" not in trip and "0 minutes before the start" not in said  # no arrival is taken from it, and the gap is said once


@pytest.mark.parametrize("line", [
    "Arrive: 08:45 at Bell House, around the corner from 58 Orchard Rd; 15 minutes before the meeting",
    "Arrive: 08:45 - 58 Orchard Rd, Example City; 15 minutes before the meeting",
])
def test_a_word_or_a_dash_that_does_not_qualify_the_time_leaves_it_exact(tmp_path, line):
    """Review round 2, item 3: the whole line was searched, so "around the corner" made 08:45 approximate and "08:45 - 58
    Orchard Rd" a range. An approximate word counts where it qualifies the time (before it, or "give or take", "or so",
    "-ish" right after it), and a range is HH:MM-MM or HH:MM-HH:MM with nothing but the dash between."""
    code, report = check(tmp_path, [arrive(line), REVIEW, WALK_BACK])
    assert code == 0 and found(report, REVIEW)["arrive"] == "08:45", report


def test_a_moved_block_whose_arrive_line_was_left_behind_is_not_believed(tmp_path):
    moved = dict(WALK_IN, start=at(DAY, "08:40"), end=at(DAY, "09:20"))  # it now runs past the start; its line still says 08:45
    code, report = check(tmp_path, [moved, REVIEW, WALK_BACK])
    assert code == 1, report
    trip = found(report, REVIEW)
    assert "arrive" not in trip and any("Arrive line" in item and "disagree" in item for item in trip["lacks"]), trip["lacks"]


def test_a_planned_arrival_after_the_start_is_flagged_whatever_cushion_it_states(tmp_path):
    late = dict(arrive("Arrive: 09:05 at Bell House, 58 Orchard Rd; a 15-minute cushion"), start=at(DAY, "08:50"), end=at(DAY, "09:20"))
    code, report = check(tmp_path, [late, REVIEW, WALK_BACK])
    trip = found(report, REVIEW)
    assert code == 1 and "arrive" not in trip and any("Arrive line" in item and "disagree" in item for item in trip["lacks"]), trip


# Review round 1, item 2: the line's time is the arrival only where it is the block's end, or where it and its cushion
# come to the block's end and that end is no later than the start; a block moved later keeps no stale arrival, and a
# line that only mentions minutes in another sense, or gives no time, leaves the block's end as its arrival, as before.

def test_a_block_moved_later_keeps_no_stale_arrival(tmp_path):
    moved = dict(WALK_IN, start=at(DAY, "08:30"), end=at(DAY, "08:55"))  # its line still says 08:45, 15 minutes before
    code, report = check(tmp_path, [moved, REVIEW, WALK_BACK])
    trip = found(report, REVIEW)
    assert code == 1 and trip.get("arrive") != "08:45", trip


@pytest.mark.parametrize("line", [
    "Arrive: 08:40 at Bell House, 58 Orchard Rd, 15 minutes before",
    "Arrive: 08:40 at Bell House, 58 Orchard Rd; the bus is often 10 min early",
])
def test_a_line_whose_time_is_the_blocks_end_is_its_arrival_whatever_minutes_it_mentions(tmp_path, line):
    early = dict(arrive(line), end=at(DAY, "08:40"))
    code, report = check(tmp_path, [early, REVIEW, WALK_BACK])
    assert code == 0 and found(report, REVIEW)["arrive"] == "08:40", report


def test_a_time_that_is_the_meetings_start_is_never_its_arrival(tmp_path):
    """Review round 2, item 1: "15 minutes before the 09:00 meeting" in a block from 08:10 to 08:45 read 09:00 as the arrival
    and was refused as outside the block; main passed it. A time that is the start names the start, and with no other
    time the block's end is the arrival."""
    named = dict(arrive("Arrive: Bell House, 58 Orchard Rd, 15 minutes before the 09:00 meeting"), start=at(DAY, "08:10"),
                 end=at(DAY, "08:45"))
    code, report = check(tmp_path, [named, REVIEW, WALK_BACK])
    assert code == 0 and found(report, REVIEW)["arrive"] == "08:45", report


@pytest.mark.parametrize("start, arrival", [("18:10", "18:45"), ("18:20", "18:45")])
def test_a_time_with_no_am_or_pm_is_the_hour_inside_its_block(tmp_path, start, arrival):
    """Review round 2, item 2: "6:45" with no am or pm, in a block on the way to a 19:00 talk, was read as 06:45 and refused;
    main passed it. The hour that falls inside the block is the one meant: here the block's own end (18:10 to 18:45), or
    with its cushion the block's end (18:20 to 19:00)."""
    talk = dict(REVIEW, start=at(DAY, "19:00"), end=at(DAY, "20:00"))
    going = dict(arrive("Arrive: 6:45 at Bell House, 58 Orchard Rd; 15 minutes before the meeting"), start=at(DAY, start),
                 end=at(DAY, "18:45" if start == "18:10" else "19:00"))
    home = dict(WALK_BACK, start=at(DAY, "20:00"), end=at(DAY, "20:25"))
    code, report = check(tmp_path, [going, talk, home])
    assert code == 0 and found(report, talk)["arrive"] == arrival, report


def test_a_cushion_with_no_time_leaves_the_blocks_end_as_its_arrival(tmp_path):
    vague = arrive("Arrive: at Bell House, 15 minutes before the meeting")
    code, report = check(tmp_path, [dict(vague, end=at(DAY, "08:45")), REVIEW, WALK_BACK])
    assert code == 0 and found(report, REVIEW)["arrive"] == "08:45", report
    code, report = check(tmp_path, [vague, REVIEW, WALK_BACK])         # ending at the start, it satisfies nothing
    assert code == 1 and "the block before arrives 09:00, 0 minutes before the start; the policy asks for 15" in found(report, REVIEW)["lacks"]


# --- 2. a walk the principal keeps privately for a host's lunch inside a day already reserved -----------------------

MORNING = entry("strategy-am", "Strategy day", "09:00", "11:50", "Office, 200 Market St, Example City", day=NEXT)
LUNCH = entry("partners-lunch", "Lunch with the visiting partners", "12:00", "13:00", "Fig Room, 212 Market St, Example City",
              "Hosted by the partners; ask at the front desk.", day=NEXT)
AFTERNOON = entry("strategy-pm", "Strategy day, second half", "13:15", "15:00", "Office, 200 Market St, Example City", day=NEXT)
WALK = {"event": "Lunch with the visiting partners", "start": at(NEXT, "12:00"), "place": "Fig Room, 212 Market St, Example City",
        "there": {"from": "the office, 200 Market St", "minutes": 4}, "back": {"to": "the office, 200 Market St", "minutes": 4},
        "measured": "a map, door to door, read 2026-11-30",
        "confirmed": {"on": "2026-11-30", "source": "the principal in chat, 16:10: \"I'll walk over from the strategy day and back\""}}


def lunch(tmp_path, *events, walk=WALK):
    return check(tmp_path, events or [MORNING, LUNCH, AFTERNOON], cross={"local": [walk]}, first=NEXT, today=DAY)


def test_a_private_walk_covers_a_hosts_lunch_without_a_word_in_the_invitation(tmp_path):
    code, report = check(tmp_path, [MORNING, LUNCH, AFTERNOON], first=NEXT, today=DAY)
    assert code == 1 and "no travel line in the event" in " | ".join(found(report, LUNCH)["lacks"])   # nearness settles nothing
    code, report = lunch(tmp_path)
    assert code == 0, report
    trip = found(report, LUNCH)
    assert trip["lacks"] == [] and trip["location"] == LUNCH["location"]
    assert trip["local"] == {"place": WALK["place"], "there": WALK["there"], "back": WALK["back"], "measured": WALK["measured"],
                             "confirmed": WALK["confirmed"],
                             "cross_reference": str(tmp_path / "arranged.json")}
    assert report["in_person"] == 1                                        # the office days are the principal's named place


@pytest.mark.parametrize("change", [
    {"there": {"from": "the office, 200 Market St"}},                     # no minutes for the walk there
    {"back": {"to": "the office, 200 Market St", "minutes": "4"}},        # minutes as words
    {"back": {"to": "the office, 200 Market St", "minutes": 0}},
    {"there": {"from": "", "minutes": 4}},                                # from nowhere
    {"start": ""},                                                        # no time for the event it serves
    {"start": "lunchtime"},
    {"confirmed": "the principal said so"},                               # no date the confirmation was given
    {"place": ""},                                                        # review round 1, item 4: no place it was measured to
    # review round 1, item 7: the confirmation shows a day no later than the check's, and where; the minutes their source
    {"confirmed": {"on": "2999-01-01", "source": "the principal in chat"}},  # a day not yet come
    {"confirmed": {"on": "2026-02-30", "source": "the principal in chat"}},  # no such day
    {"confirmed": {"on": "2026-11-30"}},                                 # no word of where
    {"confirmed": "2026-11-30 16:10, the principal in chat"},           # a line of words, not the day and where apart
    {"measured": ""},                                                     # minutes from nowhere
])
def test_a_private_walk_with_no_time_or_no_dated_confirmation_is_not_read(tmp_path, change):
    assert lunch(tmp_path)[0] == 0                                         # the whole record is read: the control
    code, said = lunch(tmp_path, walk={**WALK, **change})
    assert code == 2 and "Traceback" not in said, said
    assert said.startswith('travel_check: the cross-reference\'s walk for "Lunch with the visiting partners"'), said


def test_a_walk_that_does_not_fit_beside_the_meetings_around_it_keeps_the_gap(tmp_path):
    late = dict(MORNING, end=at(NEXT, "11:58"))
    code, report = lunch(tmp_path, late, LUNCH, AFTERNOON)
    assert code == 1 and any("the walk there" in item and "does not fit" in item and '"Strategy day"' in item
                             for item in found(report, LUNCH)["lacks"]), report
    soon = dict(AFTERNOON, start=at(NEXT, "13:02"))
    code, report = lunch(tmp_path, MORNING, LUNCH, soon)
    assert code == 1 and any("the walk back" in item and "does not fit" in item for item in found(report, LUNCH)["lacks"]), report
    code, report = lunch(tmp_path, walk={**WALK, "there": {**WALK["there"], "minutes": 25}})
    assert code == 1 and any("25 minutes, over the 15 the policy calls local" in item for item in found(report, LUNCH)["lacks"])
    declined = dict(late, attendees=[{"email": ME, "self": True, "responseStatus": "declined"}])
    assert lunch(tmp_path, declined, LUNCH, AFTERNOON)[0] == 0            # a meeting the principal declined holds no time
    twice = dict(LUNCH, description="Travel: local, 4 min walk")
    code, report = lunch(tmp_path, MORNING, twice, AFTERNOON)
    assert code == 1 and any("said twice" in item for item in found(report, twice)["lacks"])


def test_a_host_program_can_cover_lunch_but_never_hides_independent_meetings(tmp_path):
    program = entry("host-day", "Venue program", "09:00", "17:00", day=NEXT)
    check_in = entry("weekly-instance", "Weekly check-in", "11:55", "12:05", day=NEXT)
    check_in["recurringEventId"] = "weekly-series"
    huddle = entry("huddle", "Team huddle", "13:02", "13:15", day=NEXT)
    agenda = {"calendar": ME, "id": "host-day", "on": "2026-11-30", "source": "Host agenda lists the partners lunch inside the program"}
    walk = dict(WALK, program=agenda)
    code, report = lunch(tmp_path, program, LUNCH, walk=walk)
    assert code == 0 and found(report, LUNCH)["local"]["program"] == agenda
    for events in ([program, LUNCH, check_in, huddle], [huddle, check_in, LUNCH, program]):
        code, report = lunch(tmp_path, *events, walk=walk)
        gaps = " ".join(found(report, LUNCH)["lacks"])
        assert code == 1 and "Weekly check-in" in gaps and "Team huddle" in gaps and "Venue program" not in gaps
    code, report = lunch(tmp_path, program, LUNCH, check_in)
    gaps = " ".join(found(report, LUNCH)["lacks"])
    assert code == 1 and "Venue program" in gaps and "Weekly check-in" in gaps
    daily = dict(program, start={"date": NEXT}, end={"date": "2026-12-09"})
    assert lunch(tmp_path, daily, LUNCH, walk=walk)[0] == 0
    assert lunch(tmp_path, daily, LUNCH)[0] == 1                         # an opaque, all-day entry still holds time
    outside = dict(daily, id="different-busy-day", summary="Independent booking")
    code, report = lunch(tmp_path, daily, LUNCH, outside, walk=walk)
    assert code == 1 and all("Independent booking" in why for why in found(report, LUNCH)["lacks"])
    assert lunch(tmp_path, daily, LUNCH, dict(outside, transparency="transparent"), walk=walk)[0] == 0
    for other in (dict(program, id="other"), dict(program, calendar="another@example.com"),
                  dict(program, start=at(NEXT, "12:01")), dict(program, end=at(NEXT, "13:02"))):
        code, report = lunch(tmp_path, other, LUNCH, walk=walk)
        assert code == 1 and any("program" in why.lower() for why in found(report, LUNCH)["lacks"])
    for changed in ({"source": ""}, {"on": "2999-01-01"}, {"calendar": ""}, {"id": ""}):
        code, error = lunch(tmp_path, program, LUNCH, walk=dict(WALK, program={**agenda, **changed}))
        assert code == 2 and "program" in error


PROGRAM_DAY = entry("day-instance", "Host program", "09:00", "17:00", day=NEXT)
AGENDA = {"calendar": ME, "id": "day-instance", "on": "2026-11-30", "source": "Host agenda includes lunch"}
PROGRAM_WALK = {**WALK, "program": AGENDA}


HOLD = entry("my-program-hold", "Reserved for the workshop", "09:00", "17:00", own=True, day=NEXT)
RESERVATION = {"calendar": ME, "id": HOLD["id"], "on": "2026-11-30", "source": "My calendar reservation for the host agenda"}
RESERVED_WALK = {**WALK, "program": {**AGENDA, "reservation": RESERVATION}}


@pytest.mark.parametrize("host_hours, hold_hours, there, back", [
    (("09:00", "13:00"), ("12:00", "17:00"), "program", "reservation"),
    (("12:00", "17:00"), ("09:00", "13:00"), "reservation", "program"),
])
def test_linked_program_and_personal_hold_can_cover_different_walks(tmp_path, host_hours, hold_hours, there, back):
    program = dict(PROGRAM_DAY, start=at(NEXT, host_hours[0]), end=at(NEXT, host_hours[1]))
    hold = dict(HOLD, start=at(NEXT, hold_hours[0]), end=at(NEXT, hold_hours[1]))
    code, report = lunch(tmp_path, program, LUNCH, hold, walk=RESERVED_WALK)
    trip = found(report, LUNCH)
    assert code == 0, trip["lacks"]
    assert trip["local"]["coverage"] == {"there": there, "back": back}


def test_host_ending_with_outing_keeps_an_independent_return_meeting_visible(tmp_path):
    program = dict(PROGRAM_DAY, end=at(NEXT, "13:00"))
    hold = dict(HOLD, start={"date": NEXT}, end={"date": "2026-12-09"})
    walk = {**RESERVED_WALK, "back": {**WALK["back"], "minutes": 10}}
    meeting = entry("review", "Independent review", "13:04", "13:08", own=True, day=NEXT)
    code, report = lunch(tmp_path, hold, meeting, LUNCH, program, walk=walk)
    trip = found(report, LUNCH)
    assert code == 1
    assert trip["local"]["coverage"] == {"there": "program", "back": "reservation"}
    assert len(trip["lacks"]) == 1 and "Independent review" in trip["lacks"][0] and "walk back" in trip["lacks"][0]


def test_an_uncovered_return_does_not_flag_the_covered_outbound_walk(tmp_path):
    program = dict(PROGRAM_DAY, end=at(NEXT, "13:00"))
    hold = dict(HOLD, end=at(NEXT, "13:02"))
    code, report = lunch(tmp_path, program, LUNCH, hold, walk=RESERVED_WALK)
    trip = found(report, LUNCH)
    assert code == 1 and trip["local"]["coverage"] == {"there": "program"}
    assert any("walk back" in gap for gap in trip["lacks"])
    assert all("walk there" not in gap for gap in trip["lacks"])


def test_personal_hold_cannot_stand_in_for_a_host_that_does_not_contain_the_outing(tmp_path):
    program = dict(PROGRAM_DAY, end=at(NEXT, "12:45"))
    code, report = lunch(tmp_path, program, LUNCH, HOLD, walk=RESERVED_WALK)
    trip = found(report, LUNCH)
    assert code == 1 and "program" not in trip["local"] and not trip["local"].get("coverage")
    assert any("host program" in gap for gap in trip["lacks"])


def test_linked_schedule_hold_and_host_program_exempt_only_the_two_named_occurrences(tmp_path):
    rows = [PROGRAM_DAY, LUNCH, HOLD]
    assert lunch(tmp_path, *rows, walk=PROGRAM_WALK)[0] == 1
    code, report = lunch(tmp_path, *rows, walk=RESERVED_WALK)
    assert code == 0, found(report, LUNCH)["lacks"]
    assert found(report, LUNCH)["local"]["program"]["reservation"] == RESERVATION
    meeting = entry("separate", HOLD["summary"], "11:58", "12:05", own=True, day=NEXT)
    code, report = lunch(tmp_path, *rows, meeting, walk=RESERVED_WALK)
    gaps = found(report, LUNCH)["lacks"]
    assert code == 1 and len(gaps) == 1 and "11:58" in gaps[0]


@pytest.mark.parametrize("change", [
    {"id": "other-instance"}, {"organizer": {"email": HOST}}, {"end": at(NEXT, "12:30")},
    {"attendees": [{"email": "guest@example.com"}]}, {"attendeesOmitted": True},
])
def test_a_missing_foreign_partial_or_attended_hold_cannot_clear_the_walk(tmp_path, change):
    code, report = lunch(tmp_path, PROGRAM_DAY, LUNCH, {**HOLD, **change}, walk=RESERVED_WALK)
    assert code == 1 and "reservation" in " ".join(found(report, LUNCH)["lacks"])
    assert "reservation" not in found(report, LUNCH)["local"].get("program", {})


MIRROR_REF = {"calendar": "second@example.com", "id": "busy-copy", "on": RESERVATION["on"],
              "source": "The calendar owner identified this availability copy of the workshop reservation"}
MIRROR = {**HOLD, "calendar": MIRROR_REF["calendar"], "account": MIRROR_REF["calendar"], "id": MIRROR_REF["id"],
          "organizer": {"email": MIRROR_REF["calendar"], "self": True}, "summary": "Busy", "visibility": "private"}


def check_program_walk(tmp_path, program, rows, config=CONFIG, calendars=None):
    sources = sorted({r["calendar"] for r in rows}) if calendars is None else calendars
    return check(tmp_path, rows, cross={"local": [{**WALK, "program": program}]}, config=config, first=NEXT, today=DAY,
                 calendars=[{"id": c, "account": c, "read": True} for c in sources])


def mirrored_walk(tmp_path, refs, entries, config=CONFIG, calendars=None):
    program = {**AGENDA, "reservation": {**RESERVATION, "mirrors": refs}}
    return check_program_walk(tmp_path, program, [PROGRAM_DAY, HOLD, LUNCH, *entries], config, calendars)


BLOCKED_EVENT_CREDIT = ('Event blocked with <b><a href="https://www.notion.com/product/calendar?source=blockedEvent">'
                        'Notion Calendar</a></b>')


@pytest.mark.parametrize("description", [
    "",
    'Event blocked with <a href="https://www.notion.com/product/calendar">Notion Calendar</a>',
    BLOCKED_EVENT_CREDIT,
    html.escape(BLOCKED_EVENT_CREDIT, quote=False),
    BLOCKED_EVENT_CREDIT + ".",
])
def test_two_windows_verify_each_named_copy_and_retain_independent_bookings(tmp_path, description):
    host = dict(PROGRAM_DAY, start=at(NEXT, "07:40"), end=at(NEXT, "15:20"))
    rows = [host, HOLD, LUNCH]
    references = {}
    for name, original in (("program", host), ("reservation", HOLD)):
        refs = []
        for i in range(4):
            calendar, occurrence = f"calendar-{i}@example.com", f"{name}-{i}"
            refs.append({"calendar": calendar, "id": occurrence, "on": AGENDA["on"],
                         "source": f"The calendar owner identified this copy of the {name}"})
            rows.append(dict(MIRROR, calendar=calendar, account=calendar, id=occurrence, start=original["start"],
                             end=original["end"], description=description, organizer={"email": calendar, "self": True}))
        references[name] = refs
    same_hours = dict(rows[3], id="independent-busy")
    meeting = entry("review", "Independent review", "13:01", "13:05", day=NEXT)
    program = dict(AGENDA, mirrors=references["program"], reservation=dict(RESERVATION, mirrors=references["reservation"]))
    code, report = check_program_walk(tmp_path, program, [same_hours, meeting, *reversed(rows)])
    trip = found(report, LUNCH)
    assert code == 1 and trip["local"]["program"]["mirrors"] == references["program"]
    assert trip["local"]["program"]["reservation"]["mirrors"] == references["reservation"]
    assert len(trip["lacks"]) == 3
    for way in ("there", "back"):
        assert any(f"walk {way}" in gap and '"Busy"' in gap for gap in trip["lacks"])
    assert any("walk back" in gap and '"Independent review"' in gap for gap in trip["lacks"])


def test_booked_walk_back_ignores_its_own_availability_copy_only(tmp_path):
    back = entry("walk-back", "Travel: walk back", "13:00", "13:04", own=True, day=NEXT,
                 description="For: " + LUNCH["summary"])
    copy = dict(back, calendar="work@example.test", id="other-calendar-block", summary="Busy",
                visibility="private", description=BLOCKED_EVENT_CREDIT + ".")
    booked = [PROGRAM_DAY, LUNCH, back, copy]
    code, report = check_program_walk(tmp_path, AGENDA, booked)
    assert code == 0 and not found(report, LUNCH)["lacks"], report
    meeting = entry("call", "Independent call", "13:02", "13:10", "Zoom", day=NEXT)
    code, report = check_program_walk(tmp_path, AGENDA, [meeting, *booked])
    issues = found(report, LUNCH)["lacks"]
    assert code == 1 and len(issues) == 1 and "Independent call" in issues[0], report


def test_host_copy_uses_its_own_window_even_without_a_reservation(tmp_path):
    ref = dict(MIRROR_REF, source="The calendar owner confirmed this copy of the host program")
    program = dict(AGENDA, mirrors=[ref])
    code, report = check_program_walk(tmp_path, program, [PROGRAM_DAY, LUNCH, MIRROR])
    assert code == 0 and found(report, LUNCH)["local"]["program"]["mirrors"] == [ref]
    for host in (dict(PROGRAM_DAY, start=at(NEXT, "08:15")), dict(PROGRAM_DAY, transparency="transparent")):
        code, report = check_program_walk(tmp_path, program, [host, LUNCH, MIRROR])
        trip = found(report, LUNCH)
        assert code == 1 and not trip["local"].get("program", {}).get("mirrors")
        assert all(any(f"walk {way}" in gap and '"Busy"' in gap for gap in trip["lacks"]) for way in ("there", "back"))


def test_a_copy_cannot_be_claimed_by_both_bookings_even_if_the_hours_match(tmp_path):
    program = dict(AGENDA, mirrors=[MIRROR_REF], reservation=dict(RESERVATION, mirrors=[MIRROR_REF]))
    code, error = check_program_walk(tmp_path, program, [PROGRAM_DAY, HOLD, LUNCH, MIRROR])
    assert code == 2 and "each mirror's distinct occurrence" in error


def test_verified_reservation_mirrors_exempt_only_the_named_copies(tmp_path):
    another = {**MIRROR_REF, "calendar": "third@example.com", "id": "other-copy"}
    second = {**MIRROR, "id": another["id"], "calendar": another["calendar"], "account": another["calendar"],
              "organizer": {"email": another["calendar"], "self": True}}
    refs, rows = [MIRROR_REF, another], [MIRROR, second]
    for saved in (rows, list(reversed(rows))):
        code, report = mirrored_walk(tmp_path, refs, saved)
        assert code == 0, report
        assert found(report, LUNCH)["local"]["program"]["reservation"]["mirrors"] == refs
    separate = {**MIRROR, "id": "independent-at-the-same-time"}
    code, report = mirrored_walk(tmp_path, refs, [*rows, separate])
    gaps = found(report, LUNCH)["lacks"]
    assert code == 1 and len(gaps) == 2 and all('"Busy"' in gap for gap in gaps)
    code, report = mirrored_walk(tmp_path, [], rows)
    assert code == 1 and len(found(report, LUNCH)["lacks"]) == 4


@pytest.mark.parametrize("changes", [
    {"id": "missing"}, {"start": at(NEXT, "09:01")}, {"end": at(NEXT, "16:59")},
    {"organizer": {"email": HOST}}, {"attendees": [{"email": HOST}]}, {"attendeesOmitted": True},
    {"summary": "Independent booking"}, {"transparency": "transparent"}, {"status": "cancelled"},
    {"location": "A booked meeting room"}, {"visibility": "public"}, {"eventType": "focusTime"},
    {"hangoutLink": "https://example.com/meeting"}, {"conferenceData": {"entryPoints": [{"entryPointType": "video"}]}},
])
def test_changed_or_unverified_occurrence_does_not_clear_the_walk(tmp_path, changes):
    code, report = mirrored_walk(tmp_path, [MIRROR_REF], [{**MIRROR, **changes}])
    item = found(report, LUNCH)
    assert code == 1 and any("mirror" in why for why in item["lacks"])
    assert not item["local"]["program"]["reservation"].get("mirrors")


def test_mirror_titles_use_preferences_and_each_calendar_must_have_been_read(tmp_path):
    config = {**CONFIG, "calendar_guardian": {"mirror_titles": ["Unavailable"]}}
    code, report = mirrored_walk(tmp_path, [MIRROR_REF], [{**MIRROR, "summary": "Unavailable"}], config)
    assert code == 0, report
    code, report = mirrored_walk(tmp_path, [MIRROR_REF], [MIRROR], {**CONFIG, "calendar_guardian": {"mirror_titles": 1}})
    assert code == 1 and any("mirror" in why for why in found(report, LUNCH)["lacks"])
    for rows, calendars in (([MIRROR, dict(MIRROR)], None), ([MIRROR], [ME])):
        code, report = mirrored_walk(tmp_path, [MIRROR_REF], rows, calendars=calendars)
        assert code == 1 and any("mirror" in why for why in found(report, LUNCH)["lacks"])


@pytest.mark.parametrize("missing", ["program@example.com", "hold@example.com"])
def test_attached_booking_does_not_establish_coverage_of_an_unread_calendar(tmp_path, missing):
    program = {**AGENDA, "calendar": "program@example.com"}
    hold = {**RESERVATION, "calendar": "hold@example.com", "mirrors": [MIRROR_REF]}
    walk = {**WALK, "program": {**program, "reservation": hold}}
    rows = [{**PROGRAM_DAY, "calendar": program["calendar"]}, {**HOLD, "calendar": hold["calendar"]}, LUNCH, MIRROR]
    calendars = [{"id": key, "read": True} for key in (program["calendar"], hold["calendar"], ME, MIRROR_REF["calendar"])]
    options = {"cross": {"local": [walk]}, "first": NEXT, "today": DAY}
    assert check(tmp_path, rows, calendars=calendars, **options)[0] == 0
    code, error = check(tmp_path, rows, calendars=[c for c in calendars if c["id"] != missing], **options)
    assert code == 2 and missing in error and "read" in error.lower()


@pytest.mark.parametrize("description", [
    "Join the call at https://meet.google.com/aaa-bbbb-ccc",
    '<p><a href="https://video.example.com/meet">Join the meeting</a></p>',
    'Event blocked with <a href="https://video.example.com/meeting">Notion Calendar</a>',
    'Event blocked with <a href="https://www.notion.com/product/calendar">Notion Calendar</a>. Join the team meeting.',
    'Event blocked with <a href="https://www.notion.com/product/calendar">Notion Calendar</a> '
    '<a href="https://video.example.com/meeting">Join the meeting</a>',
    BLOCKED_EVENT_CREDIT.replace("source=blockedEvent", "source=teamMeeting"),
    BLOCKED_EVENT_CREDIT.replace("source=blockedEvent", "source=blockedEvent&room=weekly"),
    BLOCKED_EVENT_CREDIT.replace("</b>", ""),
    BLOCKED_EVENT_CREDIT + ". Join the team meeting.",
])
def test_link_in_a_cited_copy_keeps_both_walk_conflicts(tmp_path, description):
    code, report = mirrored_walk(tmp_path, [MIRROR_REF], [{**MIRROR, "description": description}])
    trip = found(report, LUNCH)
    assert code == 1 and "mirrors" not in trip["local"]["program"]["reservation"]
    for way in ("there", "back"):
        assert any(f"walk {way}" in gap and '"Busy"' in gap for gap in trip["lacks"])
    note = '<div xmlns="http://www.w3.org/1999/xhtml">Copy of the workshop reservation.</div>'
    assert mirrored_walk(tmp_path, [MIRROR_REF], [{**MIRROR, "description": note}])[0] == 0


def test_an_empty_mirror_title_preference_keeps_the_cited_booking_busy(tmp_path):
    config = {**CONFIG, "calendar_guardian": {"mirror_titles": []}}
    code, report = mirrored_walk(tmp_path, [MIRROR_REF], [MIRROR], config)
    assert code == 1 and "mirrors" not in found(report, LUNCH)["local"]["program"]["reservation"]
    assert sum('"Busy"' in gap for gap in found(report, LUNCH)["lacks"]) == 2


def test_eight_named_copies_and_a_location_status_leave_an_independent_booking_visible(tmp_path):
    refs = [{**MIRROR_REF, "calendar": f"calendar-{i}@example.com", "id": f"copy-{i}"} for i in range(8)]
    copies = [{**MIRROR, "calendar": ref["calendar"], "account": ref["calendar"], "id": ref["id"],
               "organizer": {"email": ref["calendar"], "self": True}} for ref in refs]
    status = {**HOLD, "id": "where", "summary": "Working location", "eventType": "workingLocation"}
    code, report = mirrored_walk(tmp_path, refs, [status, *copies])
    assert code == 0 and found(report, LUNCH)["local"]["program"]["reservation"]["mirrors"] == refs
    meeting = entry("call", "Separate call", "13:01", "13:05", day=NEXT)
    code, report = mirrored_walk(tmp_path, refs, [*copies, meeting, status])
    gaps = found(report, LUNCH)["lacks"]
    assert code == 1 and len(gaps) == 1 and '"Separate call"' in gaps[0] and "walk back" in gaps[0]


@pytest.mark.parametrize("refs", [
    "busy-copy", [None], [MIRROR_REF, MIRROR_REF], [{**MIRROR_REF, "calendar": ME}],
    [{**MIRROR_REF, "source": ""}], [{**MIRROR_REF, "on": "2999-01-01"}],
])
def test_a_mirror_needs_a_distinct_occurrence_and_dated_evidence(tmp_path, refs):
    code, error = mirrored_walk(tmp_path, refs, [MIRROR])
    assert code == 2 and "mirror" in error


@pytest.mark.parametrize("times", [{}, {"start": {"date": NEXT}, "end": {"date": "2026-12-09"}}])
def test_working_location_status_is_neither_a_booking_nor_a_destination(tmp_path, times):
    status = {**HOLD, **times, "id": "where-i-work", "summary": "Working location",
              "location": "Remote office, 62 Wharf St, Example City", "eventType": "workingLocation"}
    code, report = lunch(tmp_path, PROGRAM_DAY, HOLD, LUNCH, status, walk=RESERVED_WALK)
    assert code == 0 and [e["summary"] for e in report["events"]] == [LUNCH["summary"]]
    for kind in ("default", "outOfOffice", "focusTime"):
        independent = {**status, "id": "other", "eventType": kind, "location": ""}
        code, report = lunch(tmp_path, PROGRAM_DAY, HOLD, LUNCH, status, independent, walk=RESERVED_WALK)
        assert code == 1 and len(found(report, LUNCH)["lacks"]) == 2
        assert all("Working location" in why for why in found(report, LUNCH)["lacks"])


BLOCK_LINK = {"calendar": ME, "id": REVIEW["id"], "event": REVIEW["summary"], "start": REVIEW["start"],
              "there": {"calendar": ME, "id": WALK_IN["id"]}, "back": {"calendar": ME, "id": WALK_BACK["id"]},
              "confirmed": {"on": "2026-11-30", "source": "The principal confirmed the two saved travel blocks"}}
EXTERNAL = {**REVIEW, "description": "The host's invitation."}
PRIVATE_IN, PRIVATE_BACK = ({**b, "visibility": "private"} for b in (WALK_IN, WALK_BACK))


def test_exact_private_blocks_supply_the_marker_for_an_external_invitation(tmp_path):
    rows = [PRIVATE_IN, EXTERNAL, PRIVATE_BACK]
    code, missing = check(tmp_path, rows)
    assert code == 1 and "no travel line" in " ".join(found(missing, EXTERNAL)["lacks"])
    code, report = check(tmp_path, rows, cross={"blocks": [BLOCK_LINK]})
    assert code == 0, report
    trip = found(report, EXTERNAL)
    assert (trip["leave"], trip["arrive"], trip["home"]) == ("08:20", "08:45", "10:25")
    assert trip["private_blocks"]["confirmed"] == BLOCK_LINK["confirmed"]
    assert trip["private_blocks"]["there"] == BLOCK_LINK["there"] and trip["private_blocks"]["back"] == BLOCK_LINK["back"]


@pytest.mark.parametrize("change", [
    {"id": "another-block"}, {"organizer": {"email": HOST}}, {"visibility": "public"},
    {"transparency": "transparent"}, {"status": "cancelled"},
    {"description": WALK_LINES.replace("For: Review with the design board", "For: Other outing")},
])
def test_unverified_block_never_falls_back_to_a_nearby_booking(tmp_path, change):
    substitute = {**PRIVATE_IN, "id": "nearby", "summary": "Travel: another reservation"}
    rows = [{**PRIVATE_IN, **change}, EXTERNAL, PRIVATE_BACK, substitute]
    code, report = check(tmp_path, rows, cross={"blocks": [BLOCK_LINK]})
    assert code == 1 and any("private block" in gap for gap in found(report, EXTERNAL)["lacks"])


def test_private_link_preserves_route_arrival_and_overnight_return_checks(tmp_path):
    late = {**PRIVATE_IN, "start": at(DAY, "08:59"), "end": at(DAY, "09:05"),
            "description": WALK_LINES.replace("Route: on foot along Orchard Rd", "").replace("08:45", "09:05")}
    night = {**PRIVATE_BACK, "start": at(DAY, "23:45"), "end": at(NEXT, "00:35")}
    code, report = check(tmp_path, [late, EXTERNAL, night], cross={"blocks": [BLOCK_LINK]}, days=2,
                         config={**CONFIG, "travel_policy": {**CONFIG["travel_policy"], "latest_return": "23:30"}})
    gaps = " ".join(found(report, EXTERNAL)["lacks"])
    assert code == 1 and "Route:" in gaps and "09:05" in gaps and "home at 00:35" in gaps


def test_private_leg_ids_direction_and_confirmation_must_match_the_saved_occurrences(tmp_path):
    rows = [PRIVATE_IN, EXTERNAL, PRIVATE_BACK]
    for change in ({"back": BLOCK_LINK["there"]}, {"start": "later"}, {"confirmed": {"on": DAY, "source": ""}}):
        code, reason = check(tmp_path, rows, cross={"blocks": [{**BLOCK_LINK, **change}]})
        assert code == 2 and "private blocks" in reason
    swapped = {**BLOCK_LINK, "there": BLOCK_LINK["back"], "back": BLOCK_LINK["there"]}
    code, report = check(tmp_path, rows, cross={"blocks": [swapped]})
    assert code == 1 and "wrong side" in " ".join(found(report, EXTERNAL)["lacks"])
    for change in ({"calendar": "other@example.com"}, {"id": "other-invitation"}):
        code, report = check(tmp_path, rows, cross={"blocks": [{**BLOCK_LINK, **change}]})
        assert code == 1 and "no travel line" in " ".join(found(report, EXTERNAL)["lacks"])
        assert [x["way"] for x in report["unmatched"]] == ["blocks"]
    code, report = check(tmp_path, rows + [PRIVATE_IN], cross={"blocks": [BLOCK_LINK]})
    assert code == 1 and "private block there" in " ".join(found(report, EXTERNAL)["lacks"])


def test_elapsed_private_blocks_retain_the_source_of_the_plan(tmp_path):
    code, report = check(tmp_path, [EXTERNAL, PRIVATE_IN, PRIVATE_BACK], "--now", at(DAY, "15:00"),
                         cross={"blocks": [BLOCK_LINK]})
    proof = found(report, EXTERNAL)["elapsed"]
    assert code == 0 and proof["actual"] is None
    assert any(BLOCK_LINK["confirmed"]["source"] in fact["evidence"] for fact in proof["planned"])


def test_unlabeled_private_legs_cannot_double_as_travel_for_a_simultaneous_invitation(tmp_path):
    def unlabel(block):
        return {**block, "description": block["description"].split("\n", 1)[1]}

    other = {**REVIEW, "id": "other", "summary": "Independent meeting"}
    for invites in ([other, EXTERNAL], [EXTERNAL, other]):
        code, report = check(tmp_path, [unlabel(PRIVATE_IN), *invites, unlabel(PRIVATE_BACK)], cross={"blocks": [BLOCK_LINK]})
        assert code == 1 and found(report, EXTERNAL)["lacks"] == []
        assert all("no travel block" in reason and "private travel record" in reason for reason in found(report, other)["lacks"])
        assert len(found(report, other)["lacks"]) == 2


def test_a_separately_booked_transfer_on_the_walk_remains_busy(tmp_path):
    transfer = entry("station", "Travel to the station", "11:57", "12:07", day=NEXT)
    for directions in ("", "For: Later train"):
        code, report = lunch(tmp_path, PROGRAM_DAY, LUNCH, dict(transfer, description=directions), walk=PROGRAM_WALK)
        gaps = found(report, LUNCH)["lacks"]
        assert code == 1 and len(gaps) == 1 and "walk there" in gaps[0] and "Travel to the station" in gaps[0]
    ours = dict(transfer, summary="Travel to lunch", description=f"For: {LUNCH['summary']}")
    assert lunch(tmp_path, PROGRAM_DAY, LUNCH, ours, walk=PROGRAM_WALK)[0] == 0


def test_walk_uses_the_event_calendar_and_the_single_calendar_header(tmp_path):
    secondary = "other@example.com"
    rows = [{k: v for k, v in event.items() if k != "calendar"} for event in (PROGRAM_DAY, LUNCH)]
    options = {"first": NEXT, "cross": {"local": [PROGRAM_WALK]}}
    code, report = check(tmp_path, rows, calendars=[{"id": ME, "read": True}], **options)
    assert code == 0 and found(report, LUNCH)["local"]["program"] == AGENDA
    code, report = check(tmp_path, rows, calendars=[{"id": secondary, "account": ME, "read": True}], **options)
    trip = found(report, LUNCH)
    assert code == 1 and "program" not in trip["local"]
    assert sum('"Host program"' in message for message in trip["lacks"]) == 2


def test_identical_times_and_titles_keep_each_bookings_occurrence_id(tmp_path):
    secondary = "other@example.com"
    a = entry("dentist", "Busy", "11:57", "11:59", day=NEXT)
    b = dict(a, id="call", calendar=secondary)
    options = {"first": NEXT, "cross": {"local": [PROGRAM_WALK]}, "calendars": [{"id": c, "read": True} for c in (ME, secondary)]}
    before = None
    for twins in ((a, b), (b, a)):
        code, report = check(tmp_path, [PROGRAM_DAY, LUNCH, *twins], **options)
        gaps = found(report, LUNCH)["lacks"]
        assert code == 1 and len(gaps) == 2 and all("Busy" in message for message in gaps)
        assert any("dentist" in message and ME in message for message in gaps)
        assert any("call" in message and secondary in message for message in gaps)
        assert before is None or gaps == before
        before = gaps


def test_date_only_busy_defaults_to_one_day_and_a_reversed_host_covers_nothing(tmp_path):
    day = dict(PROGRAM_DAY, id="blackout", summary="Blackout", start={"date": NEXT})
    del day["end"]
    code, report = lunch(tmp_path, PROGRAM_DAY, day, LUNCH, walk=PROGRAM_WALK)
    assert code == 1 and sum("Blackout" in gap for gap in found(report, LUNCH)["lacks"]) == 2
    for end in (DAY, NEXT):
        wrong = dict(PROGRAM_DAY, start={"date": NEXT}, end={"date": end})
        code, error = lunch(tmp_path, wrong, LUNCH, walk=PROGRAM_WALK)
        assert code == 2 and "Host program" in error and "end" in error


def test_a_walk_needs_every_touched_day_and_each_declared_calendar(tmp_path):
    unread = [{"id": ME, "read": True}, {"id": "other@example.com", "read": False, "error": "unavailable"}]
    code, report = check(tmp_path, [PROGRAM_DAY, LUNCH], first=NEXT, cross={"local": [PROGRAM_WALK]}, calendars=unread)
    assert code == 2 and "other@example.com" in report
    for start, end, missing in (("23:30", "23:58", "2026-12-09"), ("00:02", "00:45", DAY)):
        outing = dict(LUNCH, start=at(NEXT, start), end=at(NEXT, end))
        walk = {**WALK, "start": outing["start"]}
        code, error = lunch(tmp_path, outing, walk=walk)
        assert code == 2 and missing in error
        options = {"from": min(NEXT, missing), "through": max(NEXT, missing)}
        assert check(tmp_path, [outing], first=NEXT, cross={"local": [walk]}, window=options)[0] == 0
    midnight = dict(LUNCH, start=at(NEXT, "23:20"), end=at(NEXT, "23:56"))
    assert lunch(tmp_path, midnight, walk=dict(WALK, start=midnight["start"]))[0] == 0


def test_walk_requires_expanded_recurring_occurrences_and_uses_the_moved_time(tmp_path):
    old = entry("weekly", "Weekly call", "11:57", "11:59", day="2026-12-01")
    master = dict(old, recurrence=["RRULE:FREQ=WEEKLY"])
    code, error = lunch(tmp_path, PROGRAM_DAY, LUNCH, master, walk=PROGRAM_WALK)
    assert code == 2 and "Weekly call" in error and "instance" in error
    instance = dict(old, id="weekly-on-tuesday", recurringEventId="weekly", originalStartTime={"dateTime": at(NEXT, "11:57")})
    assert lunch(tmp_path, PROGRAM_DAY, LUNCH, dict(instance, start=at(NEXT, "14:00"), end=at(NEXT, "14:30")), walk=PROGRAM_WALK)[0] == 0
    moved_in = dict(instance, start=at(NEXT, "11:57"), end=at(NEXT, "11:59"), originalStartTime={"dateTime": at(NEXT, "14:00")})
    code, report = lunch(tmp_path, PROGRAM_DAY, LUNCH, moved_in, walk=PROGRAM_WALK)
    assert code == 1 and "Weekly call" in found(report, LUNCH)["lacks"][0]


def test_walk_and_program_intervals_preserve_provider_timestamp_precision(tmp_path):
    booking = entry("call", "Brief call", "11:40", "11:56", day=NEXT)
    assert lunch(tmp_path, PROGRAM_DAY, LUNCH, booking, walk=PROGRAM_WALK)[0] == 0
    for fraction in ("5", "500000000"):
        edge = f"{NEXT}T11:56:00.{fraction}-05:00"
        code, report = lunch(tmp_path, PROGRAM_DAY, LUNCH, dict(booking, end=edge), walk=PROGRAM_WALK)
        assert code == 1 and "11:56:00.5" in found(report, LUNCH)["lacks"][0]
    code, report = lunch(tmp_path, dict(PROGRAM_DAY, start=edge), LUNCH, walk=PROGRAM_WALK)
    assert code == 1 and "program" not in found(report, LUNCH)["local"]
    code, error = lunch(tmp_path, PROGRAM_DAY, LUNCH, dict(booking, end=f"{NEXT}T11:56:00.0000001-05:00"), walk=PROGRAM_WALK)
    assert code == 2 and "precision" in error



def test_a_walk_measured_to_a_place_the_host_has_since_moved_from_covers_nothing(tmp_path):
    """Review round 1, item 4: the host moved the lunch to a venue across town at the same time, and the four-minute walk
    still covered it. The record names the place the walk was measured to; another location is another trip."""
    moved = dict(LUNCH, location="Harbor Pavilion, 9 Pier Rd, Harbor Town")
    code, report = lunch(tmp_path, MORNING, moved, AFTERNOON)
    assert code == 1, report
    trip = found(report, moved)
    said = " | ".join(trip["lacks"])
    assert "local" not in trip and 'measured to "Fig Room, 212 Market St, Example City"' in said and "Harbor Pavilion" in said, said
    respaced = dict(LUNCH, location="Fig Room,  212 Market St.\nExample City")   # the same place written another way
    assert lunch(tmp_path, MORNING, respaced, AFTERNOON)[0] == 0


def test_two_records_for_one_event_and_start_are_refused_whatever_their_order(tmp_path):
    """Review round 1, item 6: with two walks for one lunch the first one won, so the file's order decided the verdict (four
    minutes first passed, fourteen first refused). Two walks for one event and start are not read, and neither are two
    rides for one event, start and way, of which the last had won the same way."""
    assert lunch(tmp_path)[0] == 0 and dinner(tmp_path, VAN, DINNER, TAXI)[0] == 0       # one of each is read: the control
    longer = {**WALK, "there": {**WALK["there"], "minutes": 14}}
    for walks in ([WALK, longer], [longer, WALK]):
        code, said = check(tmp_path, [MORNING, LUNCH, AFTERNOON], cross={"local": walks}, first=NEXT, today=DAY)
        assert code == 2 and "two walks" in said and "Lunch with the visiting partners" in said and "Traceback" not in said, said
    taxi = dict(RIDE, ride="Taxi to the partners dinner")
    code, said = check(tmp_path, [VAN, DINNER, TAXI], cross={"arranged": [RIDE, taxi]}, first=NEXT, today=DAY)
    assert code == 2 and "two ways there" in said and "Dinner with the partners" in said and "Traceback" not in said, said


def test_a_walk_that_matches_no_event_is_said_and_flags_nothing_by_itself(tmp_path):
    code, report = lunch(tmp_path, MORNING, AFTERNOON)
    assert code == 0 and report["unmatched"] == [{"event": WALK["event"], "start": WALK["start"], "way": "walk"}]


# --- 3. a venue the host names alone, its street address in the principal's own return block ------------------------

VAN = entry("van", "Van to the partners dinner", "17:45", "18:30", description="The organizer's van from the hotel.", day=NEXT)
DINNER = entry("dinner", "Dinner with the partners", "18:30", "20:00", "The Copper Pot", "A table for eight.", day=NEXT)
RETURN_LINES = ("For: Dinner with the partners\nPaid by: business\nLeave: 20:00 from The Copper Pot, 19 Wharf Rd, Harbor Town\n"
                "Route: a taxi home\nArrive: 20:50 at home\nBackup: the 20:40 ferry\nFare: the meter and a tip\nTicket: none")
TAXI = entry("taxi", "Travel", "20:00", "20:50", description=RETURN_LINES, own=True, day=NEXT)
RIDE = {"event": "Dinner with the partners", "start": at(NEXT, "18:30"), "way": "there", "host": "the partners' organizer",
        "ride": "Van to the partners dinner", "ride_start": at(NEXT, "17:45"),
        "confirmed": "2026-11-30 16:12, the principal in chat: \"I'll take the van\"",
        "arrive_buffer_minutes": 0, "buffer_reason": "the van arrives with the group at the start, as the principal chose"}


def dinner(tmp_path, *events, config=CONFIG):
    return check(tmp_path, events, cross={"arranged": [RIDE]}, first=NEXT, today=DAY, config=config)


def test_a_venue_named_alone_takes_its_street_address_from_the_principals_own_return_block(tmp_path):
    code, report = check(tmp_path, [VAN, DINNER, TAXI], cross={"arranged": []}, first=NEXT, today=DAY)
    assert code == 1                                                       # without the host's ride there is no way there
    code, report = dinner(tmp_path, VAN, DINNER, TAXI)
    assert code == 0, report
    trip = found(report, DINNER)
    assert trip["lacks"] == [] and trip["location"] == "The Copper Pot"  # the host's location, kept as given
    assert trip["address"] == {"reads": "20:00 from The Copper Pot, 19 Wharf Rd, Harbor Town", "line": "Leave",
                               "block": "Travel", "at": at(NEXT, "20:00")}
    named = {**CONFIG, "principal_addresses": [ME]}                       # the organizer named by the principal's address
    assert dinner(tmp_path, VAN, DINNER, dict(TAXI, organizer={"email": ME}), config=named)[0] == 0


@pytest.mark.parametrize("taxi", [
    dict(TAXI, organizer={"email": "colleague@example.com", "self": False}),                  # someone else's block
    {k: v for k, v in TAXI.items() if k != "organizer"},                                      # a read that names no organizer
    dict(TAXI, description=RETURN_LINES.replace("For: Dinner with the partners\n", "")),      # names no event
    dict(TAXI, description=RETURN_LINES.replace("Fare: the meter and a tip\n", "")),          # a line missing
    dict(TAXI, description=RETURN_LINES.replace("from The Copper Pot", "from The Brass Kettle")),  # another venue
    dict(TAXI, description=RETURN_LINES.replace("The Copper Pot, 19 Wharf Rd, Harbor Town",       # another place's street,
                                                "Wharf station, 1 Station Sq, by The Copper Pot")),  # the venue named beside it
    dict(TAXI, start=at("2026-12-09", "20:00"), end=at("2026-12-09", "20:50")),               # another day
])
def test_a_block_that_is_not_the_principals_calendars_block_for_the_event_leaves_the_venue_unresolved(tmp_path, taxi):
    assert dinner(tmp_path, VAN, DINNER, TAXI)[0] == 0                    # the principal's calendar's block settles it: the control
    code, report = dinner(tmp_path, VAN, DINNER, taxi)
    assert code == 1, report
    trip = found(report, DINNER)
    assert "address" not in trip and trip["location"] == "The Copper Pot"
    assert any(item.startswith('no exact address: the location reads "The Copper Pot"') for item in trip["lacks"]), trip["lacks"]


@pytest.mark.parametrize("confirmed", [
    "2999-01-01 09:00, the principal in chat: \"I'll take the van\"",   # a day not yet come
    "2026-02-30 09:00, the principal in chat",                          # no such day
    "2026-11-30",                                                       # a day and no word of where
])
def test_a_hosts_ride_confirmed_on_a_day_not_yet_come_or_from_nowhere_is_not_read(tmp_path, confirmed):
    """Review round 1, item 7, for the host's ride as for the walk: a confirmation shows a real day no later than the day the
    check runs, and where it was given."""
    assert dinner(tmp_path, VAN, DINNER, TAXI)[0] == 0                    # the ride confirmed on a past day: the control
    code, said = check(tmp_path, [VAN, DINNER, TAXI], cross={"arranged": [dict(RIDE, confirmed=confirmed)]}, first=NEXT, today=DAY)
    assert code == 2 and said.startswith("travel_check: the cross-reference's arrangement") and "Traceback" not in said, said
    assert f'the confirmation "{confirmed}" is what fails' in said, said   # review round 2: the rule that broke is named


def test_two_blocks_of_the_principals_that_disagree_on_the_street_leave_the_venue_unresolved(tmp_path):
    going = entry("going", "Travel", "17:40", "18:10", own=True, day=NEXT,
                  description=RETURN_LINES.replace("Leave: 20:00 from The Copper Pot, 19 Wharf Rd, Harbor Town", "Leave: 17:40 from home")
                  .replace("Arrive: 20:50 at home", "Arrive: 18:10 at The Copper Pot, 91 Wharf Rd, Harbor Town"))
    hosted = dict(DINNER, description="A table for eight.\nTravel: blocks before and after")
    code, report = check(tmp_path, [going, hosted, TAXI], first=NEXT, today=DAY)
    assert code == 1
    said = " | ".join(found(report, hosted)["lacks"])
    assert "no exact address" in said and "19 Wharf Rd" in said and "91 Wharf Rd" in said, said


# Review round 1, item 1: a number after the venue's name is its street only as `<venue>, <number> <street name>`; a
# cushion, a duration or a distance is none, and the venue's name with no street gives no address.

@pytest.mark.parametrize("leave", [
    "Leave: 20:00 from The Copper Pot; 15 minutes after the dinner",
    "Leave: 20:00 from The Copper Pot, 10 min after the dinner ends",
    "Leave: 20:00 from The Copper Pot, 2 blocks north of the pier",
    "Leave: 20:00 from The Copper Pot, 3 doors down from the pier",       # review round 2, item 4: a count in a unit the
    "Leave: 20:00 from The Copper Pot, 5 stops past the market",          # filter does not list, with no street-type word
])
def test_a_number_after_the_venues_name_that_is_no_street_leaves_the_venue_unresolved(tmp_path, leave):
    assert dinner(tmp_path, VAN, DINNER, TAXI)[0] == 0                    # the block with a street settles it: the control
    taxi = dict(TAXI, description=RETURN_LINES.replace("Leave: 20:00 from The Copper Pot, 19 Wharf Rd, Harbor Town", leave))
    code, report = dinner(tmp_path, VAN, DINNER, taxi)
    assert code == 1, report
    trip = found(report, DINNER)
    assert "address" not in trip and any(item.startswith('no exact address: the location reads "The Copper Pot"') for item in trip["lacks"])


@pytest.mark.parametrize("leave", [
    "Leave: 20:00 from The Copper Pot, 19 Mile Rd, Harbor Town",            # a street named with a unit's word
    "Leave: 20:00 from The Copper Pot, 405 5th Ave, Harbor Town",           # a street named with a number
])
def test_a_street_named_with_a_number_or_a_units_word_still_gives_the_address(tmp_path, leave):
    """Review round 2, item 4: a street is a house number and a street-type word (Rd, Ave, Street and the like) after its
    name; "19 Mile Rd" is one, though a mile is a distance."""
    taxi = dict(TAXI, description=RETURN_LINES.replace("Leave: 20:00 from The Copper Pot, 19 Wharf Rd, Harbor Town", leave))
    code, report = dinner(tmp_path, VAN, DINNER, taxi)
    assert code == 0 and found(report, DINNER)["address"]["reads"] == leave.split(": ", 1)[1], report


def test_a_cushion_after_the_venues_name_registers_no_address_for_an_elapsed_dinner(tmp_path):
    def going(arrive_line):
        return entry("going", "Travel", "17:45", "18:30", own=True, day=NEXT, description=RETURN_LINES.replace(
            "Leave: 20:00 from The Copper Pot, 19 Wharf Rd, Harbor Town", "Leave: 17:45 from home").replace("Arrive: 20:50 at home", arrive_line))
    hosted = dict(DINNER, description="A table for eight.\nTravel: blocks before and after")
    home = dict(TAXI, description=RETURN_LINES.replace("Leave: 20:00 from The Copper Pot, 19 Wharf Rd, Harbor Town", "Leave: 20:00 from The Copper Pot"))
    code, report = check(tmp_path, [going("Arrive: 18:15 at The Copper Pot, 19 Wharf Rd; 15 minutes before the dinner"), hosted, home],
                         first=NEXT, today="2026-12-09")
    assert code == 0 and found(report, hosted)["elapsed"]["planned"][-1]["fact"].startswith("the address: 18:15 at The Copper Pot, 19 Wharf Rd")
    code, report = check(tmp_path, [going("Arrive: 18:15 at The Copper Pot; 15 minutes before the dinner"), hosted, home],
                         first=NEXT, today="2026-12-09")
    past = found(report, hosted)["elapsed"]
    assert not any(fact["fact"].startswith("the address") for fact in past["planned"]), past
    assert any(gap.startswith('no exact address: the location reads "The Copper Pot"') for gap in past["not_established"]), past


# --- 4. an elapsed day, registered as what it was ---------------------------------------------------------------------

def test_an_elapsed_day_is_registered_as_planned_each_fact_with_its_evidence(tmp_path):
    code, report = check(tmp_path, [WALK_IN, REVIEW, WALK_BACK], today=NEXT)    # the day after: that morning is over
    assert code == 0 and report["verdict"] == "OK", report
    past = found(report, REVIEW)
    assert past["lacks"] == []
    assert past["elapsed"] == {
        "through": at(DAY, "10:25"),
        "planned": [{"fact": "there: leave 08:20, arrive 08:45", "evidence": 'the travel block "Travel" from 08:20 to 09:00, its Arrive line'},
                    {"fact": "back: leave 10:00, arrive 10:25", "evidence": 'the travel block "Travel" from 10:00 to 10:25'},
                    {"fact": "the address: Bell House, 58 Orchard Rd, Example City", "evidence": "the event's location"}],
        "not_established": [], "actual": None}


def test_an_elapsed_event_whose_travel_was_never_worked_out_registers_no_arrival_and_names_each_gap(tmp_path):
    bare = dict(REVIEW, location="Bell House", description="")
    code, report = check(tmp_path, [bare], today=NEXT)
    assert code == 0, report
    past = found(report, bare)
    assert past["lacks"] == [] and past["elapsed"]["planned"] == [] and past["elapsed"]["actual"] is None
    gaps = " | ".join(past["elapsed"]["not_established"])
    assert "no exact address" in gaps and "no travel line" in gaps and "no travel block before it" in gaps and "no travel block after it" in gaps
    assert not {"leave", "arrive", "home"} & set(past)                    # nothing invented: no time, no route


def test_an_elapsed_block_whose_arrive_line_contradicts_it_registers_its_leaving_and_no_arrival(tmp_path):
    told = arrive("Arrive: 08:10 at Bell House, 58 Orchard Rd; 50 minutes before the meeting")
    code, report = check(tmp_path, [told, REVIEW, WALK_BACK], today=NEXT)
    assert code == 0, report
    past = found(report, REVIEW)
    assert past["elapsed"]["planned"][0] == {"fact": "there: leave 08:20", "evidence": 'the travel block "Travel" from 08:20 to 09:00'}
    assert any("Arrive line" in gap and "disagree" in gap for gap in past["elapsed"]["not_established"])


def test_a_private_walk_and_a_hosts_ride_are_registered_with_their_evidence(tmp_path):
    code, report = check(tmp_path, [MORNING, LUNCH, AFTERNOON], cross={"local": [WALK]}, first=NEXT, today="2026-12-09")
    assert code == 0, report
    facts = found(report, LUNCH)["elapsed"]["planned"]
    said = (f"the principal's private record, its minutes from {WALK['measured']}, confirmed on {WALK['confirmed']['on']}: "
            f"{WALK['confirmed']['source']}")
    assert facts[:2] == [{"fact": "there: a 4-minute walk from the office, 200 Market St", "evidence": said},
                         {"fact": "back: a 4-minute walk to the office, 200 Market St", "evidence": said}]
    code, report = check(tmp_path, [VAN, DINNER, TAXI], cross={"arranged": [RIDE]}, first=NEXT, today="2026-12-09")
    assert code == 0, report
    facts = found(report, DINNER)["elapsed"]["planned"]
    assert facts == [{"fact": "there: the host's ride, leave 17:45, arrive 18:30",
                      "evidence": f'the host\'s entry "Van to the partners dinner", and the principal\'s confirmation: {RIDE["confirmed"]}'},
                     {"fact": "back: leave 20:00, arrive 20:50", "evidence": 'the travel block "Travel" from 20:00 to 20:50'},
                     {"fact": "the address: 20:00 from The Copper Pot, 19 Wharf Rd, Harbor Town", "evidence": 'the travel block "Travel" at 20:00, its Leave line'}]


def test_a_historic_registration_resolves_no_trip_still_ahead(tmp_path):
    ahead = dict(REVIEW, id="review-2", start=at(NEXT, "09:00"), end=at(NEXT, "10:00"), description="")
    code, report = check(tmp_path, [dict(REVIEW, description=""), ahead], days=2, today=NEXT)
    assert code == 1 and report["verdict"] == "REFUSE" and report["flagged"] == 1
    assert [bool(e.get("elapsed")) for e in report["events"]] == [True, False]
    assert found(report, ahead)["lacks"] and not found(report, dict(REVIEW, description=""))["lacks"]


def test_a_short_night_before_a_commitment_still_ahead_stays_flagged_after_the_trip_home(tmp_path):
    """Review round 1, item 5: home from a supper at 00:30 with a breakfast at 06:30. At 01:00 the trip home is over, and
    the short night was filed as history while the breakfast could still be moved; it stays flagged until that morning."""
    rested = {**CONFIG, "travel_policy": {**CONFIG["travel_policy"], "sleep_hours": 8, "latest_return": "23:30"}}
    lines = ("For: Supper with the review board\nPaid by: personal\nLeave: {leave}\nRoute: Line 1, then the Harbor line\n"
             "Arrive: {arrive}\nBackup: the next train\nFare: $9.00\nTicket: the rail app")
    events = [entry("going", "Travel", "18:00", "18:40", own=True, description=lines.format(leave="18:00 from home", arrive="18:40 at 31 Quay St")),
              entry("supper", "Supper with the review board", "19:00", "23:00", "Quay Room, 31 Quay St, Harbor Town",
                    "Travel: blocks before and after"),
              dict(entry("home", "Travel", "23:00", "23:59", own=True, description=lines.format(leave="23:00 from 31 Quay St",
                                                                                               arrive="00:30 at home")), end=at(NEXT, "00:30")),
              entry("breakfast", "Breakfast with the editors", "06:30", "07:30", "Office, 200 Market St, Example City", day=NEXT)]
    supper = events[1]
    code, report = check(tmp_path, events, "--now", f"{NEXT}T01:00", days=2, today=NEXT, config=rested)
    trip = found(report, supper)
    assert code == 1 and "elapsed" not in trip, report
    assert any('"Breakfast with the editors" starts 06:30 the next morning' in item for item in trip["lacks"]), trip["lacks"]
    code, report = check(tmp_path, events, "--now", f"{NEXT}T07:00", days=2, today=NEXT, config=rested)
    past = found(report, supper)["elapsed"]                                  # that morning has come: history now
    assert code == 0 and any('"Breakfast with the editors" starts 06:30' in gap for gap in past["not_established"]), report


def test_now_decides_within_the_day_and_a_way_back_never_written_waits_for_the_day_to_end(tmp_path):
    code, report = check(tmp_path, [WALK_IN, REVIEW, WALK_BACK], "--now", f"{DAY}T10:30")
    assert code == 0 and found(report, REVIEW)["elapsed"]["through"] == at(DAY, "10:25")
    code, report = check(tmp_path, [WALK_IN, REVIEW, WALK_BACK], "--now", f"{DAY}T10:20")
    assert code == 0 and "elapsed" not in found(report, REVIEW)          # the walk home is under way
    code, report = check(tmp_path, [WALK_IN, REVIEW], "--now", f"{DAY}T18:00")
    assert code == 1 and "elapsed" not in found(report, REVIEW)          # no way back written: not over until the day is
    code, said = check(tmp_path, [WALK_IN, REVIEW, WALK_BACK], "--now", "tonight")
    assert code == 2 and "--now" in said and "Traceback" not in said
    code, said = check(tmp_path, [WALK_IN, REVIEW, WALK_BACK], "--now", f"{NEXT}T10:30")
    assert code == 2 and "--now" in said and "--today" in said             # two clocks that disagree judge nothing


def test_the_text_report_says_what_elapsed_and_what_is_not_established(tmp_path):
    prefs, read = tmp_path / "preferences.json", tmp_path / "events.json"
    prefs.write_text(json.dumps(CONFIG), encoding="utf-8")
    read.write_text(json.dumps({"window": {"from": DAY, "through": DAY}, "events": [dict(REVIEW, location="Bell House", description="")]}),
                    encoding="utf-8")
    done = subprocess.run([sys.executable, str(SCRIPT), "--events", str(read), "--config", str(prefs), "--from", DAY, "--days", "1",
                           "--today", NEXT], capture_output=True, text=True)
    lines = done.stdout.splitlines()
    assert done.returncode == 0, done.stdout + done.stderr
    assert lines[0] == ("travel: 1 in-person event from 2026-12-07 through 2026-12-07; none ahead lacks its travel; 1 elapsed, "
                        "registered as planned (no actual arrival or attendance established), 4 facts not established")
    assert lines[1] == "  ELAPSED Mon 2026-12-07 09:00 Review with the design board"
    assert lines[2].startswith('          - not established: no exact address: the location reads "Bell House"')


def test_the_exit_codes_say_what_an_elapsed_events_gaps_do():
    """Review round 1, item 8: "Exit 0 when every in-person event is whole" was false once an elapsed event's facts not
    established exited 0 as well; the script's help and the reference say what exit 0 means."""
    reference = (SCRIPT.parents[1] / "references" / "in-person-travel.md").read_text(encoding="utf-8")
    for text in (SCRIPT.read_text(encoding="utf-8"), reference):
        words = " ".join(text.split())
        assert "every in-person event is whole" not in words
        assert "Exit 0 when no in-person event lacks travel that can still be worked out" in words
