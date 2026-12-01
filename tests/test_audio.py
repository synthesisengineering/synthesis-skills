"""Quiet hours for spoken alerts: quiet at work, heard in the evening and at the weekend only while no meeting is on.

The principal asked on 2026-11-20 (BACKLOG A26) for audio alerts to stay quiet in weekday working hours, to play in
the evening and weekend windows only when free/busy shows no meeting under way, to stay quiet whenever the calendar
cannot be read, and to keep the manual mute while adding a timed `audio on`. On-screen reports are unchanged, and
spoken alerts and banners stay a count and a pointer. Each alert decides when it fires. Committed before the module.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from synthesis import audio, cli

ZONE = ZoneInfo("America/New_York")
PREFS = {"timezone": "America/New_York"}
TUESDAY = datetime(2026, 12, 1, tzinfo=ZONE)          # a weekday
SATURDAY = datetime(2026, 12, 5, tzinfo=ZONE)


def at(day: datetime, hour: int, minute: int = 0) -> datetime:
    return day.replace(hour=hour, minute=minute)


@pytest.fixture
def home(tmp_path, monkeypatch):
    """The principal's home folder for the mute flag and the preferences; the synthesis home is the test's own."""
    folder = tmp_path / "home"
    (folder / ".synthesis" / "chief-of-staff").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(folder))
    return folder


def busy(now: datetime, *spans, read=None, frm=None, through=None, not_read=()):
    """Keep a free/busy read as `synthesis audio busy` keeps one."""
    answer = {"timeMin": (frm or now.replace(hour=0, minute=0)).isoformat(),
              "timeMax": (through or now.replace(hour=23, minute=59)).isoformat(),
              "calendars": {"primary": {"busy": [{"start": s.isoformat(), "end": e.isoformat()} for s, e in spans]},
                            **{c: {"errors": [{"reason": "notFound"}]} for c in not_read}}}
    return audio.keep_busy(answer, read or now)


def test_weekday_working_hours_are_quiet(home):
    assert audio.decide(at(TUESDAY, 10), PREFS) == (False, "working hours, 09:00-18:00")


def test_the_evening_plays_on_a_fresh_read_with_no_meeting_now(home):
    now = at(TUESDAY, 19)
    busy(now, (at(TUESDAY, 14), at(TUESDAY, 15)))
    assert audio.decide(now, PREFS) == (True, "the evening window, with no meeting now")


def test_a_meeting_under_way_keeps_the_evening_quiet_until_it_ends(home):
    busy(at(TUESDAY, 19), (at(TUESDAY, 18, 30), at(TUESDAY, 19, 30)))
    assert audio.decide(at(TUESDAY, 19), PREFS) == (False, "in a meeting until 19:30")
    assert audio.decide(at(TUESDAY, 19, 30), PREFS)[0] is True


@pytest.mark.parametrize("now, why", [
    (at(TUESDAY, 19), "the calendar has not been read: quiet until it is"),
    (at(SATURDAY, 11), "the calendar has not been read: quiet until it is"),
])
def test_with_no_calendar_read_every_window_is_quiet(home, now, why):
    assert audio.decide(now, PREFS) == (False, why)


def test_a_stale_read_a_calendar_not_read_or_a_read_that_does_not_cover_now_is_quiet(home):
    now = at(TUESDAY, 20)
    busy(now, read=now - timedelta(minutes=61))
    assert audio.decide(now, PREFS) == (False, "the calendar was last read at 18:59, more than 60 minutes ago")
    busy(now, not_read=("work",))
    assert audio.decide(now, PREFS) == (False, "a calendar could not be read: quiet until it is")
    busy(now, through=at(TUESDAY, 19))
    assert audio.decide(now, PREFS) == (False, "the last calendar read does not cover now")


def test_the_weekend_window_and_outside_every_window(home):
    busy(at(SATURDAY, 11))
    assert audio.decide(at(SATURDAY, 11), PREFS) == (True, "the weekend window, with no meeting now")
    assert audio.decide(at(SATURDAY, 8), PREFS) == (False, "outside the audio windows")
    assert audio.decide(at(TUESDAY, 23), PREFS) == (False, "outside the audio windows")


def test_the_principals_own_windows_are_read_from_the_preferences(home):
    prefs = {"timezone": "America/New_York", "audio": {"working_hours": ["08:00", "17:00"], "evening": ["17:00", "23:00"],
                                                      "freebusy_max_minutes": 90}}
    now = at(TUESDAY, 17, 30)
    busy(now, read=now - timedelta(minutes=80))
    assert audio.decide(now, prefs) == (True, "the evening window, with no meeting now")
    (home / ".synthesis" / "chief-of-staff" / "preferences.json").write_text(json.dumps(prefs), encoding="utf-8")
    assert audio.decide(now) == (True, "the evening window, with no meeting now")


@pytest.mark.parametrize("given", [{"evening": ["22:00", "18:00"]}, {"working_days": "weekdays"}, {"weekend": ["9am", "10pm"]},
                                   {"freebusy_max_minutes": 0}, "loud"])
def test_settings_that_cannot_be_read_are_quiet(home, given):
    now = at(TUESDAY, 19)
    busy(now)
    heard, why = audio.decide(now, {"timezone": "America/New_York", "audio": given})
    assert heard is False and why.startswith("the audio settings cannot be read")


def test_the_mute_flag_mutes_at_any_time_and_the_timed_override_plays_until_it_ends(home):
    now = at(TUESDAY, 15)
    audio.turn_on(at(TUESDAY, 17), now)
    assert audio.decide(now, PREFS) == (True, "audio on until 17:00")
    assert audio.decide(at(TUESDAY, 17, 1), PREFS) == (False, "working hours, 09:00-18:00")  # then the schedule again
    (home / ".synthesis" / "quiet-audio").touch()
    assert audio.decide(now, PREFS) == (False, "mute flag")


def run(*argv) -> tuple[int, str]:
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(["audio", *argv])
    return code, out.getvalue()


def test_audio_on_lifts_the_mute_flag_and_audio_off_sets_it_and_ends_the_override(home):
    flag = home / ".synthesis" / "quiet-audio"
    flag.touch()
    later = (datetime.now(ZONE) + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    (home / ".synthesis" / "chief-of-staff" / "preferences.json").write_text(json.dumps(PREFS), encoding="utf-8")
    code, out = run("on", "--until", later)
    assert code == 0 and not flag.exists() and "the mute flag is lifted" in out and later[-5:] in out
    code, out = run("status")
    assert code == 0 and out.startswith(f"audio: on (audio on until {later[-5:]})")
    code, out = run("off")
    assert code == 0 and flag.exists() and "muted" in out
    code, out = run("status")
    assert code == 1 and out.startswith("audio: quiet (mute flag)")


@pytest.mark.parametrize("until, says", [("2026-01-01T09:00", "has passed"), ("soon", "HH:MM"),
                                         ((datetime.now(ZONE) + timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M"), "at most a day")])
def test_an_override_that_has_passed_is_no_time_or_runs_past_a_day_is_refused(home, until, says, capsys):
    assert cli.main(["audio", "on", "--until", until]) == 2
    assert says in capsys.readouterr().err
    assert not (audio.folder() / "on.json").exists()


def test_end_of_day_is_an_override(home):
    code, out = run("on", "--until", "end-of-day")
    assert code == 0 and "23:59" in out


def test_busy_keeps_busy_times_and_never_a_title(home, tmp_path):
    now = datetime.now(ZONE).replace(second=0, microsecond=0)
    day = now.date().isoformat()
    read = {"window": {"from": day, "through": day}, "calendars": [{"id": "work", "read": True}], "events": [
        {"summary": "Board dinner with the investors", "start": {"dateTime": now.isoformat()},
         "end": {"dateTime": (now + timedelta(hours=1)).isoformat()}},
        {"summary": "Declined call", "start": {"dateTime": now.isoformat()}, "end": {"dateTime": (now + timedelta(hours=1)).isoformat()},
         "attendees": [{"self": True, "responseStatus": "declined"}]},
        {"summary": "Free block", "start": {"dateTime": now.isoformat()}, "end": {"dateTime": (now + timedelta(hours=1)).isoformat()},
         "transparency": "transparent"},
        {"summary": "Holiday", "start": {"date": day}, "end": {"date": day}}]}
    saved = tmp_path / "read.json"
    saved.write_text(json.dumps(read), encoding="utf-8")
    code, out = run("busy", "--read", str(saved))
    assert code == 0 and "kept 1 busy time" in out
    kept = (audio.folder() / "freebusy.json").read_text(encoding="utf-8")
    assert "Board dinner" not in kept and "investors" not in kept and len(json.loads(kept)["busy"]) == 1
    code, out = run("status", "--json")
    state = json.loads(out)
    assert state["freebusy"]["busy_times"] == 1 and state["mute_flag"] is False and state["audio"] is (code == 0)


def test_busy_refuses_what_it_cannot_read(home, tmp_path, capsys):
    saved = tmp_path / "read.json"
    saved.write_text(json.dumps({"events": "none"}), encoding="utf-8")
    assert cli.main(["audio", "busy", "--read", str(saved)]) == 2
    assert "free/busy" in capsys.readouterr().err and not (audio.folder() / "freebusy.json").exists()


def test_an_unreadable_override_or_read_never_plays(home):
    audio.folder().mkdir(parents=True)
    (audio.folder() / "on.json").write_text("{not json", encoding="utf-8")
    (audio.folder() / "freebusy.json").write_text("[]", encoding="utf-8")
    assert audio.decide(at(TUESDAY, 19), PREFS) == (False, "the calendar has not been read: quiet until it is")
    assert audio.decide(at(TUESDAY, 10), PREFS)[0] is False


def test_time_on_the_clock_is_read_in_the_principals_zone(home):
    utc = datetime(2026, 12, 2, 0, 30, tzinfo=timezone.utc)          # 19:30 on Tuesday in New York
    busy(utc.astimezone(ZONE))
    assert audio.decide(utc, PREFS) == (True, "the evening window, with no meeting now")
