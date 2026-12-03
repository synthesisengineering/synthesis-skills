"""A ritual is not recorded while a calendar conflict it should carry is dropped from the day's plan.

The operations seat's report of 2026-12-02 (A62): a Monday plan named an overlap between a Wednesday workshop and the
principal's standing 1:1, in prose. Both stayed on the calendar, he told the other person a minute before the start,
and the Wednesday brief showed nothing open for the missed meeting. A workspace can now turn the conflict check on
(`"conflict_check": {"store": "<its readiness folder>"}`): `ritual_state.py record` then reads the conflict ledger
(synthesis-chief-of-staff's `conflicts.py`) and refuses while its last scan predates the inventory's latest read, while
an unsettled conflict is missing from the day's plan, has no recommended disposition, is past its start with its day
read only before it, or was missed with a side left without its disposition; a clean record past a decision deadline
nobody met is refused, and a partial one names it. With `--store`, `meeting_briefs.py` carries each unsettled conflict
into the brief. Every person, meeting and date here is invented. Committed before the change.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ritual_state  # noqa: E402

REFERENCES = SCRIPTS.parent / "references"
COS = SCRIPTS.parents[1] / "synthesis-chief-of-staff"
OCCURRENCES, CONFLICTS, BRIEFS = COS / "scripts" / "occurrences.py", COS / "scripts" / "conflicts.py", SCRIPTS / "meeting_briefs.py"
PREFS = {"timezone": "America/New_York", "principal_addresses": ["pat@example.com"],
         "working_hours": {"start": "09:00", "end": "17:00"}, "meeting_defaults": {"minimum_notice_hours": 24},
         "calendar_guardian": {"holds": {"title": "Hold"}, "personal_markers": ["#reserved"]}}
WORK = {"id": "pat@example.com", "read": True, "timeZone": "America/New_York"}
MON, TUE, WED, THU, FRI = "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"
WEEKLY_KEY, WORKSHOP_KEY = "pat@example.com|pc-weekly_20261216", "pat@example.com|ws-1216"


def at(day: str, hhmm: str) -> dict:
    return {"dateTime": f"{day}T{hhmm}:00-05:00", "timeZone": "America/New_York"}


def attendee(name: str, email: str, answer: str = "accepted", **more) -> dict:
    return {"email": email, "displayName": name, "responseStatus": answer, **more}


ME = {"email": "pat@example.com", "displayName": "Pat Example", "self": True, "responseStatus": "accepted"}
WORKSHOP = {"id": "ws-1216", "summary": "Pricing workshop", "start": at(WED, "10:30"), "end": at(WED, "12:30"), "calendar": "pat@example.com",
            "status": "confirmed", "iCalUID": "ws-1216@partner.example", "organizer": {"email": "morgan@partner.example", "displayName": "Morgan Hale"},
            "attendees": [ME, attendee("Morgan Hale", "morgan@partner.example", organizer=True), attendee("Riley Chen", "riley@partner.example"),
                          attendee("Jordan Park", "jordan@example.com")]}
WEEKLY = {"id": "pc-weekly_20261216", "summary": "Pat / Casey weekly", "start": at(WED, "10:30"), "end": at(WED, "11:00"),
          "calendar": "pat@example.com", "status": "confirmed", "iCalUID": "pc-weekly@example.com", "recurringEventId": "pc-weekly",
          "originalStartTime": at(WED, "10:30"), "organizer": {"email": "pat@example.com", "self": True},
          "attendees": [ME, attendee("Casey Lee", "casey@example.com")]}
BUDGET = {"id": "bs-1217", "summary": "Budget sync", "start": at(THU, "09:30"), "end": at(THU, "10:00"), "calendar": "pat@example.com",
          "status": "confirmed", "iCalUID": "bs-1217@example.com", "organizer": {"email": "pat@example.com", "self": True},
          "attendees": [ME, attendee("Alex Kim", "alex@example.com")]}


def week(first: str = MON, through: str = "2026-12-23") -> dict:
    return {"window": {"from": first, "through": through}, "calendars": [WORK], "events": [WEEKLY, WORKSHOP, BUDGET]}


class Seat:
    """One workspace: its private records (readiness folder, plans, prep packs), its ritual settings and the
    principal's preferences, in a home of the test's own."""

    def __init__(self, tmp_path: Path, monkeypatch, check=None):
        self.tmp, self.monkeypatch = tmp_path, monkeypatch
        self.home = tmp_path / "home"
        prefs = self.home / ".synthesis" / "chief-of-staff" / "preferences.json"
        prefs.parent.mkdir(parents=True)
        prefs.write_text(json.dumps(PREFS), encoding="utf-8")
        self.store, self.plans, self.packs = (tmp_path / "knowledge" / name for name in ("meeting-readiness", "daily-plans", "meeting-preps"))
        self.plans.mkdir(parents=True)
        self.packs.mkdir(parents=True)
        self.state = tmp_path / "state"
        self.state.mkdir()
        setting = {"conflict_check": {"store": str(self.store)}} if check is None else {"conflict_check": check} if check is not False else {}
        (self.state / "config.json").write_text(json.dumps({"workspaces": {"desk": {"plans_dirs": [str(self.plans)], **setting}}}),
                                                encoding="utf-8")
        monkeypatch.setenv("HOME", str(self.home))
        monkeypatch.setenv("RITUAL_STATE_DIR", str(self.state))
        self.reads = 0

    def run(self, script: Path, *args) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True,
                              env={**os.environ, "HOME": str(self.home), "TZ": "America/New_York"})

    def reconcile(self, read: dict, now: str, trigger: str = "day-start", code: int = 0) -> Path:
        """A read saved with the time it was made, as the rituals save one, then reconciled (2: a calendar not read)."""
        self.reads += 1
        path = self.tmp / f"read-{self.reads}.json"
        path.write_text(json.dumps({"read_at": f"{now}:00-05:00", **read}), encoding="utf-8")
        done = self.run(OCCURRENCES, "reconcile", "--store", self.store, "--read", path, "--trigger", trigger, "--now", now)
        assert done.returncode == code, done.stderr
        return path

    def conflicts(self, command: str, *args, codes=(0, 1)) -> dict:
        done = self.run(CONFLICTS, command, "--store", self.store, "--by", "ops-seat", *args, "--json")
        assert done.returncode in codes and done.stdout.startswith("{"), (done.returncode, done.stdout, done.stderr)
        return json.loads(done.stdout)

    def scan(self, now: str, read=None) -> list:
        """The scan after a reconcile, given the read it follows, as the rituals run it."""
        return self.conflicts("scan", "--now", now, *(["--read", read] if read else []))["conflicts"]

    def plan(self, day: str, *ids: str) -> None:
        """The day's plan, carrying the conflicts named, each put as a choice with its consequences and recommendation."""
        body = "".join(f"### Wed 10:30: Pat / Casey weekly overlaps the Pricing workshop\n**Conflict:** {cid}\n"
                       "**Option A:** Move this week's Pat / Casey weekly to Thu 10:00-10:30; asks Casey Lee\n"
                       "**Option B:** Decline this occurrence of the Pricing workshop; moves no one\n"
                       "**Consequences:** A asks Casey to move a day later; B loses two hours of the workshop.\n"
                       "**Recommendation:** **A**: the standing 1:1 moves more easily than a one-off workshop.\n\n" for cid in ids)
        (self.plans / f"{day}.md").write_text(f"# Daily Action Plan — {day}\n\n" + (
            f"## Calendar conflicts: needs your attention\n\n{body}" if ids else "") + "## Priority Tasks\n\nNothing else today.\n",
                                              encoding="utf-8")

    def record(self, day: str, now: str, *extra, direction: str = "day-start"):
        if not (self.plans / f"{day}.md").exists():
            self.plan(day)  # a day with a plan, so the deadline sweep covers it whole
        self.monkeypatch.setattr(ritual_state, "today", lambda: date.fromisoformat(day))
        self.monkeypatch.setattr(ritual_state, "now", lambda: datetime.fromisoformat(f"{now}-05:00"))
        try:
            return ritual_state.main(["record", "--direction", direction, "--workspace", "desk", "--date", day, *extra]), ""
        except SystemExit as exc:
            return 1, str(exc)

    def history(self) -> str:
        log = self.state / "history.jsonl"
        return log.read_text(encoding="utf-8") if log.exists() else ""

    def monday(self) -> str:
        """Monday's day-start: the read, the scan and the proposal; the conflict's id."""
        read = self.reconcile(week(), f"{MON}T09:05")
        cid = self.scan(f"{MON}T09:06")[0]["id"]
        self.conflicts("propose", "--conflict", cid, "--side", WEEKLY_KEY, "--action", "move", "--start", f"{THU}T10:00",
                       "--end", f"{THU}T10:30", "--read", read, "--why", "the standing 1:1 moves more easily", "--now", f"{MON}T09:10")
        return cid


@pytest.fixture
def seat(tmp_path, monkeypatch):
    return Seat(tmp_path, monkeypatch)


def test_a_workspace_that_has_not_turned_the_check_on_records_as_before(tmp_path, monkeypatch, capsys):
    off = Seat(tmp_path, monkeypatch, check=False)
    off.reconcile(week(), f"{MON}T09:05")  # a conflict on the calendar, and no scan
    code, refusal = off.record(MON, f"{MON}T09:30")
    assert code == 0, refusal
    assert "conflicts" not in capsys.readouterr().out and '"workspace":"desk"' in off.history()


@pytest.mark.parametrize("check", [True, {"store": ""}, {"store": "relative/meeting-readiness"}, {"folder": "/elsewhere"}])
def test_a_setting_that_names_no_readiness_folder_from_a_fixed_place_is_refused(tmp_path, monkeypatch, check):
    odd = Seat(tmp_path, monkeypatch, check=check)
    code, refusal = odd.record(MON, f"{MON}T09:30")
    assert code != 0 and "conflict_check" in refusal and odd.history() == ""


def test_with_the_check_on_a_record_needs_a_scan_of_the_inventorys_latest_read(seat):
    seat.reconcile(week(), f"{MON}T09:05")
    code, refusal = seat.record(MON, f"{MON}T09:30")
    assert code != 0 and "conflicts.py scan" in refusal and seat.history() == ""
    cid = seat.monday()
    seat.plan(MON, cid)
    code, refusal = seat.record(MON, f"{MON}T09:30")
    assert code == 0, refusal
    seat.reconcile(week(), f"{MON}T11:00", trigger="sweep")  # the same read again records nothing: the scan still covers it
    code, refusal = seat.record(MON, f"{MON}T11:05", direction="midday")
    assert code == 0, refusal
    budget = {**BUDGET, "start": at(THU, "09:00"), "end": at(THU, "09:30")}
    seat.reconcile({**week(), "events": [WEEKLY, WORKSHOP, budget]}, f"{MON}T12:00", trigger="sweep")  # a change since the scan
    code, refusal = seat.record(MON, f"{MON}T12:05", direction="midday")
    assert code != 0 and "conflicts.py scan" in refusal


def test_an_unsettled_conflict_the_plan_does_not_carry_or_that_has_no_proposal_is_refused_by_its_id(seat, capsys):
    seat.reconcile(week(), f"{MON}T09:05")
    cid = seat.scan(f"{MON}T09:06")[0]["id"]
    seat.plan(MON)  # the plan names no conflict
    code, refusal = seat.record(MON, f"{MON}T09:30")
    assert code != 0 and cid in refusal and "not carried" in refusal and "conflicts.py propose" in refusal
    seat.plan(MON, cid)
    code, refusal = seat.record(MON, f"{MON}T09:30")
    assert code != 0 and "conflicts.py propose" in refusal  # carried, and still no recommended disposition
    assert seat.history() == ""
    read = seat.tmp / "read-1.json"
    seat.conflicts("propose", "--conflict", cid, "--side", WEEKLY_KEY, "--action", "move", "--start", f"{THU}T10:00",
                   "--end", f"{THU}T10:30", "--read", read, "--why", "the standing 1:1 moves more easily", "--now", f"{MON}T09:10")
    code, refusal = seat.record(MON, f"{MON}T09:30")
    assert code == 0, refusal
    assert "conflicts: 1 unsettled, each carried in today's plan" in capsys.readouterr().out


def test_past_its_decision_deadline_with_no_decision_only_a_partial_record_stands_and_says_so(seat, capsys):
    cid = seat.monday()
    seat.reconcile(week(TUE), f"{TUE}T07:30")
    seat.scan(f"{TUE}T07:31")
    seat.plan(TUE, cid)
    code, refusal = seat.record(TUE, f"{TUE}T11:00", direction="day-sweep")  # the deadline was 10:30 and nobody decided
    assert code != 0 and cid in refusal and "past its decision deadline" in refusal and "--outcome partial" in refusal
    code, refusal = seat.record(TUE, f"{TUE}T11:00", "--outcome", "partial", direction="day-sweep")
    assert code == 0, refusal
    assert "1 past its decision deadline" in capsys.readouterr().out


def test_a_conflict_past_its_start_whose_day_was_read_only_before_it_is_refused_until_it_is_read_again(seat):
    cid = seat.monday()
    morning = seat.reconcile(week(WED), f"{WED}T07:30")
    seat.scan(f"{WED}T07:31", morning)
    seat.plan(WED, cid)
    code, refusal = seat.record(WED, f"{WED}T11:01", direction="midday")  # 10:30 has passed; the last read was at 07:30
    assert code != 0 and cid in refusal and "read" in refusal and "again" in refusal


def test_a_stale_conflicts_refusal_names_read_at_which_a_read_saved_without_it_lacks(seat):
    """Review round 2, R8: the refusal said only to read the day again, reconcile it and run the scan; a read saved
    without its read_at proves nothing after a start, so the same refusal came back with nothing to say why."""
    cid = seat.monday()
    morning = seat.reconcile(week(WED), f"{WED}T07:30")
    seat.scan(f"{WED}T07:31", morning)
    seat.plan(WED, cid)
    bare = seat.tmp / "read-bare.json"
    bare.write_text(json.dumps(week(WED)), encoding="utf-8")  # Wednesday read again at 11:00, saved without the time it was made
    done = seat.run(OCCURRENCES, "reconcile", "--store", seat.store, "--read", bare, "--trigger", "sweep", "--now", f"{WED}T11:00")
    assert done.returncode == 0, done.stderr
    assert [c["stale"] for c in seat.conflicts("scan", "--now", f"{WED}T11:00", "--read", bare, codes=(2,))["conflicts"]] == [True]
    code, refusal = seat.record(WED, f"{WED}T11:01", direction="midday")
    assert code != 0 and cid in refusal and "past its start" in refusal and "read_at" in refusal


def test_a_missed_overlap_keeps_a_clean_record_waiting_on_each_sides_disposition_and_a_partial_one_names_them(seat, capsys):
    """Review round 1, blocker 3 (probes B, B2): with the principal still in the workshop nothing true can be said of it
    yet, and a partial mid-day sync or day-end was refused as well. A clean record waits for each side's disposition; a
    partial one stands and names each side still owed."""
    cid = seat.monday()
    sweep = seat.reconcile(week(WED, THU), f"{WED}T11:05", trigger="sweep")
    assert seat.scan(f"{WED}T11:06", sweep)[0]["state"] == "missed"
    seat.plan(WED, cid)
    code, refusal = seat.record(WED, f"{WED}T11:10", direction="day-sweep")
    assert code != 0 and "Pat / Casey weekly" in refusal and "Pricing workshop" in refusal and "let go" in refusal
    assert "--outcome partial" in refusal
    seat.conflicts("propose", "--conflict", cid, "--side", WEEKLY_KEY, "--action", "move", "--start", f"{THU}T10:00",
                   "--end", f"{THU}T10:30", "--read", sweep, "--why", "the replacement Pat promised Casey", "--now", f"{WED}T11:20")
    capsys.readouterr()
    code, refusal = seat.record(WED, f"{WED}T15:00", "--outcome", "partial", direction="midday")  # the workshop's fate unknown
    assert code == 0, refusal
    assert "owed a disposition: Pricing workshop" in capsys.readouterr().out
    code, refusal = seat.record(WED, f"{WED}T18:10", "--outcome", "partial", direction="day-end")
    assert code == 0, refusal
    code, refusal = seat.record(WED, f"{WED}T18:11", direction="day-end")
    assert code != 0 and "Pricing workshop" in refusal and "Pat / Casey weekly" not in refusal  # only the side still owed
    seat.conflicts("step", "--conflict", cid, "--step", "attended", "--side", WORKSHOP_KEY, "--now", f"{WED}T18:20",
                   "--evidence", "Pat, Wed 18:20: 'I was in the workshop the whole time.'")
    code, refusal = seat.record(WED, f"{WED}T18:21", direction="day-end")
    assert code == 0, refusal  # the replacement is under way and still carried: it is open until Casey confirms it


def test_a_missed_sides_replacement_whose_time_passed_unapproved_keeps_a_clean_record_from_standing(seat):
    """Review round 1, should-fix E (probe E): the weekly's replacement, proposed for Thursday 10:00 and never approved,
    let Friday's day-start record clean. Its time passed with it not on the calendar: past its deadline."""
    cid = seat.monday()
    sweep = seat.reconcile(week(WED, THU), f"{WED}T11:05", trigger="sweep")
    seat.scan(f"{WED}T11:06", sweep)
    seat.conflicts("step", "--conflict", cid, "--step", "attended", "--side", WORKSHOP_KEY, "--now", f"{WED}T12:40",
                   "--evidence", "Pat, Wed 12:40: 'I was in the workshop.'")
    seat.conflicts("propose", "--conflict", cid, "--side", WEEKLY_KEY, "--action", "move", "--start", f"{THU}T10:00",
                   "--end", f"{THU}T10:30", "--read", sweep, "--why", "the replacement Pat promised Casey", "--now", f"{WED}T12:45")
    friday = seat.reconcile({"window": {"from": FRI, "through": "2026-12-24"}, "calendars": [WORK], "events": []}, f"{FRI}T07:30")
    seat.scan(f"{FRI}T07:31", friday)
    seat.plan(FRI, cid)
    code, refusal = seat.record(FRI, f"{FRI}T07:40")
    assert code != 0 and cid in refusal and "has passed" in refusal and "--outcome partial" in refusal
    code, refusal = seat.record(FRI, f"{FRI}T07:40", "--outcome", "partial")
    assert code == 0, refusal


def test_a_day_whose_calendar_could_not_be_read_records_partial_and_never_clean(seat):
    """Review round 1, blocker 4 (probe K): the connector failed on Tuesday morning; the seat reconciled the failed read
    and scanned, and even a partial day-start was refused, since the record wanted a successful read of the day. A scan of
    the day's reconciled read stands for the day, and the calendar not read refuses a clean record alone."""
    quiet = {"window": {"from": MON, "through": "2026-12-23"}, "calendars": [WORK], "events": [BUDGET]}
    monday = seat.reconcile(quiet, f"{MON}T07:30")
    seat.scan(f"{MON}T07:31", monday)
    seat.plan(MON)
    assert seat.record(MON, f"{MON}T07:40")[0] == 0
    failed = {"window": {"from": TUE, "through": "2026-12-23"}, "events": [],
              "calendars": [{**WORK, "read": False, "error": "the connector's token expired"}]}
    tuesday = seat.reconcile(failed, f"{TUE}T07:30", code=2)  # a calendar not read: the report still prints
    seat.conflicts("scan", "--now", f"{TUE}T07:31", "--read", tuesday, codes=(2,))
    seat.plan(TUE)
    code, refusal = seat.record(TUE, f"{TUE}T07:40")
    assert code != 0 and "token expired" in refusal and "--outcome partial" in refusal
    code, refusal = seat.record(TUE, f"{TUE}T07:40", "--outcome", "partial")
    assert code == 0, refusal


def test_a_close_written_the_next_morning_is_judged_by_the_conflicts_known_by_that_days_end(seat):
    """Review round 1, should-fix D (probes D, D2): Wednesday's close written on Thursday morning was judged by the ledger
    and the clock as they stood then, so a conflict Thursday's day-start first found had to be in Wednesday's plan before
    even a partial close recorded. A past day is judged by what was known by its end."""
    quiet = {"window": {"from": WED, "through": "2026-12-24"}, "calendars": [WORK], "events": [BUDGET]}
    wednesday = seat.reconcile(quiet, f"{WED}T07:30")
    seat.scan(f"{WED}T07:31", wednesday)
    seat.plan(WED)
    assert seat.record(WED, f"{WED}T07:40")[0] == 0
    pitch = {**BUDGET, "id": "pp-1218", "summary": "Partner pitch", "start": at(FRI, "11:00"), "end": at(FRI, "12:00"),
             "iCalUID": "pp-1218@example.com", "attendees": [ME, attendee("Ivy Chen", "ivy@partner.example")]}
    board = {**BUDGET, "id": "bp-1218", "summary": "Board prep", "start": at(FRI, "11:30"), "end": at(FRI, "12:30"),
             "iCalUID": "bp-1218@example.com", "attendees": [ME, attendee("Ari Shah", "ari@example.com")]}
    thursday = seat.reconcile({**quiet, "window": {"from": THU, "through": "2026-12-24"}, "events": [BUDGET, pitch, board]}, f"{THU}T07:30")
    assert seat.scan(f"{THU}T07:31", thursday)  # found this morning, after Wednesday ended
    code, refusal = seat.record(WED, f"{THU}T08:00", direction="day-end")  # Wednesday's close, written Thursday morning
    assert code == 0, refusal


def test_a_close_written_the_next_morning_still_carries_a_conflict_known_by_that_days_end(seat):
    cid = seat.monday()
    tuesday = seat.reconcile(week(TUE), f"{TUE}T07:30")
    seat.scan(f"{TUE}T07:31", tuesday)
    seat.plan(TUE)  # Tuesday's plan drops the conflict known since Monday
    wednesday = seat.reconcile(week(WED), f"{WED}T07:30")
    seat.scan(f"{WED}T07:31", wednesday)
    code, refusal = seat.record(TUE, f"{WED}T08:00", "--outcome", "partial", direction="day-end")
    assert code != 0 and cid in refusal and "not carried" in refusal
    seat.plan(TUE, cid)
    code, refusal = seat.record(TUE, f"{WED}T08:00", "--outcome", "partial", direction="day-end")
    assert code == 0, refusal


def test_a_close_recorded_after_midnight_counts_the_read_of_its_own_day(seat):
    """Review round 1, should-fix D (probe I): Wednesday's close recorded at 00:20 on Thursday, its last read Wednesday at
    17:00, was refused clean for a calendar last read before today."""
    quiet = {"window": {"from": WED, "through": "2026-12-24"}, "calendars": [WORK], "events": [BUDGET]}
    wednesday = seat.reconcile(quiet, f"{WED}T17:00", trigger="day-close")
    seat.scan(f"{WED}T17:01", wednesday)
    seat.plan(WED)
    code, refusal = seat.record(WED, f"{THU}T00:20", direction="day-end")
    assert code == 0, refusal


def test_a_close_written_after_its_day_records_partial_over_an_overlap_that_began_after_the_days_last_read(seat, capsys):
    """Review round 2, the blocker (probes R1, R1b): judged by what was known by its end, a day whose overlap began after
    its last read stays past its start with its day read only before it, and the read made after midnight that the
    refusal asked for is left out of that day; nothing let even a partial close record. After its day, that holds back
    only a clean close, and a partial one names it."""
    cid = seat.monday()
    seat.conflicts("step", "--conflict", cid, "--step", "approved", "--now", f"{MON}T10:00", "--evidence", "Pat, Mon 10:00: 'yes'")
    morning = seat.reconcile(week(WED, THU), f"{WED}T07:30")  # the day's last read, before the 10:30 start
    seat.scan(f"{WED}T07:31", morning)
    seat.plan(WED, cid)
    assert seat.record(WED, f"{WED}T07:40")[0] == 0
    again = seat.reconcile(week(WED, THU), f"{THU}T08:00", trigger="sweep")  # Wednesday read again on Thursday, as asked
    seat.scan(f"{THU}T08:01", again)
    capsys.readouterr()
    code, refusal = seat.record(WED, f"{THU}T08:05", "--outcome", "partial", direction="day-end")
    assert code == 0, refusal
    assert f"by that day's end: {cid} past its start" in capsys.readouterr().out
    code, refusal = seat.record(WED, f"{THU}T08:06", direction="day-end")
    assert code != 0 and cid in refusal and "past its start" in refusal and "--outcome partial" in refusal


def test_a_close_recorded_after_midnight_records_partial_over_an_overlap_that_began_after_the_days_last_read(seat):
    cid = seat.monday()
    seat.conflicts("step", "--conflict", cid, "--step", "approved", "--now", f"{MON}T10:00", "--evidence", "Pat, Mon 10:00: 'yes'")
    morning = seat.reconcile(week(WED, THU), f"{WED}T07:30")
    seat.scan(f"{WED}T07:31", morning)
    seat.plan(WED, cid)
    late = seat.reconcile(week(WED, THU), f"{THU}T00:15", trigger="sweep")  # Wednesday read again at a quarter past midnight
    seat.scan(f"{THU}T00:16", late)
    code, refusal = seat.record(WED, f"{THU}T00:20", "--outcome", "partial", direction="day-end")
    assert code == 0, refusal


def test_a_close_written_after_its_day_records_partial_over_a_conflict_proposed_after_midnight(seat, capsys):
    """Review round 2, the blocker (probe R2): a conflict an invitation brought at 21:00, proposed at 07:50 the next
    morning, had no recommended disposition by its day's end, and the proposal that would give it one was left out."""
    quiet = {"window": {"from": WED, "through": "2026-12-24"}, "calendars": [WORK], "events": [BUDGET]}
    wednesday = seat.reconcile(quiet, f"{WED}T07:30")
    seat.scan(f"{WED}T07:31", wednesday)
    seat.plan(WED)
    assert seat.record(WED, f"{WED}T07:40")[0] == 0
    pitch = {**BUDGET, "id": "pp-1218", "summary": "Partner pitch", "start": at(FRI, "11:00"), "end": at(FRI, "12:00"),
             "iCalUID": "pp-1218@example.com", "attendees": [ME, attendee("Ivy Chen", "ivy@partner.example")]}
    board = {**BUDGET, "id": "bp-1218", "summary": "Board prep", "start": at(FRI, "11:30"), "end": at(FRI, "12:30"),
             "iCalUID": "bp-1218@example.com", "attendees": [ME, attendee("Ari Shah", "ari@example.com")]}
    invited = seat.reconcile({**quiet, "events": [BUDGET, pitch, board]}, f"{WED}T21:00", trigger="invitation")
    cid = seat.scan(f"{WED}T21:01", invited)[0]["id"]
    seat.plan(WED, cid)
    seat.conflicts("propose", "--conflict", cid, "--side", "pat@example.com|bp-1218", "--action", "move", "--start",
                   "2026-12-21T10:00", "--end", "2026-12-21T11:00", "--read", invited, "--why", "the prep can move", "--now", f"{THU}T07:50")
    capsys.readouterr()
    code, refusal = seat.record(WED, f"{THU}T08:00", "--outcome", "partial", direction="day-end")
    assert code == 0, refusal
    assert f"by that day's end: {cid} no recommended disposition" in capsys.readouterr().out


def test_day_end_puts_a_conflict_found_at_the_close_in_the_plan_the_record_reads(seat):
    """Review round 1, should-fix C (probe C): day-end.md put a conflict found at the close "in tomorrow's plan", while the
    record reads the plan of the day being closed, so following the reference was refused. The reference names the plan
    of the day being closed, which the record reads; the next day-start carries the conflict on."""
    text = (REFERENCES / "day-end.md").read_text(encoding="utf-8")
    assert "stands in tomorrow's plan" not in text and "in the plan of the day being closed" in text
    pitch = {**BUDGET, "id": "pp-1218", "summary": "Partner pitch", "start": at(FRI, "11:00"), "end": at(FRI, "12:00"),
             "iCalUID": "pp-1218@example.com", "attendees": [ME, attendee("Ivy Chen", "ivy@partner.example")]}
    board = {**BUDGET, "id": "bp-1218", "summary": "Board prep", "start": at(FRI, "11:30"), "end": at(FRI, "12:30"),
             "iCalUID": "bp-1218@example.com", "attendees": [ME, attendee("Ari Shah", "ari@example.com")]}
    close = seat.reconcile({"window": {"from": THU, "through": "2026-12-24"}, "calendars": [WORK], "events": [BUDGET, pitch, board]},
                           f"{THU}T17:00", trigger="day-close")
    cid = seat.scan(f"{THU}T17:01", close)[0]["id"]
    seat.conflicts("propose", "--conflict", cid, "--side", "pat@example.com|bp-1218", "--action", "move", "--start",
                   "2026-12-21T10:00", "--end", "2026-12-21T11:00", "--read", close, "--why", "the prep can move", "--now", f"{THU}T17:02")
    seat.conflicts("step", "--conflict", cid, "--step", "approved", "--now", f"{THU}T17:05",  # found inside its notice: due at once
                   "--evidence", "Pat, Thu 17:05: 'yes, move the prep to Monday at 10'")
    seat.plan(THU, cid)
    code, refusal = seat.record(THU, f"{THU}T17:10", direction="day-end")
    assert code == 0, refusal


def test_the_wednesday_brief_carries_the_conflict_before_the_start_and_the_owed_replacement_after_it(seat):
    cid = seat.monday()
    morning = seat.reconcile(week(WED, THU), f"{WED}T07:30")
    seat.scan(f"{WED}T07:31")
    brief = seat.run(BRIEFS, "--events", morning, "--packs", seat.packs, "--store", seat.store, "--now", f"{WED}T07:45",
                     "--config", seat.home / ".synthesis" / "chief-of-staff" / "preferences.json")
    assert brief.returncode == 1, brief.stderr  # something waits
    lines = brief.stdout.splitlines()
    assert any(line.startswith("BRIEF") and "Pat / Casey weekly" in line and f"conflict {cid} open" in line for line in lines)
    assert any(line.startswith("OPEN") and cid in line for line in lines)

    sweep = seat.reconcile(week(WED, THU), f"{WED}T11:05", trigger="sweep")  # unchanged since 07:30: the scan is given it
    seat.scan(f"{WED}T11:06", sweep)
    late = seat.run(BRIEFS, "--events", sweep, "--packs", seat.packs, "--store", seat.store, "--now", f"{WED}T11:06",
                    "--config", seat.home / ".synthesis" / "chief-of-staff" / "preferences.json", "--json")
    found = json.loads(late.stdout)
    assert late.returncode == 1 and [c["id"] for c in found["conflicts"]] == [cid] and found["conflicts"][0]["state"] == "missed"
    text = seat.run(BRIEFS, "--events", sweep, "--packs", seat.packs, "--store", seat.store, "--now", f"{WED}T11:06",
                    "--config", seat.home / ".synthesis" / "chief-of-staff" / "preferences.json").stdout
    assert any(line.startswith("MISSED") and cid in line and "Pat / Casey weekly" in line for line in text.splitlines())


def test_the_rituals_references_carry_the_scan_the_plan_section_and_the_record_check():
    def read(name: str) -> str:
        return (REFERENCES / name).read_text(encoding="utf-8")
    for name in ("procedure.md", "day-start.md", "day-end.md", "day-sweep.md", "weekly-and-longer.md"):
        assert "conflicts.py scan" in read(name), name
    assert "conflict" in read("mid-day-and-modes.md").lower()
    assert "Calendar conflicts: needs your attention" in read("plan-format.md")
    scripts = read("scripts.md")
    assert "conflict_check" in scripts and "conflicts:" in scripts
    inventory = (COS / "references" / "forward-inventory.md").read_text(encoding="utf-8")
    for command in ("conflicts.py scan", "conflicts.py propose", "conflicts.py step", "conflicts.py show"):
        assert command in inventory, command
    example = json.loads((SCRIPTS.parent / "assets" / "ritual-config.example.json").read_text(encoding="utf-8"))
    assert "store" in example["workspaces"]["work"]["conflict_check"]
