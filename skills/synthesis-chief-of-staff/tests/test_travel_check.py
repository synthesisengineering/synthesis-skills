"""The travel check: an in-person commitment is not on the calendar until its travel is.

On 2026-11-11 a principal who owns no car found an evening event, 28 miles from home, that had sat on his
calendar for six days with no travel time, no route and no fare. Its location read a town and "address on the
card". It had been carried through three daily plans, a guest's arrival logistics and that morning's day-start,
and no step had asked how he would get there or get home. A rule about realistic travel was in his preferences,
filed under something else, so nothing ran it. These tests pin the check that now runs wherever a commitment
with a place is recorded: an exact address, a travel block on each side with every line a traveler needs, the
arithmetic between them, and the two cases that go to the principal. The fixture is that evening, made up.
Committed before the script.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "travel_check.py"
POLICY = {
    "home": {"label": "Home", "address": "10 River St, Example City", "area": "Riverside, Example City"},
    "places": [{"label": "Office", "address": "200 Market St, Example City", "minutes": 35, "route": "Line 4 to Market St"}],
    "car": False,
    "modes": ["subway", "bus", "commuter rail", "ferry", "bike share", "walk"],
    "local_minutes": 20,
    "arrive_early_minutes": 15,
    "latest_return": "23:30",
    "cost": {"personal": "the cheapest reliable public option, bought ahead", "business": "an expensable car where it saves real time"},
    "block_title": "Travel",
    "online": ["zoom", "teams", "meet", "phone", "call", "online", "virtual"],
}
CONFIG = {"timezone": "America/New_York", "travel_policy": POLICY}
DAY = "2026-11-11"
OUT = ("For: Book launch at the Grand Theatre\nPaid by: personal\nLeave: 17:05 from Home\n"
       "Route: Line 1 to Central Station, the 17:50 Harbor line train\nArrive: 18:30 at 149 Main St, Harbor Town\n"
       "Backup: the 18:20 train, arriving 19:02\nFare: $15.00 train and $3.00 subway\nTicket: the rail app, before boarding")
BACK = ("For: Book launch at the Grand Theatre\nPaid by: personal\nLeave: 22:13 from Harbor Town station\n"
        "Route: the 22:13 Harbor line train to Central Station, Line 1 home\nArrive: 23:20 at Home\n"
        "Backup: the 23:13 train\nFare: $11.00 train and $3.00 subway\nTicket: the rail app, before boarding")


def event(summary, start, end, location="", description="", day=DAY):
    return {"summary": summary, "start": f"{day}T{start}", "end": f"{day}T{end}", "location": location, "description": description}


LAUNCH = event("Book launch at the Grand Theatre", "19:00", "22:00", "Harbor Town (address on the invitation)")
RESOLVED = event("Book launch at the Grand Theatre", "19:00", "22:00", "The Grand Theatre, 149 Main St, Harbor Town",
                 "Travel: blocks before and after")
GOING = event("Travel: to the Grand Theatre", "17:05", "18:30", "", OUT)
RETURNING = event("Travel: home from the Grand Theatre", "22:13", "23:20", "", BACK)


def check(tmp_path, events, *args, config=CONFIG, window=("2026-11-11", "2026-11-18"), today="2026-11-11", calendars=()):
    prefs, read = tmp_path / "preferences.json", tmp_path / "events.json"
    if config is not None:
        prefs.write_text(json.dumps(config), encoding="utf-8")
    saved = {"window": {"from": window[0], "through": window[1]}, "events": list(events)} if window else list(events)
    if calendars:
        saved["calendars"] = [{"id": name, "read": True} for name in calendars]
    read.write_text(json.dumps(saved), encoding="utf-8")
    done = subprocess.run([sys.executable, str(SCRIPT), "--events", str(read), "--config", str(prefs), "--today", today, "--json", *args],
                          capture_output=True, text=True)
    return done.returncode, (json.loads(done.stdout) if done.stdout.strip().startswith("{") else done.stdout + done.stderr)


def test_replay_requires_the_exact_original_calendar_bytes(tmp_path):
    import hashlib
    events = [GOING, RESOLVED, RETURNING]
    code, report = check(tmp_path, events)
    assert code == 0
    original = (tmp_path / "events.json").read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    assert report["events_sha256"] == digest
    assert check(tmp_path, events, "--events-sha256", digest) == (code, report)
    for wrong in (digest[:-1], "", hashlib.sha256(original + b"\n").hexdigest()):
        status, reason = check(tmp_path, events, "--events-sha256", wrong)
        assert status == 2 and "SHA-256" in reason
    status, reason = check(tmp_path, events[:-1], "--events-sha256", digest)
    assert status == 2 and "SHA-256" in reason and RESOLVED["summary"] not in reason
    status, reason = check(tmp_path, events, "--events-sha256", "0" * 64, "--events-sha256", digest)
    assert status == 2 and "SHA-256" in reason


def lacks(report, summary="Book launch at the Grand Theatre") -> list:
    return next(e["lacks"] for e in report["events"] if e["summary"] == summary)


@pytest.mark.parametrize("out_start,back_end,call_at,expected", [
    ("11:45", "14:30", "15:15", "13 minutes short"),
    ("11:45", "14:45", "14:45", "Design call"),
    ("11:45", "15:00", "15:15", None),
    ("11:45", None, "15:15", "no travel block after"),
    ("12:15", "15:00", "15:15", "13 minutes short"),
])
def test_reserved_travel_compared_with_route_and_call_setup(tmp_path, out_start, back_end, call_at, expected):
    title = "Studio appointment"
    trip = event(title, "13:00", "14:00", "Studio, 61 River Road, Example City", "Travel: blocks before and after")
    call = event("Design call", call_at, "16:00", "Zoom", "Setup time required: 10 minutes to join from home.")

    def leg(way, start, end):
        description = (f"For: {title}\nPaid by: business\nLeave: {start}\n"
                       "Route: transit and walking, 43 minutes door to door according to today's timetable.\n"
                       f"Arrive: {end}\nBackup: next service\nFare: three dollars\nTicket: transit card")
        return event("Travel: " + way, start, end, description=description)

    rows = [trip, call, leg("out", out_start, "12:45")]
    if back_end:
        rows.append(leg("home", "14:00", back_end))
    code, report = check(tmp_path, rows, "--now", DAY + "T09:00")
    issues = " ".join(lacks(report, title))
    assert (code, report["verdict"]) == ((1, "REFUSE") if expected else (0, "OK")), report
    if expected:
        assert expected in issues
    if expected == "Design call":
        assert "10 minutes" in issues and "0 minutes" in issues and "13:50" in issues
    if out_start == "12:15":
        assert "12:02" in issues


@pytest.mark.parametrize("change,outcome", [
    ({}, None), ({"minutes": [35, 78]}, "11 minutes short"),
    ({"valid_until": DAY + "T08:59-05:00"}, "refresh"), ({"checked_at": DAY + "T09:01-05:00"}, "refresh"),
    ({"departure": DAY + "T22:00-05:00"}, "refresh"), ({"place": "another venue"}, "refresh"),
    ({"route": "a different service"}, "refresh"), ({"disrupted": True}, "refresh"),
    ({"minutes": [78, 35]}, "ordered range"), ({"source": ""}, "source"),
])
def test_reading_matches_the_trip_check_instant_and_service(tmp_path, change, outcome):
    route = "Harbor line, door to door: 38–43 minutes including the station walks"
    estimate = {"route": route, "mode": "rail", "source": "operator timetable", "minutes": [38, 43],
                "checked_at": DAY + "T08:30-05:00", "valid_until": DAY + "T22:30-05:00",
                "departure": RETURNING["start"] + "-05:00", "place": RESOLVED["location"], **change}
    back = dict(RETURNING, description=BACK.replace("the 22:13 Harbor line train to Central Station, Line 1 home", route),
                route_estimate=estimate)
    code, result = check(tmp_path, [RESOLVED, GOING, back], "--now", DAY + "T09:00")
    assert code == (1 if outcome else 0), result
    if outcome:
        assert any(outcome in s for s in lacks(result))


@pytest.mark.parametrize("route,expected", [
    ("Transit; components: 8 min walk + 15 min waiting and riding + 20 min walk and entry", "13 minutes short"),
    ("Transit, components: 8 min walk + 15 min ride + 20 min walk; 43 minutes door to door", "13 minutes short"),
    ("Transit: 35–48 minutes door to door", "18 minutes short"),
    ("Rail: 1 hour and 15 minutes door to door", "45 minutes short"),
    ("Rail: 15 min on board; total unknown", "door-to-door total"),
])
def test_timed_route_uses_the_full_journey_once(tmp_path, route, expected):
    back = dict(RETURNING, end=DAY + "T22:43",
                description=BACK.replace("the 22:13 Harbor line train to Central Station, Line 1 home", route))
    code, result = check(tmp_path, [RESOLVED, GOING, back])
    assert code == 1 and any(expected in s for s in lacks(result)), result


def test_short_local_walk_keeps_the_next_calls_setup_and_ignores_a_free_copy(tmp_path):
    walk = event("Studio visit", "12:00", "13:00", "61 River Road", "Travel: local, 4 min walk")
    call = event("Design call", "13:04", "13:34", "Zoom", "<p>Setup: 10 minutes</p>")
    code, result = check(tmp_path, [walk, call])
    assert code == 1 and any("Design call" in x and "12:50" in x for x in lacks(result, "Studio visit"))
    for next_event in (dict(call, start=DAY + "T13:14"), dict(call, transparency="transparent")):
        code, result = check(tmp_path, [walk, next_event])
        assert code == 0, result


RETURN_FOOTER = 'Event blocked with <b><a href="https://www.notion.com/product/calendar?source=blockedEvent">Notion Calendar</a></b>.'
RETURN_SOURCE = dict(RETURNING, calendar="home", id="return", iCalUID="ride@travel.example", organizer={"self": True},
                     description=BACK.replace("the 22:13 Harbor line train to Central Station, Line 1 home", "rail, 60 minutes door to door"))
RETURN_COPY = dict(event("Busy", "22:13", "23:20", description=RETURN_FOOTER), calendar="work", id="block",
                   visibility="private", organizer={"self": True})


def check_calendar_return(tmp_path, *following, source=RETURN_SOURCE):
    return check(tmp_path, [RESOLVED, GOING, *following, source], calendars=("home", "work", "team", "other"))


def test_own_return_copies_leave_the_adjacent_call_visible(tmp_path):
    copies = [dict(RETURN_COPY, calendar=cal, id=f"copy-{i}") for i, cal in
              enumerate(("work", "team", "other", "work", "team", "other", "work"))]
    code, report = check_calendar_return(tmp_path, *copies)
    assert code == 0 and not lacks(report), report
    call = event("Design call", "23:20", "23:45", "Zoom")
    code, report = check_calendar_return(tmp_path, *reversed(copies), call)
    issues = lacks(report)
    assert code == 1 and len(issues) == 1 and "Design call" in issues[0] and "no setup time" in issues[0], report
    assert "leave by" not in issues[0]
    code, report = check_calendar_return(tmp_path, *copies, dict(call, description="Setup: 5 minutes"))
    assert code == 1 and len(lacks(report)) == 1 and "0 minutes" in lacks(report)[0] and "22:08" in lacks(report)[0]
    for ready_call in (dict(call, description="Setup: 0 minutes"), dict(call, start=DAY + "T23:25"),
                       dict(call, start=DAY + "T23:25", description="Setup: 5 minutes"), dict(call, transparency="transparent")):
        code, report = check_calendar_return(tmp_path, *copies, ready_call)
        assert code == 0 and not lacks(report), report


@pytest.mark.parametrize("change", [
    {"description": ""}, {"calendar": "home"}, {"calendar": "unread"}, {"id": ""}, {"organizer": {}},
    {"attendees": [{"email": "guest@example.test"}]}, {"attendeesOmitted": True}, {"location": "Zoom"},
    {"conferenceData": {"conferenceId": "room"}}, {"end": DAY + "T23:19"}, {"visibility": "public"},
    {"description": RETURN_FOOTER + " Bring the agenda."},
])
def test_an_unverified_busy_booking_remains_a_conflict(tmp_path, change):
    code, report = check_calendar_return(tmp_path, {**RETURN_COPY, **change})
    assert code == 1 and any('"Busy"' in issue for issue in lacks(report)), report


@pytest.mark.parametrize("uid,expected", [("ride@travel.example", 0), ("", 1), (" ", 1), (["invalid"], 1)])
def test_a_shared_occurrence_uid_can_identify_a_copy_without_a_footer(tmp_path, uid, expected):
    copy = dict(RETURN_COPY, description="", iCalUID=uid)
    code, report = check_calendar_return(tmp_path, copy, source=dict(RETURN_SOURCE, iCalUID=uid))
    assert code == expected and len(lacks(report)) == expected, report


def test_independent_bookings_and_ambiguous_copies_survive(tmp_path):
    own_copy = dict(RETURN_COPY, iCalUID=RETURN_SOURCE["iCalUID"])
    same_time = dict(event("Independent meeting", "22:13", "23:20", "Zoom"), calendar="team", id="meeting")
    early = event("Ongoing call", "21:55", "22:22", "Zoom")
    code, report = check_calendar_return(tmp_path, same_time, own_copy, early)
    issues = lacks(report)
    assert code == 1 and len(issues) == 2, report
    assert all(any(name in issue for issue in issues) for name in ("Independent meeting", "Ongoing call"))
    code, report = check_calendar_return(tmp_path, same_time, RETURN_COPY)
    assert code == 1 and len(lacks(report)) == 2 and any('"Busy"' in i for i in lacks(report)), report
    for extra in (dict(own_copy), dict(RETURN_SOURCE)):
        code, report = check_calendar_return(tmp_path, own_copy, extra)
        assert code == 1 and any('"Busy"' in i for i in lacks(report)), report


def test_that_evening_is_flagged_for_its_address_and_both_blocks(tmp_path):
    code, report = check(tmp_path, [LAUNCH])
    assert code == 1 and report["verdict"] == "REFUSE"
    missing = " | ".join(lacks(report))
    assert "exact address" in missing and "address on the invitation" in missing
    assert "travel line" in missing and "block before" in missing and "block after" in missing
    assert report["in_person"] == 1 and report["flagged"] == 1


def test_it_passes_once_the_address_and_both_blocks_exist(tmp_path):
    code, report = check(tmp_path, [RESOLVED, GOING, RETURNING])
    assert code == 0, report
    assert report["verdict"] == "OK" and lacks(report) == [] and report["in_person"] == 1  # a travel block is not a commitment
    trip = next(e for e in report["events"] if e["summary"].startswith("Book launch"))
    assert trip["leave"] == "17:05" and trip["home"] == "23:20" and trip["paid_by"] == "personal"


@pytest.mark.parametrize("line", ["For", "Paid by", "Leave", "Route", "Arrive", "Backup", "Fare", "Ticket"])
def test_a_block_missing_a_line_a_traveler_needs_is_flagged_by_that_line(tmp_path, line):
    thin = dict(GOING, description="\n".join(row for row in OUT.splitlines() if not row.startswith(line + ":")))
    code, report = check(tmp_path, [RESOLVED, thin, RETURNING])
    if line == "For":  # a block that names no commitment is still found by standing next to it
        assert code == 0, report
    else:
        assert code == 1 and any(f"the block before has no `{line}:` line" in item for item in lacks(report))


@pytest.mark.parametrize("vague", ["TBD", "tbc", "to be confirmed", "?", "ask at the desk"])
def test_a_line_that_says_nothing_is_no_line(tmp_path, vague):
    thin = dict(GOING, description=OUT.replace("Backup: the 18:20 train, arriving 19:02", f"Backup: {vague}"))
    code, report = check(tmp_path, [RESOLVED, thin, RETURNING])
    assert (code == 1) == (vague != "ask at the desk")  # words are taken as given; placeholders are not


def test_an_arrival_after_the_start_or_too_close_to_it_is_flagged(tmp_path):
    late = dict(GOING, start=f"{DAY}T18:00", end=f"{DAY}T19:10")
    code, report = check(tmp_path, [RESOLVED, late, RETURNING])
    assert code == 1 and any("arrives 19:10, after the 19:00 start" in item for item in lacks(report))
    tight = dict(GOING, end=f"{DAY}T18:50")
    code, report = check(tmp_path, [RESOLVED, tight, RETURNING])
    assert code == 1 and any("arrives 18:50, 10 minutes before the start; the policy asks for 15" in item for item in lacks(report))


def test_a_return_that_leaves_before_the_end_is_flagged(tmp_path):
    early = dict(RETURNING, start=f"{DAY}T21:30")
    code, report = check(tmp_path, [RESOLVED, GOING, early])
    assert code == 1 and any("leaves 21:30, before the 22:00 end" in item for item in lacks(report))
    said = dict(early, description=BACK + "\nDecision: leaving at 21:30, before the end, for the earlier train")
    code, report = check(tmp_path, [RESOLVED, GOING, said])
    assert code == 0, report  # leaving early is the principal's to decide, and here it is decided


def test_a_return_after_the_latest_hour_goes_to_the_principal(tmp_path):
    late = dict(RETURNING, end=f"{DAY}T23:48", description=BACK.replace("Arrive: 23:20", "Arrive: 23:48"))
    code, report = check(tmp_path, [RESOLVED, GOING, late])
    assert code == 1 and any("home at 23:48, after 23:30" in item and "decision" in item for item in lacks(report))
    decided = dict(late, description=late["description"] + "\nDecision: \"the 22:13 is fine\"")
    code, report = check(tmp_path, [RESOLVED, GOING, decided])
    assert code == 0, report


def test_a_car_on_a_personal_trip_needs_the_principals_decision(tmp_path):
    car = dict(GOING, description=OUT.replace("Route: Line 1 to Central Station, the 17:50 Harbor line train", "Route: a rideshare door to door"))
    code, report = check(tmp_path, [RESOLVED, car, RETURNING])
    assert code == 1 and any("a car on a personal trip" in item for item in lacks(report))
    business = dict(car, description=car["description"].replace("Paid by: personal", "Paid by: business"))
    code, report = check(tmp_path, [RESOLVED, business, dict(RETURNING, description=BACK.replace("personal", "business"))])
    assert code == 0, report


def test_a_place_within_the_local_walk_needs_a_line_and_no_blocks(tmp_path):
    near = event("Dinner with Sam", "19:00", "21:00", "Corner Bistro, 22 River St, Example City", "Travel: local, 6 min walk")
    code, report = check(tmp_path, [near])
    assert code == 0 and lacks(report, "Dinner with Sam") == []
    far = dict(near, description="Travel: local, 35 min walk")
    code, report = check(tmp_path, [far])
    assert code == 1 and any("35 minutes is over the 20 the policy calls local" in item for item in lacks(report, "Dinner with Sam"))
    silent = dict(near, description="")
    code, report = check(tmp_path, [silent])
    assert code == 1 and any("travel line" in item for item in lacks(report, "Dinner with Sam"))


def test_home_a_named_place_and_an_online_meeting_need_nothing(tmp_path):
    events = [event("Movers", "09:00", "10:00", "Home"),
              event("Plumber", "10:00", "11:00", "10 River St, Example City"),
              event("Staff meeting", "13:00", "14:00", "Office"),
              event("Board call", "15:00", "16:00", "https://meet.example.com/abc"),
              event("Catch-up", "16:00", "16:30", "Zoom"),
              event("Focus", "11:00", "13:00", "")]
    code, report = check(tmp_path, events)
    assert code == 0 and report["in_person"] == 0 and report["flagged"] == 0, report


def test_only_the_days_asked_for_are_judged_and_the_read_must_cover_them(tmp_path):
    later = dict(LAUNCH, start="2026-11-25T19:00", end="2026-11-25T22:00")
    code, report = check(tmp_path, [later], "--days", "7")
    assert code == 0 and report["in_person"] == 0  # two weeks out is not in a 7-day look
    code, said = check(tmp_path, [LAUNCH], "--days", "14")
    assert code == 2 and "does not cover" in said  # a read to 11-18 cannot answer for 14 days
    code, said = check(tmp_path, [LAUNCH], window=None)
    assert code == 2 and "which days it covers" in said


def test_no_policy_is_not_a_pass(tmp_path):
    code, said = check(tmp_path, [LAUNCH], config={"timezone": "America/New_York"})
    assert code == 2 and "travel_policy" in said
    code, said = check(tmp_path, [LAUNCH], config=None)
    assert code == 2 and "preferences" in said


def test_the_text_report_names_each_event_and_what_it_lacks(tmp_path):
    prefs, read = tmp_path / "preferences.json", tmp_path / "events.json"
    prefs.write_text(json.dumps(CONFIG), encoding="utf-8")
    read.write_text(json.dumps({"window": {"from": "2026-11-11", "through": "2026-11-18"}, "events": [LAUNCH]}), encoding="utf-8")
    done = subprocess.run([sys.executable, str(SCRIPT), "--events", str(read), "--config", str(prefs), "--today", "2026-11-11"],
                          capture_output=True, text=True)
    lines = done.stdout.splitlines()
    assert done.returncode == 1
    assert lines[0] == "travel: 1 in-person event from 2026-11-11 through 2026-11-17; 1 lacks its travel"
    assert lines[1].startswith("  REFUSE  Wed 2026-11-11 19:00 Book launch at the Grand Theatre")
    assert any(line.startswith("          - no exact address") for line in lines)


def test_an_all_day_event_with_a_place_is_asked_for_its_line(tmp_path):
    fair = {"summary": "Trade fair", "start": {"date": "2026-11-13"}, "end": {"date": "2026-11-14"}, "location": "Hall 3, 1 Expo Way, Harbor Town"}
    code, report = check(tmp_path, [fair])
    assert code == 1 and any("travel line" in item for item in lacks(report, "Trade fair"))
    code, report = check(tmp_path, [dict(fair, description="Travel: blocks before and after")])
    assert code == 1 and any("holds no clock times" in item for item in lacks(report, "Trade fair"))


def test_an_entry_with_no_start_is_passed_over_and_the_rest_are_judged(tmp_path):
    code, report = check(tmp_path, [{"summary": "A note with no time"}, LAUNCH])          # no time and no place: no event
    assert code == 1 and report["in_person"] == 1 and report["events"][0]["summary"].startswith("Book launch")


# --- found on a real week's calendar read (2026-11-11), each as a test that failed first ----------------

def test_a_block_that_names_no_commitment_belongs_to_the_one_nearest_to_it(tmp_path):
    """A morning session and an evening event on one day: the evening's blocks, which name no commitment, were
    taken for the morning's too, so the morning looked half provided for."""
    morning = event("Training session", "08:15", "09:15", "Riverside Gym, 40 Dock St, Harbor Town", "Travel: blocks before and after")
    unnamed = lambda block, text: dict(block, description="\n".join(row for row in text.splitlines() if not row.startswith("For:")))  # noqa: E731
    code, report = check(tmp_path, [morning, RESOLVED, unnamed(GOING, OUT), unnamed(RETURNING, BACK)])
    assert code == 1
    assert lacks(report) == []  # the evening is whole
    missing = " | ".join(lacks(report, "Training session"))
    assert "no travel block before it" in missing and "no travel block after it" in missing and "has no" not in missing


def test_one_office_visit_carries_renamed_meetings_to_the_verified_return(tmp_path):
    site = "Studio West, Harbor Tower, 86 Canal Road, floor 5"
    first = event("Morning discussion", "08:00", "10:00", site, "Travel: blocks before and after the office visit")
    second = event("Afternoon plans", "10:00", "11:45", site.replace("floor 5", "room 10"),
                   "Travel: local, 10 min walk to the lobby")
    other = event("At the library", "10:30", "11:00", "Library, 92 Canal Road", "Travel: blocks before and after")
    def own(row, key):
        return dict(row, id=key, calendar="work", organizer={"self": True})
    outbound = own(event("Travel: reception", "06:40", "08:00", "86 Canal Road, Example City",
                         "For: 8:00 AM office start\nLeave: 6:40 AM from home\nArrive: 7:40 AM at the building"), "walk-out")
    back = own(event("Travel", "13:10", "14:20", "Harbor Tower to home",
                     "Walk home after lunch. Includes time to leave the office."), "walk-back")
    indoor = own(event("Travel", "11:50", "12:00", "Office to cafe"), "indoor")
    clock = ("--from", DAY, "--days", "1", "--now", DAY + "T16:00:00-05:00")
    def travel(rows):
        _, report = check(tmp_path, rows, *clock)
        return {entry["summary"]: entry for entry in report["events"]}
    by_title = travel([outbound, first, second, indoor, back, other])
    for meeting in (first, second):
        record = by_title[meeting["summary"]]
        assert record["visit_blocks"] == {"there": {"calendar": "work", "id": "walk-out"},
                                           "back": {"calendar": "work", "id": "walk-back"}}
        assert record["elapsed"]["through"] == DAY + "T14:20:00-05:00"
        assert record["elapsed"]["actual"] is None
        assert record["elapsed"]["not_established"]  # the blocks omit details a traveler would need
    assert "visit_blocks" not in by_title[other["summary"]]
    assert by_title[other["summary"]]["lacks"]
    moved = travel([outbound, first, dict(second, location=other["location"]), back])[second["summary"]]
    assert "visit_blocks" not in moved
    missing = travel([outbound, first, second, indoor])[first["summary"]]
    assert "elapsed" not in missing and any("no travel block after" in gap for gap in missing["lacks"])
    foreign = travel([outbound, first, dict(back, organizer={"self": False})])[first["summary"]]
    assert "elapsed" not in foreign and foreign["lacks"]
    ambiguous = travel([outbound, first, back, dict(back, id="also-back")])[first["summary"]]
    assert "elapsed" not in ambiguous and ambiguous["lacks"]


def test_a_description_written_as_html_is_read_line_by_line(tmp_path):
    """Calendar connectors often return a description as HTML, where a line break is a tag."""
    html = lambda text: "<p>" + "<br>".join(f"<b>{row.split(':', 1)[0]}:</b>{row.split(':', 1)[1]}" for row in text.splitlines()) + "</p>"  # noqa: E731
    going = dict(GOING, description=html(OUT).replace("$15.00 train and", "$15.00 train &amp; "))
    returning = dict(RETURNING, description=BACK.replace("\n", "<br/>\n"))
    resolved = dict(RESOLVED, description="<div>Doors at 18:45.</div><div>Travel: blocks before and after</div>")
    code, report = check(tmp_path, [resolved, going, returning])
    assert code == 0, report
    trip = next(e for e in report["events"] if e["summary"].startswith("Book launch"))
    assert trip["paid_by"] == "personal" and trip["leave"] == "17:05"


# --- after a second model's review of the check (2026-11-11), each as a test that failed first ------------

DINNER = event("Dinner at Rosa's", "19:00", "20:00", "Rosa's, 12 Quay St, Harbor Town", "Travel: blocks before and after")
SHOW = event("Late show", "20:30", "22:00", "The Grand Theatre, 149 Main St, Harbor Town", "Travel: blocks before and after")
LAUNCH_NAME = "Book launch at the Grand Theatre"


def named(block, *titles):
    """The block with its `For:` line replaced by one for each title given; none given, a block that names nothing."""
    rows = [row for row in block["description"].splitlines() if not row.startswith("For:")]
    return dict(block, description="\n".join([f"For: {title}" for title in titles] + rows))


def test_one_pair_of_blocks_does_not_cover_two_places(tmp_path):
    """Out before the first and home after the second leaves the way between them unwritten."""
    code, report = check(tmp_path, [DINNER, SHOW, named(GOING), named(RETURNING)])
    assert code == 1 and report["flagged"] == 2, report
    assert any("no travel block after it" in item for item in lacks(report, "Dinner at Rosa's"))
    assert any("no travel block before it" in item for item in lacks(report, "Late show"))


def test_a_block_between_two_places_names_both_and_serves_both(tmp_path):
    between = named(event("Travel: Rosa's to the Grand Theatre", "20:02", "20:14", "", OUT), "Dinner at Rosa's", "Late show")
    code, report = check(tmp_path, [DINNER, SHOW, named(GOING, "Dinner at Rosa's"), between, named(RETURNING, "Late show")])
    assert code == 0, report
    alone = named(between, "Late show")  # named for one of them, it is that one's only
    code, report = check(tmp_path, [DINNER, SHOW, named(GOING, "Dinner at Rosa's"), alone, named(RETURNING, "Late show")])
    assert code == 1 and lacks(report, "Late show") == []
    assert any("no travel block after it" in item for item in lacks(report, "Dinner at Rosa's"))


def test_a_block_named_for_another_event_is_not_this_ones(tmp_path):
    launch = dict(RESOLVED, summary="Book launch")
    code, report = check(tmp_path, [launch, named(GOING, "Book launch planning lunch"), named(RETURNING, "Book launch planning lunch")])
    assert code == 1, report
    missing = " | ".join(lacks(report, "Book launch"))
    assert "no travel block before it" in missing and "no travel block after it" in missing
    assert "Book launch planning lunch" in missing  # and it says whose the block beside it is


def test_a_block_may_name_its_event_by_the_opening_words_of_its_title(tmp_path):
    code, report = check(tmp_path, [RESOLVED, named(GOING, "book launch"), named(RETURNING, "Book  launch at the Grand")])
    assert code == 0, report


def test_events_with_one_title_each_take_the_blocks_nearest_them(tmp_path):
    again = dict(RESOLVED, start="2026-11-13T19:00", end="2026-11-13T22:00")
    code, report = check(tmp_path, [RESOLVED, GOING, RETURNING, again])
    assert code == 1 and report["flagged"] == 1, report
    later = next(e for e in report["events"] if e["start"].startswith("2026-11-13"))
    assert any("no travel block before it" in item for item in later["lacks"])


@pytest.mark.parametrize("location", ["Studio 54", "Pier 39", "Room 4, Floor 12", "Harbor Town, 7 pm", "Main entrance, 18:30"])
def test_a_number_in_a_venues_name_or_a_time_is_not_an_address(tmp_path, location):
    code, report = check(tmp_path, [dict(RESOLVED, location=location), GOING, RETURNING])
    assert code == 1 and any("no exact address" in item for item in lacks(report)), report


@pytest.mark.parametrize("location", ["149 Main St", "Hauptstraße 5, 10115 Berlin", "Kungsgatan 44, 111 35 Stockholm", "Calle Mayor, 5, Madrid",
                                      "12, MG Road, Bengaluru 560001", "405 5th Ave, New York", "東京都千代田区丸の内1丁目9-1",
                                      "The Grand Theatre\n149 Main St\nHarbor Town", "Doors at 149 Main St"])
def test_an_address_is_read_as_one_however_its_country_writes_it(tmp_path, location):
    code, report = check(tmp_path, [dict(RESOLVED, location=location), GOING, RETURNING])
    assert code == 0, report


def test_an_online_word_in_a_venues_name_does_not_hide_its_address(tmp_path):
    code, report = check(tmp_path, [event("Town meeting", "19:00", "21:00", "Zoom Hall, 149 Main St, Harbor Town")])
    assert code == 1 and report["in_person"] == 1, report
    code, report = check(tmp_path, [event("Stand-up", "09:00", "09:15", "Zoom, passcode 12345")])
    assert code == 0 and report["in_person"] == 0, report


def test_an_event_under_way_when_the_days_begin_is_judged_for_its_way_back(tmp_path):
    workshop = {"summary": "Overnight workshop", "start": "2026-11-10T23:00", "end": "2026-11-11T20:00",
                "location": "The Grand Theatre, 149 Main St, Harbor Town", "description": "Travel: blocks before and after"}
    code, report = check(tmp_path, [workshop])  # the read starts on the 11th
    assert code == 1 and report["in_person"] == 1, report
    missing = " | ".join(lacks(report, "Overnight workshop"))
    assert "no travel block after it" in missing and "block before" not in missing  # the way there is behind it, outside this read
    code, report = check(tmp_path, [workshop], window=("2026-11-10", "2026-11-18"))
    assert "no travel block before it" in " | ".join(lacks(report, "Overnight workshop"))  # a read that holds its start shows both


def test_an_all_day_event_that_began_earlier_counts_on_the_days_it_covers(tmp_path):
    offsite = {"summary": "Offsite", "start": {"date": "2026-11-09"}, "end": {"date": "2026-11-13"}, "location": "The Lodge, 3 Lake Rd, Harbor Town"}
    code, report = check(tmp_path, [offsite])
    assert code == 1 and report["in_person"] == 1, report
    over = dict(offsite, end={"date": "2026-11-11"})  # an all-day end names the day after its last
    assert check(tmp_path, [over])[1]["in_person"] == 0


def test_a_read_it_cannot_make_sense_of_is_not_a_verdict(tmp_path):
    """Exit 1 means an event lacks its travel; a read whose shape breaks the check must not look like that."""
    odd = {"summary": None, "start": "2026-11-11T19:00", "end": "2026-11-11T18:00", "location": {"street": "149 Main St"}, "description": 7}
    code, said = check(tmp_path, [odd, "a stray string", {"summary": "Travel: x", "start": "2026-11-11T17:00", "end": "2026-11-11T18:00",
                                                           "description": ["For: nothing"]}])
    assert code in (1, 2) and "Traceback" not in str(said), said
    code, said = check(tmp_path, [dict(RESOLVED, start={"dateTime": 5})])
    assert code == 2 and "Traceback" not in str(said), said


def test_a_named_place_is_known_by_its_label_with_a_room_or_a_note_after_it(tmp_path):
    """His real week: "the gym (main floor), <his building>" was read as somewhere away."""
    events = [event("Stand-up", "09:00", "09:30", "Office, 4th floor"), event("Review", "10:00", "11:00", "Office (east wing)"),
              event("Movers", "12:00", "13:00", "Home - ring twice")]
    code, report = check(tmp_path, events)
    assert code == 0 and report["in_person"] == 0, report
    for elsewhere in ("Home Depot, 40 W 23rd St, Example City", "Officers' Club, 9 Fort Rd, Example City"):
        code, report = check(tmp_path, [event("Errand", "09:00", "10:00", elsewhere)])
        assert code == 1 and report["in_person"] == 1, report


# --- sleep is a cost (2026-11-11) --------------------------------------------------------------------------
# The principal, shown the plan for that evening: the trip was a burden he had not seen when he said yes, and a
# short night before an early morning is a cost of its own. The policy can say how many hours he keeps between
# getting home and the next morning's first commitment; a shorter night is his to decide, like a late return.

def test_a_short_night_before_an_early_commitment_goes_to_the_principal(tmp_path):
    rested = {**CONFIG, "travel_policy": {**POLICY, "sleep_hours": 8}}
    early = event("Training session", "07:00", "08:00", "Office", day="2026-11-12")  # home 23:20, so 7 h 40 min
    code, report = check(tmp_path, [RESOLVED, GOING, RETURNING, early], config=rested)
    assert code == 1, report
    night = next(item for item in lacks(report) if "home at 23:20" in item)
    assert '"Training session" starts 07:00 the next morning' in night and "7 h 40 min" in night and "8 hours" in night and "decision" in night
    decided = dict(RETURNING, description=BACK + '\nDecision: "worth it, and I will start late on Friday"')
    assert check(tmp_path, [RESOLVED, GOING, decided, early], config=rested)[0] == 0
    later = dict(early, start="2026-11-12T08:00", end="2026-11-12T09:00")
    assert check(tmp_path, [RESOLVED, GOING, RETURNING, later], config=rested)[0] == 0       # 8 h 40 min is enough
    assert check(tmp_path, [RESOLVED, GOING, RETURNING, early])[0] == 0                       # no sleep_hours, no rule
    same_day = event("Call", "23:40", "23:55", "", day=DAY)                                   # later the same night is not the morning
    assert check(tmp_path, [RESOLVED, GOING, RETURNING, same_day], config=rested)[0] == 0


def test_the_policys_morning_counts_when_the_calendar_holds_no_entry(tmp_path):
    """A principal's mornings began at a fixed hour with nothing on the calendar, so the night after a late return
    looked whole (2026-11-11). `morning_starts` is that hour."""
    rested = {**CONFIG, "travel_policy": {**POLICY, "sleep_hours": 8, "morning_starts": "06:30"}}
    code, report = check(tmp_path, [RESOLVED, GOING, RETURNING], config=rested)             # home 23:20, so 7 h 10 min
    assert code == 1, report
    night = next(item for item in lacks(report) if "home at 23:20" in item)
    assert "the morning starts 06:30" in night and "7 h 10 min" in night and "8 hours" in night and "decision" in night
    decided = dict(RETURNING, description=BACK + '\nDecision: "worth it, and the morning starts late"')
    assert check(tmp_path, [RESOLVED, GOING, decided], config=rested)[0] == 0
    later = {**CONFIG, "travel_policy": {**POLICY, "sleep_hours": 8, "morning_starts": "07:30"}}
    assert check(tmp_path, [RESOLVED, GOING, RETURNING], config=later)[0] == 0               # 8 h 10 min is enough
    unreadable = {**CONFIG, "travel_policy": {**POLICY, "sleep_hours": 8, "morning_starts": "6am"}}
    code, said = check(tmp_path, [RESOLVED, GOING, RETURNING], config=unreadable)
    assert code == 2 and "morning_starts" in str(said)                                       # no time of day: nothing is judged


# --- the second review round (2026-11-11), each as a test that failed first --------------------------------

def test_a_street_number_that_only_contains_the_home_number_is_another_address(tmp_path):
    code, report = check(tmp_path, [event("Dinner", "19:00", "21:00", "110 River St, Example City")])
    assert code == 1 and report["in_person"] == 1, report
    code, report = check(tmp_path, [event("Plumber", "19:00", "21:00", "10 River St, Example City")])
    assert code == 0 and report["in_person"] == 0, report


@pytest.mark.parametrize("line", ["Travel: locally unavailable", "Travel: 80 min train; local transfer, 5 min walk",
                                  "Travel: by car", "Travel: nonexistent", "Travel: local"])
def test_a_travel_line_that_is_not_one_of_its_three_forms_excuses_nothing(tmp_path, line):
    code, report = check(tmp_path, [dict(RESOLVED, description=line)])
    missing = " | ".join(lacks(report))
    assert code == 1 and "travel line" in missing, report
    if line != "Travel: local":
        assert "no travel block before it" in missing and "no travel block after it" in missing


@pytest.mark.parametrize("events", ["unreadable events", ["a broken event"], {"an": "object"}, [None], [RESOLVED, 7]])
def test_events_that_are_not_a_list_of_entries_cannot_be_judged(tmp_path, events):
    prefs, read = tmp_path / "preferences.json", tmp_path / "events.json"
    prefs.write_text(json.dumps(CONFIG), encoding="utf-8")
    read.write_text(json.dumps({"window": {"from": "2026-11-11", "through": "2026-11-18"}, "events": events}), encoding="utf-8")
    done = subprocess.run([sys.executable, str(SCRIPT), "--events", str(read), "--config", str(prefs), "--today", DAY, "--json"],
                          capture_output=True, text=True)
    assert done.returncode == 2 and "Traceback" not in done.stderr, done.stdout + done.stderr


@pytest.mark.parametrize("location", ["Room 4, Harbor Town", "The Grand Theatre, Room 4", "Harbor Town, Suite 12", "Floor 3, The Annex"])
def test_a_room_and_a_town_are_not_an_address(tmp_path, location):
    code, report = check(tmp_path, [dict(RESOLVED, location=location), GOING, RETURNING])
    assert code == 1 and any("no exact address" in item for item in lacks(report)), report


def test_a_for_line_in_quotes_names_its_event_and_one_event_on_two_calendars_is_one_event(tmp_path):
    quoted = [named(GOING, '"Book launch at the Grand Theatre"'), named(RETURNING, "\u201cBook launch at the Grand Theatre\u201d.")]
    code, report = check(tmp_path, [RESOLVED, dict(RESOLVED), *quoted])  # the same event read from two calendars
    assert code == 0 and report["in_person"] == 1, report


def test_the_next_mornings_first_commitment_may_be_a_trip(tmp_path):
    rested = {**CONFIG, "travel_policy": {**POLICY, "sleep_hours": 8}}
    dawn = event("Travel: to the airport", "05:30", "06:30", "", OUT, day="2026-11-12")
    code, report = check(tmp_path, [RESOLVED, GOING, RETURNING, dawn], config=rested)
    assert code == 1 and any("Travel: to the airport" in item and "05:30" in item for item in lacks(report)), report


def test_punctuation_does_not_make_another_event_or_another_address(tmp_path):
    marked = [named(GOING, "Book launch at the Grand Theatre."), named(RETURNING, "Book launch at the Grand Theatre:")]
    code, report = check(tmp_path, [RESOLVED, *marked])
    assert code == 0, report
    code, report = check(tmp_path, [event("Plumber", "09:00", "10:00", "10 River St., Example City")])  # the home, with a full stop
    assert code == 0 and report["in_person"] == 0, report


def test_each_event_of_the_result_says_when_it_ends(tmp_path):
    """The record gate holds each event against the days the result claims, so the result gives the end as well."""
    code, report = check(tmp_path, [RESOLVED, GOING, RETURNING])
    assert all(e["end"] >= e["start"] for e in report["events"]) and report["events"][0]["end"].startswith("2026-11-")


# --- a block that is there, in another form (2026-11-11) ---------------------------------------------------------
# A Sunday session away had its travel on the calendar as "Pre-workout — pack & travel to Weehawken" and "Return
# from Weehawken". The check said the event had no blocks, since neither title starts with the block's title, and a
# seat reading that would look for a trip nobody had planned. A block in another form is still not the labeled
# form (no route, no fare, no backup can be read from it), so the event stays flagged; the line now says the block
# is there and what it needs.

def test_a_block_in_another_form_is_named_not_reported_as_missing(tmp_path):
    session = event("Training session", "06:45", "08:30", "The Boathouse, 77 Shore Rd, Harbor Town", "Travel: blocks before and after", day="2026-11-15")
    old = [event("Pre-workout — pack & travel to Harbor Town #reserved", "06:00", "06:45", day="2026-11-15"),
           event("Return from Harbor Town (walk, ferry, bike) #reserved", "08:30", "10:00", day="2026-11-15")]
    code, report = check(tmp_path, [session, *old])
    missing = lacks(report, "Training session")
    assert code == 1 and len(missing) == 2, missing
    assert "Pre-workout" in missing[0] and "06:00" in missing[0] and "labeled form" in missing[0] and "before" in missing[0], missing[0]
    assert "Return from Harbor Town" in missing[1] and "08:30" in missing[1] and "labeled form" in missing[1], missing[1]
    assert all('starts with "Travel"' in item for item in missing), missing
    far = [event("Return the rental van", "13:00", "14:00", day="2026-11-15"), event("Commute planning with the team", "06:00", "06:40", "", "", day="2026-11-14")]
    code, report = check(tmp_path, [session, *far])
    missing = lacks(report, "Training session")
    assert all("labeled form" not in item for item in missing) and "no travel block before it" in missing[0], missing   # not beside it: no block at all


def test_an_event_at_a_place_with_no_start_stops_the_check(tmp_path):
    """The eighth review: an in-person event whose start was absent or empty was left out, and the check said OK."""
    for start in (None, "", {}):
        entry = {"summary": "Dinner at Rosa's", "location": "Rosa's, 12 Smith St, Harbor Town", "start": start, "end": f"{DAY}T21:00"}
        code, report = check(tmp_path, [entry])
        assert code == 2 and "Dinner at Rosa's" in report and "start" in report, (start, report)
    online = {"summary": "Weekly call", "location": "Zoom", "start": None, "end": None}
    code, report = check(tmp_path, [online])                                                # nothing to travel to: not this check's to judge
    assert code == 0


def test_an_event_whose_title_only_begins_with_the_block_word_is_an_event(tmp_path):
    """The ninth review: "Travel planning workshop", three hours at a place with no address, was read as a travel
    block and passed over. A block's title is the word alone, or the word and then a colon, a dash or a direction."""
    workshop = event("Travel planning workshop", "19:00", "22:00", "Harbor Town (address on the invitation)")
    code, report = check(tmp_path, [workshop])
    assert code == 1 and report["in_person"] == 1
    missing = " | ".join(lacks(report, "Travel planning workshop"))
    assert "exact address" in missing and "travel line" in missing
    code, report = check(tmp_path, [RESOLVED, GOING, RETURNING])                              # real blocks are still blocks
    assert code == 0 and report["in_person"] == 1, report
    plain = [RESOLVED, event("Travel to the Grand Theatre", "17:05", "18:30", "Central Station, 1 Station Sq", OUT),
             event("Travel home", "22:13", "23:20", "", BACK)]
    code, report = check(tmp_path, plain)
    assert code == 0 and report["in_person"] == 1, report
    labeled = [RESOLVED, event("Travel planning for the evening", "17:05", "18:30", "", OUT), RETURNING]
    code, report = check(tmp_path, labeled)                                                   # one that carries a block's lines is a block
    assert code == 0 and report["in_person"] == 1, report


# --- the tenth review (2026-11-12), each as a test that failed first ------------------------------------------

def test_a_commitment_begun_before_the_return_ends_leaves_no_night(tmp_path):
    """The tenth review: the return ended at 07:30 the next day, a commitment had begun at 07:00, and the check
    said OK: an entry that began before the principal was home was not looked at."""
    rested = {**CONFIG, "travel_policy": {**{k: v for k, v in POLICY.items() if k != "latest_return"}, "sleep_hours": 8}}
    slow = dict(RETURNING, end="2026-11-12T07:30", description=BACK.replace("Arrive: 23:20", "Arrive: 07:30"))
    early = event("Training session", "07:00", "08:00", "Office", day="2026-11-12")
    code, report = check(tmp_path, [RESOLVED, GOING, slow, early], config=rested)
    assert code == 1, report
    night = next(item for item in lacks(report) if "home at 07:30" in item)
    assert '"Training session" began at 07:00 before the return' in night and "no night" in night and "decision" in night, night
    decided = dict(slow, description=slow["description"] + '\nDecision: "the first train home, and the session is on the way"')
    assert check(tmp_path, [RESOLVED, GOING, decided, early], config=rested)[0] == 0
    assert check(tmp_path, [RESOLVED, GOING, slow], config=rested)[0] == 0                    # its own way home is no commitment
    second = event("Separate call", "07:10", "07:40", "Zoom", day="2026-11-12")
    code, report = check(tmp_path, [RESOLVED, GOING, decided, early, second], config=rested)
    assert code == 1 and any("Separate call" in issue for issue in lacks(report)), report
    code, report = check(tmp_path, [RESOLVED, GOING, decided, dict(early, description="Setup: 5 minutes")], config=rested)
    assert code == 1 and any("5 minutes of setup" in issue for issue in lacks(report)), report


def test_a_mornings_outing_is_not_a_night_out(tmp_path):
    """Found by this project's own probe after the tenth review: with no hour given for the morning, a breakfast
    across town, home at 09:00 and a call at 09:30 read as a night of half an hour."""
    rested = {**CONFIG, "travel_policy": {**POLICY, "sleep_hours": 8}}
    day = "2026-11-12"
    said = lambda text, leave, arrive: (text.replace("Book launch at the Grand Theatre", "Breakfast with the board")  # noqa: E731
                                        .replace(text.split("Leave: ")[1][:5], leave).replace(text.split("Arrive: ")[1][:5], arrive))
    outing = [event("Breakfast with the board", "07:30", "08:30", "Cafe Aroma, 5 Dock St, Harbor Town", "Travel: blocks before and after", day),
              event("Travel: to breakfast", "06:40", "07:10", "", said(OUT, "06:40", "07:10"), day),
              event("Travel: back from breakfast", "08:30", "09:00", "", said(BACK, "08:30", "09:00"), day),
              event("Standup", "09:30", "10:00", "Zoom", day=day)]
    code, report = check(tmp_path, outing, config=rested)
    assert code == 0, report


def test_an_entry_titled_like_a_block_with_no_clock_times_is_still_an_event(tmp_path):
    """The tenth review: "Travel planning workshop" with no start, or all day, was passed over as a block: the
    older test of a title's first word had been kept for entries without clock times."""
    place = "Harbor Town (address on the invitation)"
    code, report = check(tmp_path, [{"summary": "Travel planning workshop", "start": None, "end": None, "location": place}])
    assert code == 2 and "Travel planning workshop" in report and "start" in report, report
    all_day = {"summary": "Travel planning workshop", "start": {"date": "2026-11-13"}, "end": {"date": "2026-11-14"}, "location": place}
    code, report = check(tmp_path, [all_day])
    assert code == 1 and report["in_person"] == 1, report
    missing = " | ".join(lacks(report, "Travel planning workshop"))
    assert "exact address" in missing and "travel line" in missing
    marker = {"summary": "Travel: to Lisbon", "start": {"date": "2026-11-13"}, "end": {"date": "2026-11-14"}, "location": "Lisbon"}
    code, report = check(tmp_path, [marker])                                                  # a block with no clock times is still a block
    assert code == 0 and report["in_person"] == 0, report


def test_a_night_before_an_all_day_commitment_cannot_be_judged_and_says_so(tmp_path):
    """The eleventh review: home at 23:20 with eight hours kept, and the next morning's commitment an all-day
    workshop at a place: it holds no start, so it was left out, and the evening passed as if the night were whole."""
    rested = {**CONFIG, "travel_policy": {**POLICY, "sleep_hours": 8}}
    workshop = {"summary": "Workshop", "start": {"date": "2026-11-12"}, "end": {"date": "2026-11-13"},
                "location": "12 Mill Lane, Harbor Town", "description": "Travel: none, a ride with a colleague"}
    code, report = check(tmp_path, [RESOLVED, GOING, RETURNING, workshop], config=rested)
    assert code == 1, report
    night = next(item for item in lacks(report) if "home at 23:20" in item)
    assert '"Workshop"' in night and "all day" in night and "cannot be judged" in night and "decision" in night, night
    decided = dict(RETURNING, description=BACK + '\nDecision: "the workshop starts at ten; the night is fine"')
    assert check(tmp_path, [RESOLVED, GOING, decided, workshop], config=rested)[0] == 0
    later = dict(workshop, start={"date": "2026-11-13"}, end={"date": "2026-11-14"})        # the day after next is not that morning
    assert check(tmp_path, [RESOLVED, GOING, RETURNING, later], config=rested)[0] == 0
    timed = event("Workshop", "10:00", "17:00", "12 Mill Lane, Harbor Town", "Travel: none, a ride with a colleague", day="2026-11-12")
    assert check(tmp_path, [RESOLVED, GOING, RETURNING, timed], config=rested)[0] == 0      # with a start, it is judged by it: 10 h 40 min


def test_an_all_day_commitment_at_the_principals_own_office_leaves_the_night_unjudged_too(tmp_path):
    """The twelfth review: the all-day workshop the next morning was at the office the policy names, which is no
    place to travel to, so it never reached the night check and the evening passed."""
    rested = {**CONFIG, "travel_policy": {**POLICY, "sleep_hours": 8}}
    workshop = {"summary": "Workshop", "start": {"date": "2026-11-12"}, "end": {"date": "2026-11-13"}, "location": "200 Market St, Example City"}
    code, report = check(tmp_path, [RESOLVED, GOING, RETURNING, workshop], config=rested)
    assert code == 1, report
    night = next(item for item in lacks(report) if "home at 23:20" in item)
    assert '"Workshop"' in night and "all day" in night and "cannot be judged" in night, night
    assert [e["summary"] for e in report["events"]] == ["Book launch at the Grand Theatre"]      # and it is still no trip of its own
    hours = {**CONFIG, "travel_policy": {**POLICY, "sleep_hours": 8, "morning_starts": "09:00"}}
    assert check(tmp_path, [RESOLVED, GOING, RETURNING, workshop], config=hours)[0] == 1        # an hour for the morning does not give the workshop one
    note = {"summary": "A colleague's birthday", "start": {"date": "2026-11-12"}, "end": {"date": "2026-11-13"}}
    assert check(tmp_path, [RESOLVED, GOING, RETURNING, note], config=rested)[0] == 0          # an entry at no place is a note on the day
