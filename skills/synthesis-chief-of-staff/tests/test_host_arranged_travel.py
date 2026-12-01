"""Transport an outside host arranges, which the principal confirmed riding, is travel: read from a private cross-reference.

On 2026-12-01 a seat's day-start met a dinner whose invitation and group ride were both an outside organizer's: the ride
ended at the dinner's official start, and the principal had chosen to ride with the organizer. The travel check asked
for a `Travel:` line in the host's own event, a travel block in the labeled form in place of the host's ride, and an
arrival fifteen minutes before the start: each could be met only by editing a colleague's events or writing times that
were not theirs. The principal's private cross-reference now names the host's event, the way it covers, the host, the
host's ride as the calendar shows it, the principal's confirmation with its date, and, where arriving at the start is
accepted, the exception and its reason. The check reads the host's events as they are and edits nothing. The fixture is
made up. Committed before the change to the script.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "travel_check.py"
POLICY = {"home": {"label": "Home", "address": "10 River St, Example City"}, "car": False, "modes": ["subway", "walk"],
          "local_minutes": 20, "arrive_early_minutes": 15, "latest_return": "23:30", "block_title": "Travel",
          "online": ["zoom", "meet", "call"]}
CONFIG = {"timezone": "America/New_York", "travel_policy": POLICY}
DAY = "2026-12-03"
DINNER = {"summary": "Dinner for the visiting team", "start": f"{DAY}T19:00", "end": f"{DAY}T21:30",
          "location": "Harbor Room, 88 Pier St, Harbor Town", "description": "The organizer's dinner. Rides leave the lobby."}
RIDE = {"summary": "Group ride to dinner", "start": f"{DAY}T18:15", "end": f"{DAY}T19:00",
        "location": "Lobby, 5 Market St, Example City", "description": "The organizer's van."}
HOME = {"summary": "Travel: home from the dinner", "start": f"{DAY}T21:40", "end": f"{DAY}T22:45", "location": "",
        "description": "For: Dinner for the visiting team\nPaid by: personal\nLeave: 21:40 from Harbor Town station\n"
                       "Route: the 21:52 Harbor line train, Line 1 home\nArrive: 22:45 at Home\nBackup: the 22:52 train\n"
                       "Fare: $11.00\nTicket: the rail app"}
THERE = {"event": "Dinner for the visiting team", "start": f"{DAY}T19:00", "way": "there", "host": "the organizer",
         "ride": "Group ride to dinner", "ride_start": f"{DAY}T18:15",
         "confirmed": "2026-12-01 09:40, the principal in chat: \"I'll ride over with them\"",
         "arrive_buffer_minutes": 0, "buffer_reason": "the host's ride arrives at the start, and the principal chose it"}


def check(tmp_path, events, *cross):
    prefs, read = tmp_path / "preferences.json", tmp_path / "events.json"
    prefs.write_text(json.dumps(CONFIG), encoding="utf-8")
    read.write_text(json.dumps({"window": {"from": DAY, "through": "2026-12-09"}, "events": list(events)}), encoding="utf-8")
    extra = []
    if cross:
        given = tmp_path / "arranged.json"
        given.write_text(json.dumps({"arranged": list(cross)}), encoding="utf-8")
        extra = ["--arranged", str(given)]
    before = read.read_bytes()
    done = subprocess.run([sys.executable, str(SCRIPT), "--events", str(read), "--config", str(prefs), "--today", DAY,
                           "--json", *extra], capture_output=True, text=True)
    assert read.read_bytes() == before                                    # the host's events are read, never written
    return done.returncode, (json.loads(done.stdout) if done.stdout.startswith("{") else done.stdout + done.stderr)


def dinner(report):
    return next(e for e in report["events"] if e["summary"] == DINNER["summary"])


def test_without_the_cross_reference_the_hosts_dinner_asks_for_edits_no_one_may_make(tmp_path):
    code, report = check(tmp_path, [DINNER, RIDE, HOME])
    assert code == 1
    said = " | ".join(dinner(report)["lacks"])
    assert "no travel line in the event" in said and "no travel block before it" in said


def test_the_hosts_ride_the_principal_confirmed_is_the_way_there(tmp_path):
    code, report = check(tmp_path, [DINNER, RIDE, HOME], THERE)
    assert code == 0, report
    assert report["in_person"] == 1                                       # the host's ride is a way there, not an event to reach
    trip = dinner(report)
    assert trip["lacks"] == [] and trip["leave"] == "18:15" and trip["home"] == "22:45"
    assert trip["arranged"] == [{"way": "there", "host": "the organizer", "ride": "Group ride to dinner",
                                 "leave": f"{DAY}T18:15", "arrive": f"{DAY}T19:00", "confirmed": THERE["confirmed"],
                                 "buffer": {"minutes": 0, "reason": THERE["buffer_reason"]}, "overnight": None,
                                 "cross_reference": str(tmp_path / "arranged.json")}]


def test_arriving_at_the_start_needs_the_principals_exception_and_after_it_is_never_excused(tmp_path):
    bare = {k: v for k, v in THERE.items() if k not in ("arrive_buffer_minutes", "buffer_reason")}
    code, report = check(tmp_path, [DINNER, RIDE, HOME], bare)
    assert code == 1
    assert any("the host's ride arrives 19:00, 0 minutes before the start; the policy asks for 15, and the cross-reference "
               "gives no exception" in item for item in dinner(report)["lacks"])
    late = dict(RIDE, end=f"{DAY}T19:20")
    code, report = check(tmp_path, [DINNER, late, HOME], THERE)
    assert code == 1 and any("the host's ride arrives 19:20, after the 19:00 start" in item for item in dinner(report)["lacks"])


def test_a_ride_the_host_moved_is_not_the_one_the_principal_confirmed(tmp_path):
    moved = dict(RIDE, start=f"{DAY}T18:30")
    code, report = check(tmp_path, [DINNER, moved, HOME], THERE)
    assert code == 1
    said = " | ".join(dinner(report)["lacks"])
    assert 'the host\'s ride "Group ride to dinner" at 18:15' in said and "read the calendar again" in said
    assert "no travel block before it" not in said                        # one gap, said once


def test_the_way_back_still_needs_the_principals_own_block(tmp_path):
    code, report = check(tmp_path, [DINNER, RIDE], THERE)
    assert code == 1 and any("no travel block after it" in item for item in dinner(report)["lacks"])


def test_a_ride_home_the_host_arranges_takes_the_principals_decision_for_a_late_return(tmp_path):
    back = {"summary": "Group ride back", "start": f"{DAY}T22:00", "end": f"{DAY}T23:50", "location": "", "description": ""}
    home = dict(THERE, way="back", ride="Group ride back", ride_start=f"{DAY}T22:00")
    del home["arrive_buffer_minutes"], home["buffer_reason"]
    code, report = check(tmp_path, [DINNER, RIDE, back], THERE, home)
    assert code == 1 and any("home at 23:50, after 23:30" in item for item in dinner(report)["lacks"])
    code, report = check(tmp_path, [DINNER, RIDE, back], THERE, dict(home, decision="\"back near midnight is fine\""))
    assert code == 0, report
    assert [a["way"] for a in dinner(report)["arranged"]] == ["there", "back"]


def test_an_arrangement_that_matches_no_event_is_said_and_flags_nothing_by_itself(tmp_path):
    code, report = check(tmp_path, [DINNER, RIDE, HOME], THERE, dict(THERE, event="Breakfast with the board", start=f"{DAY}T08:00"))
    assert code == 0, report
    assert report["unmatched"] == [{"event": "Breakfast with the board", "start": f"{DAY}T08:00", "way": "there"}]


@pytest.mark.parametrize("change", [
    {"confirmed": ""},                                                    # no confirmation
    {"confirmed": "the principal said yes"},                             # no date it was given
    {"way": "both"},
    {"ride": ""},
    {"start": "tonight"},
    {"arrive_buffer_minutes": 0, "buffer_reason": ""},                    # an exception with no reason
    {"arrive_buffer_minutes": -5},
    {"overnight": "the host's hotel"},                                   # a stay belongs to a way back
])
def test_a_cross_reference_that_cannot_be_held_to_its_words_is_not_read(tmp_path, change):
    code, said = check(tmp_path, [DINNER, RIDE, HOME], {**THERE, **change})
    assert code == 2 and "travel_check: the cross-reference" in said and "Traceback" not in said


def test_the_text_report_names_an_unmatched_arrangement(tmp_path):
    prefs, read, given = tmp_path / "preferences.json", tmp_path / "events.json", tmp_path / "arranged.json"
    prefs.write_text(json.dumps(CONFIG), encoding="utf-8")
    read.write_text(json.dumps({"window": {"from": DAY, "through": "2026-12-09"}, "events": [DINNER, RIDE, HOME]}), encoding="utf-8")
    given.write_text(json.dumps({"arranged": [THERE, dict(THERE, start=f"{DAY}T20:00")]}), encoding="utf-8")
    done = subprocess.run([sys.executable, str(SCRIPT), "--events", str(read), "--config", str(prefs), "--today", DAY,
                           "--arranged", str(given)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "OK      Thu 2026-12-03 19:00 Dinner for the visiting team (leave 18:15, home 22:45)" in done.stdout
    assert "  CROSS-REFERENCE 2026-12-03T20:00 Dinner for the visiting team: matches no event in the days judged" in done.stdout


# --- the follow-up of 2026-12-01: overnight travel a host arranges -------------------------------------------------

NEXT = "2026-12-04"
STAY = {**{k: v for k, v in THERE.items() if k not in ("arrive_buffer_minutes", "buffer_reason")}, "way": "back",
        "ride": "Group ride back", "ride_start": f"{NEXT}T10:00", "overnight": "the hotel the host booked near the venue"}
RIDE_BACK = {"summary": "Group ride back", "start": f"{NEXT}T10:00", "end": f"{NEXT}T11:30", "location": "", "description": ""}


def test_a_night_the_host_arranges_is_no_late_return_and_the_ride_home_the_next_day_is_the_way_back(tmp_path):
    code, report = check(tmp_path, [DINNER, RIDE, RIDE_BACK], THERE, STAY)
    assert code == 0, report
    trip = dinner(report)
    assert trip["home"] == "11:30"
    back = next(a for a in trip["arranged"] if a["way"] == "back")
    assert (back["leave"], back["arrive"], back["overnight"]) == (f"{NEXT}T10:00", f"{NEXT}T11:30", STAY["overnight"])
    plain = {k: v for k, v in STAY.items() if k != "overnight"}               # the same ride, with no night said
    code, report = check(tmp_path, [DINNER, RIDE, RIDE_BACK], THERE, plain)
    assert code == 1 and any("home at 11:30, after 23:30" in item and "decision" in item for item in dinner(report)["lacks"])


def test_a_night_said_for_a_ride_home_the_same_evening_is_not_believed(tmp_path):
    same = dict(STAY, ride="Group ride back", ride_start=f"{DAY}T22:00")
    evening = dict(RIDE_BACK, start=f"{DAY}T22:00", end=f"{DAY}T23:00")
    code, report = check(tmp_path, [DINNER, RIDE, evening], THERE, same)
    assert code == 1 and any("says the principal stays the night" in item for item in dinner(report)["lacks"])


def test_a_ride_home_through_midnight_is_a_late_return_the_principal_decides(tmp_path):
    late = {"summary": "Group ride back", "start": f"{DAY}T23:30", "end": f"{NEXT}T00:45", "location": "", "description": ""}
    home = {**{k: v for k, v in STAY.items() if k != "overnight"}, "ride_start": f"{DAY}T23:30"}
    code, report = check(tmp_path, [DINNER, RIDE, late], THERE, home)
    assert code == 1 and any("home at 00:45, after 23:30" in item for item in dinner(report)["lacks"])
    code, report = check(tmp_path, [DINNER, RIDE, late], THERE, dict(home, decision="\"the late van is fine\""))
    assert code == 0, report
    back = next(a for a in dinner(report)["arranged"] if a["way"] == "back")
    assert (back["leave"], back["arrive"]) == (f"{DAY}T23:30", f"{NEXT}T00:45")


def test_an_event_over_two_days_with_the_hosts_rides_both_ways(tmp_path):
    offsite = dict(DINNER, summary="Two-day offsite", start=f"{DAY}T14:00", end=f"{NEXT}T16:00")
    there = dict(RIDE, summary="Coach to the offsite", start=f"{DAY}T12:30", end=f"{DAY}T13:45")
    back = dict(RIDE_BACK, summary="Coach home", start=f"{NEXT}T16:30", end=f"{NEXT}T18:00")
    cross = [{**{k: v for k, v in THERE.items() if k not in ("arrive_buffer_minutes", "buffer_reason")}, "event": "Two-day offsite",
              "start": f"{DAY}T14:00", "ride": "Coach to the offsite", "ride_start": f"{DAY}T12:30"},
             {**{k: v for k, v in STAY.items() if k != "overnight"}, "event": "Two-day offsite", "start": f"{DAY}T14:00",
              "ride": "Coach home", "ride_start": f"{NEXT}T16:30"}]
    code, report = check(tmp_path, [offsite, there, back], *cross)
    assert code == 0, report                                              # home at 18:00 on the day it ends is no late return
    assert report["in_person"] == 1


def test_the_principals_own_return_on_the_last_day_of_an_event_over_two_days_is_no_late_return(tmp_path):
    offsite = dict(DINNER, summary="Two-day offsite", start=f"{DAY}T14:00", end=f"{NEXT}T16:00")
    there = dict(RIDE, summary="Coach to the offsite", start=f"{DAY}T12:30", end=f"{DAY}T13:45")
    home = dict(HOME, summary="Travel: home from the offsite", start=f"{NEXT}T16:30", end=f"{NEXT}T18:00",
                description=HOME["description"].replace("For: Dinner for the visiting team", "For: Two-day offsite"))
    cross = {**{k: v for k, v in THERE.items() if k not in ("arrive_buffer_minutes", "buffer_reason")}, "event": "Two-day offsite",
             "start": f"{DAY}T14:00", "ride": "Coach to the offsite", "ride_start": f"{DAY}T12:30"}
    code, report = check(tmp_path, [offsite, there, home], cross)
    assert code == 0, report
