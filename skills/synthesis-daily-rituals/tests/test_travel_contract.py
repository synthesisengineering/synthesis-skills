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


def checked(tmp_path: Path, cross: bool) -> tuple[int, Path]:
    prefs, events, given, out = (tmp_path / name for name in ("prefs.json", "events.json", "arranged.json", "travel.json"))
    prefs.write_text(json.dumps({"timezone": "America/New_York", "travel_policy": POLICY}), encoding="utf-8")
    events.write_text(json.dumps({"window": {"from": DAY, "through": "2026-12-07"}, "events": [DINNER, RIDE, HOME]}), encoding="utf-8")
    given.write_text(json.dumps(CROSS), encoding="utf-8")
    done = subprocess.run([sys.executable, str(CHECKER), "--events", str(events), "--config", str(prefs), "--today", DAY,
                           "--json", *(["--arranged", str(given)] if cross else [])], capture_output=True, text=True)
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
