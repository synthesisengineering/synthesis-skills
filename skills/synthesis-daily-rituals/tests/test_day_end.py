"""The day-end launcher and the 16:55 nudge, as `synthesis install` lays them out.

The v5 install copies `day-end` and `day-end-nudge.sh` into `<synthesis home>/bin/`, beside
`current/synthesis/rituals.py`. The nudge fires unless every workspace expected to
close today has closed (2026-09-02: the first close used to silence it for every
other workspace), fires when its state tool is missing or fails, shows only fixed
generic text, and never writes state. It also runs the critical-deadline alert over every
workspace's declared plan folders, so a day with no ritual still alerts (2026-11-06), and says so
with a second fixed banner when that check cannot run.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
PLUGIN = Path(__file__).resolve().parents[3]
BANNER = '-e display notification "Evening ritual window — details in your synthesis console" with title "Synthesis"'
UNCHECKED = '-e display notification "Critical-deadline check could not run — details in your synthesis console" with title "Synthesis"'
SWEEP = Path("current") / "skills" / "synthesis-daily-rituals" / "scripts" / "decay_sweep.py"
def today() -> str:
    """Today as the code under test reads it, taken when each test runs, so a suite that crosses midnight agrees with it."""
    return date.today().isoformat()


def runtime(tmp_path: Path, with_rituals: bool = True) -> Path:
    home = tmp_path / "v5"
    (home / "bin").mkdir(parents=True)
    for name in ("day-end", "day-end-nudge.sh"):
        shutil.copy2(SCRIPTS / name, home / "bin" / name)
    if with_rituals:
        shutil.copytree(PLUGIN / "synthesis", home / "current" / "synthesis",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (home / SWEEP).parent.mkdir(parents=True)
        shutil.copy2(SCRIPTS / "decay_sweep.py", home / SWEEP)
    return home


def state(home: Path, records: list[dict], config: dict | None = None) -> None:
    (home / "rituals").mkdir(parents=True, exist_ok=True)
    (home / "rituals" / "history.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    if config is not None:
        (home / "rituals" / "config.json").write_text(json.dumps(config), encoding="utf-8")


def snapshot(root: Path) -> dict:
    return {str(p): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def nudge(home: Path, tmp_path: Path) -> list[str]:
    record = tmp_path / "notifications"
    record.write_text("", encoding="utf-8")
    # Source the unchanged script in a shell whose absolute notification command is a
    # function; prove the interception before any nudge code runs.
    wrapper = """
set -euo pipefail
function /usr/bin/osascript { printf '%s\\n' "$*" >> "$NUDGE_RECORD"; }
[[ "$(type -t /usr/bin/osascript)" == function ]] || exit 96
source "$1"
"""
    # The critical alert finds its banner and speech commands on PATH; these stand in for both.
    tools = tmp_path / "tools"
    tools.mkdir(exist_ok=True)
    for name in ("osascript", "say"):
        (tools / name).write_text(f'#!/bin/sh\necho "{name}: $*" >> "{tmp_path / "critical-alerts"}"\n', encoding="utf-8")
        (tools / name).chmod(0o755)
    env = {**os.environ, "SYNTHESIS_HOME": str(home), "NUDGE_RECORD": str(record), "HOME": str(tmp_path),
           "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"}
    env.pop("RITUAL_STATE_DIR", None)
    done = subprocess.run(["bash", "--noprofile", "--norc", "-c", wrapper, "nudge-test", str(home / "bin" / "day-end-nudge.sh")],
                          env=env, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return record.read_text(encoding="utf-8").splitlines()


EVERY_DAY = {"defaults": {"weekdays": [0, 1, 2, 3, 4, 5, 6]}, "workspaces": {"alpha": {"streak": "expected-days"},
                                                                            "beta": {"streak": "expected-days"}}}


def test_the_nudge_stays_quiet_only_when_every_expected_workspace_has_closed(tmp_path: Path) -> None:
    home = runtime(tmp_path)
    closed = [{"date": today(), "direction": d, "workspace": w, "ts": "x"}
              for w in ("alpha", "beta") for d in ("day-start", "day-end")]
    state(home, closed, EVERY_DAY)
    before = snapshot(home)
    assert nudge(home, tmp_path) == []
    assert snapshot(home) == before, "the nudge must never write state"


def test_one_closed_workspace_does_not_silence_the_nudge_for_another(tmp_path: Path) -> None:
    home = runtime(tmp_path)
    state(home, [{"date": today(), "direction": "day-end", "workspace": "alpha", "ts": "x"}], EVERY_DAY)
    assert nudge(home, tmp_path) == [BANNER]


def test_a_workspace_started_today_and_not_closed_fires_the_nudge(tmp_path: Path) -> None:
    home = runtime(tmp_path)
    state(home, [{"date": today(), "direction": "day-start", "workspace": "gamma", "ts": "x"}])
    assert nudge(home, tmp_path) == [BANNER]


@pytest.mark.parametrize("break_it", ["missing-tool", "unreadable-config"])
def test_the_nudge_fires_when_its_state_tool_cannot_answer(tmp_path: Path, break_it: str) -> None:
    home = runtime(tmp_path, with_rituals=break_it != "missing-tool")
    state(home, [], EVERY_DAY)
    if break_it == "unreadable-config":
        (home / "rituals" / "config.json").write_text("not JSON\n", encoding="utf-8")
    assert nudge(home, tmp_path) == [UNCHECKED, BANNER]  # neither check could answer, and each says so


def test_the_banner_texts_are_fixed_and_name_nothing() -> None:
    text = (SCRIPTS / "day-end-nudge.sh").read_text(encoding="utf-8")
    assert text.count("display notification") == 7
    assert all("$" not in part.splitlines()[0] for part in text.split("display notification")[1:])


ONE = '-e display notification "One agent app has guards not confirmed running — details in your synthesis console" with title "Synthesis"'
SEVERAL = '-e display notification "More than one agent app has guards not confirmed running — details in your synthesis console" with title "Synthesis"'
NO_LOOK = '-e display notification "Agent app guards not checked since synthesis last updated — details in your synthesis console" with title "Synthesis"'
EVENTS = ["session_start", "user_prompt_submit", "pre_tool_use", "stop"]


def _all_closed(home: Path, ago: float = 3600.0, version: str = "", raw: str = "", **waiting) -> None:
    """Every workspace closed, and the note as a run of the doctor `ago` seconds back would have left it."""
    closed = [{"date": today(), "direction": d, "workspace": w, "ts": "x"} for w in ("alpha", "beta") for d in ("day-start", "day-end")]
    state(home, closed, EVERY_DAY)
    (home / "state").mkdir(exist_ok=True)
    released = re.search(r'__version__ = "([^"]+)"', (home / "current" / "synthesis" / "__init__.py").read_text(encoding="utf-8"))[1]
    names = {"codex": "codex hook trust", "muse": "muse hook approval"}
    (home / "state" / "harness-approvals.json").write_text(raw or json.dumps({"seen": {names[k]: {
        "at": time.time() - ago, "version": version or released, "waiting": v, "struck": {}, "said": "the doctor's line"}
        for k, v in waiting.items()}}), encoding="utf-8")


def test_the_nudge_says_when_a_harness_has_not_shown_its_guard_running(tmp_path: Path) -> None:
    """2026-11-13: after each of six releases in a day, one harness ran none of the plugin's hooks until its hooks
    were approved again, and only the doctor's own line said so. The doctor writes down which hooks wait; the
    evening job reads that note, asks no harness anything, and shows a fixed banner: one, or more than one."""
    home = runtime(tmp_path)
    _all_closed(home, codex=EVENTS)
    before = snapshot(home)
    assert nudge(home, tmp_path) == [ONE]
    assert snapshot(home) == before, "the nudge must never write state"
    assert not list(home.rglob("__pycache__")), "nor compiled files beside the runtime it reads"
    _all_closed(home, codex=EVENTS, muse=["pre_tool_use"])
    assert nudge(home, tmp_path) == [SEVERAL]
    state(home, [{"date": today(), "direction": "day-end", "workspace": "alpha", "ts": "x"}], EVERY_DAY)
    assert nudge(home, tmp_path) == [SEVERAL, BANNER]                           # and the evening banner beside it


UNSAVED_ONE = '-e display notification "One repository has claimed records left unsaved — details in your synthesis console" with title "Synthesis"'
UNSAVED_SEVERAL = ('-e display notification "More than one repository has claimed records left unsaved — details in your synthesis '
                   'console" with title "Synthesis"')


def _claimed_and_unsaved(home: Path, tmp_path: Path, name: str) -> None:
    """A repository with a file 30 hours old that no commit holds, in a folder a session claimed on home's board."""
    repo = tmp_path / name
    subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
    (repo / "notes").mkdir()
    (repo / "notes" / "draft.md").write_text("not committed\n", encoding="utf-8")
    when = time.time() - 30 * 3600
    os.utime(repo / "notes" / "draft.md", (when, when))
    claim = "import sys; sys.path.insert(0, sys.argv[1]); from synthesis import board; board.claim('S-' + sys.argv[3], [sys.argv[2]])"
    subprocess.run([sys.executable, "-S", "-B", "-c", claim, str(home / "current"), str(repo / "notes"), name], check=True,
                   env={**os.environ, "SYNTHESIS_HOME": str(home)})


def test_the_nudge_says_when_claimed_records_stay_unsaved(tmp_path: Path) -> None:
    """Plan item 13.5, part 2 (5.19.0): a record a seat claimed and left unsaved past the config's hours. The doctor
    counts the repositories that hold one, reading the board and git and writing nothing; a fixed banner says one,
    or more than one, and names nothing."""
    home = runtime(tmp_path)
    _all_closed(home, codex=[])
    assert nudge(home, tmp_path) == []
    _claimed_and_unsaved(home, tmp_path, "first")
    before = snapshot(home)
    assert nudge(home, tmp_path) == [UNSAVED_ONE]
    assert snapshot(home) == before, "the nudge must never write state"
    _claimed_and_unsaved(home, tmp_path, "second")
    assert nudge(home, tmp_path) == [UNSAVED_SEVERAL]
    (home / "config.json").write_text(json.dumps({"unsaved_hours": 72}), encoding="utf-8")
    assert nudge(home, tmp_path) == []


def test_the_nudge_says_when_no_look_was_taken_since_synthesis_changed(tmp_path: Path) -> None:
    """Review of 5.14.0, finding 2: a release installed with no run of the doctor left a note saying none wait."""
    home = runtime(tmp_path)
    _all_closed(home, version="5.0.0", codex=[], muse=[])
    assert nudge(home, tmp_path) == [NO_LOOK]
    _all_closed(home, version="5.0.0", codex=EVENTS)                            # what waited under another release is not counted
    assert nudge(home, tmp_path) == [NO_LOOK]
    _all_closed(home, ago=3 * 86400.0, version="5.0.0", codex=[])               # and three days on it is still not checked
    assert nudge(home, tmp_path) == [NO_LOOK]


@pytest.mark.parametrize("note", [{"codex": [], "muse": []}, {"codex": ["stop", "session_start"]}, {"ago": 2 * 86400.0, "codex": EVENTS},
                                  {"raw": "{not json"}, {"raw": '{"at": 1, "waiting": ["codex hook trust"]}'}])
def test_the_nudge_says_nothing_of_guards_when_none_waits_or_the_note_is_old_or_unreadable(tmp_path: Path, note) -> None:
    home = runtime(tmp_path)
    _all_closed(home, **note)
    assert nudge(home, tmp_path) == []


def test_the_nudge_says_nothing_of_guards_where_no_run_of_the_doctor_wrote_the_note(tmp_path: Path) -> None:
    home = runtime(tmp_path)
    _all_closed(home, codex=[])
    (home / "state" / "harness-approvals.json").unlink()
    assert nudge(home, tmp_path) == []


def test_the_nudge_sounds_the_critical_alert_on_a_day_with_no_ritual(tmp_path: Path) -> None:
    home, plans = runtime(tmp_path), tmp_path / "plans"
    plans.mkdir()
    (plans / "2026-01-05.md").write_text("### Renew the passport\n**Critical:** identity document\n**Decay ID:** passport\n"
                                         f"**Calendar:** event 9\n**Decays:** {today()} (the appointment)\n", encoding="utf-8")
    closed = [{"date": today(), "direction": d, "workspace": "alpha", "ts": "x"} for d in ("day-start", "day-end")]
    state(home, closed, {"defaults": {"weekdays": [0, 1, 2, 3, 4, 5, 6]},
                         "workspaces": {"alpha": {"streak": "expected-days", "plans_dirs": [str(plans)]}}})
    (home / "audio").mkdir(parents=True, exist_ok=True)  # the principal's timed `synthesis audio on` (A26)
    (home / "audio" / "on.json").write_text(json.dumps({"until": (datetime.now().astimezone() + timedelta(hours=2)).isoformat()}),
                                            encoding="utf-8")
    before = snapshot(home)
    assert nudge(home, tmp_path) == []  # the workspace closed, so no evening banner
    said = (tmp_path / "critical-alerts").read_text(encoding="utf-8")
    assert "osascript: " in said and "say: " in said and "1 critical deadline " in said and "passport" not in said.lower()
    assert snapshot(home) == before, "the nudge must never write state"


def test_the_nudge_is_silent_about_critical_deadlines_when_none_is_due_an_alert(tmp_path: Path) -> None:
    home = runtime(tmp_path)
    closed = [{"date": today(), "direction": d, "workspace": w, "ts": "x"} for w in ("alpha", "beta") for d in ("day-start", "day-end")]
    state(home, closed, EVERY_DAY)
    assert nudge(home, tmp_path) == [] and not (tmp_path / "critical-alerts").exists()


# --- the launcher ------------------------------------------------------------------------


def fake_agent(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('#!/bin/sh\nprintf "%s|%s" "$0" "$1"\n', encoding="utf-8")
    path.chmod(0o755)
    return path


def launch(home: Path, env: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(home / "bin" / "day-end"), *args], capture_output=True, text=True,
                          env=env, check=False)


def test_launcher_auto_prefers_codex_and_honors_a_persisted_choice(tmp_path: Path) -> None:
    home = runtime(tmp_path, with_rituals=False)
    bin_dir = tmp_path / "fake-bin"
    codex, claude = fake_agent(bin_dir / "codex"), fake_agent(bin_dir / "claude")
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path)}

    auto = launch(home, env, "-q")
    assert auto.returncode == 0, auto.stderr
    assert auto.stdout.startswith(f"{codex}|") and "Quick Close" in auto.stdout

    (home / "agent-cli").write_text("claude\n", encoding="utf-8")
    chosen = launch(home, env, "-f")
    assert chosen.stdout.startswith(f"{claude}|") and "Mode: full." in chosen.stdout


def test_launcher_accepts_an_explicit_command_path(tmp_path: Path) -> None:
    home = runtime(tmp_path, with_rituals=False)
    agent = fake_agent(tmp_path / "custom-agent")
    done = launch(home, {**os.environ, "DAY_END_AGENT_CMD": str(agent)}, "-o")
    assert done.returncode == 0, done.stderr
    assert "Mode: observer." in done.stdout and "Day-End ritual" in done.stdout


def test_launcher_finds_a_named_agent_in_known_locations(tmp_path: Path) -> None:
    home = runtime(tmp_path, with_rituals=False)
    fake_agent(tmp_path / ".local" / "bin" / "codex")
    done = launch(home, {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "DAY_END_AGENT_CMD": "codex"})
    assert done.returncode == 0, done.stderr
    assert "one-letter mode question" in done.stdout


def test_launcher_fails_closed_when_no_agent_exists(tmp_path: Path) -> None:
    home = runtime(tmp_path, with_rituals=False)
    done = launch(home, {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "empty"), "DAY_END_AGENT_CMD": "codex",
                         "SYNTHESIS_CODEX_BIN": ""})
    assert done.returncode == 127 and "unavailable" in done.stderr


def test_launcher_honors_a_binary_override(tmp_path: Path) -> None:
    home = runtime(tmp_path, with_rituals=False)
    agent = fake_agent(tmp_path / "custom" / "codex")
    done = launch(home, {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "DAY_END_AGENT_CMD": "codex",
                         "SYNTHESIS_CODEX_BIN": str(agent)}, "-q")
    assert done.returncode == 0 and done.stdout.startswith(f"{agent}|")


def test_launcher_refuses_an_unknown_mode(tmp_path: Path) -> None:
    home = runtime(tmp_path, with_rituals=False)
    agent = fake_agent(tmp_path / "custom-agent")
    done = launch(home, {**os.environ, "DAY_END_AGENT_CMD": str(agent)}, "-x")
    assert done.returncode == 2 and "usage" in done.stderr
