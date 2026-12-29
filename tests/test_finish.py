"""A project's finish line and the stop that holds a project to it (synthesis/finish.py): the list is read from the record,
each stop comes from facts, and only words the principal typed lift one.

The day this was written for: projects had run for days and weeks on work they gave themselves, and shipped nothing.
"""

import json
import re
import statistics
import time
from datetime import date, datetime, timedelta
from datetime import time as at
from pathlib import Path
from types import SimpleNamespace

import pytest

from synthesis import autopilot, board, cli, decisions, finish, hook, paths, project, reply_check

DAY = 24 * 3600
STEPS = ("[ ] 1. Save a note", "[ ] 2. Find it again", "[ ] 3. Put it in the store")
ONE_MESSAGE = ("People can save and find a note in the test build. The store listing is in the way: it needs a screenshot. The "
               "shortest way to ship is that one picture.\n\nShip that, extend it, or end it?")


@pytest.fixture
def clock(monkeypatch):
    """The module's clock, at noon today until a test moves it, and the one that stands still while the Mac is `asleep`."""
    def wait(days=0.0, minutes=0.0, asleep=False):
        moved.now += days * DAY + minutes * 60
        moved.slept += (days * DAY + minutes * 60) * asleep
        return moved.now
    moved = SimpleNamespace(now=datetime.combine(date.today(), at(12)).timestamp(), slept=0.0, wait=wait)
    monkeypatch.setattr(finish, "time", SimpleNamespace(time=lambda: moved.now, monotonic=lambda: moved.now - moved.slept))
    return moved


@pytest.fixture
def seated(monkeypatch):
    """A chat a person sits at, and a network that shows a repository with no release."""
    from synthesis import doctor
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(doctor, "fetch_text", QUIET)


@pytest.fixture
def home(tmp_path, write_config):
    root = tmp_path / "kb"
    (root / "projects").mkdir(parents=True)
    write_config({"knowledge_roots": [str(root)]})
    return root


def section(steps=STEPS, *, outcome="A person keeps notes in one place.", ships="GitHub release org/notes", started=0, due=14, more=""):
    """The section as a record holds it; `started` and `due` in days from today, None to leave the line out."""
    said = [("Outcome", outcome), ("Ships to", ships), ("Started", started), ("Due", due)]
    said = [(name, (date.today() + timedelta(days=value)).isoformat() if isinstance(value, int) else value) for name, value in said if value is not None]
    return ("## Finish line\n\n" + "\n".join(f"**{name}:** {value}" for name, value in said) + more + "\n\n"
            + "\n".join(f"- {step}" for step in steps) + "\n")


def make(home, name="alpha", text=None, *, bounded=True, status="active", session="S1", **said):
    """A project with its index entry and its record, and `session` bound to it."""
    folder = home / "projects" / name
    folder.mkdir(exist_ok=True)
    index = home / "projects" / "index.yaml"
    if not index.is_file() or f"- id: {name}\n" not in index.read_text(encoding="utf-8"):
        with index.open("a", encoding="utf-8") as rows:
            rows.write(f"- id: {name}\n  status: {status}\n  bounded: {str(bounded).lower()}\n  title: {name}\n")
    write(folder, section(**said) if text is None else text)
    if session:
        board.touch(session, project=name, harness="claude-code")
    return folder


def write(folder, text, before="**Phase:** Building.\n"):
    (folder / "CONTEXT.md").write_text(f"# {folder.name}\n\n{before}\n{text}\n## Notes\n\n- [ ] not a step of the list\n", encoding="utf-8")


def ends(session="S1", reply="Done.", sent=False):
    return finish.turn_end({"session_id": session, "last_assistant_message": reply}, sent)


def turn(clock, minutes=0.0, session="S1", words="", reply="Done.", **ended):
    """A turn from its prompt to its end: what goes back to the chat at its end."""
    finish.prompted(session, words)
    clock.wait(minutes=minutes)
    return ends(session, reply, **ended)


def worked(name="alpha") -> float:
    """The hours counted since the last thing that counts."""
    return round(finish.look(finish.of(project.find(name)))["spent"] / 3600, 2)


def stop_it(clock, days=3.01):
    """The stop, as a chat meets it: first seen, then nothing for more than three days."""
    finish.look(finish.of(project.find("alpha")))
    clock.wait(days=days)


class Missing(OSError):
    code = 404


def web(pages: dict):
    """The network as a dictionary: the first address that begins the one asked for, and 404 for any other."""
    def fetch(url):
        for start, text in pages.items():
            if url.startswith(start):
                if isinstance(text, Exception):
                    raise text
                return text
        raise Missing(url)
    return fetch


RELEASES = "https://api.github.com/repos/org/notes/releases/latest"
QUIET = web({RELEASES: Missing("404"), "https://api.github.com/repos/org/notes": "{}"})  # a public repository with no release yet


# ---- the list ---------------------------------------------------------------------------------------------------------

def test_a_finish_line_is_read_from_its_section_alone(home):
    folder = make(home, steps=("[x] 1. Save a note", "[-] 2. Sync it: the store's own backup does that", "[ ] 3. Find it again\n  - [ ] by its words",
                               "[ ] 4. Put it in the store"),
                  more="\n\n```\n- [ ] an example is no step\n```\n<!-- a note -->")
    line = finish.of(folder)
    assert [mark for mark, _ in line.steps] == ["x", "-", " ", " "] and not line.lacks and not line.runs
    assert line.outcome.startswith("A person keeps") and line.ships == "GitHub release org/notes"
    assert (line.started, line.due) == (date.today(), date.today() + timedelta(days=14)) and line.name == line.call == "alpha"


@pytest.mark.parametrize("bounded,status,text,held", [
    (True, "active", "", "lacks"), (True, "active", None, "held"), (False, "active", None, "held"),
    (False, "active", "", None), (True, "paused", "", None), (True, "paused", None, None), (True, "completed", None, None)])
def test_a_project_with_an_end_is_held_and_a_standing_or_resting_one_is_not(home, bounded, status, text, held):
    line = finish.of(make(home, text=text, bounded=bounded, status=status))
    assert {None: line is None, "held": bool(line and not line.lacks), "lacks": bool(line and len(line.lacks) == 4)}[held]


@pytest.mark.parametrize("heading", ["## Finish line · December 28, 2026, Eastern", "## Finish line • December 26, 2026", "## Finish line: 1.0"])
def test_a_heading_that_says_more_is_the_finish_line_still(home, heading):
    """Two of the first three chats that wrote one put its date in the heading (2026-12-26), and were told they had none."""
    line = finish.of(make(home, text=section().replace("## Finish line", heading)))
    assert not line.lacks and line.steps
    prose = finish.of(make(home, "beta", f"{heading}\n\nThis is a delivery target.\n\n1. Submit the update.\n"))
    assert "beta has a finish line the program can't read yet: it lacks Outcome, Ships to, Due" in finish.missing(prose)


def test_a_section_the_program_cannot_read_says_what_it_lacks(home):
    prose = ("## Finish line\n\n**Outcome:** An editor reads a story's review in the assistant.\n**Next date:** December 30.\n\n"
             "- **1. The listing.** Waits for the store.\n")
    line = finish.of(make(home, text=prose))
    assert line.lacks == ["Ships to", "Due (a date: 2027-01-31)", "steps (`- [ ] 1. ...`, each at the margin)"]
    said = finish.missing(line)
    assert "has a finish line the program can't read yet: it lacks Ships to" in said and finish.form() in said


def test_the_form_is_read_once_its_places_are_filled_and_not_before(home):
    assert len(finish.of(make(home, text=finish.form())).lacks) == 2  # its dates and its two steps are there; the rest is a place
    filled = finish.form().replace("<what a person can do once this ships>", "A person keeps notes.").replace(
        "<App Store 1234567890, GitHub release owner/repository, https://a.page/ or /a/file>", "https://notes.example/")
    line = finish.of(make(home, text=filled))
    assert not line.lacks and len(line.steps) == 2 and line.due == date.today() + timedelta(days=14)


def test_an_index_is_read_by_its_entries_lines_and_says_nothing_of_one_that_is_missing(home):
    (home / "projects" / "index.yaml").write_text(
        "# projects\nprojects:\n- id: one\n  status: active\n  bounded: true\n  description: a line\n    status: paused\n- id: two\n"
        "  bounded: false\n  status: paused\ninitiatives:\n- id: three\n  status: \"active\"\n", encoding="utf-8")
    assert finish.entries(home) == [("one", "active", True), ("two", "paused", False), ("three", "active", False)]
    assert finish.entries(home / "nowhere") == []


# ---- the facts --------------------------------------------------------------------------------------------------------

def test_three_days_with_no_step_closed_and_nothing_shipped_stop_a_project(home, clock):
    folder = make(home)
    assert not finish.look(finish.of(folder))["why"]
    clock.wait(days=2.9)
    assert not finish.look(finish.of(folder))["why"]
    clock.wait(days=0.2)
    facts = finish.look(finish.of(folder))
    assert facts["why"].startswith("no step closed and nothing shipped since") and not facts["asked"]
    assert finish.sentence(finish.of(folder), facts).startswith("alpha: STOPPED, no step closed")


def test_a_closed_step_or_a_release_starts_the_three_days_again(home, clock):
    folder = make(home)
    finish.look(finish.of(folder))
    clock.wait(days=2)
    make(home, steps=("[x] 1. Save a note", *STEPS[1:]))
    assert finish.look(finish.of(folder))["closed"] == 1
    clock.wait(days=2.9)
    line = finish.of(folder)
    assert not finish.look(line)["why"]
    finish._change(line, lambda kept: {**kept, "shipped": "v1 on GitHub", "shipped_at": clock.now})
    clock.wait(days=2.9)
    facts = finish.look(line)
    assert not facts["why"] and "last shipped v1 on GitHub" in finish.sentence(line, facts)
    clock.wait(days=0.2)
    assert finish.look(line)["why"]


def test_a_list_that_fills_as_fast_as_it_empties_stops_whoever_filled_it(home, clock):
    """The loop itself: a chat closes work every day and finds as much again, so it never comes nearer to shipping."""
    steps, folder = list(STEPS), make(home)
    finish.look(finish.of(folder))
    for n in range(1, 4):
        clock.wait(days=1.01)
        steps[n - 1] = steps[n - 1].replace("[ ]", "[x]")
        steps.append(f"[ ] {3 + n}. Harden what review {n} found")
        make(home, steps=steps)
        facts = finish.look(finish.of(folder))
    assert facts["closed"] == 3 and len(facts["left"]) == 3 and facts["why"].startswith("no step closed and nothing shipped")


def test_a_list_settles_in_its_first_hour_and_only_then_counts_what_is_added(home, clock):
    folder = make(home, steps=STEPS[:1])
    finish.look(finish.of(folder))
    clock.wait(minutes=30)
    make(home)
    assert not finish.look(finish.of(folder))["added"]
    clock.wait(minutes=90)
    assert finish.look(finish.of(folder))["added"] == 0 and not finish.grown(finish.of(folder), finish.look(finish.of(folder)))
    make(home, steps=(*STEPS, "[ ] 4. Read it aloud"), due=21)
    line = finish.of(folder)
    said = finish.grown(line, finish.look(line))
    assert "has 1 more step(s) than the principal accepted and moved its date" in said and "Only their words do that" in said
    make(home, steps=("[ ] 1. Save a note", "[ ] 2. Find it again"), due=7)  # a shorter list and an earlier date need nobody's word,
    assert not finish.grown(finish.of(folder), finish.look(finish.of(folder)))
    make(home, due=7)  # and what was taken out leaves no room for another
    assert finish.look(finish.of(folder))["added"] == 1


def test_a_passed_date_stops_a_project_that_still_closes_steps(home, clock):
    folder = make(home, due=2, steps=STEPS)
    finish.look(finish.of(folder))
    clock.wait(days=1)
    make(home, due=2, steps=("[x] 1. Save a note", *STEPS[1:]))
    clock.wait(days=1.4)
    assert not finish.look(finish.of(folder))["why"]  # still its last day
    clock.wait(days=0.2)
    assert finish.look(finish.of(folder))["why"].endswith("has passed")


def test_work_released_and_waiting_for_a_first_use_is_no_open_step_until_it_comes_back(home, clock):
    back = (date.today() + timedelta(days=5)).isoformat()
    folder = make(home, steps=("[x] 1. Save a note", f"[ ] 2. [wait: first real use, back {back}] Find it again", "[ ] 3. [wait: first real use, back 2031-01-01] Share it"))
    facts = finish.look(finish.of(folder))
    assert (len(facts["left"]), facts["released"]) == (1, 1)  # a date years ahead hides nothing
    assert "1 released and waiting for a first use" in finish.sentence(finish.of(folder), facts)
    clock.wait(days=5)
    assert len(finish.look(finish.of(folder))["left"]) == 2


def test_a_project_whose_every_step_waits_on_someone_is_brought_up_once(home, clock):
    folder = make(home, due=30, steps=("[x] 1. Send it to the store", "[ ] 2. [wait: the store's review] Ship it"))
    finish.look(finish.of(folder))
    clock.wait(days=3.1)
    assert finish.look(finish.of(folder))["why"]
    assert "every step left waits" in finish.sentence(finish.of(folder), finish.look(finish.of(folder)))
    ends(reply=ONE_MESSAGE)
    clock.wait(minutes=5)
    finish.prompted("S1", "extend it, the store takes a week")
    finish.accept(finish.of(folder), "extend it")
    clock.wait(days=9)
    assert not finish.look(finish.of(folder))["why"]


def test_what_another_mac_wrote_down_of_the_principals_answer_counts_here(home, clock):
    folder = make(home)
    stop_it(clock)
    assert finish.look(finish.of(folder))["why"]
    stamp = datetime.fromtimestamp(clock.now - 600).astimezone().isoformat(timespec="minutes")
    due = date.today() + timedelta(days=20)
    make(home, due=20, more=f'\n**Accepted:** {stamp}, 3 steps, due {due}: "extend it"')
    facts = finish.look(finish.of(folder))
    assert not facts["why"] and not finish.grown(finish.of(folder), facts) and facts["due"] == due


# ---- what a chat is told ----------------------------------------------------------------------------------------------

def test_every_chat_gets_the_finish_line_first_and_the_question_that_each_piece_of_work_has_to_answer(home, clock):
    folder = make(home, steps=("[x] 1. Save a note", *STEPS[1:]))
    (folder / "PRIME-DIRECTIVE.md").write_text("Keep notes simple.\n", encoding="utf-8")
    said = project.brief(folder, "S1").split("\n\n")
    assert said[1].startswith("Finish line of alpha: day 1 of 15 · due ") and "1 of 3 steps closed · next: 2. Find it again" in said[1]
    assert finish.WORTH in said[1] and "busywork" in finish.WORTH and "what that person will notice" in finish.WORTH
    assert said[2] == "Keep notes simple."


def test_a_project_with_an_end_and_no_finish_line_is_told_to_write_one_before_anything_else(home, clock):
    folder = make(home, text="")
    said = project.brief(folder, "S1")
    assert "alpha has an end and no finish line. Before anything else, write it" in said and "**Ships to:**" in said
    assert "alpha has an end" in ends()  # once a day at the end of a turn
    assert not ends() and not ends(session="S2")
    clock.wait(days=1.01)
    assert ends()


def test_a_chat_that_does_not_write_the_records_is_not_asked_to_write_the_finish_line(home, clock):
    folder = make(home, text="")
    write(folder, "", before=f"**Record writer:** {project.writer_id('S1')}\n")
    board.touch("S2", project="alpha", harness="claude-code")
    assert "Before anything else, write it" in project.brief(folder, "S1") and ends("S1")
    said = project.brief(folder, "S2")
    assert "The chat that writes its records owes it" in said and "**Ships to:**" not in said
    clock.wait(days=2)
    assert not ends("S2")


def test_a_finished_list_says_close_the_project_and_start_nothing(home):
    said = finish.brief(make(home, steps=("[x] 1. Save a note", "[-] 2. Share it: nobody asked")))
    assert "1 of 2 steps closed, 1 not done · every step has its end" in said
    assert "close the project, and start nothing: new work needs the principal's own words" in said


def test_nothing_that_goes_wrong_with_a_finish_line_costs_a_chat_its_start(home, monkeypatch):
    folder = make(home)
    monkeypatch.setattr(finish, "of", lambda where: 1 / 0)
    assert finish.brief(folder) == "" and "Active project: alpha" in project.brief(folder, "S1")


# ---- the stop, at a turn's end ------------------------------------------------------------------------------------------

def test_a_stopped_project_brings_the_principal_one_message_and_waits(home, clock):
    make(home)
    stop_it(clock)
    first = ends()
    assert "alpha is stopped" in first and "Start nothing new" in first and finish.ASKS in first
    assert not ends(sent=True)  # a turn goes back once
    assert not ends(reply=ONE_MESSAGE) and finish.look(finish.of(project.find("alpha")))["asked"] == clock.now
    clock.wait(minutes=60)
    assert not ends()  # the same day, nothing they typed: a wake or a helper's report does not nag them
    finish.prompted("S1", "what is the weather?")
    again = ends()
    assert "The principal was asked on" in again and "end the reply with the question" in again
    assert not ends(reply=f"Sunny.\n\n{finish.ASKS}")
    clock.wait(days=1.1)
    assert "The principal was asked on" in ends()


def test_the_question_is_known_by_its_words_whatever_marks_it_carries(home, clock):
    make(home)
    stop_it(clock)
    assert not ends(reply="It is ready.\n\n**Ship that, extend it, or end it?**") and ends(session="S1", reply="x") == ""


def test_the_one_message_passes_every_other_check_of_a_reply(home, clock):
    session = {"session_id": "S1", "last_assistant_message": ONE_MESSAGE}
    assert reply_check.check(session, {}) is None and not decisions.reply_problem(ONE_MESSAGE, session)


def test_a_list_that_grew_goes_back_once_for_each_change(home, clock):
    make(home)
    finish.look(finish.of(project.find("alpha")))
    clock.wait(minutes=90)
    make(home, steps=(*STEPS, "[ ] 4. Read it aloud"))
    assert "has 1 more step(s)" in ends() and not ends()
    make(home, steps=(*STEPS, "[ ] 4. Read it aloud", "[ ] 5. Sing it"))
    assert "has 2 more step(s)" in ends()
    make(home)
    assert not ends()


# ---- the hours of work --------------------------------------------------------------------------------------------------

def test_the_time_of_every_turn_of_every_chat_adds_up_until_something_counts(home, clock):
    """The day this was written for: projects went round for hours in turns the principal began, with no step closed, while
    the stop counted days."""
    folder = make(home)
    board.touch("S2", project="alpha", harness="codex")
    turn(clock, 40, words="how is it going?")
    clock.wait(minutes=300)  # nobody works
    turn(clock, 30, session="S2")  # a wake, an automation or a helper's report began it
    assert worked() == round(70 / 60, 2)
    assert "no step closed in the last 1.2 hours of work" in finish.sentence(finish.of(folder), finish.look(finish.of(folder)))
    finish.prompted("S1")
    clock.wait(minutes=50)
    make(home, steps=("[x] 1. Save a note", *STEPS[1:]))
    ends()
    assert worked() == 0  # a step closed,
    turn(clock, 45)
    finish._change(finish.of(folder), lambda kept: {**kept, "shipped": "v1 on GitHub", "shipped_at": clock.now})
    assert worked() == 0  # something shipped,
    turn(clock, 45, words="keep going with this list")
    finish.accept(finish.of(folder), "keep going with this list")
    assert worked() == 0  # or they answered
    turn(clock, 20)
    assert worked() == round(20 / 60, 2) and "hours of work" not in finish.sentence(finish.of(folder), finish.look(finish.of(folder)))


def test_a_step_closed_while_the_list_is_still_being_written_starts_the_hours_over(home, clock):
    make(home)
    turn(clock, 45)
    make(home, steps=("[x] 1. Save a note", *STEPS[1:]))
    turn(clock, 10)
    assert worked() == round(10 / 60, 2)
    assert not turn(clock, 119) and not turn(clock, 15)


def test_a_list_that_fills_as_fast_as_it_empties_goes_on_counting(home, clock):
    make(home)
    turn(clock, 60)
    make(home, steps=("[x] 1. Save a note", *STEPS[1:], "[ ] 4. Harden what a review found"))
    turn(clock, 60)
    assert worked() == 2


def test_a_turn_counts_for_what_it_worked_and_no_more(home, clock):
    make(home)
    turn(clock)
    finish.prompted("S1")
    clock.wait(minutes=20)
    clock.wait(minutes=600, asleep=True)  # the lid was closed in the middle of it
    ends()
    assert worked() == round(20 / 60, 2)
    turn(clock, 14 * 60)  # a question held it open all night
    assert worked() == round(20 / 60, 2) + 2
    make(home, "beta", session="S3")
    turn(clock, session="S3")
    finish.prompted("S3", "do that")
    clock.wait(minutes=12)
    finish.prompted("S3", "no, this")  # it was interrupted, or this prompt joined it,
    assert worked("beta") == 0.2
    clock.wait(minutes=300)
    finish.prompted("S3", "good morning")  # and one nobody saw end is not counted to the next morning
    assert worked("beta") == 0.7
    clock.wait(minutes=6)
    ends("S3")
    assert worked("beta") == 0.8


def test_a_turn_a_hook_sent_back_counts_to_its_real_end_and_a_quiet_chat_does_not(home, clock):
    make(home)
    turn(clock, 30)
    finish.running("S1")  # the turn-end hook's, for a turn it sends on
    clock.wait(minutes=30)
    ends()
    assert worked() == 1
    clock.wait(minutes=90)
    ends()  # a turn whose beginning no hook saw
    assert worked() == 1


def test_each_two_and_a_half_hours_that_closed_nothing_send_a_chat_back_once_and_ask_nobody(home, clock):
    folder = make(home)
    assert not turn(clock, 80) and not turn(clock, 60)
    said = turn(clock, 15)
    assert said.startswith("alpha: no step closed and nothing shipped in the last 2.6 hours of work. Stop this line of work.")
    for words in ("Say in one line why", "closes the next listed step (1. Save a note)", "or ships the part that works", "do that now",
                  "not another check, rehearsal, review or record", "Ask the principal nothing for it", "drop nothing from the list"):
        assert words in said
    assert not ends(sent=True) and not turn(clock, 60) and not turn(clock, 60)  # once
    again = turn(clock, 30)
    for words in ("in the last 5.1 hours of work. Stop this line of work and ship the part that works today", "indented parts under its step (1. Save a note)",
                  "in one line what ships and what is left"):
        assert words in again
    assert not turn(clock, 100) and "in the last 7.8 hours of work" in turn(clock, 60) and not turn(clock, 60)
    assert not finish.look(finish.of(folder))["why"] and not decisions.reply_problem(said + again, {"session_id": "S1"}) and "?" not in said + again
    make(home, steps=("[x] 1. Save a note", *STEPS[1:]))
    assert not turn(clock, 5) and not turn(clock, 119)
    assert "closes the next listed step (2. Find it again)" in turn(clock, 40)  # and again when the hours have started over


def test_a_turn_that_runs_on_is_held_once_at_each_crossing_and_its_helpers_never(home, clock, monkeypatch, capsys):
    """Turns of one to three hours went round inside themselves and met no turn's end."""
    make(home)
    monkeypatch.setattr(hook, "time", SimpleNamespace(time=lambda: clock.now, monotonic=time.monotonic))

    def held(minutes, **more):
        clock.wait(minutes=minutes)
        hook.pre_tool_use({"session_id": "S1", "tool_name": "Read", "tool_input": {"file_path": "/etc/hosts"}, **more})
        return said_by(capsys).get("hookSpecificOutput", {}).get("permissionDecisionReason", "")
    finish.prompted("S1")
    assert [held(minutes) for minutes in (1, 60, 60, 28)] == [""] * 4 and not held(3, agent_id="helper")
    assert held(0).startswith("Nothing ran: alpha: no step closed and nothing shipped in the last 2.5 hours of work. Stop this line of work. Say")
    assert not held(0) and not held(5) and not ends()  # never twice, the turn's end included
    finish.prompted("S1")
    assert not held(119) and not held(2) and "ship the part that works today" in held(24)
    make(home, steps=("[x] 1. Save a note", *STEPS[1:]))
    assert not held(120) and worked() == 0  # a step closed in the middle of the turn
    assert not held(30, tool_name="AskUserQuestion") and not held(700) and worked() == 0.5  # a question left open overnight is no work
    for steps, status in ((("[ ] 2. [wait: a signature] It is signed",), "active"), (STEPS, "paused")):  # nothing to close: no moment is kept
        make(home, "rests-" + status, steps=steps, status=status)
        finish.prompted("S1")
        assert not paths.turn_moment("S1").exists() and not held(400)


def test_a_turn_that_went_back_already_hears_of_its_hours_at_the_next_end(home, clock):
    make(home)
    turn(clock, 119)
    assert not turn(clock, 60, sent=True) and "Stop this line of work" in turn(clock, 1)


def test_hours_in_a_project_where_nothing_can_be_closed_send_no_turn_back(home, clock):
    make(home, steps=("[x] 1. Send it to the store", "[ ] 2. [wait: the store's review] Ship it"))
    assert not turn(clock, 100) and not turn(clock, 100)
    make(home, "beta", steps=("[x] 1. Save a note",), session="S2")
    assert not turn(clock, 100, session="S2") and not turn(clock, 100, session="S2")


def test_the_person_sees_the_line_again_at_each_hour_of_work_that_closed_nothing(home, clock):
    make(home)
    turn(clock, 50)
    assert "hours of work" not in finish.shown("S1") and not finish.shown("S1")
    turn(clock, 15)
    assert "no step closed in the last 1.1 hours of work" in finish.shown("S1") and not finish.shown("S1")
    turn(clock, 15)
    assert not finish.shown("S1")
    turn(clock, 45)
    assert "no step closed in the last 2.1 hours of work" in finish.shown("S1")


# ---- what every prompt carries ----------------------------------------------------------------------------------------

def test_every_prompt_of_a_chat_held_to_a_list_carries_it_in_a_line(home, clock):
    make(home, steps=("[x] 1. Save a note", "[ ] 2. **Find** it again by any word in it, or by its day", "[ ] 3. [wait: the store's review] In the store",
                      *(f"[ ] {n}. Step {n} of a long list that has no end" for n in range(4, 9))))
    for words in ("make the title bigger", ""):  # typed, or a wake's, an automation's and a helper's report
        said = finish.prompted("S1", words)
        assert said.startswith("Open steps of alpha: 2. Find it again by; 4. Step 4 of a; ") and "; and 3 more. Do what this prompt asks" in said
        assert "else only a listed step" in said and "What turns up gets one line and no work" in said
        assert said.endswith("End by naming the step this turn closed, or say none closed.") and len(said.split()) <= 60, len(said.split())


@pytest.mark.parametrize("status,steps,said", [
    ("active", ("[x] 1. Save a note", "[ ] 2. [wait: a signature] It is signed"), "Every open step of alpha waits. "),
    ("active", ("[x] 1. Save a note",), "Every step of alpha has its end. "),
    ("paused", STEPS, "alpha is paused in its index. "),
    ("completed", ("[x] 1. Save a note",), "alpha is completed in its index. ")])
def test_where_no_step_can_be_worked_a_turn_does_what_its_prompt_asks_and_no_more(home, clock, status, steps, said):
    make(home, status=status, steps=steps)
    assert finish.prompted("S1", "what does it do?") == finish.prompted("S1") == said + finish.ONLY


def test_a_chat_held_to_no_list_gets_no_line(home, clock):
    make(home, "standing", bounded=False)
    write(project.find("standing"), "")
    make(home, "resting", bounded=False, status="paused", session="S2")
    make(home, "unwritten", text="", session="S3")
    board.touch("S4", harness="codex")
    assert [finish.prompted(chat, "hello") for chat in ("S1", "S2", "S3", "S4", "S5", "")] == [""] * 6


def test_a_wake_in_a_stopped_project_gets_no_long_message(home, clock):
    make(home)
    stop_it(clock)
    assert finish.prompted("S1").startswith("alpha is stopped: no step closed and nothing shipped since ") and finish.prompted("S1").endswith(finish.ONLY)
    assert "end the reply with one message" in finish.prompted("S1", "what is left?")


def test_nothing_that_goes_wrong_here_costs_a_chat_a_prompt_or_a_turns_end(home, clock, monkeypatch, seated, capsys):
    make(home)
    turn(clock, 119)
    for name in ("_timed", "look", "_mine", "entries"):
        with monkeypatch.context() as broken:
            broken.setattr(finish, name, lambda *given, **named: 1 / 0)
            assert finish.prompted("S1", "hello") == ends() == finish.running("S1") == "" and (name == "_timed" or not finish.shown("S1"))
            hook.user_prompt_submit({"session_id": "S1", "prompt": "hello"})
            hook.stop({"session_id": "S1", "last_assistant_message": "Done."})
            assert "decision" not in said_by(capsys)
    paths.write_json(finish._file(finish.of(project.find("alpha"))), {"turns": {"S1": "?"}, "work": [], "typed": 3})  # a file no version wrote
    assert finish.prompted("S1", "hello") == ends() == ""


# ---- the principal's words ----------------------------------------------------------------------------------------------

def test_only_words_the_principal_typed_lift_a_stop(home, clock):
    folder = make(home)
    finish.prompted("S1", "please extend it")  # before the stop: no answer to it
    stop_it(clock)
    line = finish.of(folder)
    with pytest.raises(ValueError, match="have not been asked yet"):
        finish.accept(line, "please go on")
    ends(reply=ONE_MESSAGE)
    clock.wait(minutes=5)
    for words in ("extend it", "ship that", "", "***"):  # nobody typed them since
        with pytest.raises(ValueError, match="in no prompt the principal typed"):
            finish.accept(line, words)
    assert "If what they typed since answers that" in finish.prompted("S1", "Fine: extend it by a week, and drop the search.")
    record = finish.accept(line, "extend it by a week")
    assert record.startswith("**Accepted:** ") and ', 3 steps, due ' in record and record.endswith(': "extend it by a week"')
    facts = finish.look(line)
    assert not facts["why"] and not ends()
    clock.wait(days=3.1)
    assert finish.look(line)["why"]  # three more days, no more


def test_an_answer_that_came_before_the_question_was_put_counts_when_it_names_one(home, clock):
    folder = make(home)
    stop_it(clock)
    finish.look(finish.of(folder))
    clock.wait(minutes=5)
    finish.prompted("S1", "I saw it's stopped. End it.")
    assert finish.accept(finish.of(folder), "End it")


def test_a_passed_date_needs_a_new_one_before_the_answer_is_taken(home, clock):
    folder = make(home, due=2)
    finish.look(finish.of(folder))
    clock.wait(days=3)
    ends(reply=ONE_MESSAGE)
    clock.wait(minutes=1)
    finish.prompted("S1", "extend it to next week")
    with pytest.raises(ValueError, match="write the new one on the Due line first"):
        finish.accept(finish.of(folder), "extend it to next week")
    make(home, due=9)
    assert finish.accept(finish.of(folder), "extend it to next week") and not finish.look(finish.of(folder))["why"]


def test_a_step_the_principal_asked_for_joins_the_list_on_their_words(home, clock):
    folder = make(home)
    finish.look(finish.of(folder))
    clock.wait(days=1)
    finish.prompted("S1", "Please fix this too: it forgets the last note I wrote.")
    make(home, steps=(*STEPS, "[ ] 4. The last note is kept"))
    assert ends()
    with pytest.raises(ValueError, match="quote theirs, word for word"):
        finish.accept(finish.of(folder), "he asked for the last note to be kept")
    finish.accept(finish.of(folder), "please fix this TOO: it forgets the last note")
    assert not ends() and not finish.grown(finish.of(folder), finish.look(finish.of(folder)))


def test_what_is_kept_of_the_principals_prompts_is_short_recent_and_holds_no_code(home, clock):
    folder = make(home)
    for n in range(20):
        finish.prompted("S1", f"prompt {n} approve " + "1a2b" + "3c " + "x" * 5000)
        clock.wait(minutes=1)
    kept = paths.read_json(finish._file(finish.of(folder)))["typed"]
    assert len(kept) == finish.TYPED_KEPT and all(len(text) <= finish.TYPED_CUT and "1a2b" + "3c" not in text for _, _, text in kept)
    assert kept[-1][2].startswith("prompt 19 <code> xxx")
    assert finish.prompted("nobody", "hello") == ""


# ---- an unattended run -------------------------------------------------------------------------------------------------

def plan(folder, *, status="running", checklist=STEPS, blockers=(), engaged=0, session="S1", name="2026-12-01-notes-plan.md"):
    where = folder / "resources" / "artifacts" / name
    where.parent.mkdir(parents=True, exist_ok=True)
    began = (datetime.now().astimezone() - timedelta(days=engaged)).isoformat(timespec="minutes")
    where.write_text(f"# Autopilot plan: notes\n\nStatus: {status}\nOwner session: {session}\nEngaged: {began}\nHorizon: sitting\n\n## Checklist\n\n"
                     + "\n".join(f"- {step}" for step in checklist) + "\n\n## Blockers\n\n" + "\n".join(blockers) + "\n", encoding="utf-8")
    autopilot._write_pointer(session, {"plan": str(where)})
    return where


def test_a_run_starts_and_goes_on_only_inside_its_projects_finish_line(home, clock):
    folder = make(home, text="")
    where = plan(folder)
    assert "has an end and no finish line" in finish.refusal(autopilot.load(where))
    make(home)
    assert finish.refusal(autopilot.load(where)) == ""
    stop_it(clock)
    refused = finish.refusal(autopilot.load(where))
    assert "alpha is stopped" in refused and "set Status: blocked" in refused


def test_a_run_in_a_standing_project_is_held_to_its_own_list(home, clock):
    folder = make(home, name="alpha", text="", bounded=False)
    where = plan(folder)
    line = finish.of_run(autopilot.load(where))
    assert line.runs and line.name == "notes" and line.call == str(where) and not line.lacks
    assert finish.refusal(autopilot.load(where)) == ""
    clock.wait(days=3.1)
    assert "notes is stopped" in finish.refusal(autopilot.load(where))
    said = ends(reply=ONE_MESSAGE)
    assert said == "" and finish.look(line)["asked"]
    clock.wait(minutes=3)
    finish.prompted("S1", "extend it, please")
    assert finish.accept(line, "extend it") == "" and finish.refusal(autopilot.load(where)) == ""


def test_a_stopped_run_ends_blocked_and_its_wakes_start_no_turn(home, clock):
    folder = make(home)
    where = plan(folder)
    wake = f"{board.AUTOPILOT_WAKE}{where}. Read that file first."
    assert finish.held(autopilot.load(where)) == "" and finish.idle(wake) == ""
    stop_it(clock)
    assert finish.idle(wake) == ""  # not asked yet: this wake's turn is the one that asks
    assert "Record it under ## Blockers" in finish.held(autopilot.load(where))
    ends(reply=ONE_MESSAGE)
    assert "set Status: blocked" in finish.held(autopilot.load(where))
    assert finish.idle(wake).startswith("This run waits for the principal's answer")
    plan(folder, status="blocked")
    assert finish.held(autopilot.load(where)) == ""
    assert finish.idle("What is next?") == "" and finish.idle(f"{board.AUTOPILOT_WAKE}/nowhere/plan.md. Read it.") == ""
    plan(folder, status="done")
    assert finish.idle(wake) == ""  # it still has its own schedule to delete


@pytest.mark.parametrize("blockers,idle", [
    (("- [ ] the store's password — alerted 2026-12-26T10:00-05:00 (banner)",), True), (("- [ ] the store's password",), False),
    (("- [ ] one — alerted 2026-12-26T10:00-05:00 (banner)", "- [ ] two"), False), ((), False)])
def test_a_run_blocked_on_a_person_who_was_told_is_not_woken_for_other_work(home, clock, blockers, idle):
    where = plan(make(home), status="blocked", blockers=blockers)
    assert bool(finish.idle(f"{board.AUTOPILOT_WAKE}{where}. Read that file first.")) == idle


# ---- the hooks ---------------------------------------------------------------------------------------------------------

def said_by(capsys) -> dict:
    text = capsys.readouterr().out.strip()
    return json.loads(text.splitlines()[-1]) if text else {}


def test_the_hooks_stop_a_project_put_the_question_and_take_the_answer(home, clock, seated, capsys):
    make(home)
    session = {"session_id": "S1", "hook_event_name": "Stop"}
    hook.stop({**session, "last_assistant_message": "Saved the note."})
    first = said_by(capsys)
    assert "decision" not in first and "alpha: day 1 of 15" in first["systemMessage"]  # the person sees the line once a day,
    hook.stop({**session, "last_assistant_message": "Again."})
    assert not said_by(capsys)
    make(home, steps=("[x] 1. Save a note", *STEPS[1:]))
    hook.stop({**session, "last_assistant_message": "Closed one."})
    assert "1 of 3 steps closed" in said_by(capsys)["systemMessage"]  # and when it changed
    clock.wait(days=3.1)
    hook.stop({**session, "last_assistant_message": "Looked into something else."})
    back = said_by(capsys)
    assert back["decision"] == "block" and "alpha is stopped" in back["reason"]
    hook.stop({**session, "stop_hook_active": True, "last_assistant_message": "I looked into something else."})
    assert said_by(capsys).get("decision") != "block"
    hook.stop({**session, "last_assistant_message": ONE_MESSAGE})
    assert said_by(capsys).get("decision") != "block"
    clock.wait(minutes=9)
    hook.user_prompt_submit({**session, "hook_event_name": "UserPromptSubmit", "prompt": "extend it by three days"})
    assert "If what they typed since answers that" in capsys.readouterr().out
    assert cli.main(["finish", "alpha", "--said", "extend it by three weeks"]) == 1 and "refused: " in capsys.readouterr().err
    assert cli.main(["finish", "alpha", "--said", "extend it by three days"]) == 0
    said = capsys.readouterr().out
    assert "STOPPED" not in said and "nothing shipped yet" in said and "**Accepted:**" in said
    hook.stop({**session, "last_assistant_message": "Back to step 2."})
    assert said_by(capsys).get("decision") != "block"


def test_the_hooks_time_a_turn_from_any_prompt_and_send_back_the_one_that_closed_nothing(home, clock, seated, capsys):
    make(home)
    session = {"session_id": "S1", "hook_event_name": "Stop"}
    for prompt in ("carry on", "<task-notification>\nThe build is done.\n</task-notification>"):
        hook.user_prompt_submit({**session, "prompt": prompt})
        assert "Open steps of alpha: 1. Save a note; 2. Find it again; 3. Put it in the. Do what this prompt asks" in capsys.readouterr().out
        clock.wait(minutes=70)
        hook.stop({**session, "last_assistant_message": "I looked into it."})
        assert said_by(capsys).get("decision") != "block"
    hook.user_prompt_submit({**session, "prompt": "carry on"})
    clock.wait(minutes=15)
    capsys.readouterr()
    hook.stop({**session, "last_assistant_message": "I looked into it again."})
    back = said_by(capsys)
    assert back["decision"] == "block" and "Stop this line of work" in back["reason"]
    clock.wait(minutes=12)  # the turn goes on, and its time counts
    hook.stop({**session, "stop_hook_active": True, "last_assistant_message": "It closed nothing since I kept looking. Now step 1."})
    assert said_by(capsys).get("decision") != "block" and worked() == round((70 + 70 + 15 + 12) / 60, 2)


def test_a_wake_of_a_run_that_waits_for_the_principal_runs_no_turn(home, clock, seated, capsys):
    where = plan(make(home), status="blocked", blockers=("- [ ] the password — alerted 2026-12-26T10:00-05:00 (banner)",))
    hook.user_prompt_submit({"session_id": "S1", "prompt": f"{board.AUTOPILOT_WAKE}{where}. Read that file first."})
    said = said_by(capsys)
    assert said["decision"] == "block" and said["reason"].startswith("This run waits for the principal's answer")
    board.notify("S1", "S9", "The build is ready.")  # but mail is delivered
    hook.user_prompt_submit({"session_id": "S1", "prompt": f"{board.AUTOPILOT_WAKE}{where}. Read that file first."})
    assert "The build is ready." in capsys.readouterr().out


def test_a_wake_a_notice_or_a_chat_with_nobody_at_it_is_never_taken_for_the_principals_words(home, clock, seated, monkeypatch):
    folder = make(home)
    for prompt in (f"{board.AUTOPILOT_WAKE}/a/plan.md. extend it", "<task-notification>\nextend it\n</task-notification>"):
        hook.user_prompt_submit({"session_id": "S1", "prompt": prompt})
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")
    hook.user_prompt_submit({"session_id": "S1", "prompt": "extend it"})
    assert not paths.read_json(finish._file(finish.of(folder))).get("typed")
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "claude-desktop")
    hook.user_prompt_submit({"session_id": "S1", "prompt": "extend it"})
    assert [text for _, _, text in paths.read_json(finish._file(finish.of(folder)))["typed"]] == ["extend it"]


# ---- what shipped, and the command -------------------------------------------------------------------------------------

def test_the_public_addresses_a_project_ships_to_are_known_by_their_form():
    assert finish.places("the App Store (iPhone and iPad, 6849639503) and App Store com.example.notes") == [("App Store", "id=6849639503")]
    assert finish.places("App Store com.example.notes") == [("App Store", "bundleId=com.example.notes")]
    assert finish.places("https://apps.apple.com/us/app/notes/id6849639503") == [("App Store", "id=6849639503")]
    assert finish.places("GitHub release org/notes, and https://notes.example/start.") == [("GitHub", "org/notes"), ("page", "https://notes.example/start")]
    assert finish.places("https://github.com/org/notes") == [("GitHub", "org/notes")]
    assert finish.places("the file ~/Desktop/plan.pdf") == [("file", "~/Desktop/plan.pdf")] and finish.places("his desk") == []


def test_what_shipped_is_read_from_the_store_a_release_a_page_or_a_file(home, clock, tmp_path):
    released = "2026-12-21T17:47:04Z"
    store = web({"https://itunes.apple.com/lookup?id=6849639503": json.dumps({"results": [{"version": "1.0", "currentVersionReleaseDate": released}]}),
                 RELEASES: json.dumps({"tag_name": "v2", "published_at": "2026-12-26T18:23:54Z"}),
                 "https://notes.example/": "<html>"})
    folder = make(home, ships="App Store 6849639503, and GitHub release org/notes")
    line = finish.of(folder)
    finish.refresh(line, store)
    kept = paths.read_json(finish._file(line))
    assert kept["shipped"] == "v2 on GitHub" and kept["shipped_at"] == autopilot._moment("2026-12-26T18:23:54Z") and not kept["missed"]
    line = finish.of(make(home, "page", ships="https://notes.example/"))
    finish.refresh(line, store)
    first = clock.now
    clock.wait(days=2)
    finish.refresh(line, store)  # a page counts from the look that first found it
    assert paths.read_json(finish._file(line))["shipped_at"] == first
    made = tmp_path / "plan.pdf"
    line = finish.of(make(home, "file", ships=f"{made}"))
    finish.refresh(line, store)
    assert "nothing shipped yet" in finish.sentence(line, finish.look(line))
    made.write_bytes(b"%PDF\xff")
    finish.refresh(line, store)
    assert "last shipped " in finish.sentence(line, finish.look(line))


def test_an_address_that_cannot_be_read_is_said_and_never_taken_for_nothing_shipped(home, clock):
    line = finish.of(make(home))
    finish.refresh(line, web({}))  # the repository is not there to see either
    assert "what shipped could not be read (GitHub org/notes: Missing)" in finish.sentence(line, finish.look(line))
    finish.refresh(line, QUIET)
    assert "nothing shipped yet" in finish.sentence(line, finish.look(line))
    finish.refresh(line, web({"https://": TimeoutError("slow")}))
    assert "TimeoutError" in finish.sentence(line, finish.look(line))


def test_the_command_gives_a_line_for_each_project_with_an_end_the_stopped_first(home, clock, capsys):
    make(home)
    stop_it(clock)
    make(home, "beta", text="", session="")
    make(home, "gamma", session="", due=3)
    make(home, "delta", bounded=False, text="", session="")
    make(home, "epsilon", status="paused", text="", session="")
    assert finish.command(fetch=QUIET) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "3 active project(s) with an end, 1 stopped, 1 with no finish line to read"
    assert lines[1].startswith("- alpha: STOPPED") and lines[2].startswith("- gamma: day 4 of 4") and lines[3] == "- beta: no finish line yet"
    assert len(lines) == 4


def test_the_command_for_one_project_reads_what_shipped_first_and_says_what_to_do(home, clock, capsys):
    folder = make(home)
    stop_it(clock)
    assert finish.command("alpha", fetch=QUIET) == 0
    said = capsys.readouterr().out
    assert "alpha is stopped" in said and "nothing shipped yet" in said
    recent = datetime.fromtimestamp(clock.now - 3600).astimezone().isoformat()
    shipped = web({RELEASES: json.dumps({"tag_name": "v1", "published_at": recent})})
    assert finish.command("alpha", fetch=shipped) == 0
    out = capsys.readouterr().out
    assert "last shipped v1 on GitHub" in out and "stopped" not in out.lower()
    assert finish.command("nowhere") == 1 and "no project 'nowhere'" in capsys.readouterr().err
    make(home, "delta", bounded=False, text="", session="")
    assert finish.command("delta") == 1 and "standing project" in capsys.readouterr().out
    finish.prompted("S1", "make the date the 5th")
    assert finish.command("alpha", "make the date the 6th", QUIET) == 1 and capsys.readouterr().err.startswith("refused: ")
    assert finish.command("alpha", "make the date the 5th", QUIET) == 0
    assert "Write this under its Due line" in capsys.readouterr().out
    assert finish.command(str(plan(folder)), fetch=QUIET) == 0 and capsys.readouterr().out.startswith("alpha: ")


# ---- the assignment another project brought (2026-12-26): the chain of agent-made work ends, and real work goes on ------------

def test_a_chain_of_accepted_suggestions_ends_however_the_work_is_labeled(home, clock):
    """Its example: a list is finished, the chat proposes another check, the person says yes, and the check proposes the
    next. With no word on who proposed what, and with it, the outcome is the same: the list is closed."""
    for labels in ("", " (proposed by the agent, accepted by the person)"):
        name = "chain" + str(bool(labels)).lower()
        folder = make(home, name, steps=("[x] 1. Say which source to use",), session=name)
        finish.look(finish.of(folder))
        clock.wait(minutes=90)
        assert "start nothing" in finish.brief(folder)
        make(home, name, steps=("[x] 1. Say which source to use", f"[ ] 2. Audit the answer once more{labels}"), session=name)
        assert "has 1 more step(s) than the principal accepted" in ends(name)
        assert "has 1 more step(s)" in finish.brief(folder)  # across a restart
        assert "has 1 more step(s)" in finish.refusal(autopilot.load(plan(folder, session=name)))  # and at a run's wake


def test_a_question_is_answered_and_a_requested_change_is_finished_with_no_next_task_and_no_extra_prompt(home, clock):
    folder = make(home, steps=("[x] 1. Save a note", "[ ] 2. The title is bigger"))
    finish.prompted("S1", "Which font is it? And make the title bigger.")
    assert not ends(reply="It is the system font. The title is bigger now.")
    make(home, steps=("[x] 1. Save a note", "[x] 2. The title is bigger"))
    assert not ends(reply="Both are done.") and "every step has its end" in finish.shown("S1") and not finish.shown("S1")


@pytest.mark.parametrize("words,step", [
    ("It must also open old notes, or it isn't done.", "[ ] 4. Old notes open"),               # a completion criterion not met
    ("That changes it: use the other store.", "[ ] 4. The other store has it"),                  # a finding that changes the decision
    ("New goal: people share a note.", "[ ] 4. A person shares a note"),                           # an explicit new objective
    ("Spend one hour looking for other uses.", "[ ] 4. One hour on other uses, then stop")])       # exploration with a limit
def test_real_work_goes_ahead_on_the_principals_words(home, clock, words, step):
    folder = make(home)
    finish.look(finish.of(folder))
    clock.wait(minutes=90)
    finish.prompted("S1", words)
    make(home, steps=(*STEPS, step))
    finish.accept(finish.of(folder), words)
    assert not ends() and step[4:] in finish.of(folder).steps[-1][1]


def test_a_failed_check_of_a_listed_step_is_that_steps_own_work(home, clock):
    folder = make(home)
    finish.look(finish.of(folder))
    clock.wait(minutes=90)
    make(home, steps=("[ ] 1. Save a note\n  - [ ] it is there after a restart: the check failed", *STEPS[1:]))
    assert not ends() and finish.look(finish.of(folder))["added"] == 0


def test_a_project_that_ships_no_software_is_held_the_same_way(home, clock, tmp_path):
    letter = tmp_path / "letter.pdf"
    folder = make(home, outcome="The landlord has a signed request in hand.", ships=f"`{letter}`", due=5,
                  steps=("[x] 1. The facts are in one page", "[ ] 2. [wait: a signature] The letter is signed"))
    assert "every step left waits: 2." in finish.sentence(finish.of(folder), finish.look(finish.of(folder)))
    letter.write_bytes(b"signed")
    finish.refresh(finish.of(folder), web({}))
    assert "last shipped" in finish.sentence(finish.of(folder), finish.look(finish.of(folder)))


# ---- what the skills say of it ----------------------------------------------------------------------------------------------

SKILLS = Path(__file__).resolve().parents[1] / "skills"


def test_the_finish_line_page_shows_a_form_the_program_reads_and_the_lines_it_prints(home, clock, capsys):
    """The page is where a chat learns the form, so its example is read here, and its output is printed, days aside."""
    page = (SKILLS / "synthesis-project-management" / "references" / "finish-line.md").read_text(encoding="utf-8")
    line = finish.of(make(home, "example", re.search(r"```markdown\n(.*?)```", page, re.S)[1]))
    assert not line.lacks and len(line.steps) == 4 and finish.places(line.ships) == [("App Store", "id=1234567890")]
    assert (line.due - line.started).days == 14
    (home / "projects" / "index.yaml").unlink()
    make(home, "notes-app", steps=("[x] 1. Save", "[x] 2. Find", "[ ] 3. The listing: name, two pictures and the privacy answers", "[ ] 4. In the store"),
         ships="App Store 1234567890", started=-8, due=5)
    clock.wait(days=-3)
    finish.look(finish.of(project.find("notes-app")))
    clock.wait(days=3)
    make(home, "notes-site", steps=("[x] 1. The front page", "[ ] 2. The pricing page", "[ ] 3. Live"), started=-2, due=7)
    make(home, "notes-widget", "")
    released = datetime.fromtimestamp(clock.now - DAY).astimezone().isoformat()
    fetch = web({"https://itunes.apple.com/lookup": '{"results": []}', RELEASES: json.dumps({"tag_name": "v1.2.0", "published_at": released})})
    capsys.readouterr()
    assert finish.command(fetch=fetch) == 0

    def aside(text):
        """Days as the page has them stand for any day; the count of days is the program's own."""
        return re.sub(r"\b[A-Z][a-z]{2} [A-Z][a-z]{2} \d{1,2}(?:, \d{4})?", "<day>", text).strip().splitlines()
    shown = re.search(r"`synthesis finish` prints.*?```text\n(.*?)```", page, re.S)[1]
    assert aside(capsys.readouterr().out) == aside(shown)


@pytest.mark.parametrize("page,said", [
    ("synthesis-daily-rituals/references/day-start.md", ("**Finish lines:** run `synthesis finish`", "ship that, extend it, or end it", "never as nothing shipped")),
    ("synthesis-anti-shortcuts/references/methodology.md", ("notice and value, or busywork?", "Such a line is no deferral", "are not progress")),
    ("synthesis-anti-shortcuts/SKILL.md", ("sent so, it is no deferral",)),
    ("synthesis-adversarial-review/references/review-caps.md", ("A finding becomes no item of the project's list by itself",)),
    ("synthesis-project-management/references/records-and-conventions.md", ("a period is no outcome",)),
])
def test_the_other_skills_hold_to_the_same_rule(page, said):
    text = " ".join((SKILLS / page).read_text(encoding="utf-8").split())
    assert not [words for words in said if words not in text]


# ---- what it costs -----------------------------------------------------------------------------------------------------

def test_a_turn_end_a_prompt_and_a_start_stay_quick_with_a_long_index(home, pace):
    with (home / "projects" / "index.yaml").open("a", encoding="utf-8") as rows:
        rows.writelines(f"- id: old-{n}\n  status: archived\n  bounded: true\n  title: old\n  description: {'words ' * 40}\n" for n in range(200))
    folder = make(home, steps=[f"[ ] {n}. Step {n}" for n in range(1, 60)])
    for piece in (ends, lambda: finish.shown("S1"), lambda: finish.prompted("S1", "hello"), lambda: finish.brief(folder, "S1")):
        took = []
        for _ in range(7):
            began = time.perf_counter()
            piece()
            took.append(time.perf_counter() - began)
        assert statistics.median(took) < 0.012 * pace, (piece, took)
