"""Autopilot: the turn-end check for a delegated run, and the plan reader it uses (R6).

A run is one markdown plan file in the project (R6.1). `engage` records which
plan this session owns; at turn end `evaluate()` reads only that plan. When the
plan is running and the turn ended without the next step, it asks for one of
three things: continue the next open checklist item, record a blocker and
alert the principal, or close honestly (R6.4). Nothing sends a run past its own
list: when every item left waits on a person, the run ends. When the list is
stopped (`finish`: three days with no step closed and nothing shipped, or its
date), it asks for the one message to bring the principal, and holds the run
until they answer. It asks at most three times in a row for a plan, and returns
None on any error, because a turn-end check that fails closed asks for another
turn forever.

The commands an agent runs by hand (engage, status, cycle, close, alert,
wake-prompt, takeover) live in the skill: python3 -S
<runtime>/skills/synthesis-autopilot/scripts/autopilot_cli.py <command> --help
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from synthesis import paths

OPEN = ("running", "waiting", "blocked", "paused")
CLOSED = ("done", "incomplete", "cancelled")
SHORT_HORIZONS = ("turn", "sitting", "session")
FIRST_WAKE_GRACE = 3600
MAX_PLAN_BYTES = 4 << 20

FIELD = re.compile(r"^\**([A-Za-z][A-Za-z ]{1,30}?)\**\s*:\**\s*(.*?)\s*$")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+\[([ xX])\]\s+(.*?)\s*$")
LIST = re.compile(r"^\s*[-*+]\s+(?:\[([ xX])\]\s+)?(.*?)\s*$")
EVIDENCE = re.compile(r"\s(?:[—–]|--)\s+\S")
STOPPED = re.compile(r"\b(deleted|stopped|ended|cancelled|canceled|removed)\b", re.I)
ABSENCE = re.compile(r"\b(not (?:available|supported|installed|possible)|unavailable|unsupported|no way to|"
                     r"cannot (?:run|reach|access|schedule|call|connect|install|use|find|wake))\b", re.I)
WHEN = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?")
ALERTED = re.compile(r"\balerted\s+(" + WHEN.pattern + ")", re.I)


# ---- the plan file ----------------------------------------------------------

def _visible_lines(text: str) -> list[str]:
    """Lines outside HTML comments and fenced blocks: examples there never count."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    lines, fence = [], ""
    for line in text.splitlines():
        marker = line.lstrip()[:3]
        if marker in ("```", "~~~"):
            fence = "" if fence == marker else (fence or marker)
            continue
        if not fence:
            lines.append(line)
    return lines


def _names(labels: list) -> str:
    return ", ".join(labels[:10]) + (f" and {len(labels) - 10} more" if len(labels) > 10 else "")


def delivery_groups(rows):
    """One classification for the checklist at a wake and the project backlog before a build."""
    groups = {key: {} for key in ("ready", "field", "separate", "wait")}
    priority = {"critical": [], "unblocks": []}
    missing, seen = [], set()
    for key, text in rows:
        mark = re.fullmatch(r"\[(ready|field|separate|wait):\s*([^\[\]]+)\]\s+(\S.*)", text, re.I)
        if not key or key in seen or not mark or not mark[2].strip():
            missing.append(key)
        else:
            groups[mark[1].lower()].setdefault(mark[2].strip(), []).append(key)
            for tag in priority:
                if mark[1].lower() != "wait" and mark[3].startswith(f"[{tag}] "):
                    priority[tag].append(key)
        seen.add(key)
    return groups, priority, missing


class Plan:
    """The header fields (before the first `## `) and the sections of a plan file."""

    def __init__(self, path: Path, text: str):
        self.path, self.text = Path(path), text
        self.fields: dict[str, str] = {}
        self.sections: dict[str, list[str]] = {}
        self._items: dict[str, list[tuple[bool, str]]] = {}
        current = None
        for line in _visible_lines(text):
            if line.startswith("## "):
                current = re.sub(r"\s*\(.*$", "", line[3:]).strip().lower()
                self.sections.setdefault(current, [])
            elif current is not None:
                self.sections[current].append(line)
            elif not line.startswith("#"):
                match = FIELD.match(line.strip())
                if match:
                    self.fields.setdefault(match.group(1).strip().lower(), match.group(2).strip())

    def field(self, name: str) -> str:
        value = self.fields.get(name, "")
        return "" if not value or (value.startswith("<") and value.endswith(">")) else value

    @property
    def status(self) -> str:
        word = re.match(r"[a-z]+", self.field("status").lower())
        return {"canceled": "cancelled"}.get(word.group(0), word.group(0)) if word else ""

    @property
    def status_reason(self) -> str:
        return re.sub(r"^[A-Za-z]+[\s:—–-]*", "", self.field("status")).strip()

    @property
    def title(self) -> str:
        heading = next((l for l in self.text.splitlines() if l.startswith("# ")), "")
        return re.sub(r"^#\s*(Autopilot plan:\s*)?", "", heading).strip() or self.path.stem

    def items(self, section: str) -> list[tuple[bool, str]]:
        """A section's checkbox items, read once per loaded plan: the check reads them several times."""
        if section not in self._items:
            self._items[section] = [(m.group(1) != " ", m.group(2)) for m in map(ITEM.match, self.sections.get(section, [])) if m]
        return self._items[section]

    def open_items(self) -> list[str]:
        return [text for done, text in self.items("checklist") if not done]

    def delivery(self) -> tuple[str, str]:
        """Show the whole cut, including independent work during CI. Labels do not grant authority."""
        rows = self.items("checklist")
        if not any(text.lower().startswith(("[ready:", "[field:", "[separate:", "[wait:")) for _, text in rows):
            return "", ""
        groups, priority, missing = delivery_groups((str(i), text) for i, (done, text) in enumerate(rows, 1) if not done)
        if missing:
            return "review", f"Classify checklist rows {_names(missing)} as ready, field, separate or wait first."
        parts = [f"{tag} {', '.join(ids)}" for tag, ids in priority.items() if ids]
        first = next((ids[0] for ids in priority.values() if ids), "")
        for kind, label in (("ready", "one candidate"), ("field", "field"), ("separate", "separate")):
            if groups[kind]:
                first = first or next(iter(groups[kind].values()))[0]
                parts.append(label + ": " + " / ".join(f"{name} {', '.join(ids)}" for name, ids in groups[kind].items()))
        if first:
            summary = " | ".join(parts)
            if len(summary) > 768:
                return "review", "Read all checklist groups before selecting the combined candidate and independent checks."
            return "ready", f"{rows[int(first)-1][1][:180]} ({summary})"
        return "wait", "Recheck the dependencies before choosing work."

    def next_item(self) -> str:
        if self.status not in ("running", "waiting"):
            return ""
        items = self.open_items()
        return self.delivery()[1] or items[0] if items else ""

    @property
    def long_horizon(self) -> bool:
        word = re.match(r"[a-z-]+", self.field("horizon").lower())
        return bool(word) and word.group(0) not in SHORT_HORIZONS


def load(path) -> Plan:
    path = Path(path)
    with open(path, "rb") as handle:
        return Plan(path, handle.read(MAX_PLAN_BYTES).decode("utf-8", "replace"))


TREE = r"[a-f0-9]{40}(?:[a-f0-9]{24})?"


def _candidate_rows(lines, plan):
    """Respect the checklist boundary of a run. A project backlog can span several sections."""
    rows, errors, seen, today = [], [], set(), set()
    section, day, position = "", datetime.now().date(), 0
    for number, line in enumerate(lines, 1):
        if line.startswith("## "):
            section = re.sub(r"\s*\(.*$", "", line[3:]).strip().lower()
        elif section == "build history" and line.strip():
            parts = line.split()
            try:
                stamp = datetime.strptime(parts[1], "%Y-%m-%d").date()
                if parts[0] != "-" or stamp > day or not re.fullmatch(TREE, parts[2]):
                    raise ValueError
                seen.add(parts[2])
                if stamp == day:
                    today.add(parts[2])
            except (IndexError, ValueError):
                errors.append(f"build history row {number}")
        elif (section == "checklist" if plan else not re.match(r"^(parked|moved out)\b", section)):
            item = ITEM.match(line)
            if item:
                position += 1
            if item and item[1] == " ":
                if item[2].startswith("["):
                    label = re.match(r"\[[^\]]+\]\s+(?:\[(?:critical|unblocks)\]\s+)?([\w-]+)\.\s", item[2])
                    rows.append((label[1] if label else f"#{position}", item[2]))
                else:
                    key, _, task = item[2].partition(" ")
                    rows.append((key.rstrip("."), task.lstrip()))
    return rows, errors, seen, today


def candidate(path: Path, tree="", include=None, reason="") -> dict:
    """Read the project's own open rows. No engagement, repository writes or implicit approval."""
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_PLAN_BYTES + 1)
        if len(data) > MAX_PLAN_BYTES:
            raise ValueError("backlog exceeds the plan reader limit")
        text = data.decode("utf-8")
        lines = _visible_lines(text)
    except (OSError, ValueError) as exc:
        return {"decision": "review", "error": str(exc)}
    plan = Plan(path, text) if any(line.lower().startswith("# autopilot plan:") for line in lines) else None
    rows, errors, seen, today = _candidate_rows(lines, plan)
    groups, priority, missing = delivery_groups(rows)
    ready = {key for ids in groups["ready"].values() for key in ids}
    included = set(include) if include else ready
    if tree and not re.fullmatch(TREE, tree):
        errors.append("use the full source tree ID")
    if plan and plan.status not in ("running", "waiting"):
        decision = "hold"
    elif missing or errors or ready != included:
        decision = "review"
    elif not ready:
        decision = "independent" if groups["field"] or groups["separate"] else ("wait" if rows else "empty")
    elif tree in seen:
        decision = "reuse"
    elif len(today) >= 3:
        decision = "hold"
    elif len(today) == 2 and not reason.strip():
        decision = "explain third"
    else:
        decision = "combine"
    return dict(decision=decision, open=len(rows), today=len(today), review=missing + errors, unclassified=len(missing),
                omitted=sorted(ready - included), outside=sorted(included - ready), tree=tree,
                reason=reason.strip(), **priority, **groups)


def _moment(value: str) -> float | None:
    """The time a value carries, in seconds since the epoch; None when it carries none, or one that cannot be read
    (a date that does not exist, or one too far out to convert), so a crafted stamp never switches a check off."""
    found = WHEN.search(value or "")
    if not found:
        return None
    stamp = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", found.group(0).replace(" ", "T").replace("Z", "+00:00"))
    try:
        return datetime.fromisoformat(stamp).astimezone(timezone.utc).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def _age_seconds(value: str) -> float | None:
    moment = _moment(value)
    return None if moment is None else time.time() - moment


def project_root(plan_path: Path) -> Path | None:
    """The project folder holding the plan: the child of a `projects` folder, else the repository root."""
    parents = list(Path(plan_path).resolve().parents)
    for parent in parents:
        if parent.parent.name == "projects":
            return parent
    return next((p for p in parents if (p / ".git").exists()), None)


def _scratch(real: str) -> bool:
    roots = ["/tmp", "/private/tmp", "/var/folders", "/private/var/folders", os.environ.get("TMPDIR", "")]
    roots = [os.path.realpath(r).rstrip("/") for r in roots if r]
    return "scratchpad" in real.lower() or any(real == r or real.startswith(r + "/") for r in roots)


def _cited(text: str) -> str:
    for pattern in (r"\]\(<?([^)>\s]+)>?\)", r"`([^`]+)`", r"(\S*/\S+|\S+\.(?:md|json|py|csv|tsv|txt|html|ya?ml|log))"):
        found = re.search(pattern, text)
        if found:
            return found.group(1).rstrip(".,;:)")
    return ""


def evidence_problems(plan: Plan) -> list[str]:
    """Each file cited under `## Required evidence` must exist inside the project (R6.5, R9.2)."""
    root = project_root(plan.path)
    root_real = os.path.realpath(root) if root else ""
    problems = []
    for line in plan.sections.get("required evidence", []):
        item = LIST.match(line)
        target = _cited(item.group(2)) if item else ""
        if not target:
            continue
        if re.match(r"[a-z][a-z0-9+.-]*://", target) and not target.startswith("file://"):
            problems.append(f"{target} is a URL, not a file in the project")
            continue
        raw = os.path.expanduser(target[7:] if target.startswith("file://") else target).replace("%20", " ")
        candidates = [Path(raw)] if os.path.isabs(raw) else [plan.path.parent / raw] + ([root / raw] if root else [])
        found = next((c for c in candidates if c.exists()), candidates[0])
        real = os.path.realpath(found)
        inside = bool(root_real) and (real == root_real or real.startswith(root_real + os.sep))
        if not inside and _scratch(real):
            problems.append(f"{target} sits in a scratch or temp folder; move it into the project and cite the new path")
        elif not found.exists():
            problems.append(f"{target} does not exist")
        elif root_real and not inside:
            problems.append(f"{target} is outside the project ({root})")
    return problems


def close_problems(plan: Plan, status: str) -> list[str]:
    """What stands between this plan and an honest close as `status`."""
    problems = []
    if status in ("incomplete", "cancelled"):
        if not plan.status_reason:
            problems.append(f"'Status: {status}' needs the reason after it")
    else:
        criteria = plan.items("completion criteria")
        if not criteria:
            problems.append("it has no completion criteria")
        for done, text in criteria:
            if not done:
                problems.append(f"criterion not met: {text[:90]}")
            elif not EVIDENCE.search(" " + text):
                problems.append(f"criterion checked without evidence after ' — ': {text[:90]}")
        open_items = plan.open_items()
        if open_items:
            problems.append(f"{len(open_items)} checklist item(s) still open, first: {open_items[0][:90]}")
        for done, text in plan.items("standing checklist"):
            item = re.split(r"[:\s]", text, maxsplit=1)[0]
            if done and not EVIDENCE.search(" " + text):
                problems.append(f"standing item {item} is checked without evidence after ' — '")
            elif not done and "waived:" not in text.lower():
                problems.append(f"standing item {item} has no disposition (evidence, or WAIVED: reason)")
        problems += [f"blocker still open: {text[:90]}" for done, text in plan.items("blockers") if not done]
        problems += ["required evidence: " + p for p in evidence_problems(plan)]
    for name in ("continuation", "backstop"):
        value = plan.field(name)
        if value and not value.lower().startswith("none") and not STOPPED.search(value):
            problems.append(f"the {name.capitalize()}: job is not recorded as deleted; delete it, read the deletion "
                            f"back from the harness, and write 'deleted <time>' on that line")
    return problems


# ---- the turn-end check -----------------------------------------------------

def _backstop_problems(plan: Plan) -> list[str]:
    if not plan.long_horizon:
        return []
    backstop = plan.field("backstop")
    if not backstop or backstop.lower().startswith("none"):
        return [f"the horizon is {plan.field('horizon')}, so record a backstop that survives this session "
                f"on the Backstop: line (references/continuation.md)"]
    if "stop:" not in backstop.lower():
        return ["the Backstop: line does not say how to stop it ('stop: ...')"]
    return []


def _continuation_problems(plan: Plan, payload: dict, grace: float) -> list[str]:
    problems = []
    live = bool(payload.get("background_tasks")) or bool(payload.get("session_crons"))
    mechanism = plan.field("continuation")
    if not live:
        if not mechanism or mechanism.lower().startswith("none"):
            problems.append("nothing is recorded that will wake this session (Continuation: line)")
        elif _age_seconds(plan.field("first wake")) is None:
            age = _age_seconds(plan.field("engaged"))
            if age is None or age > grace:
                problems.append(f"the continuation ({mechanism[:80]}) has no observed first wake "
                                f"{int(grace // 60)} minutes after engagement; a listed job is not a job that fires")
    return problems + _backstop_problems(plan)


# Nothing fills a wait: until 5.82.0 this check sent a run whose items all waited to any other work it could find, and
# such work is what kept runs alive for weeks with nothing shipped (the principal's ruling of December 26, 2026).
ALL_WAIT = ("If every item left waits, start nothing else. Where a wake can see the wait end (a build, a review), set Status: "
            "waiting with a 'Waiting on:' line and a continuation that will wake this session. Where it waits on a person, put "
            "all they owe in one ask, record it under ## Blockers, alert the principal and set Status: blocked: the run ends there.")


def turn_end_reason(plan: Plan, payload: dict, settings: dict) -> str | None:
    """The continuation request for this plan at turn end, or None when the turn may end."""
    from synthesis import finish

    status, where = plan.status, plan.path
    if status in CLOSED:
        problems = close_problems(plan, status)
        return (f"Your autopilot plan {where} says {status}, but " + "; ".join(problems)
                + ". Fix these, or close it as incomplete with the reason.") if problems else None
    held = finish.held(plan) if status in ("running", "waiting", "blocked") else ""
    if held:
        return f"Your autopilot plan {where}: {held}"  # a stop holds the whole run, whatever its status
    if status == "blocked":
        blockers = [text for done, text in plan.items("blockers") if not done]
        if not blockers:
            return (f"Your autopilot plan {where} says blocked but lists no open blocker under ## Blockers. Record "
                    f"what blocks the run and alert the principal, or set Status: running and continue.")
        problems = [f"no alert recorded for: {t[:80]}" for t in blockers if "alerted" not in t.lower()]
        problems += [f"no probe recorded for the capability claim: {t[:80]}"
                     for t in blockers if ABSENCE.search(t) and "probe:" not in t.lower()]
        return (f"Your autopilot plan {where} says blocked, but " + "; ".join(problems) + ". Alert the principal "
                "(autopilot_cli.py alert), note 'alerted <time> (<outcome>)' on each blocker, and record "
                "'probe: <command> -> <output>' for any missing capability.") if problems else None
    items = plan.open_items()
    kind, advice = plan.delivery() if items else ("", "")
    if status == "waiting":
        problems = [] if plan.field("waiting on") else ["no 'Waiting on:' line names the external event"]
        if kind in ("ready", "review"):
            problems.append("reconcile the open checklist with this wait before proceeding: " + advice)
        problems += _continuation_problems(plan, payload, float(settings.get("first_wake_grace_seconds", FIRST_WAKE_GRACE)))
        return (f"Your autopilot plan {where} says waiting, but " + "; ".join(problems) + ". Set up the "
                "continuation, or set Status: running and take the next listed item that does not wait. " + ALL_WAIT) if problems else None
    if status != "running" or (payload.get("background_tasks") and kind not in ("ready", "review")):
        return None  # paused by the principal, unknown, or a running task will wake this session
    if kind:
        message = f"Your autopilot plan {where} has {len(items)} open. "
        if kind == "ready":
            message += "Verify scope and prerequisites. Combine compatible work and advance independent checks. "
        message += advice
        if kind == "wait":
            message += " " + ALL_WAIT
    elif items:
        more = f" ({len(items) - 1} more open after it)" if len(items) > 1 else ""
        message = (f"Your autopilot plan {where} still has open items. Continue with the next one now: {items[0]}"
                   f"{more}. If it waits, take the next listed item that does not. {ALL_WAIT}")
    elif plan.items("checklist"):
        message = (f"Every checklist item in your autopilot plan {where} is checked, but Status is still running. "
                   f"Verify the completion criteria, then close it honestly: done, or incomplete with the reason.")
    else:
        message = (f"Your autopilot plan {where} is running but lists no '- [ ]' items under ## Checklist. Write "
                   f"the remaining work there and continue with the first item, or close the run honestly.")
    extra = [] if plan.field("continuation") or not plan.long_horizon else [
        f"no continuation is recorded for a {plan.field('horizon')} horizon"]
    extra += _backstop_problems(plan)
    return message + (" Also: " + "; ".join(extra) + "." if extra else "")


def _pointer_file(session_id: str) -> Path:
    return paths.state() / "autopilot" / (re.sub(r"[^A-Za-z0-9._-]", "_", session_id) + ".json")


def _read_pointer(session_id: str) -> dict:
    return paths.read_json(_pointer_file(session_id))


def _write_pointer(session_id: str, data: dict) -> None:
    paths.write_json(_pointer_file(session_id), data)


def evaluate(payload: dict, config: dict | None = None) -> tuple[str | None, str | None]:
    """(reason to request a continuation, note for the person). Both None on any error."""
    try:
        return _evaluate(payload or {}, config or {})
    except Exception:
        return None, None


def _evaluate(payload: dict, config: dict) -> tuple[str | None, str | None]:
    session = paths.session_id(payload)
    pointer = _read_pointer(session) if session else {}
    if not pointer.get("plan"):
        return None, None
    plan = load(pointer["plan"])
    if plan.field("owner session") != session:
        return None, None  # another session's plan never blocks this one
    settings = config.get("autopilot") or {}
    reason = turn_end_reason(plan, payload, settings)
    if not reason:
        return None, None
    digest = hashlib.sha256(plan.text.encode("utf-8")).hexdigest()
    repeat = bool(payload.get("stop_hook_active")) or pointer.get("digest") == digest
    streak = int(pointer.get("streak") or 0) + 1 if repeat else 1
    limit = int(settings.get("max_continuations", 3))
    _write_pointer(session, {**pointer, "streak": streak, "digest": digest, "at": time.time()})
    if streak > limit:
        note = (f"Autopilot asked this session to continue {plan.path.name} {limit} times in a row, so it is "
                f"letting the session stop. Review the plan: {plan.path}")
        return None, note if streak == limit + 1 else None
    return reason, None


def owned(session_id: str) -> Plan | None:
    """The open run a session owns; None where it has none."""
    pointer = _read_pointer(session_id) if session_id else {}
    plan = load(pointer["plan"]) if pointer.get("plan") else None
    return plan if plan and plan.field("owner session") == session_id and plan.status in OPEN else None


def brief(payload: dict) -> str:
    """One paragraph for session start, including after compaction (R6.3): the run this session owns, and what stops it
    where it is held to its own list. A project's finish line, and its stop, come first in the project's own brief."""
    try:
        from synthesis import finish
        plan = owned(paths.session_id(payload))
        if plan is None:
            return ""
        lead = f"Autopilot run in progress: {plan.path} (Status: {plan.status}). Read the plan before anything else."
        refused = finish.refusal(plan) if finish.of_run(plan).runs else ""
        if refused or plan.status in ("paused", "blocked"):
            return f"{lead} {refused or 'Respect the hold until resolved.'}"
        return lead + f" Next open item: {plan.next_item() if plan.open_items() else 'none; verify and close'}."
    except Exception:
        return ""
