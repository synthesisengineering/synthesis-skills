"""The Day Sweep: on demand, as often as asked in a day, every declared source from its last verified read, no repository.

The principal asked on 2026-11-20, through an operations seat, for a ritual to run during the day whenever he asks,
more than once on the same day, built on the mid-day sync: what other people rely on first; every declared source
read from its last verified read, his own sent mail included; the calendar and reminders of today and tomorrow; the
dry-run-first inbox cleanup over every inbox in scope; the plan changed only where something changed; and no
repository fetched, pulled or pushed, beside other live seats or not. He added: a private brief with talking points
for each newly accepted or self-scheduled meeting, an existing one refreshed and never doubled; and, for the
recordings provider the workspace declares, a transcription started only where a transcript is truly missing, a
running job kept, its state read back, every gap said, custody and holds honored. These tests hold `day_sweep.py`
(the plan, the calendar and the recordings) and the record of each sweep to that. Every person and meeting here is
invented. Committed before the script.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SWEEP = SCRIPTS / "day_sweep.py"
WS = "desk"
TZ = timezone(timedelta(hours=-5))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


WATERMARKS = _load("sync_watermark")
MAILBOXES = _load("mailboxes")


def run(tmp_path: Path, *argv: str, env=None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SWEEP), *argv], capture_output=True, text=True,
                          env={**os.environ, "HOME": str(tmp_path / "home"), **(env or {})})


# A link in the plan can stand in for five requests. Counting plan entries alone misses lost requests.
ACTION_DAY = "2026-11-13"


def action_plan(tmp_path):
    plan, review = tmp_path / f"{ACTION_DAY}.md", tmp_path / "review.md"
    review.write_text("# Review\n## Priority replies\n1. Time\n2. Price\n3. Door\n4. Route\n5. Call\n\n"
                      "> 6. Quoted example\n\n## Other\n- Unrelated\n", encoding="utf-8")
    plan.write_text("## Personal follow-through\n- See the [review](review.md#priority-replies)\n"
                    "  **Decay ID:** group\n  **Decays:** 2026-11-15\n"
                    "- Confirm the time\n  **Decay ID:** time\n  **Decays:** 2026-11-15\n"
                    "- Confirm the price\n  **Decay ID:** cost\n  **Decays:** 2026-11-15\n"
                    "## Answered questions\n- Which door?\n  **Decay ID:** door\n"
                    "  **Resolved:** 2026-11-12\n  **Evidence:** Sent message 7, east door\n", encoding="utf-8")
    return plan, review, ["actions", "--day", ACTION_DAY, "--plan", str(plan), "--review-list", str(review),
                          "Priority replies", "time,cost,door,route,call"]


def test_actions_look_from_the_linked_review_into_the_saved_plan_and_split_a_later_question(tmp_path):
    plan, review, args = action_plan(tmp_path)
    # The older answer concerns the door. The same thread now asks about access.
    args.extend(["--ask", "access"])
    before = plan.read_bytes(), review.read_bytes()
    dated = subprocess.run([sys.executable, str(SCRIPTS / "decay_sweep.py"), "--as-of", ACTION_DAY,
                            "--plans-dir", str(tmp_path), "--json"], capture_output=True, text=True,
                           env={**os.environ, "SYNTHESIS_HOME": str(tmp_path / "empty")}, check=True)
    assert json.loads(dated.stdout)["status"] == "CLEAR"  # every recorded action already has a date or a resolution
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1, result.stderr
    assert json.loads(result.stdout) == {"expected": 6, "source_count": None, "open": ["time", "cost"], "resolved": ["door"],
                                         "missing": ["route", "call", "access"], "unclear": [],
                                         "plan_entries": 4, "entries_without_id": 0}
    assert before == (plan.read_bytes(), review.read_bytes())
    plan.write_text(plan.read_text() + "## Open Actions\n" + "".join(
        f"- Check {key}\n  **Decay ID:** {key}\n  **Decays:** 2026-11-16\n" for key in ("route", "call", "access")))
    result = run(tmp_path, *args)
    assert result.returncode == 0 and "5 open" in result.stdout and "1 resolved" in result.stdout


def test_actions_tell_a_missing_id_from_a_missed_request(tmp_path):
    """Two owners' plans (2026-12-19): one grouped a request under another entry, one predated request IDs. All nine
    of its requests read as missing, though the plan held them in entries with no ID."""
    plan, review, args = action_plan(tmp_path)
    labelled = run(tmp_path, *args)
    assert labelled.returncode == 1 and "missing: route" in labelled.stdout
    assert "Every plan entry carries a Decay ID. Each missing ID is a request this plan does not hold." in labelled.stdout
    plan.write_text(plan.read_text() + "## Open Actions\n- Send the route and call back\n- Check access\n  **Decays:** 2026-11-16\n")
    grouped = run(tmp_path, *args, "--json")
    found = json.loads(grouped.stdout)
    assert grouped.returncode == 1 and found["missing"] == ["route", "call"]
    assert (found["plan_entries"], found["entries_without_id"]) == (6, 2)
    said = run(tmp_path, *args).stdout
    assert "2 of 6 plan entries carry no Decay ID. A missing ID may be one of them, so it does not show a missed request." in said
    plan.write_text("## Personal follow-through\n- Confirm the time\n- Confirm the price\n- Ask which door\n"
                    "- Plan the route\n- Return the call\n", encoding="utf-8")
    older = run(tmp_path, *args, "--json")
    found = json.loads(older.stdout)
    assert older.returncode == 1 and found["missing"] == ["time", "cost", "door", "route", "call"]
    assert (found["plan_entries"], found["entries_without_id"]) == (5, 5) and not found["open"]
    plan.write_text("We agreed to confirm the time and the price.\n", encoding="utf-8")
    prose = run(tmp_path, *args)
    assert prose.returncode == 1 and "This plan has no action entry the check can read." in prose.stdout
    plan.write_text("## Open Actions\n" + "".join(f"- Check {key}\n  **Decay ID:** {key}\n  **Decays:** 2026-11-16\n"
                                                   for key in ("time", "cost", "door", "route", "call")), encoding="utf-8")
    whole = run(tmp_path, *args, "--json")
    assert whole.returncode == 0 and "plan_entries" not in json.loads(whole.stdout)  # nothing missing, nothing to explain


def test_actions_tell_an_entry_under_an_unread_heading_from_a_missing_request(tmp_path):
    """An owner's day-open plan (2026-12-20): two requests stood in the plan with their IDs under a heading the
    reader passes over, and read as missing. With that heading renamed and nothing else changed, both were open."""
    plan, review, args = action_plan(tmp_path)
    start = plan.read_text()
    plan.write_text(start + "## Notes from the morning\n- Plan the route\n  **Decay ID:** route\n  **Decays:** 2026-11-16\n"
                    "- Return the call\n  **Decay ID:** call\n  **Decays:** 2026-11-16\n```\n- An example\n  **Decay ID:** access\n```\n")
    result = run(tmp_path, *args, "--ask", "access", "--json")
    found = json.loads(result.stdout)
    assert result.returncode == 1 and found["missing"] == ["access"]  # an ID in a fenced example is not in the plan
    assert found["unread"] == [{"id": "route", "line": 17, "heading": 16}, {"id": "call", "line": 20, "heading": 16}]
    assert found["open"] == ["time", "cost"] and found["resolved"] == ["door"] and found["expected"] == 6
    said = run(tmp_path, *args).stdout
    assert "unread: route (plan line 17, under the heading on line 16)" in said and "missing:" not in said
    assert "Rename that heading or move the entry, then compare again." in said
    plan.write_text("- Return the call\n  **Decay ID:** call\n\n" + start + "## Open Actions\n- Plan the route\n"
                    "  **Decay ID:** route\n  **Decays:** 2026-11-16\n", encoding="utf-8")
    first = run(tmp_path, *args, "--json")
    found = json.loads(first.stdout)  # an entry above every heading is passed over too; one under a read heading is read
    assert first.returncode == 1 and found["unread"] == [{"id": "call", "line": 1, "heading": None}] and found["missing"] == []
    assert found["open"] == ["time", "cost", "route"]
    assert "unread: call (plan line 1, above the first heading)" in run(tmp_path, *args).stdout
    plan.write_text(start + "## Open Actions\n- Plan the route\n  **Decay ID:** route\n  **Decays:** 2026-11-16\n"
                    "- Return the call\n  **Decay ID:** call\n  **Decays:** 2026-11-16\n", encoding="utf-8")
    renamed = run(tmp_path, *args, "--json")
    assert renamed.returncode == 0 and "unread" not in json.loads(renamed.stdout)


def test_actions_read_the_entries_under_a_heading_the_caller_names(tmp_path):
    """An operations seat's full comparison (2026-12-20): 21 reminders stood in the plan under headings the check does
    not read, 15 of them as list rows with a task box. The caller names such a heading, and its entries are compared
    like any other; the result says which named headings were read."""
    plan, review, args = action_plan(tmp_path)
    start = plan.read_text()
    rows = ("- [ ] Plan the route\n  **Decay ID:** route\n  **Decays:** 2026-11-16\n"
            "- [ ] Return the call\n  **Decay ID:** call\n  **Decays:** 2026-11-16\n")
    plan.write_text(start + "## Errands\n" + rows)
    unnamed = run(tmp_path, *args, "--json")
    assert unnamed.returncode == 1 and json.loads(unnamed.stdout)["unread"] == [
        {"id": "route", "line": 17, "heading": 16}, {"id": "call", "line": 20, "heading": 16}]
    named = run(tmp_path, *args, "--read-heading", "Errands", "--json")
    assert named.returncode == 0, named.stderr
    found = json.loads(named.stdout)
    assert found["open"] == ["time", "cost", "route", "call"] and found["resolved"] == ["door"] and "unread" not in found
    assert found["headings_read"] == [{"heading": "Errands", "lines": [16]}]
    said = run(tmp_path, *args, "--read-heading", "Errands").stdout.splitlines()
    assert said[0].endswith(", 4 open, 1 resolved") and said[1:] == ["also read: Errands (plan line 16)"]
    # A heading is named by its words: its case, its spacing and the marks around it are set aside, part of it is not it.
    plan.write_text(start + "### \N{PUSHPIN} **Errands  to run:**\n" + rows)
    for name, lines in (("errands TO run", [16]), ("Errands", [])):
        result = run(tmp_path, *args, "--read-heading", name, "--json")
        assert result.returncode == int(not lines), result.stderr
        assert json.loads(result.stdout)["headings_read"] == [{"heading": name, "lines": lines}]
    assert "no such heading: Errands (plan)" in run(tmp_path, *args, "--read-heading", "Errands").stdout
    plan.write_text(start + "# Errands\n" + rows)  # a named heading is read at any level, where a built-in one is not
    assert run(tmp_path, *args, "--read-heading", "Errands").returncode == 0 and run(tmp_path, *args).returncode == 1
    empty = run(tmp_path, *args, "--read-heading", "**")
    assert empty.returncode == 2 and "day_sweep: name a heading to read by its words" in empty.stderr


def test_a_heading_the_caller_does_not_name_stays_unread(tmp_path):
    """Naming one heading reads that heading: an entry under another, or under a heading of things finished beneath
    the named one, is still reported where it stands, and the comparison still fails."""
    plan, review, args = action_plan(tmp_path)
    plan.write_text(plan.read_text() + "## Errands\n- [ ] Plan the route\n  **Decay ID:** route\n### Done\n- Return the call\n"
                    "  **Decay ID:** call\n## Notes from the morning\n- Check access\n  **Decay ID:** access\n")
    mixed = run(tmp_path, *args, "--ask", "access", "--read-heading", "Errands", "--read-heading", "Chores")
    assert mixed.returncode == 1 and mixed.stdout.splitlines()[1:] == [
        "also read: Errands (plan line 16)", "no such heading: Chores (plan)",
        "unread: call (plan line 20, under the heading on line 19)", "unread: access (plan line 23, under the heading on line 22)",
        "An unread entry is in the plan where the check does not read. It reads entries under a heading for tasks, "
        "things waited on or things carried. Rename that heading or move the entry, then compare again."]
    found = json.loads(run(tmp_path, *args, "--ask", "access", "--read-heading", "Errands", "--json").stdout)
    assert found["open"] == ["time", "cost", "route"] and found["missing"] == []
    assert found["unread"] == [{"id": "call", "line": 20, "heading": 19}, {"id": "access", "line": 23, "heading": 22}]


def test_a_heading_with_its_own_decay_id_is_one_entry_under_a_named_heading(tmp_path):
    """Six of that seat's reminders were headings with their fields beneath them, as the plan format writes a
    deadline. Under a named heading such a heading is one entry to its next heading: a bullet beneath it is its
    detail, and a bullet that is an entry with a Decay ID of its own stays one."""
    plan, review, args = action_plan(tmp_path)
    start = plan.read_text()
    plan.write_text(start + "## Reminders\n"
                    "### Plan the route\n**Decay ID:** route\n**Decays:** 2026-11-16\n- **Owner:** Driver\n"
                    "- **Recipient:** Planner\n- Check the bridge first\n"
                    "### Return the call\n- **Decay ID:** call\n- **Resolved:** 2026-11-13\n- **Evidence:** Call log 4\n"
                    "### Pack the car\n**Decay ID:** car\n- Book the ferry\n  **Decay ID:** ferry\n  **Decays:** 2026-11-17\n"
                    "- [ ] Bring the charger\n")
    asks = [*args, "--ask", "car", "--ask", "ferry"]
    unnamed = run(tmp_path, *asks, "--json")
    assert unnamed.returncode == 1 and json.loads(unnamed.stdout)["unread"] == [
        {"id": "route", "line": 17, "heading": 17}, {"id": "call", "line": 23, "heading": 23},
        {"id": "car", "line": 27, "heading": 27}, {"id": "ferry", "line": 29, "heading": 27}]
    roles = tmp_path / "roles.json"
    roles.write_text(json.dumps({"route": {"owner": "Driver", "recipient": "Planner"}}))
    named = [*asks, "--read-heading", "reminders", "--expect", "call", "resolved", "--expect", "car", "open",
             "--review-from", str(roles)]
    read = run(tmp_path, *named, "--json")
    assert read.returncode == 0, read.stdout + read.stderr
    found = json.loads(read.stdout)
    assert found["open"] == ["time", "cost", "route", "car", "ferry"] and found["resolved"] == ["door", "call"]
    assert found["roles_checked"] == ["route"] and found["role_gaps"] == []  # the bullets beneath a heading are its detail
    assert "plan_entries" not in found and "unread" not in found  # and none of them is an entry with no ID
    assert "also read: reminders (plan line 16)" in run(tmp_path, *named).stdout
    # A mark that closes a list entry closes such a heading too, and it is then no open entry.
    plan.write_text(plan.read_text().replace("### Pack the car", "### \N{WHITE HEAVY CHECK MARK} Pack the car"))
    closed = run(tmp_path, *named)
    assert closed.returncode == 1 and "unclear: car" in closed.stdout
    # The heading's Decay ID stands in its own lines. One that follows another bullet is still reported where it stands.
    plan.write_text(start + "## Reminders\n### Renew the pass\n- Ask at the desk\n- **Decay ID:** pass\n")
    later = run(tmp_path, *args[:5], "--ask", "pass", "--read-heading", "Reminders", "--json")
    assert later.returncode == 1 and json.loads(later.stdout)["unread"] == [{"id": "pass", "line": 19, "heading": 17}]
    # A heading the caller names that carries a Decay ID of its own is that entry, and the bullet beneath is its detail.
    plan.write_text(start + "## Renew the pass\n**Decay ID:** pass\n- [ ] Ask at the desk\n")
    own = run(tmp_path, *args[:5], "--ask", "pass", "--read-heading", "Renew the pass", "--json")
    assert own.returncode == 0 and json.loads(own.stdout)["open"] == ["pass"] and "plan_entries" not in json.loads(own.stdout)
    # A heading line that opens with inline code is a heading to the plan's reader, and is read as one here.
    plan.write_text(start + "## Reminders\n`later` ### Renew the pass\n**Decay ID:** pass\n")
    odd = run(tmp_path, *args[:5], "--ask", "pass", "--read-heading", "Reminders", "--json")
    assert odd.returncode == 0 and json.loads(odd.stdout)["open"] == ["pass"], odd.stderr


def test_a_named_heading_is_read_in_the_earlier_plan_too(tmp_path):
    """The headings a caller names are read in every plan the comparison reads, so that an open reminder of the
    earlier plan is carried like any other open entry."""
    prior, plan = tmp_path / "2026-12-08.md", tmp_path / "2026-12-09.md"
    prior.write_text("## Open Actions\n- Reply to the introduction\n  **Decay ID:** reply\n"
                     "## Reminders\n### Renew the pass\n**Decay ID:** pass\n- [ ] Water the plants\n  **Decay ID:** plants\n")
    plan.write_text("## Open Actions\n- Reply to the introduction\n  **Decay ID:** reply\n")
    args = ["actions", "--day", plan.stem, "--plan", str(plan), "--carry-from", str(prior)]
    plain = run(tmp_path, *args, "--json")
    assert plain.returncode == 0 and json.loads(plain.stdout)["carried"] == ["reply"]
    named = run(tmp_path, *args, "--read-heading", "Reminders", "--json")
    found = json.loads(named.stdout)
    assert named.returncode == 1 and found["carried"] == ["reply", "pass", "plants"] and found["missing"] == ["pass", "plants"]
    assert found["headings_read"] == [{"heading": "Reminders", "lines": [], "prior_lines": [4]}]
    said = run(tmp_path, *args, "--read-heading", "Reminders").stdout.splitlines()
    assert said[1:3] == ["no such heading: Reminders (plan)", "also read: Reminders (prior plan line 4)"]
    plan.write_text(plan.read_text() + "## Other\n## Reminders\n- [ ] Renew the pass\n  **Decay ID:** pass\n"
                    "- [ ] Water the plants\n  **Decay ID:** plants\n## Later\n### Reminders\n")
    both = run(tmp_path, *args, "--read-heading", "Reminders")
    assert both.returncode == 0 and both.stdout.splitlines()[1:] == [
        "also read: Reminders (plan lines 5, 11)", "also read: Reminders (prior plan line 4)"]
    # An open row with no ID under a named heading of the earlier plan stops the comparison, as under a heading of tasks.
    prior.write_text(prior.read_text() + "## Reminders\n- [ ] A row with no ID\n")
    unkeyed = run(tmp_path, *args, "--read-heading", "Reminders")
    assert unkeyed.returncode == 2 and "day_sweep: check prior plan line 10: each open entry needs one distinct" in unkeyed.stderr
    assert run(tmp_path, *args).returncode == 0


def test_actions_count_the_entries_without_an_id_when_the_comparison_passes(tmp_path):
    """That seat counted 45 readable entries in its plan and three with no ID, where the passing result said nothing
    of them. The count is given without a failure; where every entry has its ID, nothing new is said."""
    plan, review, args = action_plan(tmp_path)
    whole = plan.read_text() + "## Open Actions\n" + "".join(
        f"- Check {key}\n  **Decay ID:** {key}\n  **Decays:** 2026-11-16\n" for key in ("route", "call"))
    plan.write_text(whole)
    clean = run(tmp_path, *args)
    assert clean.returncode == 0 and len(clean.stdout.splitlines()) == 1
    assert "plan_entries" not in json.loads(run(tmp_path, *args, "--json").stdout)
    plan.write_text(whole + "- Handoff note for the evening\n- Keys are at the desk\n  **Decays:** 2026-11-16\n")
    passed = run(tmp_path, *args, "--json")
    found = json.loads(passed.stdout)
    assert passed.returncode == 0 and found["missing"] == [] and found["open"] == ["time", "cost", "route", "call"]
    assert (found["plan_entries"], found["entries_without_id"]) == (8, 2)
    assert run(tmp_path, *args).stdout.splitlines()[1:] == [
        "2 of 8 plan entries carry no Decay ID. Every ID compared has its own entry. An entry with no ID is outside this comparison."]


def test_a_failing_comparison_says_what_it_said_before(tmp_path):
    """The count on a passing comparison and the headings a caller can name change nothing a failing one prints."""
    plan, review, args = action_plan(tmp_path)
    start = plan.read_text()
    scope = "IDs only (5 supplied, source count unchecked), action wording unchecked, "
    plan.write_text(start + "## Open Actions\n- Send the route and call back\n- Check access\n  **Decays:** 2026-11-16\n")
    missing = run(tmp_path, *args)
    assert missing.returncode == 1 and missing.stdout == (
        scope + "2 open, 1 resolved\nmissing: route\nmissing: call\n"
        "2 of 6 plan entries carry no Decay ID. A missing ID may be one of them, so it does not show a missed request. "
        "Give each entry its request's ID, then compare again.\n")
    assert json.loads(run(tmp_path, *args, "--json").stdout) == {
        "open": ["time", "cost"], "resolved": ["door"], "missing": ["route", "call"], "unclear": [], "plan_entries": 6,
        "entries_without_id": 2, "expected": 5, "source_count": None}
    plan.write_text(start + "## Notes from the morning\n- Plan the route\n  **Decay ID:** route\n  **Decays:** 2026-11-16\n"
                    "- Return the call\n  **Decay ID:** call\n  **Decays:** 2026-11-16\n- A note with no ID\n")
    unread = run(tmp_path, *args)
    assert unread.returncode == 1 and unread.stdout == (
        scope + "2 open, 1 resolved\nunread: route (plan line 17, under the heading on line 16)\n"
        "unread: call (plan line 20, under the heading on line 16)\n"
        "An unread entry is in the plan where the check does not read. It reads entries under a heading for tasks, "
        "things waited on or things carried. Rename that heading or move the entry, then compare again.\n")
    plan.write_text(start + "## Open Actions\n- Plan the route\n  **Decay ID:** route\n- Return the call\n  **Decay ID:** call\n"
                    "- A note with no ID\n")
    differs = run(tmp_path, *args, "--expect", "time", "resolved")
    assert differs.returncode == 1 and differs.stdout == scope + "4 open, 1 resolved\ntime: expected resolved, found open\n"
    assert json.loads(run(tmp_path, *args, "--expect", "time", "resolved", "--json").stdout) == {
        "open": ["time", "cost", "route", "call"], "resolved": ["door"], "missing": [], "unclear": [],
        "mismatches": [{"id": "time", "expected": "resolved", "found": "open"}], "expected": 5, "source_count": None}


def test_actions_keep_two_asks_from_one_source_row_and_a_separate_reply_visible(tmp_path):
    plan, review, args = action_plan(tmp_path)
    review.write_text(review.read_text().replace("1. Time", "1. Time and place"))
    args[-1] = "time+place,cost,door,route,call"
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1 and json.loads(result.stdout)["missing"] == ["place", "route", "call"]
    result = run(tmp_path, *args[:5], "--ask", "time", "--ask", "new-question", "--json")
    assert result.returncode == 1 and json.loads(result.stdout)["missing"] == ["new-question"]


@pytest.mark.parametrize("change", ["missing", "duplicate", "quote", "fence", "heading", "nested", "section",
                                    "empty", "date", "alias", "same", "table", "no-input"])
def test_actions_refuse_uncertain_source_coverage(tmp_path, change):
    plan, review, args = action_plan(tmp_path)
    if change == "missing":
        args[-1] = "time,cost,door"
    elif change == "duplicate":
        args.extend(["--ask", "door"])
    elif change == "heading":
        review.write_text(review.read_text() + "\n## Priority replies\n1. New\n")
    elif change == "nested":
        review.write_text(review.read_text().replace("4. Route", "4. Route\n   - Another question"))
    elif change in ("section", "table"):
        review.write_text(review.read_text().replace("## Other", "### Other" if change == "section" else "| Ask |"))
    elif change == "same":
        args[-3:] = [str(plan), "Personal follow-through", "time,cost,door"]
    elif change == "no-input":
        args = args[:5]
    elif change == "date":
        args[2] = "2026-11-12"
    elif change == "alias":
        alias = tmp_path / "alias.md"
        alias.symlink_to(review)
        args[-3] = str(alias)
    else:
        content = review.read_text()
        review.write_text({"quote": "> " + content.replace("\n", "\n> "), "fence": "~~~\n" + content + "~~~\n",
                           "empty": "## Priority replies\n"}[change])
    result = run(tmp_path, *args)
    assert result.returncode == 2 and "day_sweep:" in result.stderr and "Traceback" not in result.stderr


@pytest.mark.parametrize("extra", ["", "  **Sent:** 2026-11-12\n", "  **Resolved:** 2026-11-12\n",
                                   "  **Resolved:** 2026-11-14\n  **Evidence:** Message 6\n"])
def test_actions_require_a_dated_resolution_with_evidence_and_never_use_a_draft(tmp_path, extra):
    plan, _, args = action_plan(tmp_path)
    plan.write_text(plan.read_text() + "- Return the call\n  **Decay ID:** call\n" + extra +
                    "## Draft\n- Send directions\n  **Decay ID:** route\n  **Decays:** 2026-11-14\n")
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["resolved"] == ["door"] and report["unclear"] == ["call"] and report["open"] == ["time", "cost"]
    # The draft holds the request's ID and is never read as its entry: it is reported where it stands, not as absent.
    assert report["missing"] == [] and [row["id"] for row in report["unread"]] == ["route"]


def test_actions_keep_the_source_count_when_splitting_a_grouped_plan_entry(tmp_path):
    plan, review, args = action_plan(tmp_path)
    review.write_text("## Priority replies\n1. Confirm the time, correct the map and send the badge list.\n")
    args[-1] = "time+map+badges"
    args.extend(["--expect", "time", "open", "--expect", "map", "open", "--expect", "badges", "open", "--json"])
    requests = {"time": "Confirm the time.", "map": "Correct the map.", "badges": "Send the badge list."}
    for entries, missing in (({"time": "Confirm the time and correct the map."}, ["map", "badges"]),
                             ({"time": requests["time"], "map": requests["map"]}, ["badges"]),
                             (requests, [])):
        plan.write_text("## Open Actions\n" + "".join(
            f"- {text}\n  **Decay ID:** {key}\n  **Decays:** 2026-11-14\n" for key, text in entries.items()))
        result = run(tmp_path, *args)
        assert result.returncode == int(bool(missing)), result.stderr
        report = json.loads(result.stdout)
        assert report["expected"] == 3 and report["missing"] == missing
        assert report["open"] == list(entries)


def test_actions_compare_the_readers_count_even_when_every_supplied_id_matches(tmp_path):
    plan, review, args = action_plan(tmp_path)
    review.write_text("## Priority replies\n1. Confirm the time, correct the map and send the badge list.\n")
    args[-1] = "time"
    before = plan.read_bytes(), review.read_bytes()
    subset = run(tmp_path, *args)
    assert subset.returncode == 0 and "IDs only (1 supplied, source count unchecked)" in subset.stdout
    for count, ids in ((3, "time"), (3, "time+map"), (2, "time+map+badges")):
        args[-1] = ids
        stopped = run(tmp_path, *args, "--source-count", str(count), "--json")
        assert stopped.returncode == 2 and not stopped.stdout
        assert f"source count {count}" in stopped.stderr and f"IDs supplied {len(ids.split('+'))}" in stopped.stderr
    checked = run(tmp_path, *args, "--source-count", "3", "--json")
    assert checked.returncode == 1 and json.loads(checked.stdout)["missing"] == ["map", "badges"]
    assert before == (plan.read_bytes(), review.read_bytes())


def test_actions_count_a_later_question_and_an_answer_across_sources(tmp_path):
    plan, review, args = action_plan(tmp_path)
    review.write_text("## Priority replies\n1. Time and price?\n")
    later = tmp_path / "later.md"
    later.write_text("## Questions\n- Which door?\n")
    plan.write_text(plan.read_text() + "## Waiting on Others\n- Access after hours?\n  **Decay ID:** access\n")
    args[-1] = "time+cost"
    args.extend(["--review-list", str(later), "Questions", "door", "--ask", "access", "--expect", "door", "resolved",
                 "--expect", "access", "open", "--source-count", "4"])
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"source_count": 4, "expected": 4, "open": ["time", "cost", "access"],
                                         "resolved": ["door"], "missing": [], "unclear": []}
    assert "4 requests" in run(tmp_path, *args).stdout
    wrong = args.copy()
    wrong[wrong.index("resolved")] = "open"
    mismatch = run(tmp_path, *wrong, "--json")
    assert mismatch.returncode == 1
    assert json.loads(mismatch.stdout)["mismatches"] == [{"id": "door", "expected": "open", "found": "resolved"}]
    for invalid in (["0"], ["-1"], ["4", "--source-count", "4"], ["4", "--source-count", "3"], ["many"]):
        stopped = run(tmp_path, *args[:-1], *invalid)
        assert stopped.returncode == 2 and not stopped.stdout and "Traceback" not in stopped.stderr


def test_actions_a_reused_id_cannot_hide_a_second_request(tmp_path):
    plan, _, args = action_plan(tmp_path)
    plan.write_text(plan.read_text() + "## Open Actions\n- New question\n  **Decay ID:** door\n")
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1 and json.loads(result.stdout)["unclear"] == ["door"]


def test_actions_compare_later_evidence_even_when_every_request_has_an_entry(tmp_path):
    plan, _, args = action_plan(tmp_path)
    args = args[:5] + ["--ask", "time", "--ask", "door", "--expect", "time", "resolved", "--expect", "door", "open"]
    before = plan.read_bytes()
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1
    assert json.loads(result.stdout)["mismatches"] == [
        {"id": "time", "expected": "resolved", "found": "open"},
        {"id": "door", "expected": "open", "found": "resolved"},
    ]
    assert "time: expected resolved, found open" in run(tmp_path, *args).stdout
    assert plan.read_bytes() == before
    assert run(tmp_path, *args[:-6], "--expect", "time", "open", "--expect", "door", "resolved").returncode == 0
    for key, state in [("offer", "open"), ("time", "open"), ("time", "maybe")]:
        bad = args if state == "open" else args[:-6]
        assert run(tmp_path, *bad, "--expect", key, state).returncode != 0


def test_actions_check_the_source_weekday_even_if_count_and_open_state_match(tmp_path):
    # The writer gave both a Thursday meeting and a separate decision due earlier that day.
    plan = tmp_path / "2026-12-08.md"
    args = ["actions", "--day", plan.stem, "--plan", str(plan), "--ask", "room", "--ask", "time", "--source-count", "2",
            "--expect", "room", "open", "--expect", "time", "resolved"]
    text = ("## Open Actions\n- **Decide on a second room**\n  - **Owner:** Organizer\n"
            "  - **Source:** mail-2\n  - **Deadline:** 2026-12-09 10:00 UTC\n  **Decay ID:** room\n"
            "  **Decays:** 2026-12-09\n## Answered Questions\n- Confirm the time\n  **Decay ID:** time\n"
            "  **Resolved:** 2026-12-08\n  **Evidence:** Chat reply 7 confirms Thursday at 14:00 UTC.\n")
    plan.write_text(text)
    assert run(tmp_path, *args).returncode == 0  # no independent deadline supplied
    args += ["--expect-deadline", "room", "Thursday 2026-12-10 10:00 UTC"]
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1, result.stderr
    review = json.loads(result.stdout)
    assert review["open"] == ["room"] and review["resolved"] == ["time"]
    assert review["deadlines"] == [{"id": "room", "expected": "2026-12-10 10:00 UTC",
                                    "found": "2026-12-09 10:00 UTC"}]
    assert "room: expected deadline 2026-12-10 10:00 UTC, found 2026-12-09 10:00 UTC" in run(tmp_path, *args).stdout
    assert plan.read_text() == text
    assert run(tmp_path, *args[:-1], "Thursday 2026-12-09 10:00 UTC").returncode == 2
    plan.write_text(text.replace("12-09 10:00", "12-10 10:00"))
    assert run(tmp_path, *args).returncode == 0  # earlier review reminder stays in place
    assert "1 deadline check," in run(tmp_path, *args).stdout


def test_actions_deadline_needs_one_matching_field_on_the_right_request(tmp_path):
    plan, _, args = action_plan(tmp_path)
    args = [*args[:5], "--ask", "room", "--ask", "map", "--expect-deadline", "map", "none",
            "--expect-deadline", "room", "2026-12-10 10:00 UTC"]
    base = ("## Open Actions\n- Get the map\n  **Decay ID:** map\n  **Deadline:** none\n"
            "  **Decays:** 2026-12-10\n- Book the room\n  **Decay ID:** room\n  **Decays:** 2026-12-10\n")
    field = "  **Deadline:** 2026-12-10 10:00 UTC\n"
    for extra in ("", field * 2, field + "  Deadline: 2026-12-11\n", "> " + field, "```\n" + field + "```\n",
                  field.replace("10:00", "14:00"), field.replace("UTC", "EST"),
                  field.replace("12-10", "12-17"), field.replace("12-10", "02-30"),
                  field.replace("2026-12-10", "Wednesday 2026-12-10"),
                  field.replace("2026-12-10 10:00 UTC", "private note")):
        plan.write_text(base + extra)
        result = run(tmp_path, *args, "--json")
        assert result.returncode == 1 and "private note" not in result.stdout, result
        assert json.loads(result.stdout)["deadlines"][0] == {"id": "map", "expected": "none", "found": "none"}
    plan.write_text(base + field)
    assert run(tmp_path, *args).returncode == 0
    plan.write_text(base + field.replace(" 10:00 UTC", ""))
    assert run(tmp_path, *args[:-1], "2026-12-10").returncode == 0
    plan.write_text((base + field).replace("**Deadline:** none", "**Deadline:** 2026-12-10"))
    assert run(tmp_path, *args).returncode == 1


def test_actions_stop_on_an_invalid_or_contradictory_source_deadline(tmp_path):
    _, _, args = action_plan(tmp_path)
    for value in ("Thursday 2026-12-09 10:00 UTC", "tomorrow", "2026-02-29", "2026-12-10 24:15 UTC",
                  "2026-12-10 02:60", "2026-12-10 14:00 UTC extra"):
        result = run(tmp_path, *args, "--expect-deadline", "door", value)
        assert result.returncode == 2 and "check the original deadline for door" in result.stderr
    for ids in (["different"], ["door", "door"]):
        result = run(tmp_path, *args, *(arg for key in ids for arg in ("--expect-deadline", key, "none")))
        assert result.returncode == 2 and "once per reviewed ID" in result.stderr


def carry_pair(tmp_path):
    prior, plan = tmp_path / "2026-12-08.md", tmp_path / "2026-12-09.md"
    prior.write_text("## Open Actions\n- Reply to the introduction\n  **Decay ID:** reply\n"
                     "## Waiting On Others\n- Printed copies\n  **Decay ID:** print\n"
                     "  **Owner:** Other reader\n  **Source:** `thread-5`\n  **Deadline:** Thursday 2026-12-10 11:00 UTC\n"
                     "  **Decays:** 2026-12-09\n## Answered Questions\n- Which door?\n"
                     "  **Decay ID:** door\n  **Resolved:** 2026-12-08\n  **Evidence:** Earlier message\n")
    plan.write_text("## Open Actions\n- Follow up\n  **Decay ID:** call\n"
                    "## Answered Questions\n- Introduction\n  **Decay ID:** reply\n"
                    "  **Resolved:** 2026-12-09\n  **Evidence:** Chat reply on Wednesday\n")
    return prior, plan, ["actions", "--day", plan.stem, "--plan", str(plan), "--carry-from", str(prior)]


@pytest.mark.parametrize("old,new", [
    ("www.linkedin.com/messaging/thread/example-42/", "www.linkedin.com/messaging/"),
    ("www.linkedin.com/messaging/thread/example-42/", "www.linkedin.com/messaging/thread/new/"),
    ("www.linkedin.com/messaging/thread/example-42/", "www.linkedin.com/messaging/thread/example-43/"),
    ("www.facebook.com/messages/t/42", "www.facebook.com/messages/t/"),
    ("www.messenger.com/e2ee/t/42", "www.messenger.com/t/42"),
    ("fixture.slack.com/archives/C123/p1700000100000000", "fixture.slack.com/archives/C123"),
    ("test.enterprise.slack.com/archives/C123/p1700000100000001?thread_ts=1700000100.000000",
     "test.enterprise.slack.com/archives/C123/p1700000100000000"),
    ("mail.google.com/mail/u/0/#inbox/abc123", "mail.google.com/mail/u/1/#inbox/abc123"),
    ("outlook.office.com/mail/inbox/id/abc123", "outlook.office.com/mail/inbox"),
])
def test_carry_source_lost_when_a_conversation_becomes_an_inbox_or_another_thread(tmp_path, old, new):
    prior, plan, args = carry_pair(tmp_path)
    template = "## Open Actions\n- Confirm [the room](https://%s)\n  **Decay ID:** room\n"
    prior.write_text(template % old)
    plan.write_text(template % new + "  [Map](https://example.org/map)\n"
                    "- Supplies [other task](https://" + old + ")\n  **Decay ID:** supplies\n")
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1 and not result.stderr and "https" not in result.stdout
    out = json.loads(result.stdout)
    assert out["open"] == ["room"] and out["carry_gaps"] == [{"id": "room", "fields": ["source"]}]
    assert run(tmp_path, *args).stdout.splitlines()[-1] == "room: check source"
    plan.write_text(plan.read_text().replace("the room", "a room").replace("  [Map]", "  [Request](https://" + old + ")\n  [Map]"))
    assert run(tmp_path, *args).returncode == 0


def test_carry_source_needs_the_original_alongside_a_reply_from_another_channel(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    ask = "https://www.linkedin.com/messaging/thread/example-42/"
    reply = "https://fixture.slack.com/archives/C123/p1700000100000000"
    prior.write_text(f"## Waiting on others\n- Confirm [room]({ask})\n  **Decay ID:** room\n")
    answered = ("## Answered Questions\n- Confirmed\n  **Decay ID:** room\n  **Resolved:** 2026-12-09\n"
                f"  **Evidence:** [confirmed]({reply})\n")
    args += ["--ask", "room", "--source-count", "1", "--expect", "room", "resolved", "--json"]
    for extra in ["", f"> [quote]({ask})\n", f"  `[sample]({ask})`\n", f"```\n{ask}\n```\n"]:
        plan.write_text(answered + extra)
        result = run(tmp_path, *args)
        assert result.returncode == 1 and ask not in result.stdout and reply not in result.stdout
        assert json.loads(result.stdout)["carry_gaps"] == [{"id": "room", "fields": ["source"]}]
    plan.write_text(answered + f"  **Source:** [original]({ask})\n")
    result = run(tmp_path, *args)
    assert result.returncode == 0 and json.loads(result.stdout)["resolved"] == ["room"]


def test_carry_source_keeps_all_references_including_labeled_local_records(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    thread = "https://www.messenger.com/t/42"
    base = f"## Open Actions\n- Look at <{thread}>\n  **Decay ID:** room\n"
    old = base + "  **Source:** `entry-a`\n  **Source:** `entry-b`\n"
    prior.write_text(old)
    for missing in (old.replace("entry-b", "entry-c"), old.replace(thread, "https://www.messenger.com/t/")):
        plan.write_text(missing)
        result = run(tmp_path, *args)
        assert result.returncode == 1 and "entry-" not in result.stdout
    plan.write_text(old + "  **Source:** `entry-c`\n")
    assert run(tmp_path, *args).returncode == 0


def test_carry_source_navigation_on_both_days_is_not_evidence_of_a_lost_thread(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    item = "## Personal follow-through\n- Follow up [inbox](https://www.linkedin.com/messaging/%s)\n  **Decay ID:** room\n"
    prior.write_text(item % "thread/new/")
    plan.write_text(item % "" + "  [Related post](https://www.linkedin.com/posts/topic/)\n")
    result = run(tmp_path, *args, "--json")
    data = json.loads(result.stdout)
    assert result.returncode == 0 and data["carry_gaps"] == [] and data["source_review"] == ["room"]
    assert "room: check original" in run(tmp_path, *args).stdout
    result = run(tmp_path, *args, "--ask", "room", "--source-count", "1", "--json")
    assert result.returncode == 1 and json.loads(result.stdout)["source_review"] == ["room"]
    assert run(tmp_path, *args[:-2], "--ask", "room").returncode == 1
    plan.write_text(plan.read_text() + "  **Source:** `original-message-id`\n")
    result = run(tmp_path, *args, "--ask", "room", "--json")
    assert result.returncode == 0 and not json.loads(result.stdout).get("source_review")
    assert "original-message-id" not in result.stdout


@pytest.mark.parametrize("replacement,gaps", [
    ("Owner: Workshop\n  Recipient: Editor", ["recipient"]),
    ("Owner: Editor\n  Recipient: Workshop", ["owner", "recipient"]),
    ("Owner: Workshop\n  Recipient: unknown\n  **Who expects:** Editor", ["recipient"]),
    ("Owner: Workshop\n  Recipient: unknown\n  Owner: Workshop", ["owner"]),
])
def test_carry_role_changes_need_an_independent_read(tmp_path, replacement, gaps):
    prior, plan, args = carry_pair(tmp_path)
    line = "## Open Actions\n- Next steps\n  **Decay ID:** intro\n  "
    prior.write_text(line + "**Who owes:** Workshop\n  **Who expects:** unknown\n")
    plan.write_text(line + "Owner: Workshop\n  Recipient: unknown\n")
    assert run(tmp_path, *args).returncode == 0
    plan.write_text(line + replacement + "\n")
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1 and json.loads(result.stdout)["carry_gaps"] == [{"id": "intro", "fields": gaps}]
    assert "Workshop" not in result.stdout and "Editor" not in result.stdout


def test_source_actions_detect_substitution_and_an_omission_in_both_counts(tmp_path):
    _, plan, _ = carry_pair(tmp_path)
    inventory, review = tmp_path / "requests.json", tmp_path / "roles.json"
    inventory.write_text(json.dumps({"first": "Approve the old map.", "later": "Do not approve the new map."}))
    details = {"first": {"source": "request-1", "evidence": "answer-1"},
               "later": {"source": "request-2", "owner": "Editor", "recipient": "Printer"}}
    review.write_text(json.dumps(details))
    older = ("## Answered Questions\n- Approve the old map.\n  **Decay ID:** first\n  **Source:** request-1\n"
             "  **Resolved:** 2026-12-08\n  **Evidence:** answer-1\n")
    newer = ("## Open Actions\n- Do not approve\n  the new map.\n  **Decay ID:** later\n  **Source:** request-2\n"
             "  **Owner:** Editor\n  **Recipient:** Printer\n  **Deadline:** none\n")
    plan.write_text(older + newer)
    common = ["actions", "--day", plan.stem, "--plan", str(plan), "--review-from", str(review),
              "--ask", "first", "--source-actions", str(inventory)]
    args = [*common, "--ask", "later", "--source-count", "2", "--expect-deadline", "later", "none"]
    good = run(tmp_path, *args, "--json")
    assert good.returncode == 0 and json.loads(good.stdout)["action_gaps"] == []
    assert json.loads(good.stdout)["actions_checked"] == ["first", "later"]
    for text, changed in ((newer.replace("Do not approve", "Approve"), "later"),
                          (newer.replace("new map", "old map"), "later"),
                          (newer + "  Send the proof.\n", "later"),
                          (newer.replace("approve", "approve `today`"), "later")):
        plan.write_text(older + text)
        failed = run(tmp_path, *args)
        assert failed.returncode == 1 and f"{changed}: check action" in failed.stdout
        assert "map" not in failed.stdout + failed.stderr
    plan.write_text(older.replace("Approve", "Cancel") + newer)
    mismatch = run(tmp_path, *args, "--json")
    assert mismatch.returncode == 1 and json.loads(mismatch.stdout)["action_gaps"] == ["first"]
    plan.write_text(older)
    review.write_text(json.dumps({"first": details["first"]}))
    missing = run(tmp_path, *common, "--source-count", "1")
    assert missing.returncode == 2 and "inventory" in missing.stderr and "map" not in missing.stderr


@pytest.fixture
def reviewed_actions(tmp_path):
    _, plan, _ = carry_pair(tmp_path)
    inventory, review = tmp_path / "requests.json", tmp_path / "review.json"
    inventory.write_text(json.dumps({"time": "Confirm the start time.", "room": "Decide whether to add another room."}))
    plan.write_text("## Answered Questions\n- The time is confirmed.\n  **Decay ID:** time\n"
                    "  Owner: Host\n  Recipient: Editor\n  Source: ask-1\n  **Evidence:** reply-2\n"
                    "  **Resolved:** 2026-12-08\n  Deadline: none\n"
                    "## Open Actions\n- Decide on a second\n  room.\n  **Decay ID:** room\n"
                    "  Owner: Host\n  Recipient: unknown\n  Source: ask-1\n  Deadline: 2026-12-10 10:00 UTC\n")
    review.write_text(json.dumps({
        "time": {"owner": "Host", "recipient": "Editor", "source": "ask-1", "evidence": "reply-2",
                 "reviewed_wording": {"request": "Confirm the start time.", "entry": "The time is confirmed.",
                                      "state": "resolved", "deadline": "none"}},
        "room": {"owner": "Host", "recipient": "unknown", "source": "ask-1",
                 "reviewed_wording": {"request": "Decide whether to add another room.", "entry": "Decide on a second room.",
                                      "state": "open", "deadline": "Thursday 2026-12-10 10:00 UTC"}}}))
    args = ["actions", "--day", plan.stem, "--plan", str(plan), "--source-count", "2", "--ask", "time", "--ask", "room",
            "--source-actions", str(inventory), "--review-from", str(review)]
    return plan, inventory, review, args


def test_reviewed_wording_keeps_the_independent_check_and_unknown_recipient(tmp_path, reviewed_actions):
    plan, inventory, review, args = reviewed_actions
    before = [p.read_bytes() for p in (plan, inventory, review)]
    strict = run(tmp_path, *args[:-2], "--json")
    assert strict.returncode == 1 and json.loads(strict.stdout)["action_gaps"] == ["time", "room"]
    reviewed = run(tmp_path, *args, "--json")
    result = json.loads(reviewed.stdout)
    assert reviewed.returncode == 0 and result["action_gaps"] == []
    assert result["action_differences"] == result["wording_reviewed"] == ["time", "room"]
    assert result["open"] == ["room"] and result["resolved"] == ["time"]
    assert result["clarify"] == [{"id": "room", "fields": ["recipient"]}]
    assert "2 differences, 2 reviewed" in run(tmp_path, *args).stdout
    assert [p.read_bytes() for p in (plan, inventory, review)] == before
    data = json.loads(review.read_text())
    del data["room"]["reviewed_wording"]
    review.write_text(json.dumps(data))
    partial = run(tmp_path, *args, "--json")
    assert partial.returncode == 1 and json.loads(partial.stdout)["action_gaps"] == ["room"]


@pytest.mark.parametrize("field,old,new,key", [
    ("plan", "Decide on a second", "Cancel the second", "room"),
    ("inventory", "Decide whether to add another room.", "Reject the second room.", "room"),
    ("inventory", "Decide whether to add another room.", "Decide on a second room.", "room"),
    ("plan", "Recipient: unknown", "Recipient: Editor", "room"),
    ("plan", "Host\n  Recipient: unknown", "Editor\n  Recipient: unknown", "room"),
    ("plan", "10:00 UTC", "11:00 UTC", "room"),
    ("plan", "ask-1\n  Deadline", "ask-3\n  Deadline", "room"),
    ("plan", "reply-2", "reply-4", "time"),
    ("plan", "**Resolved:** 2026-12-08", "", "time"),
    ("plan", "10:00 UTC", "10:00 UTC\n  Evidence: reply-5", "room"),
])
def test_reviewed_wording_is_bound_to_both_sentences_and_evidence(tmp_path, reviewed_actions, field, old, new, key):
    plan, inventory, _, args = reviewed_actions
    changed = plan if field == "plan" else inventory
    changed.write_text(changed.read_text().replace(old, new))
    checked = run(tmp_path, *args, "--json")
    assert checked.returncode == 1 and json.loads(checked.stdout)["action_gaps"] == [key]
    assert key not in json.loads(checked.stdout)["wording_reviewed"]
    for private in ("Decide", "second", "Editor", "Host", "reply-2", "ask-1"):
        assert private not in checked.stdout + checked.stderr


def test_reviewed_wording_requires_exact_independent_inputs_and_explicit_state(tmp_path, reviewed_actions):
    _, _, review, args = reviewed_actions
    for changed in (args[:-4] + args[-2:], [*args, "--expect", "room", "resolved"],
                    [*args, "--expect-deadline", "room", "none"]):
        assert run(tmp_path, *changed).returncode == 2
    initial = review.read_text()
    for key in ("source", "owner", "recipient", "evidence", "state", "deadline", "request", "entry"):
        data = json.loads(initial)
        row = data["time"]
        del (row if key in row else row["reviewed_wording"])[key]
        review.write_text(json.dumps(data))
        assert run(tmp_path, *args).returncode == 2
    for invalid in (True, {}, {"approved": True}):
        data = json.loads(initial)
        data["time"]["reviewed_wording"] = invalid
        review.write_text(json.dumps(data))
        assert run(tmp_path, *args).returncode == 2


def test_source_actions_keep_independent_ids_and_check_only_fresh_requests(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    requests = tmp_path / "requests.json"
    plan.write_text(plan.read_text().replace("- Follow up", "**1. Follow up**") +
                    "## Open Actions\n- Printed copies\n  **Decay ID:** print\n  **Owner:** Other reader\n"
                    "  **Source:** `thread-5`\n  **Deadline:** Thursday 2026-12-10 11:00 UTC\n")
    common = [*args, "--source-actions", str(requests), "--ask", "call"]
    requests.write_text('{"call":"**Follow up**"}')
    assert run(tmp_path, *common).returncode == 2
    check = [*common, "--source-count", "1", "--json"]
    good = run(tmp_path, *check)
    assert good.returncode == 0 and json.loads(good.stdout)["actions_checked"] == ["call"]
    assert run(tmp_path, *check, "--source-actions", str(requests)).returncode == 2
    for bad in ('{"other":"private"}', '{"call":""}', '{"call":"private","call":"**Follow up**"}',
                '{"call":null}', '{"call":["private"]}', '[]', '{}', 'null'):
        requests.write_text(bad)
        result = run(tmp_path, *check)
        assert result.returncode == 2 and "private" not in result.stdout + result.stderr


def linked_actions(tmp_path, source="../../shared/notes.md", saved="../shared/notes.md"):
    """One request whose row links a file: read in a list in one folder, saved in a plan in another."""
    plans, lists = tmp_path / "plans", tmp_path / "reviews" / "week"
    plans.mkdir()
    lists.mkdir(parents=True)
    plan, review, inventory = plans / f"{ACTION_DAY}.md", lists / "review.md", tmp_path / "requests.json"
    review.write_text(f"## Priority replies\n1. Read the [notes]({source}) before the call\n")
    inventory.write_text(json.dumps({"reading": f"Read the [notes]({source}) before the call"}))
    plan.write_text(f"## Open Actions\n- Read the [notes]({saved}) before the call\n  **Decay ID:** reading\n")
    return plan, review, ["actions", "--day", ACTION_DAY, "--plan", str(plan), "--source-actions", str(inventory),
                          "--source-count", "1"]


@pytest.mark.parametrize("source,saved", [
    ("../../shared/notes.md", "../shared/notes.md"),
    ("../../shared/notes.md#agenda", "../shared/./notes.md#agenda"),
    ("../../shared/my%20notes.md", "<../shared/my notes.md>"),
    ("notes.md", "../reviews/week/notes.md"),
])
def test_source_actions_compare_a_relative_link_by_the_file_it_leads_to(tmp_path, source, saved):
    """An operations seat's exact comparison (2026-12-20): ten of forty rows read as different, seven of them only
    because the request's row and the plan's row named one file from two folders. Each row's link is read from the
    folder of the file the row stands in."""
    plan, review, args = linked_actions(tmp_path, source, saved)
    listed = [*args, "--review-list", str(review), "Priority replies", "reading"]
    same = run(tmp_path, *listed, "--json")
    found = json.loads(same.stdout)
    assert same.returncode == 0 and found["action_gaps"] == [] and found["actions_matched_by_link"] == ["reading"]
    said = run(tmp_path, *listed)
    assert ", 1 actions compared, 1 matched by the file a link leads to, 1 open, 0 resolved" in said.stdout
    assert not any(private in said.stdout + said.stderr for private in ("notes", "shared", "before the call"))
    # A request given with --ask names no file its row was read in, until the caller names it.
    asked = [*args, "--ask", "reading"]
    unplaced = run(tmp_path, *asked, "--json")
    assert unplaced.returncode == 1 and json.loads(unplaced.stdout)["action_gaps"] == ["reading"]
    placed = run(tmp_path, *asked, "--source-file", str(review), "reading", "--json")
    assert placed.returncode == 0 and json.loads(placed.stdout)["actions_matched_by_link"] == ["reading"]
    again = ["--source-file", str(review), "reading"]
    for misuse in ([*asked, "--source-file", str(review), "other"], [*listed, *again], [*asked, *again, *again],
                   [*asked[:5], "--ask", "reading", *again], [*asked, "--source-file", str(plan), "reading"]):
        refused = run(tmp_path, *misuse)
        assert refused.returncode == 2 and "day_sweep:" in refused.stderr and "Traceback" not in refused.stderr


@pytest.mark.parametrize("old,new", [
    ("../shared/notes.md", "../shared/other.md"),                    # another file
    ("../shared/notes.md", "../notes.md"),                           # the same name in another folder
    ("[notes]", "[the notes]"),                                      # the link's own text
    ("before the call", "after the call"),                           # the words around it
    ("../shared/notes.md", "../shared/notes.md#agenda"),             # a place in the file the request does not name
    ("../shared/notes.md", "../shared/notes.md \"Monday\""),         # a title the request does not have
    ("../shared/notes.md", "https://example.org/shared/notes.md"),   # an address is compared as written
    ("[notes](../shared/notes.md)", "notes (../shared/notes.md)"),   # a path that is no link
    ("../shared/notes.md", "ROOT/shared/notes.md"),                  # the file's path from the root, written out
])
def test_source_actions_still_flag_a_link_to_another_file_and_any_other_difference(tmp_path, old, new):
    plan, review, args = linked_actions(tmp_path)
    plan.write_text(plan.read_text().replace(old, new.replace("ROOT", os.path.realpath(tmp_path))))
    result = run(tmp_path, *args, "--review-list", str(review), "Priority replies", "reading", "--json")
    found = json.loads(result.stdout)
    assert result.returncode == 1 and found["action_gaps"] == ["reading"] and "actions_matched_by_link" not in found
    said = run(tmp_path, *args, "--review-list", str(review), "Priority replies", "reading")
    assert "reading: check action" in said.stdout
    assert not any(private in said.stdout + said.stderr for private in ("notes", "shared", "the call"))


def test_actions_introduction_requires_clarification_then_follows_explicit_reply(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    roles = tmp_path / "roles.json"
    roles.write_text(json.dumps({"intro": {"owner": "Workshop", "recipient": "unknown"}}))
    review = ["--ask", "intro", "--source-count", "1", "--expect", "intro", "open", "--review-from", str(roles)]
    first = ["actions", "--day", prior.stem, "--plan", str(prior), *review]
    day1 = ("## Open Actions\n- **Action**: Next steps\n  - **Owner**: Workshop\n"
            "  - **Recipient**: unknown\n  - **Source**: entry-1\n  - **Decay ID:** intro\n")
    for guess in ("Introducer", "Both readers", ""):
        prior.write_text(day1.replace("unknown", guess))
        wrong = run(tmp_path, *first, "--json")
        assert wrong.returncode == 1
        assert json.loads(wrong.stdout)["role_gaps"] == [{"id": "intro", "fields": ["recipient"]}]
        assert not any(value in wrong.stdout + wrong.stderr for value in ("Workshop", "Introducer", "Both readers"))
    prior.write_text(day1)
    ok = run(tmp_path, *first)
    assert ok.returncode == 0 and "intro: clarify recipient" in ok.stdout
    plan.write_text(day1)
    roles.write_text(json.dumps({"intro": {"owner": "Workshop", "recipient": "Editor"}}))
    result = run(tmp_path, *args, *review)
    assert result.returncode == 1 and "intro: check recipient" in result.stdout and "Editor" not in result.stdout
    plan.write_text(day1.replace("unknown", "Editor"))
    before = [p.read_bytes() for p in (prior, plan, roles)]
    ok = run(tmp_path, *args, *review, "--json")
    data = json.loads(ok.stdout)
    assert ok.returncode == 0 and data["roles_checked"] == ["intro"] and data["role_gaps"] == data["carry_gaps"] == []
    assert before == [p.read_bytes() for p in (prior, plan, roles)]


def test_actions_introduction_is_separate_from_a_direct_request_by_the_same_sender(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    # The coordinator introduced two people without saying who should receive next steps.
    # A different message asks for an agenda, and a later reply names just one reader.
    roles = tmp_path / "roles.json"
    source = {"intro": {"owner": "Principal", "recipient": "unknown"},
              "agenda": {"owner": "Principal", "recipient": "Coordinator"}}
    roles.write_text(json.dumps(source))
    pair = ("## Open Actions\n**1. Send next steps**\n*   **Who owes:** Principal\n"
            "*   **Who expects:** Both guests\n   **Decay ID:** intro\n"
            "**2. Send agenda**\n*   **Who owes:** Principal\n"
            "*   **Who expects:** Coordinator\n   **Decay ID:** agenda\n")
    prior.write_text(pair)
    review = ["--ask", "intro", "--ask", "agenda", "--source-count", "2", "--review-from", str(roles), "--json"]
    first = ["actions", "--day", prior.stem, "--plan", str(prior), *review]
    wrong = run(tmp_path, *first)
    assert wrong.returncode == 1
    assert json.loads(wrong.stdout)["role_gaps"] == [{"id": "intro", "fields": ["recipient"]}]
    prior.write_text(pair.replace("Both guests", "unknown"))
    assert run(tmp_path, *first).returncode == 0
    source["intro"]["recipient"] = "First guest"
    roles.write_text(json.dumps(source))
    plan.write_text(pair.replace("Both guests", "First guest"))
    assert run(tmp_path, *args, *review).returncode == 0
    plan.write_text(plan.read_text().replace("Principal", "First guest", 1))
    assert json.loads(run(tmp_path, *args, *review).stdout)["role_gaps"] == [{"id": "intro", "fields": ["owner"]}]


def test_actions_roles_apply_to_one_id_even_after_a_reply_in_another_channel(tmp_path):
    _, plan, args = carry_pair(tmp_path)
    roles = tmp_path / "roles.json"
    roles.write_text(json.dumps({"reply": {"owner": "Author", "recipient": "Editor"}}))
    plan.write_text(plan.read_text().replace("## Answered", "  Owner: Author\n  Recipient: Editor\n## Answered"))
    check = [*args[:-2], "--ask", "reply", "--review-from", str(roles)]
    wrong = run(tmp_path, *check, "--json")
    assert wrong.returncode == 1
    assert json.loads(wrong.stdout)["role_gaps"] == [{"id": "reply", "fields": ["owner", "recipient"]}]
    plan.write_text(plan.read_text() + "  Owner: Author\n  Recipient: Editor\n")
    assert run(tmp_path, *check).returncode == 0
    plan.write_text(plan.read_text() + "- Duplicate\n  **Decay ID:** reply\n")
    assert run(tmp_path, *check).returncode == 1


def test_actions_private_roles_must_be_unambiguous_and_checked(tmp_path):
    _, _, args = carry_pair(tmp_path)
    roles = tmp_path / "roles.json"
    check = [*args, "--review-from", str(roles)]
    named = '{"owner":"Writer","recipient":"Editor"}'
    valid = '{"print":' + named + '}'
    for bad in ("{}", "[]", "null", "{", '{"print":null}', '{"print":{"owner":"Writer"}}',
                valid.replace("print", "different"), valid.replace('"Editor"', '""'),
                valid.replace('"Editor"', '["Editor"]'), valid.replace("Writer", "Writer\\nEditor"),
                valid.replace('"owner"', '"owner":"Other","owner"'), '{"print":' + named + ',"print":' + named + '}'):
        roles.write_text(bad)
        result = run(tmp_path, *check)
        assert result.returncode == 2 and "day_sweep: review" in result.stderr
        assert not any(name in result.stdout + result.stderr for name in ("Writer", "Editor", "Other", "different"))
    roles.write_text(valid)
    assert run(tmp_path, *check, "--review-from", str(roles)).returncode == 2
    link = tmp_path / "link.json"
    link.symlink_to(roles)
    assert run(tmp_path, *check[:-1], str(link)).returncode == 2


def test_actions_stop_when_the_reviewed_roles_change(tmp_path, monkeypatch):
    _, _, args = carry_pair(tmp_path)
    roles = tmp_path / "roles.json"
    roles.write_text(json.dumps({"print": {"owner": "Writer", "recipient": "Editor"}}))
    module = _load("day_sweep")
    original = module.decay_sweep.commitments

    def changed(*a, **kw):
        roles.write_text(roles.read_text() + "\n")
        return original(*a, **kw)

    monkeypatch.setattr(module.decay_sweep, "commitments", changed)
    with pytest.raises(SystemExit, match="changed during the comparison"):
        module.main([*args, "--review-from", str(roles)])


def test_actions_checks_the_question_and_reply_even_when_counts_and_statuses_match(tmp_path):
    _, plan, args = carry_pair(tmp_path)
    review = tmp_path / "review.json"
    reply = "https://fixture.slack.com/archives/C123/p1700000100000000"
    ask = "https://mail.google.com/mail/u/0/#inbox/one"
    second = "https://mail.google.com/mail/u/0/#inbox/two"
    checked = {"first": {"source": ask, "evidence": reply, "owner": "Editor", "recipient": "Writer"},
               "later": {"source": second}}
    review.write_text(json.dumps(checked))
    saved = ("## Open Actions\n- Another question\n  **Decay ID:** later\n"
             f"  **Source:** [new]({second})\n## Answered Questions\n- Earlier question\n"
             "  **Decay ID:** first\n  **Owner:** Editor\n  Recipient: Writer\n"
             f"  **Source:** [original]({ask})\n  **Resolved:** 2026-12-08\n  **Evidence:** [reply]({reply})\n")
    check = [*args[:-2], "--source-count", "2", "--ask", "first", "--ask", "later",
             "--expect", "later", "open", "--review-from", str(review)]
    plan.write_text(saved)
    before = plan.read_bytes(), review.read_bytes()
    good = run(tmp_path, *check, "--json")
    data = json.loads(good.stdout)
    assert good.returncode == 0 and data["references_checked"] == ["first", "later"]
    assert data["role_gaps"] == data["reference_gaps"] == [] and data["roles_checked"] == ["first"]
    assert before == (plan.read_bytes(), review.read_bytes())
    assert run(tmp_path, *check, "--expect", "first", "open").returncode == 2
    for wrong, fields in (
            (saved.replace(ask, "PLACE").replace(second, ask).replace("PLACE", second),
             [("first", "source"), ("later", "source")]),
            (saved.replace(reply, second), [("first", "evidence")]),
            (saved.replace(ask, second).replace(reply, ask), [("first", "source"), ("first", "evidence")]),
            (saved.replace(second, second + "?copy=1"), [("later", "source")]),
            (saved.replace("**Source:** [new]", "[new]"), [("later", "source")]),
            (saved + "  **Evidence:** extra\n", [("first", "evidence")])):
        plan.write_text(wrong)
        result = run(tmp_path, *check, "--json")
        out = json.loads(result.stdout)
        assert result.returncode == 1 and out["open"] == ["later"] and out["resolved"] == ["first"]
        assert [(r["id"], k) for r in out["reference_gaps"] for k in r["fields"]] == fields
        assert all(s not in result.stdout + result.stderr for s in (ask, reply, second, "Editor", "extra"))
    assert "first: check evidence" in run(tmp_path, *check).stdout
    plan.write_text(saved)
    del checked["first"]["evidence"]
    review.write_text(json.dumps(checked))
    missing = run(tmp_path, *check, "--json")
    assert missing.returncode == 1
    assert json.loads(missing.stdout)["reference_gaps"] == [{"id": "first", "fields": ["evidence"]}]


def test_actions_local_message_number_identifies_the_request_at_the_start_of_the_action(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    review = tmp_path / "review.json"
    check = [*args[:-2], "--ask", "update", "--expect", "update", "open", "--review-from", str(review)]
    task = "## Open Actions\n- **Another update.** Answer WhatsApp 124 on timing.\n  **Decay ID:** update\n"
    plan.write_text(task)
    for message in ("WhatsApp 12", "WhatsApp 123", "iMessage 124"):
        review.write_text(json.dumps({"update": {"source": message}}))
        result = run(tmp_path, *check)
        assert result.returncode == 1 and "update: check source" in result.stdout
        assert "WhatsApp" not in result.stdout and message not in result.stdout
    review.write_text(json.dumps({"update": {"source": "WhatsApp 124"}}))
    assert run(tmp_path, *check).returncode == 0
    prior.write_text(task)
    for changed in (task.replace("124", "1240"), task.replace("Answer", "Example: Answer"),
                    task.replace("124", "124-copy"), task + "  **Source:** WhatsApp 123\n"):
        plan.write_text(changed)
        assert run(tmp_path, *check).returncode == 1
    assert run(tmp_path, *args).returncode == 1
    plan.write_text(task.replace("Answer WhatsApp 124", "Ask").replace("  **Decay", "  Source: WhatsApp 124\n  **Decay"))
    assert run(tmp_path, *args, "--review-from", str(review)).returncode == 0


def test_actions_multiple_reviewed_answers_and_carried_owner(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    ref = tmp_path / "review.json"
    entry = "## Open Actions\n- Question\n  **Decay ID:** check\n  Owner: Writer\n  Source: local-1\n"
    prior.write_text(entry)
    plan.write_text(entry.replace("Writer", "Editor"))
    ref.write_text(json.dumps({"check": {"source": "local-1"}}))
    check = [*args, "--review-from", str(ref)]
    wrong = run(tmp_path, *check, "--json")
    assert wrong.returncode == 1 and json.loads(wrong.stdout)["carry_gaps"] == [{"id": "check", "fields": ["owner"]}]
    ref.write_text(json.dumps({"check": {"source": "local-1", "evidence": ["chat-2", "mail-3"]}}))
    answers = "  **Evidence:** mail-3\n  **Evidence:** chat-2\n"
    plan.write_text(entry + answers)
    assert run(tmp_path, *check).returncode == 1
    resolved = entry + "  **Resolved:** 2026-12-08\n" + answers
    plan.write_text(resolved)
    assert run(tmp_path, *check).returncode == 0
    plan.write_text(resolved.replace("mail-3", "chat-2"))
    assert run(tmp_path, *check).returncode == 1
    for bad in ({"source": "local-1", "evidence": []}, {"evidence": "chat-2"}, {"source": ["a", "a"]},
                {"source": "unknown\nrecord"}, {"source": 1}, {"source": "https://www.linkedin.com/messaging/thread/new/"},
                {"source": ["local-1", None]}, {"source": "local-1", "replies": "mail-3"}):
        ref.write_text(json.dumps({"check": bad}))
        result = run(tmp_path, *check)
        assert result.returncode == 2 and "local-1" not in result.stderr and "linkedin" not in result.stderr


def test_carry_source_labeled_inbox_cannot_verify_an_answer(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    prior.write_text("## Open Actions\n- Reply\n  **Decay ID:** reply\n")
    plan.write_text(plan.read_text() + "  **Source:** [Inbox](https://www.messenger.com/t/)\n")
    result = run(tmp_path, *args, "--ask", "reply", "--json")
    assert result.returncode == 1 and json.loads(result.stdout)["source_review"] == ["reply"]
    assert "messenger" not in result.stdout


def test_carry_source_ignores_navigation_and_unrelated_supporting_links(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    task = "## Open Actions\n- Check\n  **Decay ID:** room\n"
    prior.write_text(task + "  [prior day](2026-12-07.md) [map](https://example.org/map)\n"
                     "  [inbox](https://www.linkedin.com/messaging/thread/new/?inboxType=SECONDARY)\n"
                     "  [topic](https://fixture.slack.com/archives/C123)\n"
                     "  [inbox](https://www.facebook.com/messages/t/)\n")
    plan.write_text(task)
    assert run(tmp_path, *args).returncode == 0


def test_carry_keeps_a_quiet_promise_separate_from_new_messages(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    args += ["--source-count", "2", "--ask", "call", "--ask", "reply", "--expect", "reply", "resolved"]
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1, result.stderr
    out = json.loads(result.stdout)
    assert out["source_count"] == 2 and out["expected"] == 3 and out["carried"] == ["reply", "print"]
    assert out["open"] == ["call"] and out["resolved"] == ["reply"] and out["missing"] == ["print"]
    assert "missing: print" in run(tmp_path, *args).stdout
    args[args.index("2")] = "3"
    assert run(tmp_path, *args).returncode == 2  # the old promise cannot stand in for an unread request


def test_carry_only_preserves_the_original_deadline_and_named_fields(tmp_path):
    prior, plan, args = carry_pair(tmp_path)
    plan.write_text(plan.read_text() + "## Waiting On Others\n- Printed copies\n  **Decay ID:** print\n"
                    "  **Decays:** 2026-12-10\n  **Deadline:** 2026-12-09 11:00 UTC\n  **Owner:** \n")
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1 and "Other reader" not in result.stdout and "thread-5" not in result.stdout
    assert json.loads(result.stdout)["carry_gaps"] == [{"id": "print", "fields": ["deadline", "owner", "source"]}]
    assert "print: check deadline, owner, source" in run(tmp_path, *args).stdout
    plan.write_text(plan.read_text().replace("  **Owner:** \n", "  Owner: Other reader\n  **Source:** `thread-5`\n"))
    assert run(tmp_path, *args).returncode == 1
    assert run(tmp_path, *args, "--expect-deadline", "print", "2026-12-09 11:00 UTC").returncode == 0
    plan.write_text(plan.read_text().replace("12-09 11:", "12-10 11:"))
    before = plan.read_bytes(), prior.read_bytes()
    result = run(tmp_path, *args)
    assert result.returncode == 0 and "2 carried" in result.stdout and "1 resolved" in result.stdout
    assert before == (plan.read_bytes(), prior.read_bytes())


def test_carry_keeps_an_unsupported_resolution_and_a_duplicate_unclear(tmp_path):
    _, plan, args = carry_pair(tmp_path)
    plan.write_text(plan.read_text().split("  **Evidence:**")[0] + "## Open Actions\n" +
                    "- First\n  **Decay ID:** print\n- Second\n  **Decay ID:** print\n")
    result = run(tmp_path, *args, "--json")
    assert result.returncode == 1 and json.loads(result.stdout)["unclear"] == ["reply", "print"]


@pytest.mark.parametrize("extra", ["- Check the price\n", "- Same\n  **Decay ID:** print\n",
                                   "- Two\n  **Decay ID:** one\n  **Decay ID:** two\n",
                                   "| Task | Owner |\n| --- | --- |\n| Check | Vendor |\n",
                                   "- Invalid\n  **Decay ID:** bad word\n"])
def test_carry_never_loses_an_unidentified_prior_action(tmp_path, extra):
    prior, _, args = carry_pair(tmp_path)
    prior.write_text(prior.read_text() + "## Personal follow-through\n" + extra)
    result = run(tmp_path, *args)
    assert result.returncode == 2 and "prior" in result.stderr and "line" in result.stderr


@pytest.mark.parametrize("case", ["future", "other", "linked", "multiple", "current", "review"])
def test_carry_requires_a_distinct_earlier_plan_in_the_same_folder(tmp_path, case):
    prior, plan, args = carry_pair(tmp_path)
    if case == "future":
        args[-1] = str(prior.rename(tmp_path / "2026-12-10.md"))
    elif case == "other":
        (tmp_path / "other").mkdir()
        args[-1] = str(prior.rename(tmp_path / "other" / prior.name))
    elif case == "linked":
        earlier = tmp_path / "2026-12-07.md"
        earlier.symlink_to(prior)
        args[-1] = str(earlier)
    elif case == "current":
        args[-1] = str(plan)
    elif case == "review":
        args += ["--review-list", str(prior), "Open Actions", "reply"]
    else:
        args += ["--carry-from", str(prior)]
    result = run(tmp_path, *args)
    assert result.returncode == 2 and "day_sweep:" in result.stderr and "Traceback" not in result.stderr


def test_carry_stops_if_prior_changes_during_the_read(tmp_path, monkeypatch):
    prior, plan, args = carry_pair(tmp_path)
    module = _load("day_sweep")
    original = module.decay_sweep.commitments

    def changed(path, **kw):
        if path == plan:
            prior.write_text(prior.read_text() + "\nNew note\n")
        return original(path, **kw)

    monkeypatch.setattr(module.decay_sweep, "commitments", changed)
    with pytest.raises(SystemExit, match="changed during the comparison"):
        module.main(args)


def test_actions_refuse_a_source_that_changed_while_reading_the_plan(tmp_path, monkeypatch):
    _, review, args = action_plan(tmp_path)
    module = _load("day_sweep")
    original = module.decay_sweep.commitments

    def changed(*a, **kw):
        review.write_text(review.read_text() + "\nMore text\n")
        return original(*a, **kw)

    monkeypatch.setattr(module.decay_sweep, "commitments", changed)
    with pytest.raises(SystemExit, match="changed during the comparison"):
        module.main(args)


# --- the plan: every declared source from its last verified read --------------------------------------------------

MANIFEST = ("workspace: desk\naccounts:\n  - address: pat@example.com\n    transport: gmail\n    role: primary\n"
            "    sweep: every-ritual\n  - address: pat@example.org\n    transport: apple-mail\n    role: personal\n"
            "    sweep: every-ritual\n  - address: alias@example.net\n    transport: forwards-to\n    delivers_to: pat@example.org\n")


def workspace(tmp_path: Path, monkeypatch, **settings) -> Path:
    root = Path(os.environ["SYNTHESIS_WORKSPACES"]) / WS
    (root / ".agents").mkdir(parents=True, exist_ok=True)
    (root / ".agents" / "mailboxes.yaml").write_text(MANIFEST, encoding="utf-8")
    (root / ".agents" / "slack-sync.yaml").write_text("workspace: desk\n", encoding="utf-8")
    (root / ".agents" / "gchat-sync.yaml").write_text("workspace: desk\n", encoding="utf-8")
    (root / ".agents" / "repos.yaml").write_text("repos:\n  - name: app\n    ritual_sync: yes\n  - name: site\n    ritual_sync: yes\n",
                                                 encoding="utf-8")
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    (state / "config.json").write_text(json.dumps({"workspaces": {WS: {"plans_dirs": [], **settings}}}), encoding="utf-8")
    monkeypatch.setenv("RITUAL_STATE_DIR", str(state))
    return root


def plan(tmp_path: Path, *extra) -> dict:
    done = run(tmp_path, "plan", "--workspace", WS, "--json", *extra)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def rows(found: dict) -> dict:
    return {row["key"]: row for row in found["sources"]}


def first_sweep(now: datetime) -> None:
    """A sweep that read slack and one mailbox, and found the other mailbox unreachable."""
    WATERMARKS.begin(WS, "day-sweep", now=now)
    WATERMARKS.advance(WS, "slack", now.isoformat(), ("C1",), now=now + timedelta(minutes=5))
    WATERMARKS.advance(WS, "email", now.isoformat(), ("pat@example.com",), now=now + timedelta(minutes=6))
    WATERMARKS.defer(WS, "email", "unreachable: the mail app's sign-in expired", "pat@example.org", now=now + timedelta(minutes=7))


def test_every_declared_source_is_read_from_its_last_verified_read(tmp_path, monkeypatch):
    workspace(tmp_path, monkeypatch)
    morning = datetime.now(TZ).replace(microsecond=0) - timedelta(hours=6)
    WATERMARKS.advance(WS, "slack", morning.isoformat(), ("C1",), now=morning)
    WATERMARKS.advance(WS, "email", morning.isoformat(), ("pat@example.com", "pat@example.org"), now=morning)
    got = rows(plan(tmp_path))
    assert got["slack:C1"]["state"] == "read" and got["slack:C1"]["from"] == morning.isoformat()
    assert got["email:pat@example.com"]["from"] == morning.isoformat() and got["email:pat@example.com"]["sent_mail"] is True
    assert got["gchat"]["state"] == "never read"                           # declared, and no read recorded yet
    assert "email:alias@example.net" not in got                           # an alias is no mailbox


def test_two_sweeps_the_same_day_each_read_only_what_came_after_the_last(tmp_path, monkeypatch):
    workspace(tmp_path, monkeypatch)
    earlier = datetime.now(TZ).replace(microsecond=0) - timedelta(hours=3)
    first_sweep(earlier)
    got = rows(plan(tmp_path))
    assert got["slack:C1"]["from"] == earlier.isoformat()                 # the second sweep starts where the first ended
    assert WATERMARKS.window(WS, "slack", "C1")["from"] == earlier.isoformat()


def test_existing_conversation_and_mailbox_reads_still_require_current_discovery(tmp_path, monkeypatch):
    workspace(tmp_path, monkeypatch)
    morning = datetime.now(TZ).replace(microsecond=0) - timedelta(hours=4)
    for surface, target in (("slack", "C1"), ("gchat", "spaces/known"), ("email", "pat@example.com")):
        WATERMARKS.advance(WS, surface, morning.isoformat(), now=morning)
        WATERMARKS.advance(WS, surface, morning.isoformat(), (target,), now=morning)
    found = plan(tmp_path)
    assert rows(found)["slack:C1"]["from"] == morning.isoformat()
    assert rows(found)["email:pat@example.org"]["from"] is None
    assert set(found["discover"]) == {"slack", "gchat"}
    text = run(tmp_path, "plan", "--workspace", WS).stdout
    assert "DISCOVER" in text and "older threads" in text and "direct and group" in text


def test_an_unreachable_inbox_is_said_and_keeps_its_unread_window(tmp_path, monkeypatch):
    workspace(tmp_path, monkeypatch)
    before = datetime.now(TZ).replace(microsecond=0) - timedelta(days=1)
    WATERMARKS.advance(WS, "email", before.isoformat(), ("pat@example.org",), now=before)
    earlier = datetime.now(TZ).replace(microsecond=0) - timedelta(hours=3)
    first_sweep(earlier)
    states, ok = MAILBOXES.report_accounts(MAILBOXES.load_manifest(Path(os.environ["SYNTHESIS_WORKSPACES"]) / WS / ".agents" /
                                                                    "mailboxes.yaml"), WS, earlier + timedelta(minutes=8))
    assert ok and {r["address"]: r["state"] for r in states}["pat@example.org"] == "UNREACHABLE"
    held = rows(plan(tmp_path))["email:pat@example.org"]
    assert held["state"] == "held" and held["from"] == before.isoformat() and "sign-in expired" in held["deferral"]
    assert WATERMARKS.window(WS, "email", "pat@example.org")["from"] == before.isoformat()  # nothing of it was lost


@pytest.mark.parametrize("seats", [[], ["--concurrent-seats"]])
def test_a_sweep_syncs_no_repository_beside_other_seats_or_not(tmp_path, monkeypatch, seats):
    workspace(tmp_path, monkeypatch)
    found = plan(tmp_path, *seats)
    assert found["skipped"] == {"repositories": 2}
    assert not any("repo" in row["key"] or row["surface"] in ("repos", "git") for row in found["sources"])
    text = run(tmp_path, "plan", "--workspace", WS, *seats).stdout
    assert "SKIP" in text and "2 declared for sync; a day sweep fetches, pulls and pushes none" in text
    assert "repo_state.py" not in text and "git fetch" not in text


def test_the_plan_names_the_days_the_cleanup_the_recordings_and_counts_the_sweeps_of_the_day(tmp_path, monkeypatch):
    workspace(tmp_path, monkeypatch, recordings={"provider": "a recorder"}, travel_check=True)
    (tmp_path / "home" / ".synthesis" / "inbox-cleanup").mkdir(parents=True)
    (tmp_path / "home" / ".synthesis" / "inbox-cleanup" / "scopes.yaml").write_text("version: 1\n", encoding="utf-8")
    today = date.today().isoformat()
    log = Path(os.environ["RITUAL_STATE_DIR"]) / "history.jsonl"
    log.write_text("".join(json.dumps({"date": today, "direction": "day-sweep", "workspace": WS, "ts": f"{today}T{h}:00:00-05:00"})
                           + "\n" for h in ("10", "13")), encoding="utf-8")
    found = plan(tmp_path)
    assert found["sweep"] == 3 and found["last"].endswith("T13:00:00-05:00")
    assert found["days"] == [today, (date.today() + timedelta(days=1)).isoformat()]
    assert found["cleanup"] is True and found["recordings"] == "a recorder" and found["travel"] == 7
    assert rows(found)["recordings"]["state"] == "never read"


def test_a_manifest_that_cannot_be_read_stops_the_plan(tmp_path, monkeypatch):
    root = workspace(tmp_path, monkeypatch)
    (root / ".agents" / "mailboxes.yaml").write_text("workspace: desk\naccounts: []\n", encoding="utf-8")
    done = run(tmp_path, "plan", "--workspace", WS)
    assert done.returncode == 2 and "mailbox manifest" in done.stderr and done.stdout == ""


def test_sweep_lists_each_configured_social_inbox_including_its_first_read(tmp_path, monkeypatch):
    root = workspace(tmp_path, monkeypatch)
    (root / ".agents" / "messenger-sync.yaml").write_text("workspace: desk\ninboxes: [chats, requests]\n", encoding="utf-8")
    previous = datetime.now(TZ).replace(microsecond=0) - timedelta(hours=2)
    for inbox in ("chats", "archived"):
        WATERMARKS.advance(WS, "messenger", previous.isoformat(), [inbox], now=previous,
                           coverage={"inbox": inbox, "coverage": {"through": previous.isoformat()}})
    found = plan(tmp_path)
    sources = rows(found)
    assert datetime.fromisoformat(sources["messenger:chats"]["from"]) == previous and found["retired"] == []
    assert sources["messenger:requests"]["state"] == "never read" and sources["messenger:requests"]["from"] is None
    assert "messenger:archived" not in sources
    assert WATERMARKS.window(WS, "messenger", "archived")["oldest"] == int(previous.timestamp())


def test_sweep_reads_no_retired_surface_and_says_so_where_one_is_still_declared(tmp_path, monkeypatch):
    root = workspace(tmp_path, monkeypatch)
    (root / ".agents" / "linkedin-sync.yaml").write_text("workspace: desk\n", encoding="utf-8")
    previous = datetime.now(TZ).replace(microsecond=0) - timedelta(hours=2)
    with monkeypatch.context() as before:  # a watermark kept from when the surface was still read
        before.setattr(WATERMARKS, "RETIRED", frozenset())
        WATERMARKS.advance(WS, "linkedin", previous.isoformat(), ["focused"], now=previous)
    found = plan(tmp_path)
    assert found["retired"] == ["linkedin"] and not [key for key in rows(found) if key.startswith("linkedin")]
    said = run(tmp_path, "plan", "--workspace", WS).stdout
    assert ".agents/linkedin-sync.yaml is still declared; no ritual reads linkedin any more" in said
    (root / ".agents" / "linkedin-sync.yaml").unlink()
    found = plan(tmp_path)
    assert found["retired"] == [] and not [key for key in rows(found) if key.startswith("linkedin")]


def test_sweep_holds_a_social_inbox_declaration_for_another_workspace(tmp_path, monkeypatch):
    root = workspace(tmp_path, monkeypatch)
    (root / ".agents" / "messenger-sync.yaml").write_text("workspace: other-desk\n", encoding="utf-8")
    done = run(tmp_path, "plan", "--workspace", WS, "--json")
    assert done.returncode == 2 and not done.stdout
    assert "other-desk" in done.stderr and WS in done.stderr


# --- the calendar and reminders of today and tomorrow ---------------------------------------------------------------

DAY, NEXT = "2026-11-24", "2026-11-25"                                       # a Tuesday and a Wednesday
NOW = f"{DAY}T13:00"
PREFS = {"timezone": "America/New_York", "principal_addresses": ["pat@example.com"],
         "calendar_guardian": {"holds": {"title": "Hold"}, "personal_markers": ["#reserved"]}}


def at(day: str, hhmm: str) -> dict:
    return {"dateTime": f"{day}T{hhmm}:00-05:00"}


def meeting(ident: str, title: str, day: str, start: str, end: str, answer="accepted", organizer=False, **more) -> dict:
    return {"id": ident, "summary": title, "start": at(day, start), "end": at(day, end),
            "organizer": {"email": "pat@example.com" if organizer else "sam@example.net"},
            "attendees": [{"email": "pat@example.com", "self": True, "responseStatus": answer},
                          {"email": "sam@example.net", "displayName": "Sam Taylor", "responseStatus": "accepted"}], **more}


SYNC = meeting("m1", "Weekly product sync", DAY, "15:00", "15:30")
REVIEW = meeting("m2", "Vendor pilot review", NEXT, "09:30", "10:00", "needsAction")
MORNING = meeting("m0", "Standup", DAY, "09:00", "09:15")


def read(*events, first=DAY, through=NEXT, reminders=None, calendars=None) -> dict:
    found = {"window": {"from": first, "through": through}, "events": list(events),
             "calendars": calendars or [{"id": "pat@example.com", "read": True}]}
    return {**found, **({"reminders": reminders} if reminders is not None else {})}


def calendar(tmp_path: Path, now_read: dict, *earlier: dict, packs=None, now=NOW):
    prefs, files = tmp_path / "prefs.json", []
    prefs.write_text(json.dumps(PREFS), encoding="utf-8")
    for n, found in enumerate((now_read, *earlier)):
        files.append(tmp_path / f"read-{n}.json")
        files[-1].write_text(json.dumps(found), encoding="utf-8")
    folder = packs or tmp_path / "meeting-preps"
    folder.mkdir(exist_ok=True)
    done = run(tmp_path, "calendar", "--events", str(files[0]), *[w for f in files[1:] for w in ("--since", str(f))],
               "--packs", str(folder), "--config", str(prefs), "--now", now, "--json")
    return done.returncode, (json.loads(done.stdout) if done.stdout.startswith("{") else done.stdout + done.stderr)


def titles(found: dict, group: str) -> list:
    return [e["title"] for e in found[group]]


def test_a_meeting_accepted_since_the_last_read_is_new_and_gets_its_brief(tmp_path):
    day_start = read(MORNING, SYNC, through=DAY)                            # the day-start read today only
    added = meeting("m3", "Budget call with finance", DAY, "16:00", "16:30")
    code, found = calendar(tmp_path, read(MORNING, SYNC, added, REVIEW), day_start)
    assert code == 1, found
    assert titles(found, "new") == ["Budget call with finance"]
    assert [(b["title"], b["pack"]["action"]) for b in found["briefs"]] == [("Budget call with finance", "write")]
    assert found["first_seen"] == [NEXT]                                    # no earlier read covers tomorrow
    assert titles(found, "unclear") == ["Vendor pilot review"]              # invited, not answered: not briefed


def test_a_second_sweep_finds_nothing_new_and_writes_no_brief_twice(tmp_path):
    now_read = read(MORNING, SYNC, REVIEW)
    code, found = calendar(tmp_path, now_read, now_read)
    assert code == 0, found
    assert found["new"] == found["changed"] == found["gone"] == found["briefs"] == []


def test_newly_accepted_and_self_scheduled_meetings_get_briefs_and_an_existing_pack_is_refreshed(tmp_path):
    packs = tmp_path / "meeting-preps"
    packs.mkdir()
    (packs / f"{NEXT}-0930-vendor-pilot-review.md").write_text("# Vendor pilot review\n**When:** 2026-11-25 09:30\n", encoding="utf-8")
    accepted = dict(REVIEW, attendees=[{"email": "pat@example.com", "self": True, "responseStatus": "accepted"},
                                       REVIEW["attendees"][1]])
    mine = meeting("m4", "Hiring debrief", NEXT, "11:00", "11:30", "needsAction", organizer=True)
    code, found = calendar(tmp_path, read(MORNING, SYNC, accepted, mine), read(MORNING, SYNC, REVIEW), packs=packs)
    assert code == 1, found
    assert [c["title"] for c in found["changed"]] == ["Vendor pilot review"] and "now accepted" in found["changed"][0]["what"]
    assert titles(found, "new") == ["Hiring debrief"]
    briefs = {b["title"]: b["pack"] for b in found["briefs"]}
    assert briefs["Vendor pilot review"]["action"] == "refresh" and briefs["Vendor pilot review"]["path"].endswith("0930-vendor-pilot-review.md")
    assert briefs["Hiring debrief"]["action"] == "write"


def test_a_moved_meeting_is_changed_a_removed_one_is_gone_and_overlaps_are_conflicts(tmp_path):
    moved = dict(SYNC, start=at(DAY, "16:00"), end=at(DAY, "16:30"))
    overlap = meeting("m5", "Partner call", DAY, "16:15", "16:45")
    code, found = calendar(tmp_path, read(moved, overlap, REVIEW), read(MORNING, SYNC, REVIEW))
    assert code == 1, found
    assert "moved from 15:00" in next(c["what"] for c in found["changed"] if c["title"] == "Weekly product sync")
    assert titles(found, "gone") == []                                      # the standup is over, not gone
    code, found = calendar(tmp_path, read(MORNING, REVIEW), read(MORNING, SYNC, REVIEW))
    assert titles(found, "gone") == ["Weekly product sync"]
    code, found = calendar(tmp_path, read(MORNING, moved, overlap, REVIEW), read(MORNING, moved, overlap, REVIEW))
    assert [sorted(c["titles"]) for c in found["conflicts"]] == [["Partner call", "Weekly product sync"]] and code == 1


def test_reminders_due_and_reminders_done_since_the_last_read(tmp_path):
    reminders = [{"id": "r1", "title": "Renew the parking permit", "due": DAY, "completed": False},
                 {"id": "r2", "title": "Call the bank", "due": DAY, "completed": True},
                 {"id": "r3", "title": "Book the dentist", "due": "2026-12-10", "completed": False}]
    earlier = [dict(r, completed=False) for r in reminders]
    code, found = calendar(tmp_path, read(MORNING, reminders=reminders), read(MORNING, reminders=earlier))
    assert [r["title"] for r in found["reminders"]["due"]] == ["Renew the parking permit"]
    assert [r["title"] for r in found["reminders"]["done"]] == ["Call the bank"]
    code, found = calendar(tmp_path, read(MORNING), read(MORNING))
    assert found["reminders"] is None                                       # not in the read: said, never read as none


def test_a_calendar_not_read_is_a_gap_and_a_read_short_of_tomorrow_is_refused(tmp_path):
    gap = [{"id": "pat@example.com", "read": True}, {"id": "pat@example.org", "read": False, "error": "sign-in expired"}]
    code, found = calendar(tmp_path, read(MORNING, calendars=gap))
    assert code == 2 and found["calendars"]["not_read"] == [{"id": "pat@example.org", "why": "sign-in expired"}]
    code, said = calendar(tmp_path, read(MORNING, through=DAY))
    assert code == 2 and "tomorrow" in said


def test_the_text_report_leads_with_what_needs_doing(tmp_path):
    prefs = tmp_path / "prefs.json"
    prefs.write_text(json.dumps(PREFS), encoding="utf-8")
    now_read, earlier = tmp_path / "now.json", tmp_path / "earlier.json"
    now_read.write_text(json.dumps(read(MORNING, SYNC, meeting("m3", "Budget call with finance", DAY, "16:00", "16:30"))), encoding="utf-8")
    earlier.write_text(json.dumps(read(MORNING, SYNC)), encoding="utf-8")
    (tmp_path / "packs").mkdir()
    done = run(tmp_path, "calendar", "--events", str(now_read), "--since", str(earlier), "--packs", str(tmp_path / "packs"),
               "--config", str(prefs), "--now", NOW)
    lines = done.stdout.splitlines()
    assert done.returncode == 1 and lines[0].startswith("calendar: Tue 2026-11-24 and Wed 2026-11-25")
    assert any(line.startswith("NEW") and "Budget call with finance" in line for line in lines)
    assert any(line.startswith("BRIEF") and "write" in line for line in lines)


# --- recordings: a transcription started only where one is truly missing --------------------------------------------

def recordings(tmp_path: Path, items, *, since=None, holds=None, custody=None, complete=True):
    listing = tmp_path / "listing.json"
    listing.write_text(json.dumps({"provider": "a recorder", "complete": complete, "recordings": items}), encoding="utf-8")
    extra = []
    for flag, value in (("--since", since), ("--holds", holds), ("--custody", custody)):
        if value is not None:
            path = tmp_path / f"{flag[2:]}.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            extra += [flag, str(path)]
    done = run(tmp_path, "recordings", "--listing", str(listing), "--workspace", WS, "--json", *extra)
    return done.returncode, (json.loads(done.stdout) if done.stdout.startswith("{") else done.stdout + done.stderr)


ITEMS = [{"id": "r-ready", "start": "2026-11-24T09:00:00-05:00", "transcript": "ready"},
         {"id": "r-running", "start": "2026-11-24T10:00:00-05:00", "transcript": "processing"},
         {"id": "r-missing", "start": "2026-11-24T11:00:00-05:00", "transcript": "none"},
         {"id": "r-held", "start": "2026-11-24T11:30:00-05:00", "transcript": "none"},
         {"id": "r-theirs", "start": "2026-11-24T12:00:00-05:00", "transcript": "none"}]


def actions(found: dict) -> dict:
    return {r["id"]: r["action"] for r in found["recordings"]}


def test_a_transcription_is_started_only_where_one_is_truly_missing(tmp_path):
    code, found = recordings(tmp_path, ITEMS, holds={"r-held": "the principal holds it"}, custody={"r-theirs": "lab"})
    assert code == 1, found
    assert actions(found) == {"r-ready": "ready", "r-running": "keep", "r-missing": "start", "r-held": "held", "r-theirs": "other"}
    assert next(r for r in found["recordings"] if r["id"] == "r-missing")["owner"] is None  # unassigned: decided from what is said


def test_the_next_sweep_keeps_the_job_it_started_and_says_what_went_wrong(tmp_path):
    _, first = recordings(tmp_path, ITEMS[:3])
    later = [dict(ITEMS[1], transcript="ready"), dict(ITEMS[2], transcript="processing")]
    code, found = recordings(tmp_path, later, since=first)
    assert actions(found) == {"r-running": "ready", "r-missing": "keep"} and code == 1  # the job it started is kept
    code, found = recordings(tmp_path, [dict(ITEMS[1], transcript="ready")], since=first)
    assert actions(found)["r-missing"] == "gap"                          # pending at the last sweep, gone from this listing
    failed = [dict(ITEMS[2], transcript="failed", detail="the audio could not be read")]
    code, found = recordings(tmp_path, failed, since=first)
    gap = next(r for r in found["recordings"] if r["id"] == "r-missing")
    assert gap["action"] == "gap" and "started" in gap["why"] and code == 1   # never started again in a loop


def test_a_failed_transcription_not_started_by_a_sweep_is_started_once(tmp_path):
    code, found = recordings(tmp_path, [dict(ITEMS[2], transcript="failed")])
    assert actions(found) == {"r-missing": "start"}


def test_a_listing_that_is_not_complete_is_a_gap_never_a_quiet_window(tmp_path):
    code, found = recordings(tmp_path, ITEMS[:1], complete=False)
    assert code == 2 and found["complete"] is False


def test_a_state_it_cannot_read_is_a_gap(tmp_path):
    code, found = recordings(tmp_path, [dict(ITEMS[0], transcript="maybe")])
    assert code == 1 and actions(found) == {"r-ready": "gap"}


# --- each sweep its own record --------------------------------------------------------------------------------------

def test_each_sweep_is_recorded_and_the_day_holds_as_many_as_were_run(tmp_path, monkeypatch, capsys):
    sys.path.insert(0, str(SCRIPTS))
    import ritual_state
    state = tmp_path / "state"
    state.mkdir()
    (state / "config.json").write_text(json.dumps({"workspaces": {WS: {"plans_dirs": []}}}), encoding="utf-8")
    monkeypatch.setenv("RITUAL_STATE_DIR", str(state))
    monkeypatch.setattr(ritual_state, "today", lambda: date.fromisoformat(DAY), raising=False)
    for _ in range(2):
        assert ritual_state.main(["record", "--direction", "day-sweep", "--workspace", WS, "--date", DAY, "--mode", "day-sweep",
                                  "--count", "email.pat@example.com=4", "--count", "cleanup.archived=12"]) == 0
    records = [json.loads(line) for line in (state / "history.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["direction"] for r in records] == ["day-sweep", "day-sweep"]
    assert records[0]["counts"] == {"email.pat@example.com": 4, "cleanup.archived": 12}
    capsys.readouterr()
    assert ritual_state.main(["query", "summary", "--workspace", WS, "--json", "--today", DAY]) == 0
    summary = json.loads(capsys.readouterr().out)["workspaces"][WS]
    assert summary["last_day_sweep"]["date"] == DAY and summary["last_day_end"] is None  # a sweep closes no workday
