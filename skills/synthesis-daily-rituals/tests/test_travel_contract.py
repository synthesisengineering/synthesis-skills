"""The travel checker and the ritual registrar say the same thing about the same day, a host's ride included.

On 2026-12-01 a seat's morning met a dinner whose invitation and group ride were both an outside organizer's: the ride
arrives at the official start, the principal chose it, and his own return block carried his Decision line. The
checker (`travel_check.py`, in synthesis-chief-of-staff) refused the dinner, and the registrar (`ritual_state.py
record`) recorded the morning as partial all the same, its summary showing the opening. Here the checker's own output
is what the registrar judges: with the principal's private cross-reference the checker accepts the host's ride and the
registrar records the opening with the travel facts; without it the checker refuses and the registrar refuses the same
result, whether or not the workspace has turned the travel check on. The fixture is made up.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
CHECKER = Path(__file__).resolve().parents[2] / "synthesis-chief-of-staff" / "scripts" / "travel_check.py"
sys.path.insert(0, str(SCRIPTS))
import ritual_state  # noqa: E402

DAY = "2026-12-01"
POLICY = {"home": {"label": "Home", "address": "10 River St, Example City"}, "car": False, "local_minutes": 20,
          "arrive_early_minutes": 15, "latest_return": "23:30", "block_title": "Travel", "online": ["zoom"]}
DINNER = {"summary": "Dinner for the visiting team", "start": f"{DAY}T19:00", "end": f"{DAY}T21:30",
          "location": "Harbor Room, 88 Pier St, Harbor Town", "description": "The organizer's dinner."}
RIDE = {"summary": "Group ride to dinner", "start": f"{DAY}T18:15", "end": f"{DAY}T19:00", "location": "Lobby, 5 Market St, Example City"}
HOME = {"summary": "Travel: home from the dinner", "start": f"{DAY}T22:05", "end": f"{DAY}T23:50", "location": "",
        "description": "For: Dinner for the visiting team\nPaid by: personal\nLeave: 22:05 from Harbor Town station\n"
                       "Route: the 22:15 Harbor line train, Line 1 home\nArrive: 23:50 at Home\nBackup: the 23:15 train\n"
                       "Fare: $11.00\nTicket: the rail app\nDecision: \"home at ten to midnight is fine\", the principal, 09:40"}
CROSS = {"arranged": [{"event": "Dinner for the visiting team", "start": f"{DAY}T19:00", "way": "there", "host": "the organizer",
                       "ride": "Group ride to dinner", "ride_start": f"{DAY}T18:15",
                       "confirmed": "2026-12-01 09:40, the principal: \"I'll ride with them\"",
                       "arrive_buffer_minutes": 0, "buffer_reason": "the group ride arrives at the start, as the principal chose"}]}


def checked(tmp_path: Path, cross: bool, *, rows=None, links=None, now=None) -> tuple[int, Path]:
    prefs, events, given, out = (tmp_path / name for name in ("prefs.json", "events.json", "arranged.json", "travel.json"))
    prefs.write_text(json.dumps({"timezone": "America/New_York", "travel_policy": POLICY}), encoding="utf-8")
    events.write_text(json.dumps({"window": {"from": DAY, "through": "2026-12-07"},
                                 "events": [DINNER, RIDE, HOME] if rows is None else rows}), encoding="utf-8")
    given.write_text(json.dumps(CROSS if links is None else links), encoding="utf-8")
    original = events.read_bytes()
    done = subprocess.run([sys.executable, str(CHECKER), "--events", str(events), "--config", str(prefs), "--today", DAY,
                           "--json", *(["--arranged", str(given)] if cross else []),
                           *(["--now", now] if now else [])], capture_output=True, text=True)
    assert events.read_bytes() == original
    out.write_text(done.stdout, encoding="utf-8")
    return done.returncode, out


@pytest.fixture
def registrar(tmp_path, monkeypatch, capsys):
    def run(settings: dict, *argv):
        state = tmp_path / "state"
        state.mkdir(exist_ok=True)
        (state / "config.json").write_text(json.dumps({"workspaces": {"desk": {"plans_dirs": [], **settings}}}), encoding="utf-8")
        monkeypatch.setenv("RITUAL_STATE_DIR", str(state))
        monkeypatch.setattr(ritual_state, "today", lambda: date.fromisoformat(DAY), raising=False)
        try:
            code, refusal = ritual_state.main(list(argv)), ""
        except SystemExit as exc:
            code, refusal = 1, str(exc)
        return code, capsys.readouterr().out, refusal
    return run


OPENING = ("record", "--direction", "day-start", "--workspace", "desk", "--date", DAY, "--outcome", "partial")


@pytest.mark.parametrize("direction", ["day-start", "midday", "day-end"])
def test_each_ritual_reports_the_named_call_and_latest_departure(tmp_path, registrar, direction):
    route = HOME["description"].replace("the 22:15 Harbor line train, Line 1 home", "rail, 45 minutes door to door")
    back = {**HOME, "start": f"{DAY}T21:30", "end": f"{DAY}T22:15", "description": route}
    call = {"summary": "Design call", "start": f"{DAY}T22:15", "end": f"{DAY}T22:45", "description": "Setup: 10 minutes"}
    code, path = checked(tmp_path, True, rows=[DINNER, RIDE, back, call], now=f"{DAY}T09:00")
    assert code == 1
    status, _, reason = registrar({"travel_check": True}, "record", "--direction", direction, "--workspace", "desk",
                                  "--date", DAY, "--outcome", "clean", "--travel", str(path))
    assert status != 0 and "Design call" in reason and "21:20" in reason
    assert not (tmp_path / "state" / "history.jsonl").exists()


@pytest.mark.parametrize("settings", [{"travel_check": True}, {}])
def test_the_checker_accepts_the_hosts_ride_and_the_registrar_records_the_opening_it_judged(tmp_path, registrar, settings):
    code, result = checked(tmp_path, cross=True)
    assert code == 0, result.read_text(encoding="utf-8")
    verdict = json.loads(result.read_text(encoding="utf-8"))
    assert verdict["verdict"] == "OK" and verdict["events"][0]["leave"] == "18:15" and verdict["events"][0]["home"] == "23:50"
    code, out, refusal = registrar(settings, *OPENING, "--travel", str(result))
    assert code == 0, refusal
    assert "1 way arranged by its host and confirmed by the principal" in out
    code, out, _ = registrar(settings, "query", "summary", "--workspace", "desk", "--today", DAY, "--json")
    view = json.loads(out)
    assert view["workspaces"]["desk"]["last_day_start"]["date"] == DAY
    assert {"workspace": "desk", "date": DAY} in view["open_workdays"]
    record = json.loads((tmp_path / "state" / "history.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert record["outcome"] == "partial" and record["travel"]["arranged"][0]["arrive"] == f"{DAY}T19:00"


@pytest.mark.parametrize("settings", [{"travel_check": True}, {}])
def test_a_result_the_checker_refused_is_never_recorded_over(tmp_path, registrar, settings):
    code, result = checked(tmp_path, cross=False)
    assert code == 1 and json.loads(result.read_text(encoding="utf-8"))["verdict"] == "REFUSE"
    code, _, refusal = registrar(settings, *OPENING, "--travel", str(result))
    assert code != 0 and "lack their travel, so this ritual is not recorded" in refusal
    assert not (tmp_path / "state" / "history.jsonl").exists()            # the registrar says what the checker said


@pytest.mark.parametrize("direction,clock", [("day-start", "08:00"), ("day-end", "21:00")])
@pytest.mark.parametrize("independent", [False, True])
def test_private_outing_and_dinner_evidence_at_both_rituals(tmp_path, registrar, direction, clock, independent):
    day, cal = "2026-12-02", "desk@example.com"

    def event(key, title, start, end, *, own=False, **fields):
        organizer = {"email": cal if own else "host@example.com", "self": own}
        return {"calendar": cal, "id": key, "summary": title, "start": f"{day}T{start}", "end": f"{day}T{end}",
                "organizer": organizer, "transparency": "opaque", **fields}

    program = event("host-day", "Visitor workshop", "09:00", "16:00")
    hold = event("my-hold", "Time reserved for the workshop", "09:00", "16:00", own=True)
    lunch = event("lunch", "Workshop lunch", "12:00", "13:00", location="Cafe, 15 River St, Example City")
    dinner = event("dinner", DINNER["summary"], "19:00", "21:30", location=DINNER["location"])
    going = event("going", "Travel to dinner", "18:10", "18:45", own=True, visibility="private",
                  description="Paid by: personal\nLeave: 18:10 at home\nRoute: Harbor train\nArrive: 18:45 at 88 Pier St\n"
                              "Backup: the ferry\nFare: $11\nTicket: rail app")
    back = event("return", HOME["summary"], "22:05", "23:50", own=True, visibility="private", description=HOME["description"])
    confirmed = {"on": "2026-11-30", "source": "The principal confirmed the plan"}
    walk = {"event": lunch["summary"], "start": lunch["start"], "place": lunch["location"],
            "there": {"from": "the workshop", "minutes": 4}, "back": {"to": "the workshop", "minutes": 4},
            "measured": "the walking route on the map", "confirmed": confirmed,
            "program": {"calendar": cal, "id": program["id"], "on": DAY, "source": "Workshop lunch on the host agenda",
                        "reservation": {"calendar": cal, "id": hold["id"], **confirmed}}}
    pair = {"event": dinner["summary"], "start": dinner["start"], "calendar": cal, "id": dinner["id"],
            "there": {"calendar": cal, "id": going["id"]}, "back": {"calendar": cal, "id": back["id"]}, "confirmed": confirmed}
    rows = [program, hold, lunch, dinner, going, back]
    if independent:
        rows.append(event("other", "Independent team call", "11:58", "12:06", own=True))
    code, path = checked(tmp_path, True, rows=rows, links={"local": [walk], "blocks": [pair]}, now=f"{DAY}T{clock}")
    result = json.loads(path.read_text(encoding="utf-8"))
    assert code == int(independent) and result["flagged"] == int(independent), result
    outcome, _, reason = registrar({"travel_check": True}, "record", "--direction", direction, "--workspace", "desk",
                                   "--date", DAY, "--outcome", "partial" if independent else "clean", "--travel", str(path))
    history = tmp_path / "state" / "history.jsonl"
    if independent:
        assert outcome and "Independent team call" in reason and not history.exists()
    else:
        assert outcome == 0, reason
        record = json.loads(history.read_text(encoding="utf-8"))
        assert (record["direction"], record["outcome"], record["travel"]["in_person"]) == (direction, "clean", 2)
        assert record["travel"]["result"] == str(path.resolve())
