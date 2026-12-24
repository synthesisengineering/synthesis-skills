"""What other people rely on has its health checked at every check-in.

A test set up on a principal's own laptop was given to two colleagues, who came to rely on it. It stopped when the
app that ran it restarted, two scheduled check-ins ran afterwards without looking at it, and it was found hours
later by accident. A workspace now declares what a person other than the principal relies on (`relied_on` in the
ritual config), each with the command that says whether it is healthy, and `relied_on.py` runs them all: whatever
is down prints first, and an entry that cannot be run as written counts as down. Committed before the script.
"""
from __future__ import annotations

import errno
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "relied_on.py"
HEALTHY = [sys.executable, "-c", "pass"]
NEEDS = 'could not be run (an entry needs "what" and "by")'
WORDS = 'could not be run ("check" must be a list of words: the program, then its arguments)'


def failing(said: str = "", code: int = 1) -> list:
    """A check that prints `said` on its error stream and exits `code`."""
    return [sys.executable, "-c", "import sys; sys.stderr.write(sys.argv[1]); sys.exit(int(sys.argv[2]))", said, str(code)]


def entry(what: str = "the intake form", by: str = "the sales team", check=HEALTHY) -> dict:
    return {"what": what, "by": by, "check": check}


def run(tmp_path: Path, *args: str, config=None, before: str = "", launch=(sys.executable, str(SCRIPT)), **workspaces):
    """Run the script over a ritual config, in a temporary synthesis home, that declares each workspace's `relied_on`;
    `before` is Python run first in the same interpreter, and `launch` the words that start the script."""
    home = tmp_path / "home"
    (home / "rituals").mkdir(parents=True, exist_ok=True)
    if config is None:
        config = json.dumps({"workspaces": {name: {"relied_on": found} for name, found in workspaces.items()}})
    (home / "rituals" / "config.json").write_text(config, encoding="utf-8")
    env = {**os.environ, "SYNTHESIS_HOME": str(home)}
    env.pop("RITUAL_STATE_DIR", None)
    if before:
        launch = (sys.executable, "-c", before + "\nimport runpy, sys\nsys.argv[:] = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')", str(SCRIPT))
    proc = subprocess.run([*launch, *args], capture_output=True, text=True, env=env)
    return proc.returncode, proc.stdout.splitlines(), proc.stderr


def stopped(pid: int) -> bool:
    """Gone, or ended and only waiting to be collected."""
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return not state or state.startswith("Z")


def test_a_healthy_check_is_ok_and_counted(tmp_path):
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk=[entry()])
    assert (code, lines) == (0, ["ok the intake form", "1 relied on, 0 down"])


def test_a_failing_check_is_down_with_its_exit_code_and_the_first_line_it_printed(tmp_path):
    refused = failing("\n   \n  connection refused  \nand more after it\n", 3)
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk=[entry(check=refused)])
    assert code == 1
    assert lines == ["DOWN the intake form (relied on by the sales team): exit 3: connection refused", "1 relied on, 1 down"]


def test_a_failing_check_that_printed_nothing_has_its_exit_code_alone_and_a_long_line_is_cut(tmp_path):
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk=[
        entry(check=failing()), entry("the status page", check=failing("x" * 300)),
        entry("the wiki", check=failing("first line\n" + "y" * 20000))])   # however much it printed after
    assert code == 1
    assert lines == ["DOWN the intake form (relied on by the sales team): exit 1",
                     "DOWN the status page (relied on by the sales team): exit 1: " + "x" * 200,
                     "DOWN the wiki (relied on by the sales team): exit 1: first line",
                     "3 relied on, 3 down"]


def test_a_check_still_running_at_the_timeout_is_down_and_stopped_with_what_it_started(tmp_path):
    started = tmp_path / "started"
    hung = ["sh", "-c", 'sleep 60 & echo $! > "$0"; wait', str(started)]
    began = time.monotonic()
    code, lines, _ = run(tmp_path, "--workspace", "desk", "--timeout", "2", desk=[entry(check=hung)])
    assert code == 1
    assert lines == ["DOWN the intake form (relied on by the sales team): no answer in 2 s", "1 relied on, 1 down"]
    assert time.monotonic() - began < 30, "the script waited for the check instead of stopping it"
    pid, deadline = int(started.read_text(encoding="utf-8")), time.monotonic() + 10
    while not stopped(pid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert stopped(pid), "what the check started is still running"


def test_a_check_that_exits_0_is_healthy_whatever_it_left_running(tmp_path):
    """The check answered when its program ended; something it started that still holds its output is not waited for."""
    code, lines, _ = run(tmp_path, "--workspace", "desk", "--timeout", "2", desk=[entry(check=["sh", "-c", "sleep 4 & exit 0"])])
    assert (code, lines) == (0, ["ok the intake form", "1 relied on, 0 down"])


def test_a_program_that_does_not_exist_is_down_and_no_shell_reads_the_words(tmp_path):
    marker = tmp_path / "a-shell-ran-this"
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk=[
        entry(check=["no-such-program-anywhere"]),
        entry("the status page", check=["sh-metachar;", "x"]),         # a program of that name, not a command line
        entry("the wiki", check=[f"touch {marker}"]),
        entry("the feed", check=["sh -c", f"touch {marker}"]),
        entry("the notes", check=["a word no program can be handed\x00"])])
    assert code == 1 and not marker.exists()
    assert lines[:4] == [f"DOWN {what} (relied on by the sales team): could not be run (No such file or directory)"
                         for what in ("the intake form", "the status page", "the wiki", "the feed")]
    assert lines[4].startswith("DOWN the notes (relied on by the sales team): could not be run (") and "null" in lines[4]
    assert lines[5:] == ["5 relied on, 5 down"]


def test_a_word_that_starts_with_the_home_sign_names_the_home(tmp_path, monkeypatch):
    """The ritual config goes from Mac to Mac, so the doctor's home paths check fails a full home path in it and asks
    for `~`. Popen takes `~/look.py` for a folder named ~, so an entry written as asked was down for ever. The home goes
    in where a shell would put it, first in a word, and before the guard reads the words."""
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "look.py").write_text("import os, sys\nsys.exit(0 if sys.argv[1:] == [os.environ['HOME'] + '/asked', 'a~/b', '--at=~/c'] "
                                      "else 'got ' + ' '.join(sys.argv[1:]))\n", encoding="utf-8")
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk=[
        entry(check=[sys.executable, "~/look.py", "~/asked", "a~/b", "--at=~/c"])])
    assert (code, lines) == (0, ["ok the intake form", "1 relied on, 0 down"])
    program = tmp_path / "look"
    program.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    program.chmod(0o755)
    assert run(tmp_path, "--workspace", "desk", desk=[entry(check=["~/look"])])[:2] == (0, lines)
    held = tmp_path / "home" / "board"  # inside the synthesis home, which the guard protects
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk=[entry(check=["touch", "~/home/board"])])
    assert code == 1 and "a guard holds it" in lines[0] and not held.exists(), lines


def test_an_entry_that_cannot_be_run_as_written_is_down_and_never_skipped(tmp_path):
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk=[
        entry(check="curl -fsS https://intake.example.com/health"),   # a command line, not a list of words
        entry("the status page", check=[]),                            # no program
        {"what": "the wiki", "by": "two colleagues"},                  # no check
        entry("the feed", check=["curl", "--max-time", 10]),           # a number is not a word
        {"by": "the sales team", "check": HEALTHY},                    # no what
        {"what": "the build cache", "check": HEALTHY},                 # no by
        {"what": " ", "by": "", "check": HEALTHY},                     # both empty
        "the intake form",                                             # not an entry
        entry("the calendar feed")])                                   # the healthy one after them still runs
    assert code == 1
    assert lines == [f"DOWN the intake form (relied on by the sales team): {WORDS}",
                     f"DOWN the status page (relied on by the sales team): {WORDS}",
                     f"DOWN the wiki (relied on by two colleagues): {WORDS}",
                     f"DOWN the feed (relied on by the sales team): {WORDS}",
                     f"DOWN entry 5 (relied on by the sales team): {NEEDS}",
                     f"DOWN the build cache (relied on by nobody named): {NEEDS}",
                     f"DOWN entry 7 (relied on by nobody named): {NEEDS}",
                     f"DOWN entry 8 (relied on by nobody named): {NEEDS}",
                     "ok the calendar feed",
                     "9 relied on, 8 down"]


def test_a_relied_on_that_is_not_a_list_is_read_as_one_entry(tmp_path):
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk=entry())
    assert (code, lines) == (0, ["ok the intake form", "1 relied on, 0 down"])
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk="the intake form")
    assert (code, lines) == (1, [f"DOWN entry 1 (relied on by nobody named): {NEEDS}", "1 relied on, 1 down"])


def test_nothing_declared_is_one_line_and_no_failure(tmp_path):
    for declared in ({}, {"relied_on": []}, {"relied_on": None}):
        code, lines, _ = run(tmp_path, "--workspace", "desk", config=json.dumps({"workspaces": {"desk": declared}}))
        assert (code, lines) == (0, ["nothing another person relies on is declared for desk"]), declared


def test_a_relied_on_that_is_there_and_is_not_a_list_is_a_malformed_entry_never_nothing_declared(tmp_path):
    """Review round 3, finding 21: `false`, `0`, `""` and `{}` were read as nothing declared, and the check passed.
    A declaration that is there is read as one entry, so a malformed one is down as any malformed entry is."""
    for declared in ({}, False, 0, ""):
        code, lines, _ = run(tmp_path, "--workspace", "desk", desk=declared)
        assert (code, lines) == (1, [f"DOWN entry 1 (relied on by nobody named): {NEEDS}", "1 relied on, 1 down"]), declared
    code, lines, _ = run(tmp_path, "--all", "--json", desk=False, lab=[])
    found = json.loads("\n".join(lines))
    assert code == 1 and found["down"] == 1 and found["nothing_declared"] == ["lab"], found



    """The settings are read the way every ritual script reads them: the defaults, then the workspace's own."""
    config = json.dumps({"defaults": {"relied_on": [entry()]},
                         "workspaces": {"desk": {}, "lab": {"relied_on": [entry("the build cache")]}, "attic": {"relied_on": []}}})
    code, lines, _ = run(tmp_path, "--all", config=config)
    assert (code, lines) == (0, ["ok desk: the intake form", "ok lab: the build cache",
                                 "nothing another person relies on is declared for attic", "2 relied on, 0 down"])


def test_whatever_is_down_prints_first_whatever_its_place_in_the_config(tmp_path):
    found = [entry(name, check=HEALTHY if name in "ace" else failing()) for name in "abcde"]
    code, lines, _ = run(tmp_path, "--workspace", "desk", desk=found)
    assert code == 1
    assert [line.split(" (")[0] for line in lines] == ["DOWN b", "DOWN d", "ok a", "ok c", "ok e", "5 relied on, 2 down"]


def test_all_checks_every_workspace_and_names_it_on_each_line(tmp_path):
    code, lines, _ = run(tmp_path, "--all", desk=[entry(), entry("the status page", "two colleagues", failing("refused"))],
                         lab=[entry("the build cache", "the release team")], attic=[])
    assert code == 1
    assert lines == ["DOWN desk: the status page (relied on by two colleagues): exit 1: refused",
                     "ok desk: the intake form",
                     "ok lab: the build cache",
                     "nothing another person relies on is declared for attic",
                     "3 relied on, 1 down"]


def test_all_with_nothing_declared_anywhere_says_so_in_one_line(tmp_path):
    code, lines, _ = run(tmp_path, "--all", desk=None, lab=[])
    assert (code, lines) == (0, ["nothing another person relies on is declared for desk, lab"])
    code, lines, _ = run(tmp_path, "--all")
    assert (code, lines) == (0, ["nothing another person relies on is declared for any workspace"])


def test_json_carries_each_row_with_whatever_is_down_first(tmp_path):
    code, lines, _ = run(tmp_path, "--all", "--json", attic=[],
                         desk=[entry(), entry("the status page", "two colleagues", failing("refused", 7))])
    assert code == 1
    assert json.loads("\n".join(lines)) == {
        "relied_on": [{"workspace": "desk", "what": "the status page", "by": "two colleagues", "ok": False, "why": "exit 7: refused"},
                      {"workspace": "desk", "what": "the intake form", "by": "the sales team", "ok": True, "why": ""}],
        "down": 1, "nothing_declared": ["attic"]}


def test_a_config_that_cannot_be_read_or_a_workspace_not_in_it_is_never_a_pass(tmp_path):
    unreadable = ("{not json", json.dumps(["desk"]), json.dumps({"workspaces": {"desk": "the intake form"}}))
    for config in unreadable:
        code, lines, err = run(tmp_path, "--all", config=config)
        assert code == 2 and lines == [] and err.startswith("NOT CHECKED: ") and "config.json: " in err, (config, err)
    code, lines, err = run(tmp_path, "--workspace", "lab", desk=[entry()])
    assert code == 2 and lines == [] and err.startswith("NOT CHECKED: ") and err.rstrip().endswith("config.json: workspace lab is not in it"), err


# ---- the rituals run it ---------------------------------------------------------------------------------------

SKILL = SCRIPT.parents[1]
COMMAND = "python3 -s <rituals>/scripts/relied_on.py --workspace <W>"  # -s: the user's own site folder loads nothing into the runtime's copy
LEADS = "**A `DOWN` line is the first thing in the plan and in the reply to the principal, before anything else,**"
INCIDENT = ("It is an incident, so the principal is told first, with who is affected and what the fix is, and the people "
            "affected are told only on the principal's approval.")


def reference(name: str) -> str:
    return (SKILL / "references" / name).read_text(encoding="utf-8")


def test_day_start_each_mid_day_sync_and_day_end_run_it_and_say_what_a_down_line_asks_for():
    """A mechanism nobody is told to run is not a control. Each ritual's own checklist carries the command, and the
    step that carries it says where a DOWN line goes and who is told."""
    for name in ("day-start.md", "mid-day-and-modes.md", "day-end.md", "procedure.md"):
        step = next((line for line in reference(name).splitlines() if COMMAND in line), "")
        assert step, f"{name} does not run the check"
        assert LEADS in step and INCIDENT in step, f"{name}: the step does not say what a DOWN line asks for"


NOT_RUN = ("never started", "printed none of the lines", "never read as healthy")


def test_every_place_that_says_how_to_take_the_result_says_a_check_that_did_not_run_is_never_healthy():
    """Review round 3, finding 24: each ritual said what a `DOWN` line and exit 2 ask for, and nothing of a checker
    that never started or printed none of the lines it documents, so such a run was free to be read as all clear.
    Each place that says how to take the result says that it is reported first, as not checked."""
    places = {name: next(line for line in reference(name).splitlines() if COMMAND in line)
              for name in ("day-start.md", "mid-day-and-modes.md", "day-end.md", "procedure.md")}
    places["scripts.md"] = next(line for line in reference("scripts.md").splitlines() if "scripts/relied_on.py" in line)
    places["plan-format.md"] = reference("plan-format.md").split("**Down section**")[1].split("\n\n")[0]
    places["observer mode"] = next(line for line in reference("mid-day-and-modes.md").split("### What Observer Mode Keeps")[1].splitlines()
                                   if "relied_on.py" in line)
    for where, text in places.items():
        text = " ".join(text.split())
        for words in NOT_RUN:
            assert words in text, (where, words)
    assert "reported first, as not checked" in " ".join(places["day-start.md"].split())


def test_it_is_the_first_check_each_ritual_runs():
    """What is down is the first thing reported, so the check runs before the rest: after the date at day-start,
    before any surface at a sync, before the mode question at day-end."""
    step_1 = reference("day-start.md").split("\n## 1. ")[1].split("\n## ")[0]
    assert COMMAND in [line for line in step_1.splitlines() if line.startswith("- [ ]")][1]
    sync = reference("mid-day-and-modes.md").split("\n## Mid-Day Sync Protocol\n")[1].split("\n## ")[0]
    assert COMMAND in sync and sync.index(COMMAND) < sync.index("1. **Slack**")
    day_end = reference("day-end.md")
    assert COMMAND in day_end and day_end.index(COMMAND) < day_end.index("ask the user the one-letter mode question")


def test_a_ritual_in_observer_or_concurrent_seats_mode_keeps_the_check():
    modes = reference("mid-day-and-modes.md")
    for heading in ("### What Observer Mode Keeps (Non-Negotiable)", "### What Concurrent-Seats Mode Keeps (Non-Negotiable)"):
        assert "relied_on.py --workspace <W>" in modes.split(heading)[1].split("\n#")[0], heading


def test_the_plan_opens_with_what_is_down():
    plan = reference("plan-format.md")
    assert "## Down: needs your attention" in plan
    assert plan.index("## Down: needs your attention") < plan.index("## Critical deadlines: needs your attention")
    assert "`## Down: needs your attention`" in reference("day-start.md").split("\n## 6. ")[1].split("\n## ")[0]
    assert "`## Down: needs your attention`" in reference("critical-deadlines.md").split("\n## Where it lives in the plan\n")[1].split("\n## ")[0]


def test_the_scripts_page_shows_the_command_and_the_key_and_the_example_config_declares_one():
    scripts = reference("scripts.md")
    assert "| `python3 -s <rituals>/scripts/relied_on.py --workspace <W>\\|--all [--timeout SECONDS] [--json]` |" in scripts
    assert '`"relied_on": [{"what": ' in scripts
    example = json.loads((SKILL / "assets" / "ritual-config.example.json").read_text(encoding="utf-8"))
    found = [declared for conf in example["workspaces"].values() for declared in conf.get("relied_on", [])]
    assert found, "the example config declares nothing another person relies on"
    for declared in found:  # the shape the script runs
        assert declared["what"].strip() and declared["by"].strip()
        assert declared["check"] and all(isinstance(word, str) for word in declared["check"])


def test_the_skill_binds_it():
    rules = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("## Binding rules")[1].split("## Contents")[0]
    rule = next((line for line in rules.splitlines() if "`relied_on.py`" in line), "")
    assert rule and "`DOWN`" in rule and "approval" in rule


def test_a_check_the_guard_would_hold_for_an_agent_is_never_started(tmp_path: Path) -> None:
    """A check is a standing command: written into the ritual config once, it runs at every ritual and every wake
    with no guard looking at it, where the same words typed by an agent would have been held. Each check is put to
    the guard as the shell command it is, and one the guard holds or refuses counts as down and is not run."""
    ran, tools = tmp_path / "ran", tmp_path / "tools"
    tools.mkdir()
    for name in ("wrangler", "cloudflared"):
        (tools / name).write_text(f'#!/bin/sh\necho "$0" >> "{ran}"\n', encoding="utf-8")
        (tools / name).chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.json").write_text(json.dumps({"temporary_addresses": {}}), encoding="utf-8")
    code, lines, _ = run(tmp_path, "--workspace", "w", w=[
        entry("the site", check=[str(tools / "wrangler"), "pages", "deploy", "dist", "--project-name=site"]),
        entry("the tunnel", check=[str(tools / "cloudflared"), "tunnel", "--url", "http://localhost:1"]),
        entry("the form")])
    out = "\n".join(lines)
    assert code == 1 and not ran.exists(), out
    assert out.count("could not be run (a guard holds it, as it would for an agent:") == 2, out
    assert "DOWN the site" in out and "DOWN the tunnel" in out and "ok the form" in out and "3 relied on, 2 down" in out


def test_a_guard_config_that_cannot_be_read_checks_nothing(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.json").write_text("{not json", encoding="utf-8")
    code, lines, err = run(tmp_path, "--workspace", "w", w=[entry()])
    assert code == 2 and "NOT CHECKED" in err and lines == []


def test_a_guard_config_that_is_not_an_object_checks_nothing_and_raises_nothing(tmp_path: Path) -> None:
    """Review round 3, finding 22: a guard config of `[]` or `null` loads as JSON and is no settings at all; the
    script raised AttributeError while putting the first check to the guard."""
    home = tmp_path / "home"
    home.mkdir()
    for found in ("[]", "null", '"deploy"', "3"):
        (home / "config.json").write_text(found, encoding="utf-8")
        code, lines, err = run(tmp_path, "--workspace", "w", w=[entry()])
        assert (code, lines) == (2, []) and "Traceback" not in err, (found, err)
        assert err == f"NOT CHECKED: the guards' config cannot be read, so no check can be judged: {home / 'config.json'} is not a JSON object\n", err


FULL = """
import errno, tempfile
made, calls = tempfile.TemporaryFile, []
def full(*args, **kwargs):  # the disk is full when the first check's output file is made, and has room after
    calls.append(1)
    if len(calls) == 1:
        raise OSError(errno.ENOSPC, "No space left on device")
    return made(*args, **kwargs)
tempfile.TemporaryFile = full
"""


def test_a_check_whose_output_file_cannot_be_made_could_not_be_run_and_the_rest_still_run(tmp_path: Path) -> None:
    """Review round 3, finding 23: the file a check's output goes to was made before anything that catches an error,
    so a full disk ended the script with a traceback and no check after it ran."""
    code, lines, err = run(tmp_path, "--workspace", "desk", before=FULL, desk=[entry(), entry("the status page")])
    assert "Traceback" not in err, err
    assert (code, lines) == (1, [f"DOWN the intake form (relied on by the sales team): could not be run ({os.strerror(errno.ENOSPC)})",
                                 "ok the status page", "2 relied on, 1 down"])


def test_a_checker_that_cannot_import_its_runtime_prints_one_not_checked_line_and_exits_2(tmp_path: Path) -> None:
    """Review round 3, finding 24: with no `synthesis` to import, the checker ended in a traceback, which no ritual
    step told the reader how to take. It says, in one line, that nothing was checked and why."""
    copy = tmp_path / "plugin" / "skills" / "synthesis-daily-rituals" / "scripts" / "relied_on.py"
    copy.parent.mkdir(parents=True)
    copy.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    absent = run(tmp_path, "--all", launch=(sys.executable, "-I", "-S", str(copy)), desk=[entry()])  # no runtime beside it, none installed
    assert absent == (2, [], "NOT CHECKED: the synthesis runtime cannot be imported, so nothing was checked: No module named 'synthesis'\n")
    (tmp_path / "plugin" / "synthesis").mkdir()
    (tmp_path / "plugin" / "synthesis" / "__init__.py").write_text("", encoding="utf-8")   # a runtime with its modules missing
    code, lines, err = run(tmp_path, "--all", launch=(sys.executable, "-I", "-S", str(copy)), desk=[entry()])
    assert (code, lines) == (2, []) and err.count("\n") == 1 and "Traceback" not in err, err
    assert err.startswith("NOT CHECKED: the synthesis runtime cannot be imported, so nothing was checked: cannot import name 'guards'"), err
