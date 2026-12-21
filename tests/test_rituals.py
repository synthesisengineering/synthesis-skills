"""R5.1 and R1.2: the SessionStart ritual line and the nudge's owed-today answer.

The line reads the append-only ritual log, names no workspace (this session's is
"this workspace", others are counts plus a pointer), and says when no day-start
has been recorded today. The nudge question fails toward nudging.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from synthesis import rituals

ROOT = Path(__file__).resolve().parents[1]
MONDAY = date(2026, 9, 14)


def log(home: Path, *records: dict, config: dict | None = None) -> None:
    folder = home / "rituals"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "history.jsonl").open("a", encoding="utf-8") as handle:
        for r in records:
            handle.write(json.dumps({"ts": "2026-09-14T09:00:00-04:00", **r}) + "\n")
    if config is not None:
        (folder / "config.json").write_text(json.dumps(config), encoding="utf-8")


def rec(direction: str, workspace: str, day: date, **extra) -> dict:
    return {"direction": direction, "workspace": workspace, "date": day.isoformat(), **extra}


def here(tmp_path: Path, monkeypatch, workspace: str = "alpha") -> str:
    monkeypatch.setenv("HOME", str(tmp_path))
    cwd = tmp_path / "workspaces" / workspace / "some-repo"
    cwd.mkdir(parents=True)
    return str(cwd)


def test_no_ritual_ever_recorded_means_no_line(isolated_home, tmp_path, monkeypatch):
    assert rituals.session_line(here(tmp_path, monkeypatch), MONDAY) == ""


def test_the_line_describes_this_workspace_without_naming_any(isolated_home, tmp_path, monkeypatch):
    log(isolated_home,
        rec("day-start", "alpha", MONDAY - timedelta(days=3)),  # Friday, never closed
        rec("day-end", "alpha", MONDAY - timedelta(days=4)),
        rec("day-start", "client-secret-name", MONDAY - timedelta(days=1)),
        rec("weekly-review", "client-secret-name", MONDAY - timedelta(days=3)),
        config={"workspaces": {"alpha": {"streak": "expected-days"}}})
    line = rituals.session_line(here(tmp_path, monkeypatch), MONDAY)

    assert line.startswith("Rituals (today Mon 2026-09-14): this workspace: last day-end 2026-09-10; streak 0")
    assert "no day-start recorded today" in line
    assert "1 workday(s) started and never closed (2026-09-11)" in line
    assert "weekly review owed (Friday 2026-09-11)" in line
    assert "1 other workspace(s): 1 with workdays never closed, 0 owing a weekly review" in line
    assert "alpha" not in line and "client-secret-name" not in line
    assert "ritual_state.py query summary" in line


def test_a_day_start_recorded_today_is_not_reported_missing(isolated_home, tmp_path, monkeypatch):
    log(isolated_home, rec("day-start", "alpha", MONDAY), rec("weekly-review", "alpha", MONDAY - timedelta(days=3)))
    line = rituals.session_line(here(tmp_path, monkeypatch), MONDAY)
    assert "no day-start recorded today" not in line
    assert "never closed" not in line  # today's open day is not yet a missed close
    assert "weekly review owed" not in line


def test_outside_a_workspace_the_line_is_counts_only(isolated_home, tmp_path, monkeypatch):
    log(isolated_home, rec("day-start", "alpha", MONDAY - timedelta(days=1)))
    monkeypatch.setenv("HOME", str(tmp_path))
    line = rituals.session_line(str(tmp_path), MONDAY)
    assert "this workspace" not in line and "1 other workspace(s): 1 with workdays never closed" in line


def test_an_unreadable_config_is_said_and_never_guessed_around(isolated_home, tmp_path, monkeypatch):
    log(isolated_home, rec("day-end", "alpha", MONDAY))
    cwd = here(tmp_path, monkeypatch)
    for broken in ("not json", "[]", '{"defaults": {}}'):
        (isolated_home / "rituals" / "config.json").write_text(broken, encoding="utf-8")
        assert "state unreadable" in rituals.session_line(cwd, MONDAY)


def test_migration_markers_and_unnamed_records_open_nothing(isolated_home):
    log(isolated_home, rec("day-start", "alpha", MONDAY, mode="migration"), rec("day-start", "", MONDAY),
        rec("day-start", "unknown", MONDAY))
    records, bad = rituals.read()
    assert rituals.open_days(records, MONDAY) == [] and bad == 0


def test_a_malformed_line_costs_only_that_line(isolated_home):
    log(isolated_home, rec("day-end", "alpha", MONDAY))
    with (isolated_home / "rituals" / "history.jsonl").open("a", encoding="utf-8") as handle:
        handle.write("{broken\n")
    records, bad = rituals.read()
    assert len(records) == 1 and bad == 1


def test_weekly_review_is_anchored_to_the_most_recent_friday(isolated_home):
    friday, cfg = date(2026, 9, 11), {"workspaces": {}}
    assert rituals.friday(friday) == friday and rituals.friday(MONDAY) == friday
    assert rituals.weekly_owed([], cfg, "alpha", MONDAY)
    review = [rec("weekly-review", "alpha", friday)]  # done Thursday, recorded for the Friday it satisfies
    assert not rituals.weekly_owed(review, cfg, "alpha", friday)
    assert rituals.weekly_owed(review, cfg, "alpha", friday + timedelta(7))
    assert rituals.weekly_owed([rec("weekly-review", "beta", friday)], cfg, "alpha", friday)  # one seat never answers for another


def test_a_workspace_worked_occasionally_owes_no_weekly_review_and_is_flagged_once_quiet_too_long(
        isolated_home, tmp_path, monkeypatch):
    """The config marked an advisory workspace 'worked occasionally' on 2026-09-02, with quiet_after_days, but the
    line still counted it as owing a weekly review, and an action sheet asked the principal to run its rituals.
    The principal, 2026-10-27: he advises there and need not work in that workspace on most days."""
    cfg = {"workspaces": {"alpha": {"streak": "expected-days"}, "advisory": {"streak": "none", "quiet_after_days": 21}}}
    log(isolated_home, rec("day-end", "alpha", MONDAY - timedelta(days=1)),
        rec("weekly-review", "alpha", MONDAY - timedelta(days=3)),
        rec("day-start", "advisory", MONDAY - timedelta(days=20)), rec("day-end", "advisory", MONDAY - timedelta(days=20)),
        config=cfg)
    records, _ = rituals.read()
    assert not rituals.weekly_owed(records, cfg, "advisory", MONDAY)  # never reviewed, and owes none
    assert rituals.quiet(records, cfg, "advisory", MONDAY) is None  # 20 quiet days, 21 allowed
    assert rituals.quiet(records, cfg, "advisory", MONDAY + timedelta(days=1)) == 21
    assert rituals.quiet(records, cfg, "alpha", MONDAY + timedelta(days=60)) is None  # a cadence workspace is never "quiet"
    cwd = here(tmp_path, monkeypatch)
    assert rituals.session_line(cwd, MONDAY).count("1 other workspace(s): 0 with workdays never closed, "
                                                    "0 owing a weekly review.") == 1
    line = rituals.session_line(cwd, MONDAY + timedelta(days=45))  # its records are past the 30-day window now
    assert ("1 other workspace(s): 0 with workdays never closed, 0 owing a weekly review, "
            "1 worked occasionally and quiet too long.") in line and "advisory" not in line


def test_a_quiet_limit_that_is_not_a_whole_number_of_days_is_refused(isolated_home, tmp_path, monkeypatch):
    log(isolated_home, rec("day-end", "alpha", MONDAY))
    cwd = here(tmp_path, monkeypatch)
    for limit in ("21", 0, 2.5, True):
        (isolated_home / "rituals" / "config.json").write_text(
            json.dumps({"workspaces": {"advisory": {"quiet_after_days": limit}}}), encoding="utf-8")
        assert "state unreadable" in rituals.session_line(cwd, MONDAY)


def test_owed_today_needs_every_expected_workspace_closed(isolated_home):
    cfg = {"defaults": {"weekdays": [0, 1, 2, 3, 4]}, "workspaces": {"alpha": {"streak": "expected-days"},
                                                                     "beta": {"streak": "expected-days"}}}
    log(isolated_home, rec("day-end", "alpha", MONDAY), config=cfg)
    assert rituals.owed_today(MONDAY)  # beta has not closed: one close never silences another
    log(isolated_home, rec("day-end", "beta", MONDAY))
    assert not rituals.owed_today(MONDAY)
    assert not rituals.owed_today(date(2026, 9, 13))  # Sunday is not expected
    log(isolated_home, rec("day-start", "gamma", MONDAY))
    assert rituals.owed_today(MONDAY)  # opened today and not closed


def test_the_nudge_entry_point_fails_toward_nudging(isolated_home, tmp_path):
    def owed(env_home):
        return subprocess.run([sys.executable, "-S", str(ROOT / "synthesis" / "rituals.py"), "--owed-today"],
                              env={"SYNTHESIS_HOME": str(env_home), "PATH": "/usr/bin:/bin",
                                   "SYNTHESIS_WORKSPACES": os.environ["SYNTHESIS_WORKSPACES"]}, capture_output=True).returncode
    assert owed(tmp_path / "empty") == 0
    log(isolated_home, rec("day-start", "alpha", date.today()))
    assert owed(isolated_home) == 1
    (isolated_home / "rituals" / "config.json").write_text("{", encoding="utf-8")
    assert owed(isolated_home) != 0


def test_a_midday_sync_neither_opens_nor_closes_a_workday_for_the_line_or_the_nudge(isolated_home, tmp_path, monkeypatch):
    """5.25.1: a mid-day sync is recorded as `midday`. Only a day-start opens a workday and only a day-end closes one,
    so the line and the nudge read as they did without it: on a day left open, on a day with no day-start, after a
    close. A workspace whose only ritual is a sync was worked, and is counted with the others, opening nothing."""
    cfg = {"workspaces": {"alpha": {"streak": "expected-days"}, "beta": {"streak": "expected-days"}}}
    log(isolated_home, rec("day-end", "alpha", MONDAY - timedelta(days=4)), rec("day-start", "alpha", MONDAY - timedelta(days=3)),
        rec("weekly-review", "alpha", MONDAY - timedelta(days=3)), rec("day-start", "beta", MONDAY), rec("day-end", "beta", MONDAY),
        config=cfg)
    cwd = here(tmp_path, monkeypatch)
    line = rituals.session_line(cwd, MONDAY)
    assert ("this workspace: last day-end 2026-09-10; streak 0; no day-start recorded today; 1 workday(s) started and "
            "never closed (2026-09-11). 1 other workspace(s): 0 with workdays never closed, 1 owing a weekly review.") in line
    assert rituals.owed_today(MONDAY)                                                    # alpha has not closed today

    log(isolated_home, rec("midday", "alpha", MONDAY - timedelta(days=3)), rec("midday", "alpha", MONDAY),
        rec("midday", "beta", MONDAY))
    assert rituals.session_line(cwd, MONDAY) == line and rituals.owed_today(MONDAY)

    log(isolated_home, rec("day-end", "alpha", MONDAY))
    closed = rituals.session_line(cwd, MONDAY)
    assert "last day-end 2026-09-14; streak 1; no day-start recorded today" in closed and not rituals.owed_today(MONDAY)
    log(isolated_home, rec("midday", "alpha", MONDAY))                                   # a sync after the close
    assert rituals.session_line(cwd, MONDAY) == closed and not rituals.owed_today(MONDAY)

    log(isolated_home, rec("midday", "gamma", MONDAY))
    records, bad = rituals.read()
    assert bad == 0 and rituals.open_days(records, MONDAY) == [("alpha", "2026-09-11")] and not rituals.owed_today(MONDAY)
    assert rituals.session_line(cwd, MONDAY) == closed.replace(
        "1 other workspace(s): 0 with workdays never closed, 1 owing", "2 other workspace(s): 0 with workdays never closed, 2 owing")


def test_a_midday_sync_ends_the_quiet_of_a_workspace_worked_occasionally(isolated_home, tmp_path, monkeypatch):
    """Quiet counts the days since a workspace's newest ritual record, and a sync reads every surface it declares: it is
    a ritual there like any other. The workspace still owes no weekly review, and its last close stays where it was."""
    cfg = {"workspaces": {"alpha": {"streak": "expected-days"}, "advisory": {"streak": "none", "quiet_after_days": 21}}}
    log(isolated_home, rec("day-end", "alpha", MONDAY - timedelta(days=1)), rec("weekly-review", "alpha", MONDAY - timedelta(days=3)),
        rec("day-end", "advisory", MONDAY - timedelta(days=25)), config=cfg)
    cwd = here(tmp_path, monkeypatch)
    records, _ = rituals.read()
    assert rituals.quiet(records, cfg, "advisory", MONDAY) == 25
    assert "1 worked occasionally and quiet too long" in rituals.session_line(cwd, MONDAY)

    log(isolated_home, rec("midday", "advisory", MONDAY - timedelta(days=2)))
    records, _ = rituals.read()
    assert rituals.quiet(records, cfg, "advisory", MONDAY) is None and not rituals.weekly_owed(records, cfg, "advisory", MONDAY)
    assert rituals.last(records, "advisory")["date"] == "2026-08-20" and rituals.open_days(records, MONDAY, "advisory") == []
    assert "quiet too long" not in rituals.session_line(cwd, MONDAY)


def test_of_two_records_in_one_second_the_one_appended_later_is_read(isolated_home):
    """day-end.md: a corrected record appended after the close wins. Times are kept to the second, and of two records
    tied on day and second the first one met was read, so a correction made within the second read as the close
    (5.25.1). The later one is read, whichever outcome it carries."""
    log(isolated_home, rec("day-end", "alpha", MONDAY, outcome="clean"), rec("day-end", "alpha", MONDAY, outcome="blocked"),
        rec("midday", "beta", MONDAY, outcome="blocked"), rec("midday", "beta", MONDAY, outcome="clean"))
    records, _ = rituals.read()
    assert records[0]["ts"] == records[1]["ts"] == records[3]["ts"]
    assert rituals.last(records, "alpha")["outcome"] == "blocked"
    assert rituals.last(records, "beta", "midday")["outcome"] == "clean"


def test_the_line_is_fast_on_a_year_of_records(isolated_home, tmp_path, monkeypatch, pace):
    start = MONDAY - timedelta(days=400)
    log(isolated_home, *[rec(d, w, start + timedelta(days=i)) for i in range(400)
                         for w in ("alpha", "beta", "gamma") for d in ("day-start", "day-end")],
        config={"workspaces": {"alpha": {"streak": "expected-days"}}})
    cwd = here(tmp_path, monkeypatch)
    took = []
    for _ in range(3):  # the quickest of three, as the pace is: work that got slower is slow each time, and a shared
        began = time.perf_counter()  # runner's first read of files it has just been given is not (2026-12-21: twice
        line = rituals.session_line(cwd, MONDAY)  # a quarter of a second on one, where this Mac takes 0.006 s)
        took.append(time.perf_counter() - began)
    assert min(took) < 0.1 * pace and "streak" in line, took


def test_session_start_carries_the_ritual_line(isolated_home, tmp_path, monkeypatch):
    import io
    from synthesis import hook
    log(isolated_home, rec("day-end", "alpha", date.today() - timedelta(days=1)))
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    hook.session_start({"session_id": "s-1", "cwd": here(tmp_path, monkeypatch)})
    context = json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]
    assert "Rituals (today" in context and "alpha" not in context


def declare(tmp_path: Path, home: Path, workspace: str, accounts: list[str], read_through: dict) -> None:
    folder = tmp_path / "workspaces" / workspace / ".agents"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "mailboxes.yaml").write_text(f"workspace: {workspace}\naccounts:\n" + "".join(accounts), encoding="utf-8")
    (home / "sync-watermarks").mkdir(parents=True, exist_ok=True)
    targets = {a: {"through": t, "updated_at": t} for a, t in read_through.items()}
    (home / "sync-watermarks" / f"{workspace}.json").write_text(
        json.dumps({"surfaces": {"email": {"targets": targets}}}), encoding="utf-8")


def account(address: str, sweep: str = "every-ritual") -> str:
    return f"  - address: {address}\n    transport: apple-mail\n    role: work\n    sweep: {sweep}\n"


def test_a_declared_mailbox_left_unread_is_counted_in_every_session_line(isolated_home, tmp_path, monkeypatch):
    """2026-10-20: a workspace's rituals stopped and its declared mailbox went ten days unread, visible only to
    that workspace's own report. Every session start now counts such accounts, naming none."""
    log(isolated_home, rec("day-end", "alpha", MONDAY - timedelta(days=1)))
    cwd = here(tmp_path, monkeypatch)
    declare(tmp_path, isolated_home, "client-secret-name",
            [account("old@client.example"), account("fresh@client.example"), account("weekly@client.example", "weekly"),
             account("asked@client.example", "on-request"), account("never@client.example")],
            {"old@client.example": "2026-09-10T09:00:00-04:00", "fresh@client.example": "2026-09-13T18:00:00-04:00",
             "weekly@client.example": "2026-09-08T09:00:00-04:00"})

    line = rituals.session_line(cwd, MONDAY)

    assert "2 declared mailbox(es) unread past their sweep cadence" in line
    assert "client" not in line
    stale = rituals.stale_mailboxes(datetime(2026, 9, 14, 16, tzinfo=timezone.utc))
    assert [(w, a) for w, a, _ in stale] == [("client-secret-name", "old@client.example"),
                                             ("client-secret-name", "never@client.example")]


def test_a_mailbox_manifest_that_cannot_be_read_counts_as_unread(isolated_home, tmp_path, monkeypatch):
    folder = tmp_path / "workspaces" / "beta" / ".agents"
    folder.mkdir(parents=True)
    (folder / "mailboxes.yaml").write_text("accounts: []\n", encoding="utf-8")  # names no workspace
    monkeypatch.setenv("HOME", str(tmp_path))
    assert rituals.stale_mailboxes(datetime(2026, 9, 14, 16, tzinfo=timezone.utc)) == [
        ("beta", "(manifest or watermark store unreadable)", "")]


def test_a_config_whose_workspace_is_no_object_is_refused_in_words(isolated_home):
    """2026-11-13, a review: such a file raised a TypeError from inside `settings`, which no caller expected."""
    for config in ({"workspaces": {"alpha": ["x"]}}, {"workspaces": {"alpha": "x"}}, {"workspaces": {"alpha": True}},
                   {"defaults": ["x"], "workspaces": {"alpha": {}}}):
        log(isolated_home, config=config)
        try:
            rituals.config()
        except ValueError as exc:
            assert "must be an object" in str(exc)
        else:
            raise AssertionError(config)
    for empty in (None, False, 0, "", []):                                       # nothing set is no fault, as it never was
        log(isolated_home, config={"defaults": empty, "workspaces": {"alpha": empty, "beta": {}}})
        assert rituals.settings(rituals.config(), "alpha")["streak"] == "none", empty


# --- a workspace's own settings, carried by git (2026-11-19) -------------------------------------------------------------
# The principal asked why his ritual settings would travel by iCloud when synthesis is meant for Windows, Linux and Mac in
# any mix. A workspace's settings now live in its private repository, linked into `<workspace>/.agents/` as its other
# manifests are, and reach every machine by git.

def _own(tmp_path, workspace, settings, *, link=False):
    repo = tmp_path / "workspaces" / workspace / f"ai-knowledge-{workspace}" / ".agents"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "rituals.json").write_text(settings if isinstance(settings, str) else json.dumps(settings), encoding="utf-8")
    agents = tmp_path / "workspaces" / workspace / ".agents"
    agents.mkdir(parents=True, exist_ok=True)
    if link:
        (agents / "rituals.json").symlink_to(Path("..") / f"ai-knowledge-{workspace}" / ".agents" / "rituals.json")
    else:
        (agents / "rituals.json").write_text((repo / "rituals.json").read_text(encoding="utf-8"), encoding="utf-8")
    return agents / "rituals.json"


def test_a_workspace_s_own_settings_take_its_place_in_the_machine_s(isolated_home, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    log(isolated_home, config={"defaults": {"weekdays": [0, 1, 2, 3, 4]}, "workspaces": {
        "alpha": {"streak": "none", "plans_dirs": ["~/old"]}, "beta": {"streak": "none"}}})
    _own(tmp_path, "alpha", {"streak": "expected-days", "plans_dirs": ["~/records/alpha-plans"]}, link=True)
    _own(tmp_path, "gamma", {"quiet_after_days": 21})
    cfg = rituals.config()
    assert rituals.settings(cfg, "alpha") == {**rituals.DEFAULTS, "streak": "expected-days",
                                              "plans_dirs": ["~/records/alpha-plans"]}  # whole, not merged key by key
    assert rituals.settings(cfg, "beta")["streak"] == "none" and rituals.settings(cfg, "gamma")["quiet_after_days"] == 21
    assert sorted(cfg["workspaces"]) == ["alpha", "beta", "gamma"]  # what `--all` walks


def test_a_link_whose_repository_is_not_on_this_machine_is_none(isolated_home, tmp_path, monkeypatch):
    """A second machine that holds only some workspaces reads the rest from nowhere, and fails none of them."""
    monkeypatch.setenv("HOME", str(tmp_path))
    log(isolated_home, config={"workspaces": {"alpha": {"streak": "none"}}})
    linked = _own(tmp_path, "alpha", {"streak": "expected-days"}, link=True)
    (tmp_path / "workspaces" / "alpha" / "ai-knowledge-alpha" / ".agents" / "rituals.json").unlink()
    assert linked.is_symlink() and rituals.workspace_files() == []
    assert rituals.settings(rituals.config(), "alpha")["streak"] == "none"


def test_workspace_settings_are_read_under_the_workspaces_root_synthesis_names(isolated_home, tmp_path, monkeypatch):
    """The ritual reader looks for workspaces where the guard does: `SYNTHESIS_WORKSPACES`, else ~/workspaces. Before,
    it read the real home's folder whatever a test or a machine set, so a test of the rituals failed on any Mac that
    keeps a workspace's own settings (2026-11-19: three such files on the principal's Mac, none on CI's runners)."""
    root = tmp_path / "elsewhere"
    (root / "alpha" / ".agents").mkdir(parents=True)
    (root / "alpha" / ".agents" / "rituals.json").write_text(json.dumps({"streak": "none"}), encoding="utf-8")
    monkeypatch.setenv("SYNTHESIS_WORKSPACES", str(root))
    assert rituals.workspace_files() == [root / "alpha" / ".agents" / "rituals.json"]


def test_every_test_starts_with_an_empty_workspaces_root(isolated_home, tmp_path):
    """The shared fixture keeps this machine's workspaces out of every test, as it keeps its synthesis home out."""
    assert Path(os.environ["SYNTHESIS_WORKSPACES"]).is_relative_to(tmp_path) and rituals.workspace_files() == []


@pytest.mark.parametrize("bad, says", [("{not json", "cannot be read"), ("[1, 2]", "must be an object"),
                                       ('{"quiet_after_days": 0}', "whole number of days")])
def test_a_workspace_file_that_cannot_be_read_stops_the_rituals_and_names_itself(isolated_home, tmp_path, monkeypatch, bad, says):
    monkeypatch.setenv("HOME", str(tmp_path))
    log(isolated_home, config={"workspaces": {}})
    named = _own(tmp_path, "alpha", bad)
    with pytest.raises(ValueError, match=says) as raised:
        rituals.config()
    assert says == "whole number of days" or str(named) in str(raised.value)


def test_the_doctor_reads_a_workspace_file_for_a_literal_home_path(tmp_path, monkeypatch):
    from synthesis import doctor
    monkeypatch.setenv("HOME", str(tmp_path))
    _own(tmp_path, "alpha", {"plans_dirs": [str(tmp_path / "workspaces" / "alpha" / "plans")]})
    found = doctor.check_home_paths(rituals.workspace_files())
    assert found.status == "fail" and "rituals.json:1" in found.detail
    _own(tmp_path, "alpha", {"plans_dirs": ["~/records/alpha-plans"]})
    assert doctor.check_home_paths(rituals.workspace_files()).status == "ok"


def test_the_prompt_checks_setting_is_read_in_one_place_for_the_day_end_and_the_doctor():
    """Off by a missing key or `false` alone; on with its folders and first day; every other value refused, with
    which of the three faults it is."""
    def fault(setting):
        try:
            return rituals.prompt_check({"prompt_reconcile": setting})
        except ValueError as exc:
            return exc.args[1]

    assert rituals.prompt_check({}) is False and fault(False) is False
    assert fault({"records": ["~/kb", "/abs/kb"]}) == (["~/kb", "/abs/kb"], "")
    assert fault({"records": ["/abs/kb"], "from": "2026-11-14"}) == (["/abs/kb"], "2026-11-14")
    assert [fault(s) for s in (None, 0, {}, [], "yes", {"records": []}, {"records": [""]}, {"records": "kb"})] == ["folders"] * 8
    assert fault({"records": ["kb"]}) == "loose" and fault({"records": ["/abs/kb", "./kb"]}) == "loose"
    assert [fault({"records": ["/abs/kb"], "from": day}) for day in ("tomorrow", 20261114, "2026-W46-4", "20261114", None)] == ["from"] * 5


def test_a_rituals_folder_named_in_the_shell_reaches_no_test():
    """The third review of 5.14.0: sixteen of these tests failed where the shell that ran them named a rituals
    folder, and a skill's test read the config in it. The run takes the name out before each test, core and skills
    alike (the repository's `conftest.py`)."""
    assert os.environ.get("RITUAL_STATE_DIR") is None  # asked by name: a failure must not print the environment


def test_every_hosts_history_is_read_once_and_a_bad_file_costs_only_its_lines(tmp_path, write_config, monkeypatch):
    """5.20.0's first review: F11 (one bad byte in a host's file cost every view), F13 (host names folded together)
    and F18 (the later of two records across time zones lost to the earlier one's clock text)."""
    from synthesis import rituals
    repo = tmp_path / "sessions-alpha"
    (repo / "rituals").mkdir(parents=True)
    write_config({"sessions_repos": {"alpha": str(repo)}})
    line = lambda r: json.dumps(r, separators=(",", ":"), sort_keys=True)  # noqa: E731
    mine = {"date": "2026-11-12", "direction": "day-end", "workspace": "alpha", "ts": "2026-11-12T09:00:00+01:00", "outcome": "clean"}
    theirs = {"date": "2026-11-12", "direction": "day-end", "workspace": "alpha", "ts": "2026-11-12T01:30:00-08:00",
              "outcome": "blocked"}  # 09:30 UTC: an hour and a half after this Mac's 08:00 UTC
    log = rituals.state_dir() / "history.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(line(mine) + "\n", encoding="utf-8")
    (repo / "rituals" / "mac-a.jsonl").write_text(line(mine) + "\n", encoding="utf-8")  # this Mac's own, as synced
    (repo / "rituals" / "mac-b.jsonl").write_bytes(line(theirs).encode() + b"\n" + b'{"date": "caf\xe9"\n')
    records, bad = rituals.read()
    assert sorted(r["outcome"] for r in records) == ["blocked", "clean"] and bad == 1
    assert rituals.last(records, "alpha")["outcome"] == "blocked"
    (rituals.state_dir() / "config.json").write_text(json.dumps({"workspaces": {"alpha": {"plans_dirs": 5}}}), encoding="utf-8")
    assert len(rituals.read()[0]) == 2  # a ritual config of another shape costs no view
    monkeypatch.setenv("SYNTHESIS_HOST", "Mac A")
    folded = rituals.host()
    monkeypatch.setenv("SYNTHESIS_HOST", "Mac-A")
    assert rituals.host() != folded and folded.startswith("Mac-A-")


def test_two_macs_of_one_host_name_keep_two_files_and_a_wrong_shaped_or_linked_file_costs_nothing(tmp_path, write_config, monkeypatch):
    """Round 2 of 5.20.0: N3 (two Macs that share a host name wrote one file, erasing each other), N9 (a line of the
    wrong shape broke every view) and N13 (a host file was read through a link)."""
    import socket
    from synthesis import rituals
    monkeypatch.delenv("SYNTHESIS_HOST", raising=False)
    monkeypatch.setattr(socket, "gethostname", lambda: "MacBook-Pro")
    monkeypatch.setattr(rituals, "_machine", lambda: "uuid-of-mac-a")
    first = rituals.host()
    monkeypatch.setattr(rituals, "_machine", lambda: "uuid-of-mac-b")
    assert rituals.host() != first and first.startswith("MacBook-Pro-")
    repo = tmp_path / "sessions-alpha"
    (repo / "rituals").mkdir(parents=True)
    write_config({"sessions_repos": {"alpha": str(repo)}})
    (repo / "rituals" / "mac-b.jsonl").write_text(json.dumps({"date": 5, "direction": "day-end", "workspace": "alpha"}) + "\n"
                                                  + json.dumps({"date": "2026-11-12", "direction": "day-end", "workspace": "alpha",
                                                                "ts": "2026-11-12T18:00:00-05:00"}) + "\n", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere.jsonl"
    elsewhere.write_text(json.dumps({"date": "2026-11-11", "direction": "day-end", "workspace": "alpha"}) + "\n", encoding="utf-8")
    (repo / "rituals" / "mac-c.jsonl").symlink_to(elsewhere)
    records, bad = rituals.read()
    assert [r["date"] for r in records] == ["2026-11-12"] and bad == 2  # the wrong-shaped line, and the link not read
    assert rituals.last(records, "alpha")["date"] == "2026-11-12"


def test_each_record_carries_the_host_whose_file_it_was_read_from(tmp_path, write_config):
    """BACKLOG D5 (2026-11-18): a summary that counts each Mac's close needs to know whose file a record came from. One
    read from this Mac's own log carries no host, its copy in this Mac's synced file included (the log is read first and
    each record once); one read from another host's synced file carries that file's host."""
    from synthesis import rituals
    repo = tmp_path / "sessions-alpha"
    (repo / "rituals").mkdir(parents=True)
    write_config({"sessions_repos": {"alpha": str(repo)}})
    line = lambda r: json.dumps(r, separators=(",", ":"), sort_keys=True)  # noqa: E731
    mine = {"date": "2026-11-18", "direction": "day-end", "workspace": "alpha", "ts": "2026-11-18T18:00:00-05:00"}
    theirs = {**mine, "ts": "2026-11-18T19:00:00-05:00"}
    log = rituals.state_dir() / "history.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(line(mine) + "\n", encoding="utf-8")
    (repo / "rituals" / "mac-a-1234abcd.jsonl").write_text(line(mine) + "\n", encoding="utf-8")
    (repo / "rituals" / "mac-b-5678ef90.jsonl").write_text(line(theirs) + "\n", encoding="utf-8")
    records, bad = rituals.read()
    assert bad == 0 and sorted((r["ts"], r["host"]) for r in records) == [(mine["ts"], ""), (theirs["ts"], "mac-b-5678ef90")]
