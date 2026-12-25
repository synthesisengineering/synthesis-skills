#!/usr/bin/env python3
"""Record and query daily-ritual state: one append-only log, every view per workspace.

There is no mutable state file. On 2026-09-02 one seat's close overwrote
another's single `last_day_end` slot; a lock would not have helped, because the
second writer still replaces the slot. So records are appended and every view
is derived. Each record carries two clocks: `date`, the logical workday opened,
synced or closed (required, never inferred, never a day ahead: a close written at 01:30
belongs to the day before), and `ts`, when it was written. On 2026-09-14 an unscoped weekly
review query let one workspace's Friday review silence every other workspace,
so every view answers for one workspace, and an empty `--workspace ""` (an
unset shell variable) is refused rather than read as "all workspaces".

    ritual_state.py record --direction day-end --workspace W --date YYYY-MM-DD \\
        [--mode quick] [--outcome clean] [--session ID] [--pointer FILE] [--count sent=3] [--travel FILE]
    ritual_state.py query summary|last|open|streak|weekly-review [--workspace W] [--json]

`record` first reads the plan folders the workspace declares in the ritual config (`plans_dirs`,
`artifacts_dirs`) with the deadline sweep. It refuses while a critical deadline is past due and open,
and refuses a clean outcome over plans it could not read whole (2026-11-06: an enrollment window
closed unanswered and the day was recorded clean). A workspace that declares neither key is refused.
A workspace that turns the travel check on (`"travel_check": true`, or `{"days": N}`) must also pass
`--travel`, the output of `travel_check.py --json` for that day and the days ahead. Missing or wrong-day
results prevent registration. If travel is unresolved, a day-start, day-sweep or day-end can record only
partial, with every issue and a next action in the dated plan. An event
whose travel was over when the check ran is registered as planned: a clean outcome over its facts not
established is refused, and a result that claims what happened or calls a trip still ahead elapsed is
refused (A60, 2026-12-02: an elapsed day could pass only by writing past events again).
It also reads the day's plan in each declared plan folder: an open item that offers options with no
recommendation, or with no word on what it costs where it would commit the principal's time, and the
ritual is not recorded (the invitation to that evening had been put as a bare accept or decline).
A workspace that turns the conflict check on (`"conflict_check": {"store": "<its readiness folder>"}`) has every
ritual but the weekly review read the calendar conflicts the Chief of Staff's `conflicts.py` keeps: none is recorded
while the last scan predates the inventory's latest read, or an unsettled conflict is missing from the day's plan,
lacks its recommended disposition or is past its start with its day read only before it (a past day's close, judged by
its end, records only partial over these two), and none clean while one was missed with a side left without its
disposition (A62, 2026-12-02: a Monday plan's overlap was missed on Wednesday).
For a workspace that turns prompt reconciliation on (`"prompt_reconcile": {"records": ["<folder>"]}`,
with `"from": "YYYY-MM-DD"` for the first day it applies) a day-end record runs
`synthesis sessions prompts` itself over that day and those folders: a clean outcome is refused while
a prompt the principal typed that day is cited by no record, a partial one says how many are open, and
nothing is recorded when the listing cannot be made (2026-11-11: what he asked reached a record only
if an agent remembered). Only a missing key or `false` turns it off: any other value that is not that
setting is refused, and so is a first day that is not a day.

The log is `<synthesis home>/rituals/history.jsonl` (`RITUAL_STATE_DIR` or
`--state-dir` points elsewhere, to exercise a copy, whose views still read every
host's synced records). A record commits nothing; the hourly `synthesis sessions
sync` carries this Mac's records of a workspace to its sessions repo, and every
view reads every host's records there (5.20.0).
Derivations live in the plugin's `synthesis/rituals.py`, which the SessionStart
line and the nudge share.
"""

from __future__ import annotations

import argparse
import bisect
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

_PLUGIN = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
for _root in (_PLUGIN, Path(os.environ.get("SYNTHESIS_HOME") or Path.home() / ".synthesis" / "v5") / "current"):
    if (_root / "synthesis" / "rituals.py").is_file():
        sys.path.insert(0, str(_root))
        break
try:
    from synthesis import paths, rituals  # noqa: E402
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decay_sweep  # noqa: E402

COS = Path(__file__).resolve().parents[2] / "synthesis-chief-of-staff" / "scripts" / "conflicts.py"  # the conflict ledger
MAX_RECORD_BYTES = 2048  # structured data only; the narrative belongs in the session log
# `midday` is a mid-day sync, every run its own record (a later run's artifact is `midday-N`; its record is `midday`).
# A sync sounds the critical alert, runs the travel check and puts what it finds in the day's plan (mid-day-and-modes.md),
# so its record is held to the deadlines, travel, choices and commitments, as a day-start's is. The prompts wait for the
# close, which reconciles the whole day: at noon the morning's may still be work under way (2026-11-18). No view counts
# a sync as opening or closing a workday. A Day Sweep (`day-sweep`, references/day-sweep.md) is recorded as a sync is, each
# sweep its own record, as many in a day as the principal asks for.
DIRECTIONS = ("day-start", "midday", "day-sweep", "day-end", "weekly-review")
OUTCOMES = ("clean", "complete", "completed", "success", "partial", "failed", "skipped", "blocked", "degraded")
VIEWS = ("summary", "last", "open", "streak", "weekly-review")
CLEAN = ("clean", "complete", "completed", "success")  # outcomes that claim nothing was left uncovered


def today() -> date:
    return date.today()


def now() -> datetime:
    return datetime.now().astimezone()


def refuse(message: str) -> None:
    raise SystemExit(f"ritual_state: {message}")


def check_workspace(value: str | None, form: str) -> None:
    if value is not None and not value.strip():
        refuse(f"--workspace {value!r} is empty, the shape an unset shell variable produces; it is "
               f"neither a workspace nor an omission, so it is refused. Accepted form: {form}")


def append(record: dict) -> None:
    """Append one bounded line under an exclusive lock; refuse an unsafe or interrupted log."""
    line = (json.dumps(record, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")
    if len(line) > MAX_RECORD_BYTES:
        refuse(f"record is {len(line)} bytes, over {MAX_RECORD_BYTES}; put prose in the session log "
               "and point to it with --pointer")
    path = rituals.state_dir() / "history.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o644)
    except OSError as exc:  # a link there is not followed
        refuse(f"the ritual is not recorded: {exc}")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":
            refuse(f"{path} ends in an interrupted line; it is left as found for you to reconcile")
        written = os.write(fd, line)
        os.fsync(fd)
        if written != len(line) or os.pread(fd, len(line), size) != line:
            refuse(f"the append to {path} did not read back whole; inspect the tail before retrying")
    finally:
        os.close(fd)


def carried_by(workspace: str) -> str:
    """Where this record goes beyond this Mac (plan item 13.5, part 5; 5.20.0). A record commits nothing: the hourly
    `synthesis sessions sync` keeps this Mac's records of a workspace in its sessions repo, which another Mac reads."""
    try:
        repo = (paths.config().get("sessions_repos") or {}).get(workspace)
    except (OSError, ValueError, AttributeError):
        repo = None
    if not isinstance(repo, str):
        return f"ritual history: kept on this Mac only ({workspace} has no sessions repo in the synthesis config)"
    return f"ritual history: `synthesis sessions sync` carries it to {os.path.expanduser(repo)}, where another Mac reads it"


def critical_deadlines(workspace: str, outcome: str, sweep=None) -> str:
    """The line `record` prints about critical deadlines, or a refusal: one past due, plans unread, none declared."""
    try:
        roots = decay_sweep.declared(rituals.config(), workspace)
    except ValueError as exc:
        refuse(f"{exc}; refusing to guess")
    if roots is None:
        refuse(f"{workspace} declares no plan folders, so its critical deadlines cannot be checked and this ritual is "
               f"not recorded. In {rituals.state_dir() / 'config.json'}, under workspaces.{workspace}, add "
               '"plans_dirs": ["<folder of dated plans>"] (and "artifacts_dirs" for ritual-worker artifacts), '
               'or "plans_dirs": [] for a workspace that keeps no dated plans')
    if not roots:
        return f"critical deadlines: {workspace} declares that it keeps no dated plans, so none are tracked"
    report = sweep(today()) if sweep else decay_sweep.collect(roots, today(), workspace)
    late = [row for row in report["critical"]["open"] if row["past_due"]]
    if late:
        refuse(f"{len(late)} critical deadline(s) past due and open, so this ritual is not recorded:\n"
               + "\n".join(f"  {r['due_date']} {r['title']} [{r['class']}] ({r['path']}:{r['line']})" for r in late)
               + "\nAsk the principal now. Each closes only with a closing mark and an **Evidence:** line at the item (a "
               "confirmation, or the principal's own words quoted with the time), or carries a new date with its reason. "
               "Never decide for the principal that nothing is needed, and never mark it Lapsed.")
    if report["gaps"] and outcome in CLEAN:
        unread = {}  # each source once, with the first reason given for it
        for entry in report["gaps"]:
            unread.setdefault(str(entry["path"]) or "(no folder declared)", entry["reason"])
        refuse(f"{len(unread)} plan source(s) were not taken in full by the sweep, so critical deadlines are not fully "
               f"covered and outcome {outcome!r} would claim they are:\n"
               + "\n".join(f"  {path}: {why}" for path, why in list(unread.items())[:5])
               + f"\n  and {len(unread) - 5} more" * (len(unread) > 5)
               + "\nRecord --outcome partial and name the gaps (decay_sweep.py lists each as NOT COVERED)")
    rows = report["critical"]["open"]
    return f"critical deadlines: {len(rows)} open, {sum(r['lead'] for r in rows)} within {decay_sweep.LEAD_DAYS} days"


def _when(moment) -> datetime:
    """A whole date and time, as the travel check writes one; anything else is no result of that check."""
    return datetime.fromisoformat(str(moment).replace("Z", "+00:00"))


def _day(moment) -> str:
    return _when(moment).date().isoformat()


_is_day = rituals.is_day  # one day written YYYY-MM-DD, read where the prompt check's first day is read
CLOCK = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01]\d|2[0-3]):[0-5]\d")  # a day and a time: a way may run overnight


def _way(a) -> bool:
    """Whether a way an outside host arranges reads as `travel_check.py --arranged` writes one: there or back, the host,
    the ride, the principal's confirmation, its real day and times in order, an arrival exception only with its reason,
    and a night away only as words (2026-12-01)."""
    buffer, night = (a.get("buffer"), a.get("overnight")) if isinstance(a, dict) else (0, 0)
    return (isinstance(a, dict) and a.get("way") in ("there", "back") and all(isinstance(a.get(k), str) and a[k].strip()
                                                                            for k in ("host", "ride", "confirmed"))
            and all(isinstance(a.get(k), str) and CLOCK.fullmatch(a[k]) for k in ("leave", "arrive")) and a["leave"] <= a["arrive"]
            and (buffer is None or isinstance(buffer, dict) and type(buffer.get("minutes")) is int and buffer["minutes"] >= 0
                 and isinstance(buffer.get("reason"), str) and bool(buffer["reason"].strip()))
            and (night is None or isinstance(night, str) and bool(night.strip())))


def _past(e) -> bool:
    """Whether an event the result registers as elapsed reads as `travel_check.py` writes one (A60, 2026-12-02): nothing
    left to act on, the moment its travel was over, each planned fact with its evidence, and each fact not established in
    words. That it claims no actual arrival or attendance, and that its travel is over, are asked apart, by name."""
    x = e.get("elapsed")
    return x is None or (isinstance(x, dict) and not e["lacks"] and _when(x["through"]).tzinfo is not None
                         and isinstance(x.get("planned"), list) and isinstance(x.get("not_established"), list)
                         and all(isinstance(p, dict) and all(isinstance(p.get(k), str) and p[k].strip() for k in ("fact", "evidence"))
                                 for p in x["planned"]) and all(isinstance(g, str) and g.strip() for g in x["not_established"]))


def travel_follow_up(workspace, day, direction, pointer, issues):
    """Return the dated plan that carries every open travel issue and its next action."""
    plans, _ = _plans(workspace, day, direction, pointer)
    for plan in plans:
        try:
            lines = _shown(plan.read_text(encoding="utf-8")).splitlines()
        except (OSError, UnicodeError) as exc:
            refuse(f"cannot read travel follow-up in {plan}: {exc}")
        section, listed, action = False, set(), False
        for line in lines + ["#"]:
            if re.match(r"^#{1,2}(?:\s|$)", line):
                if section and listed.issuperset(issues) and action:
                    return str(plan.resolve())
                section = line.rstrip().casefold() == "## travel follow-up"
                listed, action = set(), False
            elif section:
                if line.startswith("- "):
                    listed.add(line[2:].strip())
                elif line.startswith("Next action:"):
                    step = line.partition(":")[2].strip()
                    action |= bool(step and not NOTHING.fullmatch(step) and not OPEN.fullmatch(step))
    refuse("in-person events lack their travel, so this ritual is not recorded. To record partial, "
           "add these lines under '## Travel follow-up' in its dated plan:\n"
           + "\n".join("- " + issue for issue in issues)
           + "\nAdd 'Next action:' with the specific step that will resolve them. Retry when the plan is ready.")


def travel(workspace: str, day: str, given, outcome: str = "clean", direction=None, pointer=None) -> tuple:
    """The line `record` prints about travel and the facts the record keeps (the result it rests on, its days, the
    in-person count, each way a host arranges, by its real times and with no name, and how many events it registers as
    elapsed with how many facts not established), or a refusal: no result, one for other days, an event without its
    travel, an elapsed event that claims what happened or whose travel is not over, and a clean outcome over facts not
    established. A result the record is handed is judged whether or not the workspace turns the check on, so the
    registrar never records over what the checker refused (2026-12-01)."""
    wanted = rituals.settings(rituals.config(), workspace).get("travel_check")
    if not wanted and not given:
        return "", None
    days = int(wanted.get("days", 7)) if isinstance(wanted, dict) else 7
    last = (date.fromisoformat(day) + timedelta(days=days - 1)).isoformat()
    again = "travel_check.py --json (in synthesis-chief-of-staff)"
    if not given:
        refuse(f"{workspace} checks travel, and this record names no result. Read the calendar for the next {days} days, run "
               f"{again} over it, save what it prints and pass --travel <that file>")
    try:
        found = json.loads(Path(given).read_text(encoding="utf-8"))
        first, through = (date.fromisoformat(found["window"][key]).isoformat() for key in ("from", "through"))
        events = found["events"]
        bare = [e for e in events if e["lacks"]]
        sound = (isinstance(events, list) and all(isinstance(e["lacks"], list) and
                 all(isinstance(issue, str) and issue.strip() for issue in e["lacks"]) for e in events) and
                 (found["in_person"], found["flagged"], found["verdict"]) == (len(events), len(bare), "REFUSE" if bare else "OK")
                 and all(first <= _day(e["end"]) and _day(e["start"]) <= through and _when(e["start"]) <= _when(e["end"])
                         for e in events)  # each event within its days, and ending after it starts
                 and all(isinstance(e.get("arranged") or [], list) and all(map(_way, e.get("arranged") or [])) for e in events)
                 and all(map(_past, events)))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        refuse(f"the travel result {given} cannot be read ({exc!r}); run {again} again")
    if not sound:  # a result edited by hand, or cut short
        refuse(f"the travel result {given} does not agree with itself (its counts, its verdict and its events differ), "
               f"so it is not what {again} printed; run it again")
    last = last if wanted else through  # a workspace that asks for no days is held to the result's own
    if first != day or through < last:
        refuse(f"the travel result covers {first} through {through}, and this record needs {day} "
               f"through {last}. Run {again} for those days")
    issues = [f"{str(e['start'])[:16]} {e.get('summary')}: {gap}" for e in bare for gap in e["lacks"]]
    follow_up = None
    if bare and outcome == "partial" and direction in ("day-start", "day-sweep", "day-end"):
        follow_up = travel_follow_up(workspace, day, direction, pointer, issues)
    elif bare:
        refuse(f"{len(bare)} in-person event(s) through {last} lack their travel, so this ritual is not recorded:\n"
               + "\n".join(f"  {str(e.get('start'))[:16]} {e.get('summary')}: " + "; ".join(map(str, e["lacks"])) for e in bare)
               + "\nWork each trip out from a live source and add its blocks, or put the event to the principal. Never "
               "write a time that no block gives.")
    past = [e for e in events if e.get("elapsed")]  # registered as planned: a calendar read holds no arrival and no attendance
    for e in past:
        what = f"{str(e.get('start'))[:16]} {e.get('summary')}"
        if e["elapsed"].get("actual") is not None:
            refuse(f"the travel result claims the actual arrival or attendance at {what} ({e['elapsed']['actual']!r}); a calendar "
                   f"read holds the plan, never what happened, so no result of {again} claims it. Run it again")
        if _when(e["elapsed"]["through"]) > now():
            refuse(f"the travel result registers {what} as elapsed, and its travel runs to {e['elapsed']['through'][:16]}, after "
                   f"now: a past day's registration never stands for a trip still ahead. Run {again} again")
    gaps = [(e, gap) for e in past for gap in e["elapsed"]["not_established"]]
    if gaps and outcome in CLEAN:
        refuse(f"{len(gaps)} fact(s) of elapsed in-person events are not established, so outcome {outcome!r} would claim they are:\n"
               + "\n".join(f"  {str(e.get('start'))[:16]} {e.get('summary')}: {gap}" for e, gap in gaps[:10])
               + f"\n  and {len(gaps) - 10} more" * (len(gaps) > 10)
               + "\nRecord --outcome partial, which registers them as not established. Never write past events again to pass.")
    ways = [(e, a) for e in events for a in e.get("arranged") or []]
    said = "".join(f"; {a['way']} on {a['leave'][:10]}, {a['leave'][11:]} to {a['arrive'][11:]}"
                   + f" on {a['arrive'][:10]}" * (a["arrive"][:10] != a["leave"][:10]) + ", after a night the host arranged" * bool(
                       a.get("overnight")) + (f", {a['buffer']['minutes']} minutes before the start by the principal's exception"
                                              if a["buffer"] else "") for e, a in ways)
    facts = {"result": str(Path(given).resolve()), "through": through, "in_person": len(events), **({"arranged": [
        {"start": e["start"], "way": a["way"], "leave": a["leave"], "arrive": a["arrive"],
         **({"buffer": a["buffer"]["minutes"]} if a["buffer"] else {}), **({"overnight": True} if a.get("overnight") else {})}
        for e, a in ways][:6]} if ways else {}), **({"elapsed": len(past), "not_established": len(gaps)} if past else {})}
    status = f"each{' ahead' * bool(gaps)} with its travel"
    if follow_up:
        facts.update(unresolved=len(issues), follow_up_plan=follow_up)
        status = f"{len(issues)} open travel issue{'s' * (len(issues) != 1)} in {follow_up}"
        if direction == "day-sweep":
            status += "\nTravel needs attention\n" + "\n".join(f"  {issue}" for issue in issues)
    return (f"\ntravel: {len(events)} in-person event{'s' * (len(events) != 1)} through {last}, {status}" + (
        f"; {len(ways)} way{'s' * (len(ways) != 1)} arranged by {'its host' if len(ways) == 1 else 'their hosts'} and confirmed "
        "by the principal" + said if ways else "") + (
        f"; {len(past)} elapsed, registered as planned (no actual arrival or attendance established)"
        + f", {len(gaps)} fact{'s' * (len(gaps) != 1)} not established" * bool(gaps) if past else "")), facts


def prompts(workspace: str, day: str, direction: str, outcome: str) -> str:
    """The line a day-end prints about what the principal typed that day, or a refusal: the listing cannot be made,
    it answers for another workspace, day or set of folders or at odds with itself, or the close is clean while a
    prompt is cited by no record (2026-11-11: what he asked reached a record only if an agent remembered). The
    record lists the prompts itself: a result made earlier, or against other folders, says nothing about now
    (2026-11-12, a review)."""
    wanted = rituals.settings(rituals.config(), workspace).get("prompt_reconcile", False)
    if wanted is False or direction != "day-end":  # off by a missing key or `false` alone: null and 0 closed a day unchecked
        return ""
    where, fault = f'{rituals.state_dir() / "config.json"}, under workspaces.{workspace}', ""
    try:  # read where the doctor's line reads it, so neither calls on what the other refuses
        roots, _ = rituals.prompt_check({"prompt_reconcile": wanted})
    except ValueError as exc:
        fault = exc.args[1]
    if fault == "folders":
        refuse(f"{workspace} sets prompt_reconcile to {json.dumps(wanted)[:80]}, which names no folder of records: the check can "
               f'neither run nor count as off, so this ritual is not recorded. In {where}, write "prompt_reconcile": '
               '{"records": ["<folder of project records>"]}; only false, or no key at all, turns the check off')
    loose = [r for r in wanted["records"] if not os.path.isabs(os.path.expanduser(r))]
    if fault == "loose":  # read from wherever the day-end runs: another folder of that name, or none
        refuse(f"{workspace} names its folder of records {json.dumps(loose[0])} from no fixed place, so it would be read from wherever the "
               f"day-end runs, and this ritual is not recorded. In {where}, write each folder from the root (`/`) or from the home folder (`~`)")
    since = wanted.get("from", "")
    if fault == "from":  # compared as text, `tomorrow` or a number put every day before it
        refuse(f'{workspace} starts prompt_reconcile "from" {json.dumps(since)[:80]}, which is not a day written YYYY-MM-DD, so no '
               f'day can be told to come before it and this ritual is not recorded. In {where}, write "from": "YYYY-MM-DD", '
               "or leave it out")
    if day < since:  # a session exported before the workspace turned this on keeps the kinds its records were given
        return f"\nprompts: checked from {since}"
    tool, again = shutil.which("synthesis"), f"synthesis sessions prompts --workspace {workspace} --date {day} " + " ".join(
        f"--records {r}" for r in roots)
    if not tool:
        refuse(f"{workspace} checks that what the principal asked reached a record, and the `synthesis` command is not on "
               f"the PATH to list it. Nothing is recorded until `{again}` can run")
    done = subprocess.run([tool, "sessions", "prompts", "--workspace", workspace, "--date", day,
                           *[word for r in roots for word in ("--records", r)], "--json"], capture_output=True, text=True)
    if done.returncode not in (0, 1):
        refuse(f"what the principal typed on {day} could not be listed, so nothing is recorded: "
               f"{(done.stderr or done.stdout).strip()[:400]}\nRun `{again}` to see it")
    try:
        found = json.loads(done.stdout)
        total, left = found["prompts"], found["open"]
        sound = (type(total) is int and isinstance(left, list) and all(isinstance(c, str) and c for c in left)
                 and len(set(left)) == len(left) <= total and done.returncode == (1 if left else 0))
        answered = (found["workspace"], found["date"], found["records"])
    except (ValueError, KeyError, TypeError) as exc:
        refuse(f"the listing of {day}'s prompts cannot be read ({exc!r}); run `{again} --json` to see it")
    if not sound:  # 2026-11-12: an exit of 1 with `prompts: 1, open: []` was taken as a clean day
        refuse(f"the listing of {day}'s prompts does not agree with itself: it exits 1 exactly while it lists a prompt open, "
               f"lists no more than were typed and each once, and this answer exited {done.returncode} (or a field has another "
               f"shape), so nothing is recorded; run `{again} --json` to see it")
    read = [os.path.realpath(os.path.expanduser(r)) for r in roots]  # each as the listing's walk reads it and its answer names it: links followed
    if answered != (workspace, day, read):
        refuse(f"the listing answered for {answered[0]} on {answered[1]} against {answered[2]}, and this record is for {workspace} on "
               f"{day} against {read}. Run `{again}`")
    if left and outcome in CLEAN:
        refuse(f"{len(left)} of {total} prompts typed on {day} {'is' if len(left) == 1 else 'are'} cited by no record under "
               f"{', '.join(read)}, so outcome {outcome!r} would claim nothing was lost:\n" + "\n".join(f"  {c}" for c in left[:40])
               + ("\n  ..." if len(left) > 40 else "")
               + "\nOpen each as it is named here: `synthesis sessions show <session> --seq <n>`. Where its substance is in a record, "
               "cite it there as `<harness> <session> #<n>` (`#<first>-<last>` for a stretch one entry covers); where it is not, "
               "write the record first. A citation says its record accounts for the prompt, and the names above are none. Or "
               "record --outcome partial, which says the day left some open.")
    if not total:
        return f"\nprompts: none typed on {day}"
    return (f"\nprompts: all {total} typed on {day} are cited by a record under {', '.join(read)}" if not left else
            f"\nprompts: {len(left)} of {total} typed on {day} {'is' if len(left) == 1 else 'are'} cited by no record under {', '.join(read)}")


# A line of an item: plain, bold or italic, quoted, a list entry or a task-list box, a heading or a row of a table,
# in any order and however deep (`- > **Option A:**` is a quote inside a list entry).
ITEM = r"(?im)^ *(?:> *|\| *|#{1,6} +|(?:[-*+]|\d+[.)]) +(?:\[[ xX]\] +)?)*[*_]*"
LED = r"(?:[^\w\s*_>|#+.\[\]()\"'`~:-]{1,3}\s*[*_]*)?"  # a pin, a pointing hand or a tick before the word
# An option's label ends at the mark that closes its emphasis, or at a colon, a dash, a bracket, a full stop or the
# end of the line: `Option A was fine last time` is a sentence.
OPTION = re.compile(ITEM + r"Option [A-Z0-9]+(?![A-Za-z0-9])((?:[*_]+|\s*(?:$|[:\-–—().|])).*)$")
SAID = re.compile(ITEM + LED + r"(?:(?:My|Our|The) +)?(Recommend(?:ation|ed)s?|Consequences?|Commits)[*_]*\s*(?::|[-–—](?=[*_\s]))[*_\s]*(.*)$")
CLOSED = re.compile(ITEM + LED + r"(?:Decided|Decision|Resolved|Released|Lapsed|Withdrawn)[*_]*\s*:[*_\s]*(.*)$")
# A line that says nothing yet, as a decision or as a recommendation: a word that puts it off, however the line goes
# on, or one of three that are also the first word of a sentence that says something, when little follows.
OPEN = re.compile(r"(?i)\W*(?:pending|undecided|unknown|unsure|awaiting|not yet|to be |\?|(?:open|waiting|needed)\b(?:\W+\w+){0,3}\W*$)")
# What Markdown does not show as the plan's own text: a fenced block (quoted or not, closed or not), which is an
# example, and an HTML comment. Whichever opens first runs to its own end: a fence closes at a line of its own
# mark alone, at least as long as the one that opened it, so four backticks hold a sample fenced with three.
FENCE = re.compile(r"(?ms)^\s*(?:>\s*|(?:[-*+]|\d+[.)])\s+)*(?P<fence>(?P<mark>[`~])(?P=mark){2,}).*?(?:^\s*(?:>\s*)*(?P=fence)(?P=mark)*[ \t]*$|\Z)"
                   r"|<!--.*?(?:-->|\Z)")
QUOTE = re.compile(r"^( *)(?:> ?)+")  # what marks a line as quoted: the line is read as the one it quotes, as far in as the quote stands
NOTHING = re.compile(r"(?i)[*_\s]*(?:tbd|tbc|none|n/?a|no recommendation|your call|up to you|either)?[\s.*_]*")
COMMITS = re.compile(r"(?i)\b(?:accept|decline|rsvp|attend|go|join|host|schedule|meet|say (?:yes|no))\b")


TITLED = re.compile(r"(?i)(?<![A-Za-z0-9])(Recommendation|Consequences|Commits)[*_]*\s*:[*_\s]*(.*)$")  # the same word and colon on a title line
MARK = re.compile(r"^ *(?:> *|#{1,6} +|(?:[-*+]|\d+[.)]) +)*")  # what stands before a title that is a list entry or a heading; a task-list box stays, since a ticked one closes it
HEAD = re.compile(r"(?i) *(?:#{4,6} +(?!(?:the +)?(?:options?|choices?)\W*$)\S|(?:\*\*|__)[^*_\n].*(?:\*\*|__)\s*$)")  # a deeper heading or a line all in bold: a title
ENTRY = re.compile(r" *(?:>\s*)*(?:[-*+] |\d+[.)] )")  # a list entry, up to where its own text starts
LABEL = re.compile(r"(?i)Option ([A-Z0-9]+)(?![A-Za-z0-9])")


def _shown(text: str) -> str:
    """A plan without its examples: a fenced block, and a block Markdown shows as code, which is one indented four
    or more past the text of the list entry it stands in, after an empty line (the seventh review: options indented
    by four under a numbered entry are that entry's own lines, and were read as an example)."""
    lines, columns, blank, example = [], [], True, False
    for line in FENCE.sub("", text).expandtabs(4).splitlines():
        body = QUOTE.sub(r"\1", line)
        indent, entry = len(body) - len(body.lstrip(" ")), ENTRY.match(body)
        if body.strip():
            while columns and indent < columns[-1] and (blank or entry or body.lstrip().startswith("#")):
                columns.pop()  # the line stands left of that entry's text: the entry is over
            example = indent - (columns[-1] if columns else 0) >= 4 and (blank or example)
            columns += [len(entry[0])] if entry and not example else []
        lines.append("" if example else line)
        blank = not body.strip()
    return "\n".join(lines)


def _plan_lines(text: str) -> list:
    """For each line `_shown` reads, the line of the plan it stands on: a fenced block is taken out whole, so a line
    after one stands further down the plan than its place in what is read (the second review: a choice was placed
    by searching the plan for its first line, which found an earlier line that read the same)."""
    starts = [0]  # where each of the plan's lines starts
    for line in text.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    kept, plan_at, at = [], [], 0  # where each piece a fence leaves starts, in what is left and in the plan
    for found in [*FENCE.finditer(text), None]:
        kept.append(kept[-1] + plan_at[-1][1] if kept else 0)
        plan_at.append((at, (found.start() if found else len(text)) - at))
        at = found.end() if found else at
    numbers, offset = [], 0
    for line in FENCE.sub("", text).splitlines(keepends=True):
        piece = bisect.bisect_right(kept, offset) - 1  # the last piece that starts here or before: the one this line is in
        numbers.append(bisect.bisect_right(starts, plan_at[piece][0] + offset - kept[piece]))
        offset += len(line)
    return numbers


def _located(text: str):
    """Each choice a plan puts, as (the line of the plan it opens on, its own lines, the title first). A choice is a
    run of options with the lines around it: under a heading of its own, or one entry of a list under a shared
    heading. The list's next entry, or options whose label starts again (A after B), begin the next choice; a bullet
    under an option does not (the third and fourth reviews: decisions listed under a second-level heading were not
    read, a heading inside a fenced example was read as a choice, and a second entry lettered C and D was read as
    more options of the first)."""
    shown, numbers = _shown(text), _plan_lines(text)
    heads = list(re.finditer(r"(?im)^#{1,3} (?![*_]*Option [A-Z0-9])", shown))
    for begin, end in zip([0, *(head.end() for head in heads)], [*(head.start() for head in heads), len(shown)]):
        section, above_it = shown[begin:end], shown.count("\n", 0, begin)  # the section, and how many lines stand above it
        lines, firsts, label, entry, fresh = section.splitlines(), [], None, -1, False
        for at, line in enumerate(lines):
            listed = re.match(r"( *)(?:>\s*)*(?:[-*+] |\d+[.)] )", line) if at and not (SAID.match(line) or CLOSED.match(line)) else None
            if OPTION.match(line):
                this = LABEL.search(line)[1].upper()
                firsts += [at] if label is None or this <= label or fresh else []
                label, fresh = this, False
            elif listed and (label is None or fresh):
                entry = len(listed[1])  # the entry a choice's options stand under, by how far it is indented
            elif listed and len(listed[1]) <= entry:
                entry, fresh = len(listed[1]), True  # the list's next entry: its options are another choice, whatever their letters
            elif label is not None and HEAD.match(line) and not (SAID.match(line) or CLOSED.match(line)):
                fresh = True  # a deeper heading or a bold title after a choice's options: what follows is another choice
        def depth(j):  # how far in a line's own text stands, its quote marks set aside
            return len(QUOTE.sub(r"\1", lines[j])) - len(QUOTE.sub(r"\1", lines[j]).lstrip(" "))
        def titled(k):  # the line a choice starts at: the entry just above its options, else the section's own first line
            floor = firsts[k - 1] + 1 if k else 0
            above = next((j for j in range(firsts[k] - 1, floor - 1, -1) if lines[j].strip()
                          and not (OPTION.match(lines[j]) or SAID.match(lines[j]) or CLOSED.match(lines[j]))), None)
            if above is not None and depth(above) and not ENTRY.match(QUOTE.sub(r"\1", lines[above])):
                # a sentence of explanation between an entry and its options: the entry is the one it stands in,
                # the nearest above whose own text begins at or left of it
                for j in range(above - 1, floor - 1, -1):
                    found = ENTRY.match(QUOTE.sub(r"\1", lines[j]))
                    if found and len(found[0]) <= depth(above):
                        above = j
                        break
                    if lines[j].strip() and depth(j) < depth(above):
                        break  # a line left of it that is no entry: the sentence stands in no list
            if above is not None and not depth(above) and not (ENTRY.match(lines[above]) or HEAD.match(lines[above])):
                # a sentence between a title and its options: the title is the nearest heading or bold line above it
                for j in range(above - 1, floor - 1, -1):
                    if HEAD.match(lines[j]) and not (SAID.match(lines[j]) or CLOSED.match(lines[j])):
                        above = j
                    if HEAD.match(lines[j]) or OPTION.match(lines[j]) or ENTRY.match(lines[j]):
                        break
            entry = above is not None and (len(firsts) > 1 or ENTRY.match(lines[above]) or HEAD.match(lines[above]))
            return above if entry else 0 if k == 0 else firsts[k]
        starts = [titled(k) for k in range(len(firsts))]
        for k, start in enumerate(starts):
            yield numbers[above_it + start], "\n".join(lines[start:starts[k + 1] if k + 1 < len(starts) else len(lines)])


def _items(text: str):
    """Each choice a plan puts, as its own lines, the title first (see `_located`)."""
    for _, item in _located(text):
        yield item


def open_choices(text: str, located: bool = False):
    """(its title, its own lines, its options) for each choice a plan puts that offers options and records no
    decision: the record reads them for a recommendation, and the plate lists them. With `located`, the line of the
    plan the choice opens on comes first: (its line, its title, its own lines, its options)."""
    for line, item in _located(text):
        title, options = MARK.sub("", item.splitlines()[0]).strip(), OPTION.findall(item)
        done = any(not NOTHING.fullmatch(m[1]) and not OPEN.match(m[1]) for m in CLOSED.finditer(item))  # it says what was decided
        if options and not done and not title.lstrip("*_ ").startswith(("~~", "[x]", "[X]", "✓", "✔")) and "✅" not in title:
            yield (line, title, item, options) if located else (title, item, options)


def _plans(workspace: str, day: str, direction: str, pointer) -> tuple:
    """(the day's plans, whether a folder or a pointer was there to read): the day's dated plan, the worker plan of this
    run, and the pointer when it is a plan of that day by its name, never a session log (2026-11-25: a worker plan was
    not read, and 0 was said)."""
    roots = decay_sweep.declared(rituals.config(), workspace) or []
    given = Path(pointer).expanduser() if pointer else None
    plans = {os.path.realpath(p): p for p in [*decay_sweep.day_plans(roots, day, direction),
                                              *([given] if given and decay_sweep.named_plan(given, day) and given.is_file() else [])]}
    return list(plans.values()), bool(roots or given)


def _titled_workday(text: str) -> str | None:
    """Read a dated document title. Dates in tasks, examples and section headings can refer to other days."""
    heading = re.match(r"(?:---[ \t]*\n.*?\n(?:---|\.\.\.)[ \t]*\n)?(?:[ \t]*\n)* {0,3}#[ \t]+([^\n]+)",
                       text.lstrip("\ufeff\r\n"), re.DOTALL)
    if not heading:
        return None
    title = re.sub(r"\s+#+\s*$", "", heading[1]).strip()
    title = re.sub(r"^(?:daily (?:action )?plan|day plan)\s*[:–—-]\s*", "", title, flags=re.IGNORECASE)
    for pattern in ("%Y-%m-%d", "%A, %B %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(title, pattern).date().isoformat()
        except ValueError:
            continue
    return None


def choices(workspace: str, day: str, direction: str = "day-start", pointer: str | None = None) -> str:
    """The line `record` prints about the choices the day's plan puts to the principal, or a refusal: an open item
    that offers options with no recommendation, or, when it would commit their time (an accept or decline, or a
    `Commits:` line), with no word on what it costs (2026-10-30: a bare accept-or-decline got a yes to an evening
    three hours of travel away)."""
    plans, looked = _plans(workspace, day, direction, pointer)
    if not plans:
        return f"\nchoices: no plan of {day} in the declared folders or the pointer, so none was read" if looked else ""
    open_items, bare = 0, []
    for plan in plans:
        text = plan.read_text(encoding="utf-8", errors="replace")
        titled_day = _titled_workday(text) if direction != "weekly-review" else None
        if titled_day and titled_day != day:
            refuse(f"{plan.name} is headed {titled_day}, but this ritual is for {day}. Check which workday the plan "
                   "describes and correct the plan or the selected date before recording it.")
        for title, item, options in open_choices(text):
            said = {"recommendation" if m[1].lower().startswith("recommend") else "consequences" if m[1].lower().startswith("consequence") else m[1].lower(): m[2]
                    for m in [*SAID.finditer(item), *TITLED.finditer(title)] if not NOTHING.fullmatch(m[2]) and not OPEN.match(m[2])}
            said.update({"recommendation": "on the option"} if any(re.search(r"(?i)(?<!not )\brecommended\b", option) for option in options) else {})
            needs = ["recommendation"] + ["consequences"] * ("commits" in said or any(map(COMMITS.search, options)))
            lacks = [word for word in needs if word not in said]
            open_items += 1
            bare += [f"  {plan.name}: {title}: lacks its {' and its '.join(lacks)}"] if lacks else []
    if bare:
        refuse(f"{len(bare)} choice(s) in today's plan are put to the principal unfinished, so this ritual is not recorded:\n"
               + "\n".join(bare) + "\nA choice put with no view is not neutral: it defaults to yes. Under each, write "
               "`**Consequences:**` (what each answer costs the principal: the time, the trip door to door, the money, when "
               "they are home, the sleep it leaves, what it collides with that day and the next morning) and "
               "`**Recommendation:**` (which you would take and why; say decline plainly when the costs outweigh the event).")
    return f"\nchoices: {open_items} open in today's plan, each with a recommendation"


def conflicts(workspace: str, day: str, direction: str, outcome: str, pointer=None) -> str:
    """The line `record` prints about calendar conflicts, or a refusal, for a workspace that turns the check on
    (`"conflict_check": {"store": "<its readiness folder>"}`): the ledger's last scan covers the inventory's latest read,
    made on the record's day; each unsettled conflict is named in the day's plan, has a recommended disposition and is read
    again once its start has passed, which last two, for a past day judged as of its end, hold back a clean outcome alone;
    a clean outcome is refused past a decision deadline nobody met, while a side of a missed overlap waits on its
    disposition, or over a calendar not read (A62, 2026-12-02: a Monday plan's overlap was missed on Wednesday, its brief
    showing nothing open). Only a missing key or `false` turns it off; a weekly review, which writes no day's plan, is not
    held to it."""
    wanted = rituals.settings(rituals.config(), workspace).get("conflict_check", False)
    if wanted is False or direction == "weekly-review":
        return ""
    store = wanted.get("store") if isinstance(wanted, dict) else None
    if not (isinstance(store, str) and store.strip() and os.path.isabs(os.path.expanduser(store))):
        refuse(f"{workspace} sets conflict_check to {json.dumps(wanted)[:80]}, which names no readiness folder from a fixed place, so "
               f"its conflicts can neither be checked nor count as off and this ritual is not recorded. In {rituals.state_dir() / 'config.json'}, "
               f'under workspaces.{workspace}, write "conflict_check": {{"store": "<the folder occurrences.py reconciles into>"}}, from the '
               "root (`/`) or the home folder (`~`); only false, or no key at all, turns it off")
    again, past = f"conflicts.py scan --store {store} --read <that read> (synthesis-chief-of-staff)", day < now().date().isoformat()
    done = subprocess.run([sys.executable, "-s", str(COS), "show", "--store", os.path.expanduser(store), "--json", "--now",
                           now().isoformat(timespec="minutes"), *(["--through", day] if past else [])],
                          capture_output=True, text=True)  # a past day, by the conflicts and reads known by its end
    try:
        found = json.loads(done.stdout)
        unsettled, latest = found["conflicts"], found["inventory"]["attempted"]  # a read that failed is the day's read too
    except (ValueError, KeyError, TypeError):
        refuse(f"the conflict records in {store} cannot be read ({(done.stderr.strip().splitlines() or ['no answer'])[-1]}), so this "
               "ritual is not recorded")
    if not found["fresh"] or not latest or latest[:10] < day:
        refuse(f"the conflicts in {store} were last scanned {found['scanned'] or 'never'} and the calendar last read {latest or 'never'}, "
               f"so the conflicts are not known as of {day} and this ritual is not recorded: reconcile today's calendar read "
               f"(occurrences.py), then run {again}")
    plans, _ = _plans(workspace, day, direction, pointer)
    carried, lacks, unheld = "\n".join(_shown(p.read_text(encoding="utf-8", errors="replace")) for p in plans), [], []
    for c in unsettled:
        lacks += [f"  {c['id']}: not carried in the day's plan; put it under `## Calendar conflicts: needs your attention`, by its id"
                  ] if c["id"] not in carried else []
        held = [(c["id"], "no recommended disposition", "conflicts.py propose")] * (c["state"] == "open" and not c["proposal"]) + [
            (c["id"], "past its start, its day read only before it", f"read {c['overlap']['start'][:10]} again, save that read with "
             f"its read_at (one saved without it proves nothing after the start), reconcile it and run {again}")] * bool(c["stale"])
        if past:  # what a past day lacked by its end, nothing done since can give it: it holds back a clean close alone
            unheld += held
        else:
            lacks += [f"  {i}: {what}; {how}" for i, what, how in held]
    if lacks:
        refuse(f"{len(unsettled)} unsettled conflict(s), and what carries them is not whole, so this ritual is not recorded:\n"
               + "\n".join(lacks) + "\nA conflict stays in each brief until it is settled: on the calendar, read back, with the consent "
               "of each person a move asks, or in the principal's own words (synthesis-chief-of-staff, references/forward-inventory.md)")
    late = [c for c in unsettled if c["late"]]
    owed = [(c, s) for c in unsettled if c["state"] == "missed" for s in c["sides"] if s["disposition"]["state"] == "owed"]
    if (late or owed or unheld or found["gaps"]) and outcome in CLEAN:  # what only the principal can settle holds back a clean record alone
        refuse(f"outcome {outcome!r} would claim the conflicts are all in hand:\n" + "\n".join(
            [f"  {c['id']}: " + (f"past its decision deadline, {c['deadline'][:16]}, with no decision from the principal"
                                 if c["state"] == "open" else c["waits"]) for c in late]
            + [f"  {c['id']}: missed, and {s['title']} has no disposition; propose its replacement (conflicts.py propose), or record it "
               "attended or let go in the principal's words (conflicts.py step)" for c, s in owed]
            + [f"  {i}: {what} by that day's end, which nothing done since changes" for i, what, _ in unheld]
            + [f"  {g}" for g in found["gaps"]]) + "\nAsk the principal now, and record --outcome partial, which names them")
    return (f"\nconflicts: {len(unsettled)} unsettled, each carried in today's plan" if unsettled else "\nconflicts: none unsettled") + (
        f"; {len(late)} past its decision deadline with no decision from the principal" if late else "") + (
        f"; owed a disposition: {', '.join(s['title'] for _, s in owed)}" if owed else "") + (
        f"; by that day's end: {', '.join(f'{i} {what}' for i, what, _ in unheld)}" if unheld else "")


def commitments(workspace: str, day: str, outcome: str, sweep=None) -> str:
    """The line `record` prints about the seat's commitments, or a refusal, for a workspace that turns the check on
    (`"commitment_check": true`, or `{"from": "YYYY-MM-DD"}` for its first day): a clean outcome is refused while
    an open entry under a task, waiting or carried heading of the newest plan carries no date and no park, or an
    open dated item carries no Decay ID; any other outcome records and says how many. The sweep reads both
    (2026-11-11, an audit: a commitment written with no tag never reached the sweep, and only a rule said to tag
    it). Only a missing key or `false` turns the check off; any other value that is not that setting is refused."""
    wanted = rituals.settings(rituals.config(), workspace).get("commitment_check", False)
    if wanted is False:
        return ""
    if not (wanted is True or isinstance(wanted, dict) and ("from" not in wanted or _is_day(wanted["from"]))):
        refuse(f"{workspace} sets commitment_check to {json.dumps(wanted)[:80]}, which turns the check neither on nor off, so "
               f'this ritual is not recorded. In {rituals.state_dir() / "config.json"}, under workspaces.{workspace}, write '
               '"commitment_check": true, or {"from": "YYYY-MM-DD"} for its first day; only false, or no key at all, turns it off')
    since = wanted.get("from", "") if isinstance(wanted, dict) else ""
    if day < since:
        return f"\ncommitments: checked from {since}"
    roots = decay_sweep.declared(rituals.config(), workspace) or []
    if not roots:  # it keeps no dated plans, and the deadlines' own line has said so
        return "\ncommitments: no dated plan to read"
    # the plan read is the newest on or before the record's day; what is closed is judged as of today, so that a
    # record made after midnight for the day before takes a closing mark written since
    plan_day = date.fromisoformat(day)
    report = sweep(plan_day) if sweep else decay_sweep.collect(roots, max(today(), plan_day), workspace, plan_day)
    bare, loose = report["untagged"], report["no_id"]
    said = ([f"{len(bare)} in the newest plan carry no date and no park"] if bare else []) + (
        [f"{len(loose)} open dated item(s) carry no Decay ID"] if loose else [])
    if said and outcome in CLEAN:
        what = " and ".join(([f"{len(bare)} commitment(s) in the newest plan carry no date and no park"] if bare else []) + said[len(said) - bool(loose):])
        refuse(f"{what}, so this ritual is not recorded as {outcome}:\n"
               + "\n".join(f"  {row['path']}:{row['line']}: {row['title']}" for row in bare + loose) + (
                   "\nA commitment the sweep cannot see is carried only for as long as someone copies it. Under each "
                   "commitment write `**Decays:** YYYY-MM-DD (why then)`, the day to look at it again, with a `**Decay ID:**` "
                   "of its own that every later copy keeps; or, where the principal has said it waits for no date, `parked "
                   "(the reason)` on its own line." * bool(bare)) + (
                   "\nA dated item with no ID is another item to the sweep in each plan that copies it, and closing one "
                   "copy closes no other. Give each a `**Decay ID:**` line where it sits, the same in every copy that is "
                   "still open, or record its outcome there (`**Resolved:** YYYY-MM-DD (what happened)`)." * bool(loose))
               + "\nOr record --outcome partial, which closes the day with these counted as open.")
    unread = f"; {len({str(entry['path']) for entry in report['gaps']})} source(s) not taken in full" * bool(report["gaps"])
    if not report.get("plans_read"):
        return "\ncommitments: no dated plan to read" + unread
    return "\ncommitments: " + ("; ".join(said) if said else f"{report['commitments']} open in the newest plan, each with a date or a park") + unread


def asks() -> str:
    """What still waits for the principal's approval as the day closes: a count, then each ask's project, kind, age and
    end, never its text or its code. Printed and never recorded, since the asks may be other workspaces'. State this shell
    cannot read is said, never taken for none."""
    from synthesis import approvals, board
    try:
        blocked = approvals.unreadable()
        rows = [] if blocked else approvals.waiting()
        chats = {row[0]: board.load(row[0]) for row in rows}
    except (OSError, ValueError, TypeError) as exc:
        blocked = str(exc)
    if blocked:
        return f"approval asks still waiting: not known, since this shell cannot read them ({blocked})"
    return "\n".join([f"approval asks still waiting: {len(rows) or 'none'}"] + [
        f"  {getattr(chats[chat], 'project', '') or 'no project'}: {', '.join(kinds)}, asked {approvals.age(told)} ago, "
        f"ends {datetime.fromtimestamp(ends).astimezone():%Y-%m-%d %H:%M %Z}" for chat, kinds, _, told, ends in rows])


def cmd_record(args) -> int:
    check_workspace(args.workspace, "record --direction <direction> --workspace <workspace> --date YYYY-MM-DD")
    if not _is_day(args.date):  # 20261111 or 2026-W46-3, a date to Python 3.11, names no day a listing or a view finds
        refuse(f"--date {args.date!r} is not YYYY-MM-DD; the logical workday is required and never inferred")
    now, review = today(), args.direction == "weekly-review"
    early = rituals.friday(now + timedelta(days=6)).isoformat()  # the Friday a weekly review done before it satisfies
    if args.date > now.isoformat() and not (review and args.date == early):  # 2026-11-12: tomorrow closed clean, `prompts: none typed`
        refuse(f"--date {args.date} has not come: today is {now}. A ritual is recorded for the workday it opened, synced or closed, and "
               "nothing has been typed, planned or decided on a day ahead, so every check would pass over nothing. Record it on "
               "that day" + (f". A weekly review done early takes the Friday it satisfies, {early}, and no other day ahead" * review))
    if args.mode == "migration":
        refuse("mode 'migration' marks old bookkeeping and cannot be written")
    made: dict = {}

    def sweep(plan_day: date) -> dict:  # one read of the workspace's plans, as of today, for each day's plan asked about
        if plan_day not in made:
            made[plan_day] = decay_sweep.collect(decay_sweep.declared(rituals.config(), args.workspace) or [],
                                                 max(today(), plan_day), args.workspace, plan_day)
        return made[plan_day]
    deadlines = critical_deadlines(args.workspace, args.outcome, sweep)
    trip, facts = travel(args.workspace, args.date, args.travel, args.outcome, args.direction, args.pointer)
    critical = (deadlines + trip + choices(args.workspace, args.date, args.direction, args.pointer)
                + conflicts(args.workspace, args.date, args.direction, args.outcome, args.pointer)
                + commitments(args.workspace, args.date, args.outcome, sweep)
                + prompts(args.workspace, args.date, args.direction, args.outcome))
    record = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "date": args.date,
              "direction": args.direction, "workspace": args.workspace, "mode": args.mode,
              "outcome": args.outcome}
    record.update({k: v for k, v in (("session", args.session), ("pointer", args.pointer),
                                     ("note", args.note), ("travel", facts)) if v})
    counts = {}
    for pair in args.count or []:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            refuse(f"--count expects key=value, got {pair!r}")
        counts[key] = int(value) if value.lstrip("-").isdigit() else value
    if counts:
        record["counts"] = counts
    append(record)
    print(f"recorded {args.direction} {args.workspace} {args.date} ({args.outcome})\n{critical}\n{carried_by(args.workspace)}")
    if args.direction == "day-end":
        print(asks())
    return 0


def row(records: list[dict], cfg: dict, workspace: str, today: date, here: str = "") -> dict:
    end, start = rituals.last(records, workspace), rituals.last(records, workspace, "day-start")
    review, sync = rituals.last(records, workspace, "weekly-review"), rituals.last(records, workspace, "midday")
    sweep = rituals.last(records, workspace, "day-sweep")
    closes = [(r.get("host") or here, r["date"]) for r in records if r.get("workspace") == workspace and r["direction"] == "day-end"]
    return {"last_day_end": {k: end[k] for k in ("date", "mode", "outcome") if k in end} if end else None,
            "last_day_end_by_host": {host: max(d for h, d in closes if h == host) for host in sorted({h for h, _ in closes})},
            "last_day_start": {k: start[k] for k in ("date", "mode") if k in start} if start else None,
            "last_midday": {k: sync[k] for k in ("date", "ts", "mode", "outcome") if k in sync} if sync else None,
            "last_day_sweep": {k: sweep[k] for k in ("date", "ts", "mode", "outcome") if k in sweep} if sweep else None,
            "streak": rituals.streak(records, cfg, workspace, today),
            "last_weekly_review": review["date"] if review else None,
            "weekly_review_owed": rituals.weekly_owed(records, cfg, workspace, today),
            "quiet_days": rituals.quiet(records, cfg, workspace, today)}


def cmd_query(args) -> int:
    check_workspace(args.workspace, f"query {args.view} --workspace <workspace>")
    records, bad = rituals.read()
    try:
        cfg = rituals.config()
    except ValueError as exc:
        refuse(f"{exc}; refusing to guess")
    today = date.fromisoformat(args.today) if args.today else date.today()
    named = sorted({r["workspace"] for r in records if r.get("workspace") not in (None, "", "unknown")})
    workspace, inferred = args.workspace, False
    if args.view in ("streak", "weekly-review") and not workspace:
        if args.view == "streak" or len(named) != 1:
            refuse(f"query {args.view} needs --workspace: the log holds records for {len(named)} workspaces "
                   f"({', '.join(named) or 'none'}), so none can be assumed, and one workspace must not answer "
                   f"for another. Accepted form: query {args.view} --workspace <workspace>")
        workspace, inferred = named[0], True
    if args.view == "streak":
        out: dict = {"workspace": workspace, "streak": rituals.streak(records, cfg, workspace, today)}
    elif args.view == "weekly-review":
        review = rituals.last(records, workspace, "weekly-review")
        out = {"workspace": workspace, "last_weekly_review": review["date"] if review else None,
               "owed": rituals.weekly_owed(records, cfg, workspace, today)}
        out.update({"workspace_inferred": True} if inferred else {})
    else:
        out = {}
        if args.view in ("summary", "last"):  # this Mac's name, for the closes each Mac's file holds
            out["host"] = here = rituals.host()
            out["workspaces"] = {w: row(records, cfg, w, today, here) for w in ([workspace] if workspace else named)}
        if args.view in ("summary", "open"):
            out["open_workdays"] = [{"workspace": w, "date": d}
                                    for w, d in rituals.open_days(records, today, workspace)]
        if args.view == "summary":
            moment = datetime.now().astimezone() if not args.today else datetime.combine(today, time(12)).astimezone()
            out["stale_mailboxes"] = [{"workspace": w, "address": a, "read_through": t or None}
                                      for w, a, t in rituals.stale_mailboxes(moment) if workspace in (None, w)]
    unnamed = sum(1 for r in records if r.get("workspace") in (None, "", "unknown"))
    out.update({k: v for k, v in (("records_without_workspace", unnamed), ("malformed_lines", bad)) if v})
    if args.json:
        print(json.dumps(out, indent=2, sort_keys=True))
        return 0
    for name, view in (out.get("workspaces") or {}).items():
        end, still = view["last_day_end"], view["quiet_days"]
        print(f"  {name:14} close {end['date'] if end else '—':10}  streak "
              f"{'n/a' if view['streak'] is None else view['streak']:<4}  weekly "
              f"{view['last_weekly_review'] or '—'}{'  OWED' if view['weekly_review_owed'] else ''}"
              f"{'' if still is None else f'  QUIET {still} days (worked occasionally)'}")
        if set(view["last_day_end_by_host"]) - {out["host"]}:  # another Mac's close, read from its synced file
            print(f"  {'':14} closes by host: " + ", ".join(f"{host} {day}" + " (this Mac)" * (host == out["host"])
                                                          for host, day in view["last_day_end_by_host"].items()))
    for item in out.get("open_workdays", []):
        print(f"  OPEN  {item['workspace']:14} {item['date']} (started, never closed)")
    for item in out.get("stale_mailboxes", []):
        print(f"  MAIL  {item['workspace']:14} {item['address']} read through {item['read_through'] or 'never'}"
              " (past its sweep cadence; run that workspace's ritual)")
    if "last_weekly_review" in out:
        print(f"  last weekly review ({workspace}): {out['last_weekly_review'] or '—'}"
              f"{'  OWED' if out['owed'] else ''}{'  (the only workspace in the log)' if inferred else ''}")
    if "streak" in out:
        print(f"  streak ({workspace}): {'n/a' if out['streak'] is None else out['streak']}")
    if unnamed:
        print(f"  {unnamed} record(s) name no workspace (written before records were stamped); "
              "every view leaves them out")
    if bad:
        print(f"  {bad} malformed line(s) in the log")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--state-dir", help="read and write another log directory")
    sub = parser.add_subparsers(dest="command", required=True)
    rec = sub.add_parser("record", help="append one ritual record")
    rec.add_argument("--direction", required=True, choices=DIRECTIONS)
    rec.add_argument("--workspace", required=True)
    rec.add_argument("--date", required=True, help="the logical workday, YYYY-MM-DD")
    rec.add_argument("--mode", default="full")
    rec.add_argument("--outcome", default="clean", choices=OUTCOMES)
    rec.add_argument("--session")
    rec.add_argument("--pointer", help="the session log that holds the narrative")
    rec.add_argument("--note")
    rec.add_argument("--count", action="append", metavar="KEY=VALUE")
    rec.add_argument("--travel", help="the output of travel_check.py --json, for a workspace that checks travel")
    rec.set_defaults(fn=cmd_record)
    query = sub.add_parser("query", help="derive a view")
    query.add_argument("view", choices=VIEWS)
    query.add_argument("--workspace")
    query.add_argument("--today", help="YYYY-MM-DD, to ask about another day")
    query.add_argument("--json", action="store_true")
    query.set_defaults(fn=cmd_query)
    args = parser.parse_args(argv)
    if args.state_dir:
        os.environ["RITUAL_STATE_DIR"] = args.state_dir
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
