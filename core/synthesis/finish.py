"""A project's finish line, and the stop that holds a project to it (the principal's ruling of December 26, 2026: projects
ran for days and weeks on work they had given themselves, and shipped nothing).

A project with an end says at the top of its CONTEXT.md what a person can do once it ships, where it ships, its date and
the closed list of steps that get it there (`form`). Only facts are read: the day it is, how many steps are open, when
that number was last at a new low, what the public address it ships to shows, and when the principal last answered. Who
suggested a step is never asked: a list that fills as fast as it empties reaches no new low, whoever filled it. Three
days with no new low and nothing shipped stop the project, and so does its date. Words the principal typed, and nothing
else, lift a stop, add a step or move the date (`accept`). Hours of work stop nothing and ask them nothing: each stretch
that closed nothing sends the chat back to its list (`astray`), in the middle of a turn too (`running`). An unattended run
is held to its project's finish line, and in a standing project, which has none, to its own checklist (`of_run`).

One small file for each list, in the board's `finish` folder, keeps what the record cannot show by itself. It grants
nothing. The network is read by `synthesis finish` alone: a hook goes by what that kept.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from synthesis import paths

HOUR, DAY = 3600, 24 * 3600
STILL = 3  # days with no step closed and nothing shipped, after which a project stops
BACK = 2.5 * HOUR  # work that closed and shipped nothing: each stretch this long sends the chat back to its list, once
TURN, UNSEEN = 2 * HOUR, HOUR / 2  # the most that counts from one hook to the next, since a question can hold a turn open all night; and to a prompt
ONLY = "Do what this prompt asks and nothing else, then end the turn."
ASKS = "Ship that, extend it, or end it?"  # how the one message ends, and so how a reply that brings it is known
ANSWERS = re.compile(r"\b(?:ship|extend|end)\b", re.I)
HEADING = re.compile(r"^##[ \t]+Finish line\b", re.I | re.M)
STEP = re.compile(r"^(?:[-*+]|\d+\.)[ \t]+\[([ xX-])\][ \t]+(.+?)[ \t]*$")  # at the margin: a step's parts go under it, indented
WAITS = re.compile(r"\[wait:\s*[^\[\]]+\]", re.I)
FIRST_USE = re.compile(r"\[wait:\s*first real use\b[^\[\]]*\bback (\d{4}-\d{2}-\d{2})\b[^\[\]]*\]", re.I)  # released; when it comes back
WORTH = ("Before each piece of work answer the principal's own question: is this work a person who uses the product will notice and "
         "value, or busywork? Name the listed step it closes and what that person will notice. With no answer to both, don't do it.")
ACCEPTED = re.compile(r"(\S+), (\d+) steps?, due (\d{4}-\d{2}-\d{2}):")  # what `accept` gives the record for another Mac
TYPED_KEPT, TYPED_CUT, TYPED_DAYS = 12, 2000, 14  # how much of what the principal types in a project's chats is kept


# ---- the list -----------------------------------------------------------------------------------------------------

def _date(value) -> date | None:
    found = re.search(r"\b\d{4}-\d{2}-\d{2}\b", str(value or ""))
    try:
        return date.fromisoformat(found[0]) if found else None
    except ValueError:
        return None


def day(when) -> str:
    """A day as a person says it: Mon Dec 28, with its year where that is another one."""
    when = when if isinstance(when, date) else datetime.fromtimestamp(when).date()
    return f"{when:%a %b} {when.day}" + (f", {when.year}" if when.year != date.today().year else "")


class Line:
    """A closed list of steps, its date and where it ships: a project's, or an unattended run's own checklist."""

    def __init__(self, where, name: str, steps=(), outcome="", ships="", started=None, due=None, accepted="", written=True):
        from synthesis.autopilot import _moment
        self.where, self.name, self.steps, self.outcome, self.ships = Path(where), name, list(steps), outcome, ships
        self.started, self.due, self.written, self.runs = started, due, written, not Path(where).is_dir()
        self.call = str(where) if self.runs else name  # what `synthesis finish` finds it by
        said = ACCEPTED.match(accepted)
        when = _moment(said[1]) if said and _date(said[3]) else None
        self.accepted = (when, int(said[2]), said[3]) if when else None

    @property
    def lacks(self) -> list:
        """What a project's finish line has yet to say before the program can hold the project to it."""
        said = () if self.runs else (("Outcome", self.outcome), ("Ships to", self.ships), ("Due (a date: 2027-01-31)", self.due),
                                     ("steps (`- [ ] 1. ...`, each at the margin)", self.steps))
        return [name for name, value in said if not value]

    def open(self, today: date) -> list:
        """The steps left. One released and waiting only for its first real use is none until the day it comes back, a
        month ahead at most."""
        def released(text):
            back = FIRST_USE.search(text)
            return back and today.isoformat() < back[1] <= (today + timedelta(days=31)).isoformat()
        return [text for mark, text in self.steps if mark == " " and not released(text)]


def _steps(lines) -> list:
    return [(found[1].lower(), found[2]) for found in map(STEP.match, lines) if found]


def read(project_dir) -> Line | None:
    """The finish line in a project's CONTEXT.md; None where it has no such section."""
    from synthesis import autopilot
    try:
        text = (Path(project_dir) / "CONTEXT.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    found = autopilot.Plan(project_dir, text).sections if HEADING.search(text) else {}
    lines = next((lines for name, lines in found.items() if re.match(r"finish line\b", name)), None)  # its heading may give the date too
    if lines is None:
        return None
    said: dict = {}
    for found in filter(None, (autopilot.FIELD.match(line.strip()) for line in lines)):
        said.setdefault(found[1].strip().lower(), "" if re.fullmatch(r"<.*>", found[2]) else found[2])  # a place in the form never filled
    return Line(project_dir, Path(project_dir).name, _steps(lines), *(said.get(name, "") for name in ("outcome", "ships to")),
                _date(said.get("started")), _date(said.get("due")), said.get("accepted", ""))


def entries(root) -> list:
    """(project, its status, whether it has an end) for each entry of a knowledge root's project index, read by its
    lines, as `synthesis index set` writes them."""
    try:
        text = (Path(root) / "projects" / "index.yaml").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return []
    found = []
    for block in ("\n" + text).split("\n- id:")[1:]:
        name, _, rest = block.partition("\n")
        said = dict(re.findall(r"^  (status|bounded):[ \t]*[\"']?([\w-]+)", re.split(r"^\S", rest, maxsplit=1, flags=re.M)[0], re.M))
        found.append((name.strip(" \t\"'"), said.get("status", ""), said.get("bounded") == "true"))
    return found


def _entry(folder: Path) -> tuple:
    """A project's status in its index, and whether it has an end."""
    return next(((status, bounded) for name, status, bounded in entries(folder.parent.parent) if name == folder.name), ("", False))


def of(project_dir) -> Line | None:
    """The finish line a project is held to. None for a standing one, and for one its index lists as anything but active;
    where an active project with an end has none, or none the program can read, a Line that says what it `lacks`."""
    folder = Path(project_dir)
    status, bounded = _entry(folder)
    line = read(folder) if status in ("", "active") else None
    if line and not line.lacks:
        return line
    return (line or Line(folder, folder.name, written=False)) if status == "active" and bounded else None


def of_run(plan) -> Line:
    """What an unattended run is held to: its project's finish line, or, in a standing project, the run's own checklist."""
    from synthesis import autopilot
    root = autopilot.project_root(plan.path)
    return (of(root) if root else None) or Line(plan.path, plan.title, _steps(plan.sections.get("checklist", [])),
                                                started=_date(plan.field("engaged")), due=_date(plan.field("due")))


def _mine(session_id: str) -> tuple:
    """(the list a chat is held to, the open unattended run it owns, its project's folder), None for each it has not."""
    from synthesis import autopilot, board, project
    run = None
    with contextlib.suppress(OSError):  # a plan file that is gone holds nobody
        run = autopilot.owned(session_id)
    me = board.load(session_id) if session_id else None
    where = project.find(me.project) if me and me.project else None
    return of_run(run) if run else of(where) if where else None, run, where


# ---- what is kept, and what it says ---------------------------------------------------------------------------------

def _file(line) -> Path:
    import hashlib
    key = hashlib.sha256(paths.real(line.where).encode()).hexdigest()[:12]
    return paths.board() / "finish" / f"{re.sub(r'[^A-Za-z0-9._-]+', '-', line.name)[:60]}-{key}.json"


def _change(line, edit) -> dict:
    """What is kept of a list after `edit`, one writer at a time. Where nothing may be written it is what would be kept."""
    import fcntl
    file = _file(line)
    try:
        with paths.append(file.parent / "lock") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            kept = paths.read_json(file)
            after = edit(dict(kept))
            if after != kept:
                paths.write_json(file, after)
            return after
    except OSError:
        return edit(paths.read_json(file))


def look(line, now: float | None = None) -> dict:
    """The facts of a list now. What it is held to is the list as it stood an hour after it was first seen, since it is
    written in one sitting; then as the principal last accepted it. Each new low of its open steps is kept with its time."""
    now = time.time() if now is None else now
    today = datetime.fromtimestamp(now).date()
    left, done = line.open(today), sum(mark == "x" for mark, _ in line.steps)

    def edit(kept):
        known = all(isinstance(kept.get(key), (int, float)) for key in ("first", "low", "low_at", "steps"))
        if not known or now - kept["first"] < HOUR:
            first = kept["first"] if known else now
            low_at = kept["low_at"] if known and done <= kept.get("done", done) else now  # one may close while the list is still written
            kept.update(first=first, low=len(left), low_at=low_at, steps=len(line.steps), due=str(line.due or ""))
        kept["done"] = done
        if line.accepted and float(kept.get("said_at") or 0) < line.accepted[0] <= now + 300:  # on another Mac
            kept.update(said_at=line.accepted[0], low=len(left), low_at=line.accepted[0], steps=line.accepted[1], due=line.accepted[2], asked=0)
        if len(left) < kept["low"]:
            kept.update(low=len(left), low_at=now)
        kept["steps"] = min(kept["steps"], len(line.steps))  # a step taken out leaves no room for another
        if line.due and not (_date(kept.get("due")) and _date(kept["due"]) <= line.due):
            kept["due"] = str(line.due)  # an earlier date needs nobody's word
        since = max(kept["first"], kept["low_at"], *(float(kept.get(key) or 0) for key in ("said_at", "shipped_at")))
        if (kept.get("work") or {}).get("since") != since:  # a step closed, something shipped or they answered: the hours start over
            kept["work"] = {"since": since, "spent": 0}
        return kept
    kept = _change(line, edit)
    said, asked = (float(kept.get(key) or 0) for key in ("said_at", "asked"))
    due, work = _date(kept.get("due")), kept["work"]
    late = datetime.combine(due + timedelta(days=1), datetime.min.time()).timestamp() if due else 0
    waiting = bool(left) and all(WAITS.search(text) for text in left)
    why, since = "", 0.0
    if left and late and now >= late:
        why, since = f"its date, {day(due)}, has passed", late
    elif left and now - work["since"] >= STILL * DAY and not (waiting and said >= kept["low_at"]):  # a wait on others is brought up once
        why, since = f"no step closed and nothing shipped since {day(work['since'])}", work["since"] + STILL * DAY
    return dict(left=left, closed=done, dropped=sum(mark == "-" for mark, _ in line.steps),
                released=sum(mark == " " for mark, _ in line.steps) - len(left), waiting=waiting, why=why, since=since,
                asked=asked if asked >= since else 0.0, added=len(line.steps) - kept["steps"],
                moved=due if due and line.due and line.due > due else None, due=due, today=today, kept=kept, spent=work["spent"])


def _hours(seconds: float) -> str:
    return f"{seconds / HOUR:.1f} hours of work"


def sentence(line, facts: dict) -> str:
    """One line for the principal: whether it is stopped, the day, the steps, what last shipped and what comes next."""
    kept, left, parts = facts["kept"], facts["left"], []
    if line.started and facts["due"]:
        parts.append(f"day {max(1, (facts['today'] - line.started).days + 1)} of {(facts['due'] - line.started).days + 1}")
    parts += [f"due {day(facts['due'])}"] if facts["due"] else []
    parts.append(f"{facts['closed']} of {len(line.steps)} steps closed" + (f", {facts['dropped']} not done" if facts["dropped"] else "")
                 + (f", {facts['released']} released and waiting for a first use" if facts["released"] else ""))
    if kept.get("shipped_at"):
        parts.append(f"last shipped {kept.get('shipped')} on {day(kept['shipped_at'])}")
    elif kept.get("missed"):
        parts.append(f"what shipped could not be read ({kept['missed']})")
    elif kept.get("looked"):
        parts.append("nothing shipped yet")
    if left and facts["spent"] >= HOUR:
        parts.append(f"no step closed in the last {_hours(facts['spent'])}")
    if facts["why"] and facts["asked"]:
        parts.append(f"asked on {day(facts['asked'])}, no answer yet")
    after = next((text for text in left if not WAITS.search(text)), left[0] if left else "")
    parts.append(("every step left waits: " if facts["waiting"] else "next: ") + after[:160] if left else "every step has its end")
    return f"{line.name}: " + (f"STOPPED, {facts['why']}. " if facts["why"] else "") + " · ".join(parts)


def form(today: date | None = None) -> str:
    today = today or date.today()
    return (f"## Finish line\n\n**Outcome:** <what a person can do once this ships>\n**Ships to:** <App Store 1234567890, GitHub release "
            f"owner/repository, https://a.page/ or /a/file>\n**Started:** {today}\n**Due:** {today + timedelta(days=14)}\n\n"
            "- [ ] 1. <a step, said as what a person who uses it will notice; its parts go under it, indented>\n- [ ] 2. <the next>\n")


def _contributes(line, session_id: str) -> bool:
    """Whether another chat writes this project's records."""
    from synthesis import project
    try:
        return project._role((line.where / "CONTEXT.md").read_text(encoding="utf-8"), session_id).startswith("Contributor")
    except (OSError, UnicodeError):
        return False


def missing(line, session_id: str = "") -> str:
    what = f"has a finish line the program can't read yet: it lacks {', '.join(line.lacks)}" if line.written else "has an end and no finish line"
    if session_id and _contributes(line, session_id):
        return f"{line.name} {what}. The chat that writes its records owes it: do only what that chat or the principal asked you for."
    return (f"{line.name} {what}. Before anything else, write it at the top of its CONTEXT.md, from what the principal asked for: the "
            f"smallest thing a person would use, on one platform where that is faster, a first version within two weeks. The form:\n\n{form()}")


def stopped(line, facts: dict, run=None) -> str:
    """What a chat does in a stopped project, and how the principal's answer lifts the stop."""
    lift = f"change the list and its date to match, then run `synthesis finish {line.call} --said \"<their words>\"`"
    if facts["asked"]:
        return (f"{line.name} is stopped: {facts['why']}. The principal was asked on {day(facts['asked'])}. If what they typed since answers "
                f"that, {lift}. If not, do what they ask here and nothing else, and end the reply with the question, as a paragraph of its own: {ASKS}")
    return (f"{line.name} is stopped: {facts['why']}. Start nothing new. Run `synthesis finish {line.call}`, which reads what has shipped. If "
            "it is stopped still, do what the principal asks here and nothing else, and end the reply with one message: what people can use "
            f"now, what is in the way, the shortest way to ship, and then, as a paragraph of its own in these words: {ASKS} "
            + ("Record it under ## Blockers with its alert (autopilot_cli.py alert --kind blocked) and set Status: blocked. " if run else "")
            + f"Only their typed answer lifts it: {lift}.")


def grown(line, facts: dict) -> str:
    """What a chat does about a list that grew, or a date that moved, with no word of the principal's kept for it."""
    what = [f"has {facts['added']} more step(s) than the principal accepted"] if facts["added"] > 0 else []
    what += [f"moved its date from {day(facts['moved'])} to {day(line.due)}"] if facts["moved"] else []
    return (f"The list of {line.name} {' and '.join(what)}. Only their words do that. If they asked for it, run `synthesis finish {line.call} "
            "--said \"<their words>\"`, which checks them against what they typed here. If not, undo it, and send what turned up as one line to "
            "the workspace's operations project. A step's own parts go under it, indented, and are not counted.") if what else ""


def astray(line, facts: dict) -> str:
    """What a chat does once hours of work have closed nothing, and again each time as many more have. It asks the principal
    nothing, since they always answer "ship it", and no step goes."""
    step = next(text for text in facts["left"] if not WAITS.search(text))[:80]
    said = f"{line.name}: no step closed and nothing shipped in the last {_hours(facts['spent'])}. Stop this line of work"
    if facts["spent"] < 2 * BACK:
        return (f"{said}. Say in one line why these hours closed nothing. Then choose the shortest way that closes the next listed step ({step}) "
                "or ships the part that works, and do that now: not another check, rehearsal, review or record. Ask the principal nothing "
                "for it, and drop nothing from the list.")
    return (f"{said} and ship the part that works today: no other check, rehearsal, review or record comes first. Put what blocks the rest as "
            f"indented parts under its step ({step}). Tell the principal in one line what ships and what is left. Ask them only for a code "
            "the guard waits for, and drop nothing from the list.")


def _crossed(line, facts: dict) -> bool:
    """Whether the hours have passed another `BACK`: true for the hook that comes to it first, and for no other."""
    passed, first = int(facts["spent"] // BACK), []

    def edit(kept):
        if passed <= kept["work"].get("turned", 0):
            return kept
        first.append(passed)
        return {**kept, "work": {**kept["work"], "turned": passed}}
    if passed and facts["left"] and not facts["waiting"] and not facts["why"]:
        _change(line, edit)
    return bool(first)


def _harmless(hook):
    """What a hook asks of a list, where an answer that cannot be had costs the chat nothing."""
    def asked(*given, **named):
        try:
            return hook(*given, **named)
        except Exception:
            return ""
    asked.__name__, asked.__doc__ = hook.__name__, hook.__doc__
    return asked


def brief(project_dir, session_id: str = "") -> str:
    """What a chat gets of its project first, at its start and after every restart; "" for a project that needs none."""
    try:
        line = of(project_dir)
        if line is None or line.lacks:
            return missing(line, session_id) if line else ""
        facts = look(line)
        first = "Finish line of " + sentence(line, facts)
        if facts["why"]:
            return first + "\n\n" + stopped(line, facts)
        if not facts["left"]:
            return first + ". Say what people can use now, close the project, and start nothing: new work needs the principal's own words."
        return first + f". Work only the listed steps. {WORTH}" + (" " + grown(line, facts) if grown(line, facts) else "")
    except Exception:
        return ""  # a finish line that cannot be read here never costs a chat its start


# ---- a prompt, and the principal's words --------------------------------------------------------------------------------

def _timed(line, session_id: str, now: float, words: str | None = None, goes: bool = False) -> None:
    """Add a chat's turn to the hours worked since a step closed, something shipped or the principal answered (`look` starts
    them over), whoever or whatever began it: held to days alone, projects went round for whole days of turns (December
    28, 2026). While a turn `goes` on it is timed from each hook to the next, by a clock that stands still while the Mac
    sleeps. At a prompt (`words`: what the principal typed, kept for `accept`) the turn before it counts where no hook saw
    it end: it was interrupted, or the prompt joined it."""
    awake = time.monotonic()

    def edit(kept):
        turns = {chat: row for chat, row in (kept.get("turns") or {}).items() if now - row[0] < DAY}
        began, clock, runs = turns.get(session_id) or (now, awake, False)
        turns[session_id] = [now, awake, goes]
        work = {"since": 0, "spent": 0, **(kept.get("work") or {})}
        if runs:
            work["spent"] += max(0, min(now - max(began, work["since"]), awake - clock if awake >= clock else DAY, TURN if words is None else UNSEEN))
        if words:
            kept["typed"] = [row for row in kept.get("typed") or [] if now - row[0] < TYPED_DAYS * DAY][1 - TYPED_KEPT:] + [[now, session_id, words]]
        return {**kept, "turns": turns, "work": work}
    _change(line, edit)


def _next(session_id: str, now: float, facts: dict | None = None) -> None:
    """Keep the moment at which the tool hook looks at a running turn again (`paths.turn_moment`): when it will have worked
    the next `BACK` through, or as long as one look counts for. A turn that ended, and one with no step to work, has none."""
    moment = paths.turn_moment(session_id)
    if not facts or facts["why"] or facts["waiting"] or not facts["left"]:
        paths.remove(moment)
    else:
        paths.touch(moment, now + min(BACK - facts["spent"] % BACK, TURN))


@_harmless
def running(session_id: str, asks: bool = False) -> str:
    """For a turn that goes on: the tool hook's, once its moment has passed, and the turn-end hook's for one it sends on. Its
    time counts up to here and its next moment is kept. What this returns, once for each `BACK`, holds the one call: turns
    of one to three hours went round inside themselves and met no turn's end (December 28, 2026). A call that `asks` the
    person stops the clock until the next one: a question left open overnight counted as two hours of work."""
    now = time.time()
    _next(session_id, now)  # where anything below fails, this turn has no moment left, and no call is held for it
    line, *_ = _mine(session_id)
    if line is None or line.lacks:
        return ""
    _timed(line, session_id, now, goes=not asks)
    facts = look(line, now)
    said = astray(line, facts) if not asks and _crossed(line, facts) else ""
    _next(session_id, now, facts)
    if asks and paths.turn_moment(session_id).exists():
        paths.touch(paths.turn_moment(session_id), now)
    return said


@_harmless
def prompted(session_id: str, text: str = "") -> str:
    """The prompt hook's, at every prompt of a chat held to a list: time its turn from here, keep what the principal typed
    (`text`; "" for a prompt they did not), and give the turn the rule it is held to. One whose project is stopped, waits or
    has no step left, or whose index lists it as paused or completed, does what the prompt asks and no more."""
    from synthesis import approvals
    now = time.time()
    _next(session_id, now)
    line, run, where = _mine(session_id)
    if line is None:
        status, bounded = _entry(where) if where else ("", False)
        return f"{where.name} is {status} in its index. {ONLY}" if bounded and status not in ("", "active") else ""
    _timed(line, session_id, now, approvals.CODE.sub("<code>", text)[:TYPED_CUT], goes=True)
    if line.lacks:
        return ""
    facts = look(line, now)
    _next(session_id, now, facts)
    if facts["why"]:
        return stopped(line, facts, run) if text else f"{line.name} is stopped: {facts['why']}. {ONLY}"
    if facts["waiting"] or not facts["left"]:
        return (f"Every open step of {line.name} waits. " if facts["left"] else f"Every step of {line.name} has its end. ") + ONLY
    free = [re.sub(r"[*_`]", "", text).split()[:5] for text in facts["left"] if not WAITS.search(text)][:4]
    more = len(facts["left"]) - len(free)
    return (f"Open steps of {line.name}: {'; '.join(' '.join(step).rstrip('.,:;') for step in free)}" + (f"; and {more} more" if more else "")
            + ". Do what this prompt asks; else only a listed step. What turns up gets one line and no work. End by naming the step this "
            "turn closed, or say none closed.")


def _plain(text: str) -> str:
    return " " + " ".join(re.findall(r"[^\W_]+", text.casefold())) + " "


def accept(line, words: str) -> str:
    """Hold a project to its list and date as they stand now, on words the principal typed in one of its chats on this
    Mac: for a stopped one, typed after the question was put to them, or, naming one of its answers, after the stop
    began. Returns the line that says so in the record."""
    facts, now = look(line), time.time()
    if line.due and facts["today"] > line.due and facts["left"]:
        raise ValueError(f"its date, {day(line.due)}, has passed: write the new one on the Due line first")
    if facts["why"] and not facts["asked"] and not ANSWERS.search(words):
        raise ValueError(f"they have not been asked yet: end a reply with the one message, which closes with: {ASKS}")
    after = (facts["asked"] or facts["since"]) if facts["why"] else 0
    if not _plain(words).strip() or not any(when > after and _plain(words) in _plain(text) for when, _, text in facts["kept"].get("typed") or []):
        raise ValueError("those words are in no prompt the principal typed in this project's chats on this Mac"
                         + (" since it stopped" if facts["why"] else "") + ": quote theirs, word for word, or ask")
    left, due = len(facts["left"]), str(line.due or "")
    _change(line, lambda kept: {**kept, "said_at": now, "low": left, "low_at": now, "steps": len(line.steps), "due": due, "asked": 0, "flagged": []})
    stamp = datetime.fromtimestamp(now).astimezone().isoformat(timespec="minutes")
    return "" if line.runs else f"**Accepted:** {stamp}, {len(line.steps)} steps, due {due}: \"{' '.join(words.split())[:200]}\""


# ---- the turn's end, and a wake -------------------------------------------------------------------------------------

@_harmless
def turn_end(payload: dict, sent: bool = False) -> str:
    """Why this turn goes back, once in a chain of them (`sent`: it did already): its project is stopped and the reply does
    not bring the principal the question; its list grew or its date moved with no word of theirs; hours of work closed
    nothing, once for each `BACK`; or it has an end and no finish line, asked for once a day. Else ""."""
    session_id, now = paths.session_id(payload), time.time()
    _next(session_id, now)
    line, run, _ = _mine(session_id)
    if line is None:
        return ""
    if line.lacks:
        if sent or now - float(paths.read_json(_file(line)).get("told") or 0) < DAY or _contributes(line, session_id):
            return ""
        _change(line, lambda kept: {**kept, "told": now})
        return missing(line)
    _timed(line, session_id, now)
    facts = look(line, now)
    if facts["why"] and _plain(ASKS) in _plain(str(payload.get("last_assistant_message") or "")):
        _change(line, lambda kept: {**kept, "asked": now})
        return ""
    if sent:
        return ""
    if facts["why"]:
        spoke = any(when > facts["asked"] for when, where, _ in facts["kept"].get("typed") or [] if where == session_id)
        return "" if facts["asked"] and now - facts["asked"] < DAY and not spoke else stopped(line, facts, run)
    seen, back = [len(line.steps), str(line.due)], []
    if grown(line, facts) and facts["kept"].get("flagged") != seen:
        _change(line, lambda kept: {**kept, "flagged": seen})
        back.append(grown(line, facts))
    if _crossed(line, facts):
        back.append(astray(line, facts))
    if back:
        running(session_id)
    return "\n\n".join(back)


@_harmless
def shown(session_id: str) -> str:
    """The line of the chat's project for the person, at the end of a turn: once a day, when a step closed, something shipped
    or the project stopped, and at each hour of work that closed nothing. So they see what the work has come to without
    asking for it."""
    line, *_ = _mine(session_id)
    if line is None or line.lacks:
        return ""
    facts = look(line)
    news = [str(facts["today"]), facts["closed"], len(line.steps), bool(facts["why"]), facts["kept"].get("shipped", ""), int(facts["spent"] // HOUR)]
    if facts["kept"].get("shown") == news:
        return ""
    _change(line, lambda kept: {**kept, "shown": news})
    return sentence(line, facts)


def refusal(plan) -> str:
    """Why an unattended run may not start or go on: no finish line, a stop, or a list longer than the principal's. Else ""."""
    line = of_run(plan)
    if line.lacks:
        return missing(line, plan.field("owner session"))
    facts = look(line)
    return stopped(line, facts, plan) if facts["why"] else grown(line, facts)


def held(plan) -> str:
    """What the turn-end check asks of an unattended run whose list is stopped; "" where it is not, or is held as it should be."""
    line = of_run(plan)
    facts = look(line) if not line.lacks else {}
    if not facts.get("why") or facts["asked"] and plan.status == "blocked":
        return ""
    return stopped(line, facts, plan) if not facts["asked"] else (
        f"{line.name} is stopped and the principal has been asked: set Status: blocked in {plan.path}, and start nothing until they answer.")


def idle(prompt: str) -> str:
    """Why a run's scheduled wake starts no turn: the principal has been asked, and nothing goes on without their answer.
    "" for any other prompt. A closed run's wake still runs: it deletes its own schedule."""
    from synthesis import autopilot, board
    found = re.match(re.escape(board.AUTOPILOT_WAKE) + r"(.+?\.md)\. ", prompt.lstrip())
    try:
        plan = autopilot.load(found[1]) if found else None
    except OSError:
        return ""
    if plan is None or plan.status not in autopilot.OPEN:
        return ""
    blockers = [text for done, text in plan.items("blockers") if not done]
    line = of_run(plan)
    facts = look(line) if not line.lacks else {}
    if facts.get("why") and facts["asked"] or plan.status == "blocked" and blockers and all(autopilot.ALERTED.search(text) for text in blockers):
        return "This run waits for the principal's answer, so its scheduled wake starts no turn."
    return ""


# ---- what shipped, and the command ----------------------------------------------------------------------------------

def places(text: str) -> list:
    """(kind, what to look up) for each public address a "Ships to" names, four at most."""
    store = r"(?i)\bapp store\b[^;\n]{0,80}?"
    found = [("App Store", "id=" + key) for key in re.findall(store + r"\b(\d{8,12})\b", text) + re.findall(r"apps\.apple\.com/\S*?\bid(\d+)", text)]
    found += [("App Store", "bundleId=" + key) for key in re.findall(store + r"\b([a-z][\w-]*(?:\.[\w-]+){2,})", text)] if not found else []
    found += [("GitHub", key.rstrip(".")) for key in re.findall(r"(?i)\bgithub(?:\.com/| releases? | )`?([\w.-]+/[\w.-]+)", text)]
    found += [("page", key.rstrip(".,;")) for key in re.findall(r"https?://[^\s<>()\"'`]+", text) if not re.search(r"//(?:apps\.apple|github)\.com/", key)]
    found += [("file", key) for pair in re.findall(r"`((?:~/|/)[^`]+)`|(?:^|[\s(])((?:~/|/)[^\s`)]+)", text) for key in pair if key]
    return list(dict.fromkeys(found))[:4]


def _published(kind: str, key: str, fetch, kept: dict) -> tuple | None:
    """(what, when) for one address; None where nothing is there yet. A page or a file counts from the look that found it."""
    from synthesis.autopilot import _moment
    try:
        if kind == "App Store":
            rows = json.loads(fetch("https://itunes.apple.com/lookup?" + key)).get("results") or []
            return (f"{rows[0]['version']} in the App Store", _moment(rows[0]["currentVersionReleaseDate"])) if rows else None
        if kind == "GitHub":
            row = json.loads(fetch(f"https://api.github.com/repos/{key}/releases/latest"))
            return f"{row['tag_name']} on GitHub", _moment(row["published_at"])
        if kind == "page":
            with contextlib.suppress(UnicodeDecodeError):  # one that is no text is there all the same
                fetch(key)
        elif not os.path.exists(os.path.expanduser(key)):
            return None
    except OSError as exc:
        if getattr(exc, "code", 0) != 404:
            raise
        if kind == "GitHub":
            fetch(f"https://api.github.com/repos/{key}")  # one the public cannot see answers 404 here too: unread, not unshipped
        return None
    what = f"{key}, first seen"
    return what, float(kept["shipped_at"]) if kept.get("shipped") == what else time.time()


def refresh(line, fetch=None) -> None:
    """Read what the public addresses a project ships to show, and keep the newest."""
    if fetch is None:
        from synthesis.doctor import fetch_text as fetch
    kept, found, missed = paths.read_json(_file(line)), [], []
    for kind, key in places(line.ships):
        try:
            found += [published for published in [_published(kind, key, fetch, kept)] if published and published[1]]
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as exc:
            missed.append(f"{kind} {key}: {type(exc).__name__}")
    newest = max(found, key=lambda published: published[1], default=None)
    if places(line.ships):
        _change(line, lambda kept: {**kept, "missed": "; ".join(missed), **({} if missed else {"looked": time.time()}),
                                    **({"shipped": newest[0], "shipped_at": newest[1]} if newest else {})})


def _one(name: str, said: str, fetch) -> int:
    import sys
    from synthesis import autopilot, project
    where = Path(os.path.expanduser(name))
    folder = where if where.is_file() else project.find(name)
    if folder is None:
        print(f"no project {name!r} in the knowledge roots, or more than one: give its folder's full path", file=sys.stderr)
        return 1
    line = of_run(autopilot.load(folder)) if folder.is_file() else of(folder)
    if line is None or line.lacks:
        print(missing(line) if line else f"{folder.name} is a standing project, or is not active: it is held to no finish line. Its list is "
              "worked to the end, and new work comes from the principal alone.")
        return 1
    refresh(line, fetch)
    if said:
        try:
            record = accept(line, said)
        except ValueError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        print(sentence(line, look(line)) + (f"\n\nWrite this under its Due line, in place of an older one, so that a chat on another Mac has it "
                                            f"too:\n{record}" if record else ""))
        return 0
    facts = look(line)
    print("\n\n".join(part for part in (sentence(line, facts), stopped(line, facts) if facts["why"] else grown(line, facts)) if part))
    return 0


def command(name: str = "", said: str = "", fetch=None) -> int:
    """`synthesis finish`: a line for each active project with an end on this Mac, or for the one named, with what its public
    address shows now; with `--said`, the list and the date as they stand, taken on the principal's words."""
    if name:
        return _one(name, said, fetch)
    from concurrent.futures import ThreadPoolExecutor
    from synthesis import project
    lines = [line for root in project.roots() for name, status, _ in entries(root) if status == "active"
             for line in [of(root / "projects" / name)] if line]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda line: refresh(line, fetch), [line for line in lines if not line.lacks]))
    rows = []
    for line in lines:
        if line.lacks:
            rows.append((2, "", f"{line.name}: " + (f"its finish line lacks {', '.join(line.lacks)}" if line.written else "no finish line yet")))
        else:
            facts = look(line)
            rows.append((0 if facts["why"] else 1, str(facts["due"]), sentence(line, facts)))
    stops, none = (sum(row[0] == kind for row in rows) for kind in (0, 2))
    print(f"{len(rows)} active project(s) with an end" + (f", {stops} stopped" if stops else "") + (f", {none} with no finish line to read" if none else ""))
    print("".join(f"- {text}\n" for _, _, text in sorted(rows)), end="")
    return 0
