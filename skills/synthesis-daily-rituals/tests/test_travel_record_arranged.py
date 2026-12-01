"""The record keeps the travel facts, a way an outside host arranges and the principal confirmed among them.

On 2026-12-01 a seat could not record its morning: the day's dinner and its group ride were an outside organizer's,
and the only way through the travel gate was to edit the host's events or write times that were not theirs. With
the principal's private cross-reference the travel check reads that way from the host's own ride; the record takes
the result as before, holds the arranged ways to the same shape as the rest of the result, says them, and keeps the
facts in the record itself: the result it rests on, the days, the in-person count and each arranged way's real times,
whatever the outcome. Committed before the change to the script.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ritual_state  # noqa: E402

DAY = "2026-12-01"
ARRANGED = {"way": "there", "host": "the organizer", "ride": "Group ride to dinner", "leave": "2026-12-03T18:15",
            "arrive": "2026-12-03T19:00", "overnight": None,
            "confirmed": "2026-12-01 09:40, the principal in chat", "buffer": {"minutes": 0, "reason": "the host's ride arrives at the start"},
            "cross_reference": "/kb/travel/arranged.json"}
DINNER = {"summary": "Dinner for the visiting team", "start": "2026-12-03T19:00:00-05:00", "end": "2026-12-03T21:30:00-05:00",
          "location": "Harbor Room, 88 Pier St, Harbor Town", "lacks": [], "leave": "18:15", "home": "22:45",
          "paid_by": "arranged by the organizer", "arranged": [ARRANGED]}


def result(tmp_path: Path, *events) -> str:
    flagged = sum(bool(e["lacks"]) for e in events)
    saved = tmp_path / "travel.json"
    saved.write_text(json.dumps({"window": {"from": DAY, "through": "2026-12-07"}, "in_person": len(events), "flagged": flagged,
                                 "verdict": "REFUSE" if flagged else "OK", "events": list(events)}), encoding="utf-8")
    return str(saved)


@pytest.fixture
def record(tmp_path, monkeypatch, capsys):
    state = tmp_path / "state"
    state.mkdir()
    (state / "config.json").write_text(json.dumps({"workspaces": {"desk": {"plans_dirs": [], "travel_check": True}}}), encoding="utf-8")

    def run(*extra):
        monkeypatch.setenv("RITUAL_STATE_DIR", str(state))
        monkeypatch.setattr(ritual_state, "today", lambda: date.fromisoformat(DAY), raising=False)
        try:
            code, refusal = ritual_state.main(["record", "--direction", "day-start", "--workspace", "desk", "--date", DAY,
                                               *extra]), ""
        except SystemExit as exc:
            code, refusal = 1, str(exc)
        log = state / "history.jsonl"
        rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
        return code, capsys.readouterr().out, refusal, rows
    return run


def test_a_way_the_host_arranges_is_said_and_its_facts_are_kept_in_the_record(tmp_path, record):
    saved = result(tmp_path, DINNER)
    code, out, refusal, rows = record("--travel", saved)
    assert code == 0, refusal
    assert "travel: 1 in-person event through 2026-12-07, each with its travel" in out
    assert "1 way arranged by its host and confirmed by the principal" in out
    assert "there on 2026-12-03, 18:15 to 19:00, 0 minutes before the start by the principal's exception" in out
    assert rows[-1]["travel"] == {"result": str(Path(saved).resolve()), "through": "2026-12-07", "in_person": 1,
                                  "arranged": [{"start": DINNER["start"], "way": "there", "leave": "2026-12-03T18:15",
                                                "arrive": "2026-12-03T19:00",
                                                "buffer": 0}]}
    assert "the organizer" not in json.dumps(rows[-1])                    # the record keeps times, never the host's name


def test_a_partial_morning_keeps_the_same_facts(tmp_path, record):
    code, _, refusal, rows = record("--travel", result(tmp_path, DINNER), "--outcome", "partial")
    assert code == 0, refusal
    assert rows[-1]["outcome"] == "partial" and rows[-1]["travel"]["arranged"][0]["leave"] == "2026-12-03T18:15"


def test_every_record_of_a_workspace_that_checks_travel_keeps_its_count(tmp_path, record):
    code, _, refusal, rows = record("--travel", result(tmp_path))
    assert code == 0, refusal
    assert rows[-1]["travel"] == {"result": str((tmp_path / "travel.json").resolve()), "through": "2026-12-07", "in_person": 0}


@pytest.mark.parametrize("change", [
    {"confirmed": ""},
    {"way": "sideways"},
    {"leave": "about six"},
    {"leave": "18:15"},                                                   # a time with no day: an overnight way would read wrong
    {"arrive": "2026-12-03T18:00"},                                       # arriving before it leaves
    {"overnight": ""},
    {"buffer": {"minutes": -1, "reason": "x"}},
    {"buffer": {"minutes": 0, "reason": ""}},
    {"host": None},
])
def test_an_arranged_way_that_is_not_the_checks_own_output_is_refused(tmp_path, record, change):
    code, _, refusal, rows = record("--travel", result(tmp_path, dict(DINNER, arranged=[{**ARRANGED, **change}])))
    assert code != 0 and "does not agree with itself" in refusal and rows == []


def test_a_night_the_host_arranges_is_said_with_the_day_the_way_back_arrives(tmp_path, record):
    back = {**ARRANGED, "way": "back", "ride": "Group ride back", "leave": "2026-12-04T10:00", "arrive": "2026-12-04T11:30",
            "buffer": None, "overnight": "the hotel the host booked"}
    code, out, refusal, rows = record("--travel", result(tmp_path, dict(DINNER, home="11:30", arranged=[ARRANGED, back])))
    assert code == 0, refusal
    assert "2 ways arranged by their hosts and confirmed by the principal" in out
    assert "back on 2026-12-04, 10:00 to 11:30, after a night the host arranged" in out
    assert rows[-1]["travel"]["arranged"][1] == {"start": DINNER["start"], "way": "back", "leave": "2026-12-04T10:00",
                                                 "arrive": "2026-12-04T11:30", "overnight": True}
    assert "hotel" not in json.dumps(rows[-1])                            # the record keeps that there was a night, not where
