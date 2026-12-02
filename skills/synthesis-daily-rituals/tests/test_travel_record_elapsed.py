"""An elapsed day's travel is registered as planned, with what cannot be established named, and claims nothing (A60).

On 2026-12-02 an operations seat could not register a real close or day-start: an elapsed event's travel could be
passed only by writing past calendar events again, or by claiming what nobody saw. `travel_check.py` (in
synthesis-chief-of-staff) now registers an event whose travel is over as planned, each fact with its evidence, names
the facts it cannot establish, and claims no actual arrival or attendance. The registrar takes that registration: a
clean outcome over facts not established is refused and a partial one records them, counted; a result that claims the
actual arrival or attendance, registers as elapsed a trip still ahead, or gives a planned fact no evidence is refused,
so a past day's registration never stands for a trip still ahead. The fixtures are made up. Committed before the change
to the script.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
CHECKER = Path(__file__).resolve().parents[2] / "synthesis-chief-of-staff" / "scripts" / "travel_check.py"
sys.path.insert(0, str(SCRIPTS))
import ritual_state  # noqa: E402

DAY, NEXT, LAST = "2026-12-07", "2026-12-08", "2026-12-13"
PLANNED = [{"fact": "there: leave 08:20, arrive 08:45", "evidence": 'the travel block "Travel" from 08:20 to 09:00, its Arrive line'},
           {"fact": "back: leave 10:00, arrive 10:25", "evidence": 'the travel block "Travel" from 10:00 to 10:25'},
           {"fact": "the address: Bell House, 58 Orchard Rd, Example City", "evidence": "the event's location"}]
REVIEW = {"summary": "Review with the design board", "start": f"{DAY}T09:00:00-05:00", "end": f"{DAY}T10:00:00-05:00",
          "location": "Bell House, 58 Orchard Rd, Example City", "lacks": [], "leave": "08:20", "arrive": "08:45", "home": "10:25",
          "elapsed": {"through": f"{DAY}T10:25:00-05:00", "planned": PLANNED, "not_established": [], "actual": None}}
GAPS = ['no exact address: the location reads "Bell House"', "no travel block before it (leave, route, arrive, backup, fare, ticket)"]
UNPLANNED = {"summary": "Review with the design board", "start": f"{DAY}T09:00:00-05:00", "end": f"{DAY}T10:00:00-05:00",
             "location": "Bell House", "lacks": [],
             "elapsed": {"through": f"{NEXT}T00:00:00-05:00", "planned": [], "not_established": GAPS, "actual": None}}


def result(tmp_path: Path, *events) -> str:
    flagged = sum(bool(e["lacks"]) for e in events)
    saved = tmp_path / "travel.json"
    saved.write_text(json.dumps({"window": {"from": DAY, "through": LAST}, "in_person": len(events), "flagged": flagged,
                                 "verdict": "REFUSE" if flagged else "OK", "events": list(events)}), encoding="utf-8")
    return str(saved)


@pytest.fixture
def record(tmp_path, monkeypatch, capsys):
    state = tmp_path / "state"
    state.mkdir()
    (state / "config.json").write_text(json.dumps({"workspaces": {"desk": {"plans_dirs": [], "travel_check": True}}}), encoding="utf-8")

    def run(*extra, now=f"{NEXT}T09:00:00-05:00"):
        monkeypatch.setenv("RITUAL_STATE_DIR", str(state))
        monkeypatch.setattr(ritual_state, "today", lambda: date.fromisoformat(NEXT), raising=False)   # the close, written next morning
        monkeypatch.setattr(ritual_state, "now", lambda: datetime.fromisoformat(now), raising=False)
        try:
            code, refusal = ritual_state.main(["record", "--direction", "day-end", "--workspace", "desk", "--date", DAY, *extra]), ""
        except SystemExit as exc:
            code, refusal = 1, str(exc)
        log = state / "history.jsonl"
        rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
        return code, capsys.readouterr().out, refusal, rows
    return run


def test_an_elapsed_event_planned_whole_is_registered_as_planned_and_the_close_may_be_clean(tmp_path, record):
    code, out, refusal, rows = record("--travel", result(tmp_path, REVIEW))
    assert code == 0, refusal
    assert ("travel: 1 in-person event through 2026-12-13, each with its travel; 1 elapsed, registered as planned (no actual "
            "arrival or attendance established)") in out
    assert rows[-1]["outcome"] == "clean" and rows[-1]["travel"]["elapsed"] == 1 and rows[-1]["travel"]["not_established"] == 0


def test_facts_not_established_close_the_day_as_partial_never_clean(tmp_path, record):
    code, _, refusal, rows = record("--travel", result(tmp_path, UNPLANNED))
    assert code != 0 and rows == []
    assert "2 fact(s) of elapsed in-person events are not established" in refusal and "--outcome partial" in refusal
    assert GAPS[0] in refusal
    code, out, refusal, rows = record("--outcome", "partial", "--travel", result(tmp_path, UNPLANNED))
    assert code == 0, refusal
    assert ("travel: 1 in-person event through 2026-12-13, each ahead with its travel; 1 elapsed, registered as planned (no actual "
            "arrival or attendance established), 2 facts not established") in out
    assert rows[-1]["outcome"] == "partial" and rows[-1]["travel"]["elapsed"] == 1 and rows[-1]["travel"]["not_established"] == 2
    assert "Bell House" not in json.dumps(rows[-1])                       # the record keeps counts, never a name or a place


def test_a_registration_that_claims_the_actual_arrival_is_refused(tmp_path, record):
    claimed = {**REVIEW, "elapsed": {**REVIEW["elapsed"], "actual": {"arrived": "08:47", "evidence": "the principal's watch"}}}
    code, _, refusal, rows = record("--outcome", "partial", "--travel", result(tmp_path, claimed))
    assert code != 0 and rows == []
    assert "actual arrival or attendance" in refusal and "Review with the design board" in refusal


def test_a_trip_still_ahead_is_never_registered_as_elapsed(tmp_path, record):
    code, _, refusal, rows = record("--outcome", "partial", "--travel", result(tmp_path, REVIEW), now=f"{DAY}T10:00:00-05:00")
    assert code != 0 and rows == []
    assert "registers" in refusal and "elapsed" in refusal and "still ahead" in refusal


@pytest.mark.parametrize("change", [
    {"planned": [{"fact": "there: leave 08:20, arrive 08:45", "evidence": ""}]},   # a planned fact with no evidence
    {"planned": [{"fact": "there: arrived 08:45"}]},
    {"not_established": [""]},
    {"planned": "the block"},
    {"through": "2026-12-07T10:25"},                                       # no offset: no moment it can be held to
])
def test_a_registration_that_is_not_the_checks_own_shape_is_refused(tmp_path, record, change):
    odd = {**REVIEW, "elapsed": {**REVIEW["elapsed"], **change}}
    code, _, refusal, rows = record("--outcome", "partial", "--travel", result(tmp_path, odd))
    assert code != 0 and rows == [] and "travel_check.py --json" in refusal, refusal


def test_an_event_registered_as_elapsed_that_still_lacks_its_travel_is_refused(tmp_path, record):
    code, out, refusal, rows = record("--outcome", "partial", "--travel", result(tmp_path, UNPLANNED))
    assert code == 0 and len(rows) == 1 and "1 elapsed, registered as planned" in out, refusal   # the registration alone: the control
    both = {**UNPLANNED, "lacks": ["no travel block after it (leave, route, arrive, backup, fare, ticket)"]}
    code, _, refusal, rows = record("--outcome", "partial", "--travel", result(tmp_path, both))
    assert code != 0 and len(rows) == 1


# --- the checker's own output is what the registrar judges --------------------------------------------------------

CONFIG = {"timezone": "America/New_York",
          "travel_policy": {"block_title": "Travel", "arrive_early_minutes": 15, "local_minutes": 15,
                            "places": [{"label": "Office", "address": "200 Market St, Example City"}]}}
LINES = ("For: Review with the design board\nPaid by: business\nLeave: 08:20 from home\nRoute: on foot along Orchard Rd\n"
         "Arrive: 08:45 at Bell House, 58 Orchard Rd, Example City; 15 minutes before the meeting\nBackup: on foot by Mill St\n"
         "Fare: none\nTicket: none")
EVENTS = [{"summary": "Travel", "start": f"{DAY}T08:20:00-05:00", "end": f"{DAY}T09:00:00-05:00", "description": LINES,
           "organizer": {"email": "me@example.com", "self": True}},
          {"summary": "Review with the design board", "start": f"{DAY}T09:00:00-05:00", "end": f"{DAY}T10:00:00-05:00",
           "location": "Bell House, 58 Orchard Rd, Example City", "description": "Travel: blocks before and after"},
          {"summary": "Travel", "start": f"{DAY}T10:00:00-05:00", "end": f"{DAY}T10:25:00-05:00",
           "description": LINES.replace("Leave: 08:20 from home", "Leave: 10:00 from Bell House").replace(
               "Arrive: 08:45 at Bell House, 58 Orchard Rd, Example City; 15 minutes before the meeting", "Arrive: 10:25 at home")}]
SUPPER = {"summary": "Supper with the authors", "start": f"{DAY}T19:00:00-05:00", "end": f"{DAY}T21:00:00-05:00",
          "location": "The Lantern", "description": "The publisher's table."}


def checked(tmp_path: Path, *events) -> Path:
    prefs, read, out = tmp_path / "prefs.json", tmp_path / "events.json", tmp_path / "travel.json"
    prefs.write_text(json.dumps(CONFIG), encoding="utf-8")
    read.write_text(json.dumps({"window": {"from": DAY, "through": LAST}, "events": list(events)}), encoding="utf-8")
    done = subprocess.run([sys.executable, str(CHECKER), "--events", str(read), "--config", str(prefs), "--from", DAY, "--today", NEXT,
                           "--json"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    out.write_text(done.stdout, encoding="utf-8")
    return out


def test_the_checkers_registration_of_an_elapsed_day_is_what_the_registrar_records(tmp_path, record):
    code, out, refusal, rows = record("--travel", str(checked(tmp_path, *EVENTS)))
    assert code == 0, refusal
    assert "1 elapsed, registered as planned" in out and rows[-1]["travel"]["not_established"] == 0
    code, _, refusal, rows = record("--travel", str(checked(tmp_path, *EVENTS, SUPPER)))
    assert code != 0 and "not established" in refusal and len(rows) == 1  # the supper's travel was never worked out
    code, out, refusal, rows = record("--outcome", "partial", "--travel", str(checked(tmp_path, *EVENTS, SUPPER)))
    assert code == 0, refusal
    assert rows[-1]["travel"]["elapsed"] == 2 and rows[-1]["travel"]["not_established"] == 4
