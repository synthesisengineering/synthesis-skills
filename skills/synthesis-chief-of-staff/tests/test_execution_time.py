"""Execution time: the time the work takes, planned beside the time meetings take (R13, requirement 10).

A calendar that counts only meetings counts half the load. The principal asked the chief-of-staff layer to account for
the time the work itself needs: read every calendar the principal schedules from and count the same busy time once, keep
personal obligations, travel and recovery, offer a weekly plan that places long blocks first, show each workday's
protected minutes, longest block, fragments, shortfall and the calendar trades that would recover it, treat one crowded
day as an exception and bring a recurring shortfall early, never lengthen a working day to meet the target, and run again
after approval without placing a block twice. The target and the block's title are private preferences; these tests use
synthetic ones, on calendar reads in the shape slot_check.py takes. Committed before the script.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "execution_time.py"
ME = "me@example.com"
CONFIG = {
    "timezone": "America/New_York",
    "working_hours": {"start": "09:00", "end": "17:00"},
    "protected_hours": [],
    "principal_addresses": [ME],
    "tiers": {"priority": ["chief@example.com"], "peer": [], "vendor": []},
    "meeting_defaults": {"same_day_meetings": False},
    "calendar_guardian": {"thresholds": {"max_meeting_hours_per_day": 6, "min_maker_blocks_per_day": 1, "max_consecutive_meetings": 3,
                                         "maker_block_minutes": 120, "touchpoint_days": 0},
                          "holds": {"title": "Hold"}, "personal_markers": ["#personal"]},
    "execution_time": {"daily_minutes": 180, "title": "Focus block", "min_block_minutes": 30, "exceptions_per_week": 1,
                       "days": [0, 1, 2, 3, 4], "personal_calendars": ["home"]},
}
NOW = "2026-11-13T17:00"  # a Friday evening: the weekly review plans the week ahead
MON, TUE, WED, THU, FRI = "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"


def event(day, start, end, summary, attendees=(), calendar="work", **more):
    """An entry as a calendar connector gives it, with the calendar it was read from."""
    return {"start": f"{day}T{start}", "end": f"{day}T{end}", "summary": summary, "attendees": list(attendees),
            "calendar": calendar, **more}


def plan(tmp_path, events, *args, config=CONFIG, start=MON, days=7, now=NOW, window=("2026-11-13", "2026-11-30"),
         calendars=("home", "work"), text=False):
    prefs, read = tmp_path / "preferences.json", tmp_path / "read.json"
    if config is not None:
        prefs.write_text(json.dumps(config), encoding="utf-8")
    body = {"events": list(events)}
    if window:
        body["window"] = {"from": window[0], "through": window[1]}
    if calendars is not None:
        body["calendars"] = [c if isinstance(c, dict) else {"id": c, "read": True} for c in calendars]
    read.write_text(json.dumps(body), encoding="utf-8")
    done = subprocess.run([sys.executable, str(SCRIPT), "--events", str(read), "--config", str(prefs), "--from", start,
                           "--days", str(days), "--now", now, *([] if text else ["--json"]), *args], capture_output=True, text=True)
    out = done.stdout.strip()
    return done.returncode, (json.loads(out) if out.startswith("{") else done.stdout + done.stderr)


def day(report, date):
    return next(d for d in report["days"] if d["date"] == date)


def clock(stamp: str) -> str:
    return stamp[11:16]


def spans(items) -> list:
    return [(clock(i["start"]), clock(i["end"])) for i in items]


def blocks_of(report) -> list:
    """The blocks a run proposed, as the agent places them once the principal approves: titled, with no one else on them."""
    return [event(d["date"], clock(p["start"]), clock(p["end"]), "Focus block") for d in report["days"] for p in d["place"]]


# --- a heavy week ------------------------------------------------------------------------------------------------------
# Monday is booked nearly solid across two calendars, one call copied onto the personal calendar as "Busy";
# Wednesday is all meetings with someone whose timing binds. Tuesday has a free morning beside its standup.

HEAVY = [
    event(MON, "09:00", "10:00", "Leadership weekly", [ME, "chief@example.com", "a@example.com"]),
    event(MON, "10:15", "11:00", "Vendor demo", [ME, "rep@vendor.example.net"]),
    event(MON, "11:00", "12:00", "Planning", [ME, "a@example.com", "b@example.com"]),
    event(MON, "12:00", "13:00", "Lunch", calendar="home"),
    event(MON, "13:00", "14:00", "Design review", [ME, "b@example.com", "c@example.com"]),
    event(MON, "14:20", "15:00", "Interview", [ME, "candidate@example.org"]),
    event(MON, "15:00", "16:00", "Customer call", [ME, "buyer@client.example.net"]),
    event(MON, "15:00", "16:00", "Busy", calendar="home"),  # the call's copy on the other calendar
    event(MON, "16:00", "16:30", "Sync", [ME, "d@example.com"]),
    event(TUE, "09:00", "09:30", "Standup", [ME, "a@example.com"], recurringEventId="standup"),
    event(TUE, "12:00", "13:00", "Lunch", calendar="home"),
    event(TUE, "13:00", "14:00", "Staff meeting", [ME, "a@example.com", "b@example.com"]),
    event(WED, "09:00", "12:00", "Board prep", [ME, "chief@example.com"]),
    event(WED, "12:00", "13:00", "Lunch", calendar="home"),
    event(WED, "13:00", "17:00", "Board meeting", [ME, "chief@example.com", "director@board.example.org"]),
    event(THU, "08:00", "09:30", "School run", calendar="home"),  # its half hour inside the day lies under the review
    event(THU, "09:00", "11:00", "Product review", [ME, "a@example.com"]),
    event(THU, "14:00", "17:00", "Customer workshop", [ME, "e@example.com"]),
    event(FRI, "09:00", "10:00", "All hands", [{"email": ME, "optional": True}, "everyone@example.com"]),
    event(FRI, "13:00", "17:00", "Release review", [ME, "a@example.com", "b@example.com"]),
]


def test_a_heavy_week_counts_unique_minutes_and_quantifies_the_shortfall_with_specific_trades(tmp_path):
    code, got = plan(tmp_path, HEAVY)
    assert code == 1, got
    monday = day(got, MON)
    assert monday["taken_minutes"] == 415, monday  # 475 if the call's copy on the other calendar counted again
    assert got["copies"] == 1
    assert day(got, THU)["taken_minutes"] == 300  # the school run's half hour is under the review: counted once
    assert monday["protected_minutes"] == 30 and monday["longest_block_minutes"] == 30
    assert [(f["start"], f["end"], f["minutes"]) for f in monday["fragments"]] == [("10:00", "10:15", 15), ("14:00", "14:20", 20)]
    assert monday["shortfall_minutes"] == 150 and spans(monday["place"]) == [("16:30", "17:00")]
    trades = [(t["kind"], t["title"], clock(t["from"]["start"]), t["to"]["start"][:10], *spans([t["to"]])[0], t["beside"],
               t["gain_minutes"], t["slot_check"]) for t in monday["trades"]]
    assert trades == [("move", "Design review", "13:00", TUE, "09:30", "10:30", "Standup", 80, "OK"),
                      ("move", "Vendor demo", "10:15", TUE, "10:30", "11:15", "Design review", 60, "OK"),
                      ("move", "Interview", "14:20", TUE, "11:15", "11:55", "Vendor demo", 10, "OK")], trades
    assert monday["after_trades_minutes"] == 0  # each trade counts the ones above it
    wednesday = day(got, WED)
    assert wednesday["shortfall_minutes"] == 180 and wednesday["trades"] == [], wednesday  # every meeting there binds
    assert not {t["title"] for d in got["days"] for t in d["trades"]} & {"Leadership weekly", "Lunch", "Busy", "Board prep"}


def test_a_copy_that_keeps_the_title_is_the_meeting_it_copies(tmp_path):
    """A calendar that mirrors another may copy the title as well as the time. A copy no one else is on is that
    invitation, not the principal's own time on the personal calendar: the meeting can still be traded."""
    copied = HEAVY + [event(MON, "13:00", "14:00", "Design review", calendar="home")]
    code, got = plan(tmp_path, copied)
    monday = day(got, MON)
    assert got["copies"] == 2 and monday["taken_minutes"] == 415, got
    assert [t["title"] for t in monday["trades"]][:1] == ["Design review"], monday["trades"]


def test_the_lighter_of_two_equal_trades_is_proposed(tmp_path):
    """Two moves recover the same half hour and each gives the day its long block: the half-hour check-in is asked of
    its two guests before a four-hour session is moved for its one."""
    events = [event(MON, "10:00", "10:30", "Check-in", [ME, "a@example.com", "b@example.com"]),
              event(MON, "12:00", "13:00", "Lunch", calendar="home"),
              event(MON, "13:00", "17:00", "Strategy session", [ME, "x@example.com"])]
    code, got = plan(tmp_path, events)
    monday = day(got, MON)
    assert monday["shortfall_minutes"] == 30, monday
    assert [(t["title"], t["to"]["start"][:10], *spans([t["to"]])[0]) for t in monday["trades"]] == [("Check-in", TUE, "12:00", "12:30")]


SHIFT = [event(MON, "09:00", "09:30", "Sync A", [ME, "a@example.com"]), event(MON, "09:40", "10:10", "Sync B", [ME, "b@example.com"]),
         event(MON, "10:30", "11:00", "Sync C", [ME, "c@example.com"]), event(MON, "11:00", "17:00", "Workshop", [ME, "d@example.com"])]


def test_a_meeting_shifted_inside_its_own_day_joins_fragments(tmp_path):
    """Moved within its own day, a meeting adds nothing to it: the slot check's day-wide checks (deep work, meeting load)
    judge a day the meeting is already on, so they bind only when the move makes them fail. A check of the time itself,
    such as protected hours, binds as it does for any new time."""
    code, got = plan(tmp_path, SHIFT, days=1)
    monday = day(got, MON)
    assert monday["shortfall_minutes"] == 180 and [f["minutes"] for f in monday["fragments"]] == [10, 20], monday
    trades = [(t["title"], t["to"]["start"][:10], *spans([t["to"]])[0], t["beside"], t["gain_minutes"], t["slot_check"]) for t in monday["trades"]]
    assert trades == [("Sync B", MON, "09:30", "10:00", "Sync A", 30, "REVIEW")], trades
    assert {n.split(":")[0] for n in monday["trades"][0]["notes"]} >= {"deep work", "meeting load"}, monday["trades"][0]["notes"]
    guarded = {**CONFIG, "protected_hours": [{"start": "09:30", "end": "10:00", "label": "a protected half hour"}]}
    code, got = plan(tmp_path, SHIFT, days=1, config=guarded)
    assert [(t["title"], *spans([t["to"]])[0], t["beside"]) for t in day(got, MON)["trades"]] == [("Sync B", "10:00", "10:30", "Sync C")]


def test_a_short_day_with_no_trade_says_why(tmp_path):
    code, got = plan(tmp_path, HEAVY)
    assert day(got, WED)["no_trade"] == "every meeting here is with someone whose timing binds, or is the principal's own time"
    assert day(got, MON)["no_trade"] == "" and day(got, TUE)["no_trade"] == ""
    code, said = plan(tmp_path, HEAVY, text=True)
    assert ("  TRADE   none: every meeting here is with someone whose timing binds, or is the principal's own time"
            in said.splitlines()), said
    code, today = plan(tmp_path, LATE, now=f"{MON}T13:00", days=5, calendars=None)
    assert day(today, MON)["no_trade"] == "a day under way takes no trade"
    crowded = [dict(e, start=e["start"].replace(MON, d), end=e["end"].replace(MON, d)) for d in (MON, TUE) for e in SHIFT[3:]]
    code, got = plan(tmp_path, crowded + [event(MON, "09:00", "11:00", "Review", [ME, "f@example.com"])], days=2)  # no room anywhere
    assert day(got, MON)["trades"] == [] and day(got, MON)["no_trade"] == (
        "no move or skip recovers time here without taking a block or failing the slot check"), day(got, MON)


def test_an_occurrence_is_never_moved_into_a_week_where_its_series_meets_again(tmp_path):
    """A daily standup's occurrence moved to another day of its week sits beside that day's own: two standups on one
    morning. Its fix is a change to the series, which the CAUSE line names."""
    code, got = plan(tmp_path, RECURRING_WEEK)
    moved = [t for d in got["days"] for t in d["trades"] if t["title"] == "Standup" and t["kind"] == "move"]
    assert all(t["to"]["start"][:10] == t["from"]["start"][:10] for t in moved), moved
    assert [c["title"] for c in got["causes"]] == ["Standup"]


def test_the_text_report_counts_in_words_and_says_why_a_block_counts_less(tmp_path):
    code, said = plan(tmp_path, KEPT, text=True)
    assert said.splitlines()[-1] == ("in all: 2 of 3 workdays met, 1 short by 90 min (after the trades 60); 4 blocks to place, "
                                     "1 trade for approval"), said
    code, said = plan(tmp_path, LATE, text=True)
    assert '  PLACED  18:00-20:00 "Focus block", counts 0 of its 120 min; 120 min outside working hours' in said.splitlines(), said
    assert '  PLACED  16:00-18:00 "Focus block", counts 60 of its 120 min; 60 min outside working hours' in said.splitlines()
    booked = blocks_of(plan(tmp_path, ORDINARY)[1]) + [event(THU, "10:00", "11:00", "Escalation", [ME, "f@example.com"])]
    code, said = plan(tmp_path, ORDINARY + booked, text=True)
    assert '  PLACED  09:00-12:00 "Focus block", counts 120 of its 180 min; under "Escalation"' in said.splitlines(), said


def test_the_text_report_leads_with_the_plan_and_a_recurring_shortfall(tmp_path):
    code, said = plan(tmp_path, HEAVY, text=True)
    lines = said.splitlines()
    assert code == 1 and lines[0] == ('execution time Mon 2026-11-16 through Sun 2026-11-22: 180 min each workday as "Focus block", '
                                      "in blocks of 30 min or more inside 09:00-17:00"), said
    assert lines[1] == "calendars: 2 read (home, work); 1 entry counted once as a copy of another"
    assert lines[2].startswith("RECURRING short on 2 of 5 workdays in the week of 2026-11-16 (Mon, Wed): "), lines[2]
    assert ("Mon 2026-11-16: SHORT 150 min (recurring): protected 30 of 180, longest block 30, 2 fragments (35 min), "
            "taken 415 of 480; after the trades 0") in lines, said
    assert '  PLACE   16:30-17:00 "Focus block"' in lines
    assert ('  TRADE   move "Design review" from 13:00-14:00 to Tue 2026-11-17 09:30-10:30, beside "Standup": +80 min '
            "(slot check OK)") in lines, said
    assert "Tue 2026-11-17: MET: protected 180 of 180, longest block 180, no fragments, taken 150 of 480" in lines
    assert any(line.startswith("Wed 2026-11-18: SHORT 180 min (recurring): protected 0 of 180") for line in lines)


# --- an ordinary week ----------------------------------------------------------------------------------------------------

ORDINARY = [
    event(MON, "10:00", "10:30", "Standup", [ME, "a@example.com"]),
    event(MON, "13:00", "14:00", "Review", [ME, "b@example.com"]),
    event(MON, "16:00", "16:30", "Sync", [ME, "c@example.com"]),
    event(TUE, "12:00", "13:00", "Lunch with a partner", [ME, "partner@example.net"]),
    event(WED, "09:00", "09:30", "Standup", [ME, "a@example.com"]),
    event(WED, "11:00", "11:30", "Check-in", [ME, "d@example.com"]),
    event(WED, "14:00", "15:00", "Planning", [ME, "a@example.com", "b@example.com"]),
    event(FRI, "09:00", "12:00", "Workshop", [ME, "a@example.com", "e@example.com"]),
]


def test_an_ordinary_week_is_planned_with_long_blocks_first(tmp_path):
    code, got = plan(tmp_path, ORDINARY)
    assert code == 0 and got["short_days"] == 0 and got["recurring"] == [], got
    assert [d["date"] for d in got["days"]] == [MON, TUE, WED, THU, FRI]  # the weekend is no workday
    assert {d["date"]: spans(d["place"]) for d in got["days"]} == {  # the longest free time takes the first block
        MON: [("10:30", "13:00"), ("14:00", "14:30")], TUE: [("13:00", "16:00")], WED: [("11:30", "14:00"), ("15:00", "15:30")],
        THU: [("09:00", "12:00")], FRI: [("12:00", "15:00")]}
    assert all(d["protected_minutes"] == 180 and d["shortfall_minutes"] == 0 and d["status"] == "met" and d["trades"] == []
               and d["fragments"] == [] for d in got["days"])
    assert [d["longest_block_minutes"] for d in got["days"]] == [150, 180, 150, 180, 180]
    assert all(p["title"] == "Focus block" for d in got["days"] for p in d["place"])


# --- after approval ------------------------------------------------------------------------------------------------------

def test_a_second_run_after_approval_finds_the_placed_blocks_and_proposes_nothing_again(tmp_path):
    code, first = plan(tmp_path, ORDINARY)
    placed = blocks_of(first)
    copies = [dict(e, summary="Busy", calendar="home") for e in placed]  # a calendar that mirrors the blocks as busy time
    code, again = plan(tmp_path, ORDINARY + placed + copies)
    assert code == 0, again
    for before, after in zip(first["days"], again["days"]):
        assert after["place"] == [] and after["trades"] == [], after
        assert spans(after["placed"]) == spans(before["place"]) and after["protected_minutes"] == 180, after
    assert again["copies"] == len(placed) == 7  # each block's copy is that block, not time taken from it
    moved = [dict(e, start=f"{THU}T13:00", end=f"{THU}T16:00") if e["start"].startswith(THU) else e for e in placed]
    code, again = plan(tmp_path, ORDINARY + moved)  # the principal moved a block: found by its title, wherever it sits
    assert day(again, THU)["place"] == [] and spans(day(again, THU)["placed"]) == [("13:00", "16:00")]
    booked = placed + [event(THU, "10:00", "11:00", "Escalation", [ME, "f@example.com"])]  # booked over part of a block
    code, again = plan(tmp_path, ORDINARY + booked)
    thursday = day(again, THU)
    assert [(p["minutes"], p["under"]) for p in thursday["placed"]] == [(120, ["Escalation"])], thursday
    assert spans(thursday["place"]) == [("12:00", "13:00")] and thursday["protected_minutes"] == 180  # only what was lost


def test_the_heavy_week_after_approval_places_only_what_the_trades_freed_and_then_nothing(tmp_path):
    code, first = plan(tmp_path, HEAVY)
    code, placed_only = plan(tmp_path, HEAVY + blocks_of(first))
    assert all(d["place"] == [] for d in placed_only["days"]), placed_only  # no block is proposed twice
    assert day(placed_only, MON)["trades"] == day(first, MON)["trades"]  # and the trades stand as proposed
    moved = {t["title"]: t["to"] for t in day(first, MON)["trades"]}
    approved = [dict(e, **moved[e["summary"]]) if e["summary"] in moved else e for e in HEAVY] + blocks_of(first)
    code, second = plan(tmp_path, approved)
    assert spans(day(second, MON)["place"]) == [("10:00", "10:30"), ("13:00", "15:00")], day(second, MON)  # the time freed
    assert all(d["place"] == [] for d in second["days"] if d["date"] != MON)
    assert all(d["trades"] == [] for d in second["days"]), second
    code, third = plan(tmp_path, approved + blocks_of(second))
    assert all(d["place"] == [] and d["trades"] == [] for d in third["days"]), third
    assert day(third, MON)["protected_minutes"] == 180 and day(third, MON)["status"] == "met"
    assert code == 1 and day(third, WED)["status"] == "exception" and third["recurring"] == []  # one crowded day left


# --- what the plan keeps -------------------------------------------------------------------------------------------------

KEPT = [
    event(MON, "07:30", "09:15", "Travel", calendar="home"),  # to the airport, into the working day
    event(MON, "09:15", "11:45", "Flight", calendar="home"),
    event(MON, "11:45", "12:30", "Travel", calendar="home"),
    event(MON, "12:30", "13:30", "Recovery", calendar="home"),
    event(MON, "13:30", "14:00", "Team sync", [ME, "a@example.com"]),
    event(MON, "15:00", "16:00", "School play", [ME, "partner@home.example.org"], calendar="home"),  # personal, guest or not
    event(MON, "16:00", "16:30", "Physio #personal", [ME, "clinic@example.org"]),
    event(TUE, "09:00", "09:45", "Physio #personal", [ME, "clinic@example.org"]),
    event(TUE, "10:00", "11:00", "Planning", [ME, "a@example.com"]),
    {"start": {"date": THU}, "end": {"date": FRI}, "summary": "Out of office", "eventType": "outOfOffice", "calendar": "work"},
    {"start": {"date": FRI}, "end": {"date": "2026-11-21"}, "summary": "Away #personal", "calendar": "home"},
]
OWN = {"Travel", "Flight", "Recovery", "School play", "Physio #personal"}


def test_personal_obligations_travel_and_recovery_are_kept(tmp_path):
    code, got = plan(tmp_path, KEPT)
    assert code == 1, got
    monday = day(got, MON)
    assert monday["taken_minutes"] == 390 and monday["shortfall_minutes"] == 90, monday
    assert spans(monday["place"]) == [("14:00", "15:00"), ("16:30", "17:00")]
    assert {t["title"] for d in got["days"] for t in d["trades"]} == {"Team sync"}  # nothing of the principal's own moves
    for t in (t for d in got["days"] for t in d["trades"]):  # and no trade's new time takes any of it
        new = (t["to"]["start"][:16], t["to"]["end"][:16])
        assert not [e for e in KEPT if e["summary"] in OWN and e["start"] < new[1] and e["end"] > new[0]], t
    assert day(got, THU)["status"] == "off" and day(got, FRI)["status"] == "off"  # a day away is no shortfall
    assert monday["status"] == "exception" and got["recurring"] == [] and got["short_days"] == 1


def test_entries_that_take_no_time_are_free_and_the_calendars_focus_time_is_a_block(tmp_path):
    """An invitation the principal declined, a cancelled meeting, one shown as free, a working location, the agent's own
    hold and a note on the day take none of it; a room booked for the principal alone is the principal's own time; one
    invitation on two calendars counts once; and the calendar's own focus time is a block already placed."""
    entries = [event(MON, "09:00", "10:00", "Declined sync", [{"email": ME, "responseStatus": "declined"}, "a@example.com"]),
               event(MON, "10:00", "11:00", "Review", [ME, "b@example.com"], status="cancelled"),
               event(MON, "11:00", "12:00", "Launch window", [ME, "c@example.com"], transparency="transparent"),
               event(MON, "09:00", "17:00", "Office", eventType="workingLocation"),
               event(MON, "12:00", "13:00", "Hold"),
               {"start": {"date": MON}, "end": {"date": TUE}, "summary": "A colleague's birthday", "calendar": "work"},
               event(MON, "13:00", "15:00", "Focus time", eventType="focusTime"),
               event(MON, "15:00", "15:30", "Room booking", [ME, {"email": "room-4@resource.example.com", "resource": True}]),
               event(MON, "16:00", "16:30", "Partner call", [ME, "d@example.com"], iCalUID="one-invitation"),
               event(MON, "16:00", "16:30", "Partner call (personal)", [ME, "d@example.com"], calendar="home", iCalUID="one-invitation")]
    code, got = plan(tmp_path, entries, days=1)
    monday = day(got, MON)
    assert code == 0 and got["copies"] == 1, got
    assert monday["taken_minutes"] == 60 and monday["placed_minutes"] == 120, monday
    assert [(p["title"], p["minutes"]) for p in monday["placed"]] == [("Focus time", 120)]
    assert spans(monday["place"]) == [("09:00", "10:00")] and monday["protected_minutes"] == 180
    booked = [entries[7] | {"end": f"{MON}T12:00", "start": f"{MON}T09:00"},  # a room is no one: the booking is the principal's own
              event(MON, "12:00", "17:00", "Board meeting", [ME, "chief@example.com"])]
    code, got = plan(tmp_path, booked, days=1)
    assert day(got, MON)["no_trade"] == "every meeting here is with someone whose timing binds, or is the principal's own time", day(got, MON)


def test_a_meeting_the_principal_is_optional_on_is_the_lightest_trade(tmp_path):
    optional = [event(MON, "09:00", "10:00", "Standup", [ME, "a@example.com"]),
                event(MON, "11:00", "12:00", "Client call", [ME, "client@example.net"]),
                event(MON, "12:00", "13:00", "All hands", [{"email": ME, "optional": True}, "everyone@example.com"]),
                event(MON, "14:00", "17:00", "Customer session", [ME, "c@example.com"])]
    code, got = plan(tmp_path, optional)
    monday = day(got, MON)
    assert monday["shortfall_minutes"] == 60, monday
    assert [(t["kind"], t["title"], t["gain_minutes"]) for t in monday["trades"]] == [("skip", "All hands", 60)], monday
    assert monday["after_trades_minutes"] == 0


# --- exceptions and recurring shortfalls ---------------------------------------------------------------------------------

AFTERNOONS = {MON: "Customer onsite", TUE: "Partner onsite", WED: "Vendor onsite"}
RECURRING_WEEK = [e for d, title in AFTERNOONS.items() for e in (
    event(d, "10:00", "10:30", "Standup", [ME, "a@example.com", "b@example.com"], recurringEventId="standup-1"),
    event(d, "12:00", "13:00", "Lunch", calendar="home"),
    event(d, "13:00", "17:00", title, [ME, "client@example.net"]))] + [event(THU, "13:00", "14:00", "Planning", [ME, "a@example.com"])]


def test_a_recurring_shortfall_is_surfaced_with_its_cause(tmp_path):
    code, got = plan(tmp_path, RECURRING_WEEK)
    assert code == 1, got
    assert [r["days"] for r in got["recurring"]] == [[MON, TUE, WED]], got["recurring"]
    assert [day(got, d)["status"] for d in (MON, TUE, WED, THU, FRI)] == ["recurring"] * 3 + ["met"] * 2
    assert [day(got, d)["shortfall_minutes"] for d in (MON, TUE, WED)] == [30, 30, 30]
    assert [(c["title"], c["start"], c["end"], c["days"], c["gain_minutes"]) for c in got["causes"]] == [
        ("Standup", "10:00", "10:30", [MON, TUE, WED], 90)], got["causes"]


def test_the_same_weekday_short_every_week_is_recurring_though_each_week_alone_is_an_exception(tmp_path):
    late, people = "2026-11-24", {TUE: "c@example.com", "2026-11-24": "d@example.com"}
    events = [e for tue in (TUE, late) for e in (
        event(tue, "09:00", "12:00", "Steering committee", [ME, "a@example.com", "b@example.com"], recurringEventId="steering"),
        event(tue, "13:00", "15:30", "Ops review", [ME, people[tue]]))]
    code, got = plan(tmp_path, events, days=14)
    assert code == 1 and [r["days"] for r in got["recurring"]] == [[TUE, late]], got["recurring"]
    assert day(got, TUE)["status"] == day(got, late)["status"] == "recurring"
    assert [(c["title"], c["gain_minutes"]) for c in got["causes"]] == [("Steering committee", 60)], got["causes"]


# --- the working day is not made longer ----------------------------------------------------------------------------------

LATE = [
    event(MON, "09:00", "12:00", "Workshop", [ME, "a@example.com", "b@example.com"]),
    event(MON, "12:30", "16:30", "Offsite session", [ME, "a@example.com", "c@example.com"]),
    event(MON, "18:00", "20:00", "Focus block"),  # the principal's own evening block
    event(TUE, "16:00", "18:00", "Focus block"),  # half of it inside the day
]


def test_no_block_is_placed_outside_working_hours_and_no_day_is_made_longer(tmp_path):
    code, got = plan(tmp_path, LATE, calendars=None)  # a read that lists no calendars is read as slot_check.py reads it
    monday, tuesday = day(got, MON), day(got, TUE)
    assert spans(monday["place"]) == [("12:00", "12:30"), ("16:30", "17:00")] and monday["shortfall_minutes"] == 120, monday
    assert [(clock(p["start"]), clock(p["end"]), p["minutes"]) for p in monday["placed"]] == [("18:00", "20:00", 0)]
    assert tuesday["placed_minutes"] == 60 and spans(tuesday["place"]) == [("09:00", "11:00")] and tuesday["protected_minutes"] == 180
    assert [d["date"] for d in got["days"]] == [MON, TUE, WED, THU, FRI]  # a Saturday is no workday, however free
    for d in got["days"]:
        assert all("09:00" <= clock(p["start"]) and clock(p["end"]) <= "17:00" for p in d["place"]), d
        for t in d["trades"]:
            assert "09:00" <= clock(t["to"]["start"]) and clock(t["to"]["end"]) <= "17:00" and t["to"]["start"][:10] > NOW[:10], t
    assert monday["trades"], monday  # the shortfall is met by trades inside the day, never by the evening
    code, today = plan(tmp_path, LATE, now=f"{MON}T13:00", days=5, calendars=None)  # the day under way
    assert spans(day(today, MON)["place"]) == [("16:30", "17:00")] and day(today, MON)["trades"] == [], day(today, MON)


# --- review round 1 (2026-12-01), each a defect an independent review reproduced ----------------------------------------

def test_a_trade_never_lands_on_a_block_the_plan_proposes(tmp_path):
    """A first trade moved a meeting onto Tuesday, Tuesday's blocks were planned again around it, and a second trade
    landed inside the block the PLACE lines still proposed. The blocks to place hold while the trades are sought."""
    tight = [event(MON, "09:00", "10:00", "Exec A", [ME, "chief@example.com"]), event(MON, "10:00", "10:30", "Sync X", [ME, "x@example.com"]),
             event(MON, "10:30", "11:30", "Exec B", [ME, "chief@example.com"]), event(MON, "11:30", "12:30", "Review Y", [ME, "y@example.com"]),
             event(MON, "12:30", "17:00", "Exec C", [ME, "chief@example.com"]), event(TUE, "13:00", "14:00", "Lunch", calendar="home")]
    code, got = plan(tmp_path, tight, days=2, config={**CONFIG, "execution_time": {**CONFIG["execution_time"], "daily_minutes": 120}})
    proposed = [(p["start"], p["end"]) for d in got["days"] for p in d["place"]]
    moved = [(t["title"], t["to"]["start"], t["to"]["end"]) for d in got["days"] for t in d["trades"] if t["kind"] == "move"]
    assert len(moved) == 2 and not [m for m in moved for p in proposed if m[1] < p[1] and m[2] > p[0]], (proposed, moved)


def test_a_meeting_moves_to_the_nearest_day_a_later_one_first(tmp_path):
    """Moves went to the earliest workday with room, a Wednesday meeting back to Monday. The nearest day is asked
    first, and of two as near, the later: a meeting put off asks less of its people than one brought forward."""
    wednesday = [event(WED, "09:00", "11:00", "Ops", [ME, "chief@example.com"]), event(WED, "11:00", "12:00", "Budget review", [ME, "f@example.com"]),
                 event(WED, "12:00", "17:00", "Client day", [ME, "chief@example.com"])]
    code, got = plan(tmp_path, wednesday, days=5)
    assert [(t["title"], t["to"]["start"][:10]) for t in day(got, WED)["trades"]] == [("Budget review", THU)], day(got, WED)


def test_a_busy_entry_is_never_taken_as_a_copy_of_one_that_takes_no_time(tmp_path):
    """A personal `Busy` at the hours of a declined invitation was read as that invitation's copy and dropped with it;
    an all-day day off went the same way beside a working location. A copy is taken only of an entry that takes time."""
    declined = [event(MON, "14:00", "15:00", "Partner sync", [{"email": ME, "responseStatus": "declined"}, "p@example.com"]),
                event(MON, "14:00", "15:00", "Busy", calendar="home")]
    code, got = plan(tmp_path, declined, days=1)
    assert day(got, MON)["taken_minutes"] == 60 and got["copies"] == 0, day(got, MON)
    away = [{"start": {"date": MON}, "end": {"date": TUE}, "summary": "Office", "eventType": "workingLocation", "calendar": "work"},
            {"start": {"date": MON}, "end": {"date": TUE}, "summary": "Busy", "transparency": "opaque", "calendar": "home"}]
    code, got = plan(tmp_path, away, days=1)
    assert day(got, MON)["status"] == "off", day(got, MON)


def test_a_read_window_written_with_times_is_read_by_its_days(tmp_path):
    """The plan read the window's days, but the slot check compared its first day with the time written after it, so a
    trade onto that day stopped the whole plan."""
    code, got = plan(tmp_path, SHIFT, days=1, window=("2026-11-16T00:00:00-05:00", "2026-11-16T23:59:59-05:00"))
    assert code == 1 and [t["title"] for t in day(got, MON)["trades"]] == ["Sync B"], got


def test_one_event_over_several_days_is_no_recurring_cause_and_its_day_says_why_it_cannot_move(tmp_path):
    offsite = [{"start": f"{MON}T09:00", "end": f"{WED}T17:00", "summary": "Team offsite", "attendees": [ME, "a@example.com"],
                "calendar": "work"}]
    code, got = plan(tmp_path, offsite, days=5)
    assert got["causes"] == [] and [day(got, d)["status"] for d in (MON, TUE, WED)] == ["recurring"] * 3, got
    assert day(got, MON)["no_trade"] == "every meeting here binds, runs past the working day or lasts all day, or is the principal's own time"


def test_a_priority_person_named_in_the_tiers_is_matched_by_the_name_the_calendar_shows(tmp_path):
    named = {**CONFIG, "tiers": {"priority": ["chief@example.com", "Jane Smith"], "peer": [], "vendor": []}}
    monday = [event(MON, "09:00", "12:00", "Ops", [ME, "chief@example.com"]),
              event(MON, "12:00", "13:00", "Budget review", [ME, {"email": "jsmith@corp.example.com", "displayName": "Jane Smith"}]),
              event(MON, "13:00", "17:00", "Client day", [ME, "chief@example.com"])]
    code, got = plan(tmp_path, monday, days=5, config=named)
    assert day(got, MON)["trades"] == [], day(got, MON)


def test_a_moment_given_to_the_second_places_blocks_on_the_minute(tmp_path):
    code, got = plan(tmp_path, ORDINARY, now=f"{MON}T10:40:30", days=1)
    assert [p["start"][11:19] for p in day(got, MON)["place"]] == ["10:40:00", "14:00:00"], day(got, MON)


# --- review round 2 (2026-12-01) ---------------------------------------------------------------------------------------

def test_a_copy_of_the_agents_own_hold_is_that_hold(tmp_path):
    """The round-1 copy rule took no copy of an entry that takes no time, the agent's holds among them, so a calendar
    that mirrors the shield's holds as `Busy` read every held window as the principal's own and left nothing to plan."""
    shield = [event(MON, "09:00", "10:00", "Design review", [ME, "b@example.com"]), event(MON, "09:00", "10:00", "Busy", calendar="home"),
              event(MON, "10:00", "17:00", "Hold"), event(MON, "10:00", "17:00", "Busy", calendar="home")]
    code, got = plan(tmp_path, shield, days=1)
    monday = day(got, MON)
    assert monday["taken_minutes"] == 60 and spans(monday["place"]) == [("10:00", "13:00")] and got["copies"] == 2, monday
    held = [{"start": {"date": TUE}, "end": {"date": WED}, "summary": "Hold", "transparency": "opaque", "calendar": "work"},
            {"start": {"date": TUE}, "end": {"date": WED}, "summary": "Busy", "transparency": "opaque", "calendar": "home"}]
    code, got = plan(tmp_path, held, days=2)
    assert day(got, TUE)["status"] == "met", day(got, TUE)


def test_a_meeting_twice_on_one_day_is_no_cause_of_a_recurring_shortfall(tmp_path):
    twice = [event(MON, "09:00", "11:00", "Interview", [ME, "candidate@example.org"]), event(MON, "11:00", "14:00", "Workshop", [ME, "a@example.com"]),
             event(MON, "14:00", "17:00", "Interview", [ME, "candidate@example.org"]), event(TUE, "09:00", "17:00", "Board", [ME, "chief@example.com"])]
    code, got = plan(tmp_path, twice, days=2)
    assert [r["days"] for r in got["recurring"]] == [[MON, TUE]] and got["causes"] == [], got


# --- not shown enough ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("why, kwargs", [
    ("execution_time.daily_minutes", {"config": {k: v for k, v in CONFIG.items() if k != "execution_time"}}),
    ("holds", {"config": {**CONFIG, "execution_time": {**CONFIG["execution_time"], "title": "hold"}}}),
    ("plain word", {"config": {**CONFIG, "calendar_guardian": {**CONFIG["calendar_guardian"], "personal_markers": ["training"]}}}),
    ("the token expired", {"calendars": [{"id": "work", "read": True}, {"id": "home", "read": False, "error": "the token expired"}]}),
    ("does not cover", {"window": ("2026-11-16", "2026-11-18")}),
    ("today or later", {"start": "2026-11-12"}),
    ("lists no calendars", {"calendars": []}),
    ("preferences", {"config": None}),
])
def test_it_refuses_to_plan_what_it_was_not_shown(tmp_path, why, kwargs):
    code, said = plan(tmp_path, ORDINARY, **kwargs)
    assert code == 2 and isinstance(said, str) and why in said, said
