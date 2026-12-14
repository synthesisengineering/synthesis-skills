"""The record and the plate read the day's plan where the workspace keeps it: a worker's plan, or the pointer.

On 2026-11-25 a seat that runs its workspace's rituals beside other live seats recorded its day-start. The workspace
keeps no dated plans of its own (`plans_dirs` is empty) and writes each run's plan as a ritual-worker artifact,
`ritual-workers/YYYY-MM-DD-day-start.md`, the form the worker contract names. `ritual_state.py record` read only
`YYYY-MM-DD.md` in the plan folders, so it read nothing and said 0 choices, while the plan it was given as `--pointer`
put one decision with two options and no recommendation. The record now reads the worker plan of its own run and a
pointer that is a plan of that day, and the plate reads a worker plan that is newer than the dated plans.
Committed before the change to the scripts.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ritual_state  # noqa: E402

DAY = "2026-11-25"
CHOICE = ("# Wednesday\n\n## Decisions needed\n\n### 1. Which vendor runs the pilot?\n**Option A:** the incumbent\n"
          "**Option B:** the newcomer\n")
VIEW = "**Recommendation:** **A**, it already holds the data and the contract.\n"
DECIDED = "**Decided:** Option A — 2026-11-25T11:05:00-05:00\n"


def seat(tmp_path: Path, **settings) -> Path:
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    (state / "config.json").write_text(json.dumps({"workspaces": {"desk": settings}}), encoding="utf-8")
    return state


def write(folder: Path, name: str, text: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, encoding="utf-8")
    return folder / name


@pytest.fixture
def record(monkeypatch, capsys):
    def run(state: Path, *extra, direction="day-start"):
        monkeypatch.setenv("RITUAL_STATE_DIR", str(state))
        monkeypatch.setattr(ritual_state, "today", lambda: date.fromisoformat(DAY), raising=False)
        try:
            code, refusal = ritual_state.main(["record", "--direction", direction, "--workspace", "desk", "--date", DAY,
                                               *extra]), ""
        except SystemExit as exc:
            code, refusal = 1, str(exc)
        return code, capsys.readouterr().out, refusal
    return run


def test_a_workers_day_start_plan_is_read_for_the_choices_it_puts(tmp_path, record):
    workers = tmp_path / "ritual-workers"
    state = seat(tmp_path, plans_dirs=[], artifacts_dirs=[str(workers)])
    write(workers, f"{DAY}-day-start.md", CHOICE)
    code, _, refusal = record(state)
    assert code != 0 and "Which vendor runs the pilot?" in refusal and f"{DAY}-day-start.md" in refusal
    assert not (state / "history.jsonl").exists()
    write(workers, f"{DAY}-day-start.md", CHOICE + VIEW)
    code, out, refusal = record(state)
    assert code == 0, refusal
    assert "choices: 1 open in today's plan, each with a recommendation" in out


@pytest.mark.parametrize(("title", "direction"), [
    ("# Daily Plan: 2026-11-26", "day-start"),
    ("# Daily Action Plan — Thursday, November 26, 2026", "day-sweep"),
    ("# Thursday, November 26, 2026", "day-end"),
    ("---\nauthor: desk\n---\n\n# November 26, 2026", "midday"),
])
def test_record_refuses_a_plan_headed_for_another_workday(tmp_path, record, title, direction):
    plans = tmp_path / "plans"
    state = seat(tmp_path, plans_dirs=[str(plans)])
    write(plans, f"{DAY}.md", title + "\n\nThe agenda is due on 2026-11-26.\n")
    code, _, refusal = record(state, direction=direction)
    assert code and DAY in refusal and "2026-11-26" in refusal
    assert not (state / "history.jsonl").exists()


@pytest.mark.parametrize("title", [
    "# Daily Plan: 2026-11-25", "# Daily Action Plan — Wednesday, November 25, 2026",
    "# Wednesday, November 25, 2026", "# Handoff for the 2026-11-26 workshop", "# Wednesday",
    "```markdown\n# Daily Plan: 2026-11-26\n```", "> # Daily Plan: 2026-11-26",
])
def test_a_future_deadline_in_a_daily_plan_does_not_redate_it(tmp_path, record, title):
    plans = tmp_path / "plans"
    state = seat(tmp_path, plans_dirs=[str(plans)])
    write(plans, f"{DAY}.md", title + "\n\n## 2026-11-26\n\nSend the agenda by then.\n")
    code, _, refusal = record(state)
    assert code == 0, refusal
    assert json.loads((state / "history.jsonl").read_text())["date"] == DAY


def test_each_run_reads_its_own_plan_and_a_later_mid_day_run_reads_the_newest(tmp_path, record):
    workers = tmp_path / "ritual-workers"
    state = seat(tmp_path, plans_dirs=[], artifacts_dirs=[str(workers)])
    write(workers, f"{DAY}-day-start.md", CHOICE + VIEW)
    write(workers, f"{DAY}-midday.md", CHOICE.replace("Which vendor", "Which venue"))  # the mid-day plan put a new one, bare
    code, out, refusal = record(state)
    assert code == 0 and "choices: 1 open" in out, refusal                       # the day-start reads its own plan
    code, _, refusal = record(state, direction="midday")
    assert code != 0 and "Which venue" in refusal and f"{DAY}-midday.md" in refusal
    write(workers, f"{DAY}-midday-2.md", CHOICE.replace("Which vendor", "Which venue") + DECIDED)
    code, out, refusal = record(state, direction="midday")
    assert code == 0 and "choices: 0 open" in out, refusal                       # the newest mid-day run decided it


def test_a_pointer_that_is_a_plan_of_that_day_is_read(tmp_path, record):
    plans = tmp_path / "plans"
    state = seat(tmp_path, plans_dirs=[str(plans)])
    write(plans, "2026-11-24.md", "# Tuesday\n")
    elsewhere = write(tmp_path / "seat-plans", f"{DAY}-day-start.md", CHOICE)    # a plan kept outside the declared folders
    code, _, refusal = record(state, "--pointer", str(elsewhere))
    assert code != 0 and "Which vendor runs the pilot?" in refusal
    write(tmp_path / "seat-plans", f"{DAY}-day-start.md", CHOICE + VIEW)
    code, out, refusal = record(state, "--pointer", str(elsewhere))
    assert code == 0 and "choices: 1 open" in out, refusal


def test_a_pointer_that_is_a_session_log_is_not_read_as_the_plan(tmp_path, record):
    plans = tmp_path / "plans"
    state = seat(tmp_path, plans_dirs=[str(plans)])
    write(plans, f"{DAY}.md", "# Wednesday\n\n## Priority Tasks\n\n1. **Ship** it\n")
    log = write(tmp_path / "sessions", "2026-11.md", "## 2026-11-03\n" + CHOICE)  # an old choice, quoted in the narrative
    code, out, refusal = record(state, "--pointer", str(log))
    assert code == 0, refusal
    assert "choices: 0 open in today's plan" in out


def test_a_day_with_no_plan_says_so_and_never_reads_as_no_choices(tmp_path, record):
    workers = tmp_path / "ritual-workers"
    state = seat(tmp_path, plans_dirs=[], artifacts_dirs=[str(workers)])
    write(workers, "2026-11-24-day-end.md", "# Tuesday's close\n")
    code, out, refusal = record(state)
    assert code == 0, refusal
    assert "choices: no plan of 2026-11-25" in out and "choices: 0 open" not in out


def test_the_plate_reads_a_workers_plan_newer_than_the_dated_plans(tmp_path):
    plans, workers = tmp_path / "plans", tmp_path / "ritual-workers"
    state = seat(tmp_path, plans_dirs=[str(plans)], artifacts_dirs=[str(workers)])
    write(plans, "2026-11-24.md", "# Tuesday\n\n## Decisions needed\n\n### 1. Lunch or dinner?\n**Option A:** lunch\n"
                                  "**Option B:** dinner\n")
    write(workers, f"{DAY}-day-start.md", CHOICE)
    env = {**os.environ, "RITUAL_STATE_DIR": str(state)}
    done = subprocess.run([sys.executable, str(SCRIPTS / "plate.py"), "--workspace", "desk", "--as-of", DAY],
                          capture_output=True, text=True, env=env)
    assert done.returncode == 0, done.stderr
    assert "## Choices with no decision (1)" in done.stdout and "Which vendor runs the pilot?" in done.stdout
    assert "Lunch or dinner?" not in done.stdout                                  # the older plan is not the seat's plan now


def test_the_plate_reads_a_pointer_that_is_a_plan_of_that_day_and_refuses_one_that_is_not(tmp_path):
    plans = tmp_path / "plans"
    state = seat(tmp_path, plans_dirs=[str(plans)])
    write(plans, "2026-11-24.md", "# Tuesday\n")
    elsewhere = write(tmp_path / "seat-plans", f"{DAY}-day-start.md", CHOICE)
    env = {**os.environ, "RITUAL_STATE_DIR": str(state)}
    done = subprocess.run([sys.executable, str(SCRIPTS / "plate.py"), "--workspace", "desk", "--as-of", DAY, "--pointer",
                           str(elsewhere)], capture_output=True, text=True, env=env)
    assert done.returncode == 0, done.stderr
    assert "## Choices with no decision (1)" in done.stdout and "Which vendor runs the pilot?" in done.stdout
    log = write(tmp_path / "sessions", "2026-11.md", CHOICE)
    refused = subprocess.run([sys.executable, str(SCRIPTS / "plate.py"), "--workspace", "desk", "--as-of", DAY, "--pointer",
                              str(log)], capture_output=True, text=True, env=env)
    assert refused.returncode == 2 and "2026-11.md" in refused.stderr and "no plan of 2026-11-25" in refused.stderr
