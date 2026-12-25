#!/usr/bin/env python3
"""Sync watermarks: per surface and per read target, the last MOMENT actually written.

A window anchored on when the previous run executed cannot see its own holes,
and a watermark that only knows the day cannot see the hours: on 2026-09-01 a
DM read at 09:15 counted as current all day, and at 17:51 the agent called a
question unanswered that had been answered at 09:27. So:

* a watermark is an ISO-8601 moment, the last one actually written, never the
  last attempted; `window` prints the epoch `oldest` a read call takes beside
  human-readable bounds (a window is computed, never typed);
* a surface may carry one watermark per declared target (a channel, a DM, a
  mailbox), and once it does, a surface-level advance is refused unless
  `--surface-level` asserts whole-surface coverage (2026-09-01: a wholesale
  advance on the Chat surface claimed coverage no per-space read backed);
* `begin` stamps a run and `status --since run` blocks on every declared
  surface or target this run did not re-read; the store only knows what has
  been written, so status refuses an empty declared set;
* a watermark advances only after a successful write, never backwards, never
  into the future; a gap that cannot close is deferred with a reason, for one day;
* a close written after the day it closes begins with `--cutoff`: its windows end at
  that day's cutoff, and its gate asks of each target a read through the cutoff,
  recorded in this run (2026-11-24: a close written the next morning read every
  target through the day and was held stale against the morning's run start).
A read through the harness's own connectors advances like any other: no token
or receipt is required (2026-10-01: requiring them stopped every bookmark).

    sync_watermark.py begin   --workspace W [--label L] [--cutoff YYYY-MM-DD|TS]
    sync_watermark.py window  --workspace W --surface S [--target T]
    sync_watermark.py advance --workspace W --surface S --through TS [--target T ...] [--surface-level]
                              [--coverage FILE]   (required for a local message store: imessage, whatsapp;
                                                   and for linkedin and messenger, whose lists are read only as far
                                                   as they scrolled)
    sync_watermark.py defer   --workspace W --surface S [--target T] --reason TEXT
    sync_watermark.py status  --workspace W --surface S ... [--target S:T ...] [--targets-from FILE]
                              [--since run|TS] [--max-age 4h]

TS is ISO-8601 (naive means local), epoch seconds as `window` prints them
(1789397434) or as Slack's ts carries them (1789397434.123456; the fraction is
dropped, never rounded up), `now`, or YYYY-MM-DD meaning complete through the
END of that day, which is refused until that day is over. The store keeps
ISO-8601 to the second with an offset, so `window`'s `latest=` is `advance`'s `--through`.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

DEFERRAL_MAX_AGE = timedelta(days=1)  # an indefinite silence is how a gap becomes furniture
# Stores read on this Mac hold only what their app last synced, so their watermark moves no further than the reader
# read (its coverage.through). 2026-10-26: a quit WhatsApp's store held messages only to Sat 07:26, its watermark was
# advanced by hand to the window's end, 20:45, and nothing in between was ever read.
# LinkedIn's conversation list and Messenger's chat list are the same kind of source: each loads as it scrolls, so a
# read covers only as far back as it was scrolled, and `linkedin_messages.py` and `messenger_messages.py` state that reach.
LOCAL_STORES = frozenset({"messages", "imessage", "whatsapp", "sms", "linkedin", "messenger"})
OWN_READ_SURFACES = LOCAL_STORES | {"slack", "gchat", "email"}
_EPOCH = re.compile(r"\A([1-9]\d{9})(?:\.\d+)?\Z")  # ten digits, no leading zero
_EPOCH_MS = re.compile(r"\A[1-9]\d{12}\Z")
ACCEPTED = ("ISO-8601 such as 2026-09-14T09:15:00-04:00, YYYY-MM-DD for complete through the END of "
            "that day, Unix epoch seconds as `window` prints them (1789397434) or as Slack's ts carries "
            "them (1789397434.123456), or 'now'")


def now_local() -> datetime:
    return datetime.now().astimezone().replace(microsecond=0)


def parse_moment(text: str, now: datetime) -> datetime:
    raw = str(text).strip()
    if raw.lower() == "now":
        return now.replace(microsecond=0)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        try:
            end = datetime.combine(date.fromisoformat(raw) + timedelta(days=1), datetime.min.time())
            return end.replace(tzinfo=now.tzinfo)
        except ValueError:
            pass
    epoch = _EPOCH.fullmatch(raw)
    if epoch:
        return datetime.fromtimestamp(int(epoch.group(1)), tz=now.tzinfo)
    if _EPOCH_MS.fullmatch(raw):
        raise ValueError(f"not a timestamp: {text!r}: thirteen digits reads as epoch milliseconds; "
                         f"pass epoch seconds ({raw[:10]}) (use {ACCEPTED})")
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"not a timestamp: {text!r} (use {ACCEPTED})") from exc
    return (moment if moment.tzinfo else moment.replace(tzinfo=now.tzinfo)).replace(microsecond=0)


def since_moment(text: str, zone) -> datetime:
    """The first moment a reader's --since names: a day (YYYY-MM-DD) is its midnight in `zone`, any other value ISO-8601
    with its offset. A value that names no real day or moment raises ValueError (2026-11-14: `2026-11-41`, compared as
    text, made any read complete)."""
    raw = str(text).strip()
    try:
        moment = (datetime.combine(date.fromisoformat(raw), datetime.min.time()).replace(tzinfo=zone)
                  if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw) else datetime.fromisoformat(raw.replace("Z", "+00:00")))
    except ValueError:
        moment = None
    if moment is None or moment.tzinfo is None:
        raise ValueError(f"--since is a day (YYYY-MM-DD) or a moment with its offset (ISO-8601), got {text!r}")
    return moment


def parse_duration(text: str) -> timedelta:
    compact = re.sub(r"\s+", "", str(text).lower())
    parts = re.findall(r"(\d+)([dhm])", compact)
    if not parts or "".join(n + u for n, u in parts) != compact:
        raise ValueError(f"not a duration: {text!r} (use forms like 90m, 4h, 1d12h)")
    return sum((int(n) * {"d": timedelta(days=1), "h": timedelta(hours=1), "m": timedelta(minutes=1)}[u]
                for n, u in parts), timedelta())


def stamp(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def human(moment: datetime) -> str:
    """To the second: a refusal that sets two moments side by side must show two times."""
    return moment.astimezone().strftime("%a %Y-%m-%d %H:%M:%S %Z")


def span(delta: timedelta) -> str:
    minutes = int(delta.total_seconds()) // 60
    days, hours, minutes = minutes // 1440, minutes % 1440 // 60, minutes % 60
    return " ".join(f"{n}{u}" for n, u in ((days, "d"), (hours, "h"), (minutes, "m")) if n) or "0m"


def _stored(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def store_path(workspace: str, home: Path | None = None) -> Path:
    if not workspace.strip():
        raise ValueError("--workspace is empty (an unset variable?); a store names its workspace")
    home = home or Path(os.environ.get("SYNTHESIS_HOME") or Path.home() / ".synthesis" / "v5")
    return home / "sync-watermarks" / ("".join(c for c in workspace if c.isalnum() or c in "-_") + ".json")


def load(workspace: str, home: Path | None = None, reference: datetime | None = None) -> dict:
    try:
        data = json.loads(store_path(workspace, home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {"schema": 2, "run": data.get("run"), "surfaces": data.get("surfaces") or {},
            "deferrals": data.get("deferrals") or {}}


@contextlib.contextmanager
def _folder(path: Path):
    """The store's folder, open. A harness's sandbox lets an agent's shell write there, so what is done in it goes by name
    in the folder itself: no link the shell puts there, or in its place, leads this script to another file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    folder = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        yield folder
    finally:
        os.close(folder)


def _opened(name: str, folder: int):
    """A file in that folder, open to write over what it holds. It is not emptied: a lock is held on it."""
    for left in (2, 1, 0):
        try:
            return open(os.open(name, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o666, dir_fd=folder), "w", encoding="utf-8")
        except FileNotFoundError:  # macOS says so to one of two that make a file at once by its name in an open folder
            if not left:
                raise


def save(workspace: str, data: dict, home: Path | None = None) -> None:
    path = store_path(workspace, home)
    tmp = f".{path.name}.{os.getpid()}.tmp"
    with _folder(path) as folder:
        with _opened(tmp, folder) as made:
            made.truncate(0)
            made.write(json.dumps(data, indent=2, sort_keys=True) + "\n")
        os.replace(tmp, path.name, src_dir_fd=folder, dst_dir_fd=folder)


@contextlib.contextmanager
def held(workspace: str, home: Path | None = None):
    """The store, read and written back under a lock, so one writer at a time changes it. Without it two workers
    each rewrote the whole file from their own reading, and 27 of 632 advances vanished though each had printed
    `moved: true` (2026-11-11). A change that raises writes nothing."""
    path = store_path(workspace, home)
    with _folder(path) as folder, _opened(f".{path.name}.lock", folder) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load(workspace, home)
        yield data
        save(workspace, data, home)


def _entry(data: dict, surface: str, target: str | None = None) -> dict:
    entry = data["surfaces"].get(surface) or {}
    return entry if target is None else (entry.get("targets") or {}).get(target) or {}


def _key(surface: str, target: str | None = None) -> str:
    return surface if target is None else f"{surface}:{target}"


def read_start(data: dict, surface: str, target: str | None):
    through = _stored(_entry(data, surface, target).get("through"))
    if through:
        return through, "own watermark"
    # An unread inbox or message store can contain work older than a whole-service read.
    if target is None or surface in OWN_READ_SURFACES or target in LOCAL_STORES:
        return None, None
    through = _stored(_entry(data, surface).get("through"))
    return (through, "surface watermark (target never read alone)") if through else (None, None)


def _checked(target: str | None) -> str | None:
    """One target is one id. Whitespace or a comma means several ids joined into one string (2026-10-21:
    six Slack channel ids joined by spaces were stored as one target, with exit 0 and no warning)."""
    if target is not None and (not target.strip() or re.search(r"[\s,]", target)):
        raise ValueError(f"a target is one id with no spaces or commas, got {target!r}; pass --target once per id")
    return target


def begin(workspace: str, label: str = "", now: datetime | None = None, home: Path | None = None,
          cutoff: str | None = None) -> dict:
    """Stamp the run. A cutoff (a day, meaning its last second, or a moment) makes it a run for a logical day that is
    over: its windows end there, and its gate asks of each target a read through it, recorded in this run."""
    moment = now or now_local()
    end = None
    if cutoff is not None:
        raw = str(cutoff).strip()
        last = datetime.combine(date.fromisoformat(raw), time(23, 59, 59)) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw) else None
        # a day's last second, with that day's own offset on this Mac's clock (a close across a change of clocks), or
        # in the zone of a clock the caller gives
        end = parse_moment(raw, moment) if last is None else last.astimezone() if now is None else last.replace(tzinfo=moment.tzinfo)
        if end > moment:
            raise ValueError(f"the logical day's cutoff {human(end)} has not come: a cutoff closes a day that is over; "
                             "a close of today begins without one")
    with held(workspace, home) as data:
        data["run"] = {"started_at": stamp(moment), "label": label.strip(), **({"cutoff": stamp(end)} if end else {})}
    return {"started_at": stamp(moment), "label": label.strip(), "human": human(moment), "cutoff": stamp(end) if end else None}


def window(workspace: str, surface: str, target: str | None = None, now: datetime | None = None,
           home: Path | None = None) -> dict:
    data = load(workspace, home)
    cutoff = _stored((data.get("run") or {}).get("cutoff"))
    clock = now or now_local()
    moment = min(clock, cutoff) if cutoff else clock  # a run for a logical day reads to its cutoff
    through, source = read_start(data, surface, _checked(target))
    label = surface if target is None else f"{surface} (target {target})"
    oldest = int(through.timestamp()) if through else None
    said = (f"{label}: read through {human(through)}, past the logical day's cutoff {human(moment)}: nothing of that day "
            f"is left to read; record this run's read with advance --through {int(moment.timestamp())}"
            if cutoff and through and through >= moment else
            f"{label}: {human(through)} → {human(moment)} ({span(moment - through)})" if through else
            f"{label}: no watermark yet → read to the workspace's backfill bound and state that bound")
    return {"surface": surface, "target": target, "to": stamp(moment), "to_epoch": int(moment.timestamp()),
            "latest": int(moment.timestamp()), "from": stamp(through) if through else None,
            "from_epoch": oldest, "oldest": oldest, "source": source if through else None,
            "bootstrap": through is None, "span": span(moment - through) if through and through <= moment else None,
            "cutoff": stamp(cutoff) if cutoff else None,
            "human": said + (f" (to the logical day's cutoff, run begun {human(_stored(data['run']['started_at']))})"
                             if cutoff and not (through and through >= moment) else "")}


def _store_reach(surface: str, targets: list, coverage, moment: datetime) -> datetime | None:
    """How far a local message store's watermark may move: its reader's coverage.through. None for other surfaces
    advanced without coverage."""
    local = surface in LOCAL_STORES or any(t in LOCAL_STORES for t in targets)
    if isinstance(coverage, dict) and "inbox" in coverage and list(targets) != [coverage["inbox"]]:
        raise ValueError(f"this coverage is the read of {coverage['inbox'] or 'an inbox it does not name'}: advance it with "
                         f"--target {coverage['inbox'] or '<the inbox read>'} alone; an inbox moves only on its own read")
    if coverage is None:
        if local:
            raise ValueError(f"{_key(surface, ','.join(targets) or None)} is a local message store: it moves only as far "
                             "as its reader read. Pass --coverage with the reader's output (its coverage.through caps "
                             "the watermark)")
        return None
    if local and len(targets) > 1:
        raise ValueError("one coverage covers one store: advance each local message store with its own reader's coverage")
    found = coverage.get("coverage", coverage) if isinstance(coverage, dict) else None
    reach = found.get("through") if isinstance(found, dict) else None
    if not reach:
        raise ValueError("the reader's coverage has no `through`: gaps or pages remain, so finish the window first")
    return parse_moment(str(reach), moment).astimezone(moment.tzinfo)  # stored in local time, like the rest


def advance(workspace: str, surface: str, through: str, targets=(), now: datetime | None = None,
            home: Path | None = None, surface_level: bool = False, coverage=None) -> dict:
    """Record a successful write; never backwards, never into the future, and a local message store never past
    what its reader read."""
    moment = now or now_local()
    targets = [_checked(t) for t in targets]  # every id before anything is written
    new = parse_moment(through, moment)
    reach = _store_reach(surface, targets, coverage, moment)
    capped = reach is not None and new > reach
    new = min(new, reach) if reach is not None else new
    if new > moment:
        hint = (" (a bare date means complete through the END of that day; pass the moment you read)"
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(through).strip()) else "")
        raise ValueError(f"refusing a future watermark: {through} is {human(new)}, after {human(moment)}{hint}")
    with held(workspace, home) as data:
        cutoff = _stored((data.get("run") or {}).get("cutoff"))
        entry = data["surfaces"].setdefault(surface, {})
        entry.setdefault("targets", {})
        if not targets and entry["targets"] and not surface_level:
            raise ValueError(f"{surface} carries per-target watermarks ({len(entry['targets'])}); a surface-level "
                             "advance would claim coverage no target read backs. Advance the targets you read, or "
                             "pass --surface-level to assert whole-surface coverage")
        slots = [(t, entry["targets"].setdefault(t, {})) for t in targets] if targets else [(None, entry)]
        rows = []
        for target, slot in slots:
            old = _stored(slot.get("through"))
            if old is not None and new < old and cutoff is not None and new >= cutoff:  # a close's read, the store past it
                slot["read_at"] = stamp(moment)
                rows.append({"key": _key(surface, target), "moved": False, "received": True, "through": stamp(old),
                             "detail": f"kept at {human(old)}, past the cutoff; recorded as this run's read through it"})
                continue
            if old is not None and new < old:
                rows.append({"key": _key(surface, target), "moved": False, "through": stamp(old),
                             "detail": f"refused: {human(new)} is behind the recorded {human(old)}"})
                continue
            slot.update(through=stamp(new), updated_at=stamp(moment))
            data["deferrals"].pop(_key(surface, target), None)  # a write spends the deferral
            rows.append({"key": _key(surface, target), "moved": True, "through": stamp(new),
                         "detail": f"advanced to the store's reach, not {through}: the reader read no further" if capped
                         else "advanced"})
    return {"surface": surface, "through": stamp(new), "entries": rows, "moved": all(r["moved"] for r in rows),
            "recorded": all(r["moved"] or r.get("received") for r in rows)}


def defer(workspace: str, surface: str, reason: str, target: str | None = None,
          now: datetime | None = None, home: Path | None = None) -> dict:
    if not reason.strip():
        raise ValueError("a deferral requires a reason")
    _checked(target)
    moment = now or now_local()
    with held(workspace, home) as data:
        data["deferrals"][_key(surface, target)] = {"reason": reason.strip(), "deferred_at": stamp(moment)}
    return {"key": _key(surface, target), "deferred_at": stamp(moment)}


def received(slot: dict):
    """When a read of this slot was last recorded: its last advance, or a close's read through its cutoff."""
    return max(filter(None, (_stored(slot.get("updated_at")), _stored(slot.get("read_at")))), default=None)


def _judge(data: dict, key: str, through, moment: datetime, since, max_age, cutoff=None, read=None) -> dict:
    deferral = data["deferrals"].get(key) or {}
    at = _stored(deferral.get("deferred_at"))
    live = at is not None and moment - at <= DEFERRAL_MAX_AGE and (since is None or at >= since)  # this run's, not an earlier one's
    fresh = through is not None and (since is None or through >= since) and (max_age is None or moment - through <= max_age)
    if cutoff is not None:  # a run for a logical day: covered through its cutoff, and read in this run
        fresh = through is not None and through >= cutoff and read is not None and read >= since
    state = "current" if fresh else ("deferred" if live else ("missing" if through is None else "stale"))
    return {"key": key, "through": stamp(through) if through else None, "state": state,
            "blocking": state in ("missing", "stale"), "deferral_reason": deferral.get("reason") if live else None,
            "stale_deferral": bool(at and not live)}


def status(workspace: str, surfaces=(), targets: dict | None = None, *, since=None, max_age=None,
           now: datetime | None = None, home: Path | None = None) -> dict:
    moment = now or now_local()
    data = load(workspace, home)
    targets = targets or {}
    names = sorted(set(surfaces) | set(targets))
    if not names:
        raise ValueError("status requires the declared surface set: every surface with --surface and every "
                         "target with --target or --targets-from; an empty set cannot vouch for a ritual")
    bound_source, cutoff = "explicit", None
    if since == "run" or (since is None and max_age is None):
        since, bound_source = _stored((data.get("run") or {}).get("started_at")), "run"
        cutoff = _stored((data.get("run") or {}).get("cutoff"))
        if since is None:
            raise ValueError("status needs a freshness bound: --since run (after `begin`), --since <moment>, "
                             "or --max-age <duration>")
    rows, blocking = [], []
    for surface in names:
        surface_row = _judge(data, surface, _stored(_entry(data, surface).get("through")), moment, since, max_age,
                             cutoff, received(_entry(data, surface)))
        target_rows = [_judge(data, _key(surface, t), _stored(_entry(data, surface, t).get("through")),
                              moment, since, max_age, cutoff, received(_entry(data, surface, t))) for t in targets.get(surface, [])]
        if target_rows and surface_row["state"] != "deferred":
            blocked = [t["key"] for t in target_rows if t["blocking"]]
            throughs = [t["through"] for t in target_rows]
            surface_row.update(state="stale" if blocked else "current", blocking=bool(blocked),
                               through=min(throughs) if all(throughs) else None)
            blocking += blocked
        elif surface_row["blocking"]:
            blocking.append(surface)
        rows.append({**surface_row, "targets": [dict(t, state="deferred", blocking=False) for t in target_rows] if surface_row["state"] == "deferred" else target_rows})
    return {"workspace": workspace, "as_of": stamp(moment), "since": stamp(since) if since else None,
            "bound_source": bound_source, "cutoff": stamp(cutoff) if cutoff else None, "surfaces": rows, "blocking": blocking}


def parse_targets(entries, path: str | None) -> dict:
    pairs = [e.split(":", 1) if ":" in e else [e, ""] for e in entries or []]
    if path:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(payload, dict) and all(isinstance(v, list) for v in payload.values()):
            pairs += [[s, str(t)] for s, ids in payload.items() for t in ids]
        elif isinstance(payload, list) and all(isinstance(e, str) for e in payload):
            pairs += [e.split(":", 1) if ":" in e else [e, ""] for e in payload]
        else:
            raise ValueError('--targets-from expects {"surface": ["id", ...]} or ["surface:id", ...]')
    declared: dict = {}
    for surface, target in pairs:
        if not surface.strip() or not target.strip():
            raise ValueError(f"a target needs the form surface:id, got {surface}:{target}")
        _checked(target.strip())
        declared.setdefault(surface.strip(), [])
        if target.strip() not in declared[surface.strip()]:
            declared[surface.strip()].append(target.strip())
    return declared


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    moment_help = "ISO-8601, YYYY-MM-DD (END of that day), epoch seconds as `window` prints them or Slack's ts, or now"
    for name in ("begin", "window", "advance", "defer", "status"):
        p = sub.add_parser(name)
        p.add_argument("--workspace", required=True)
        p.add_argument("--json", action="store_true")
        if name == "begin":
            p.add_argument("--label", default="")
            p.add_argument("--cutoff", help="the logical day a close covers, YYYY-MM-DD (its last second), or a moment: "
                           "for a day that is over")
        if name in ("window", "advance", "defer"):
            p.add_argument("--surface", required=True)
        if name in ("window", "defer"):
            p.add_argument("--target")
        if name == "advance":
            p.add_argument("--through", required=True, help=moment_help)
            p.add_argument("--target", action="append", default=[])
            p.add_argument("--surface-level", action="store_true")
            p.add_argument("--coverage", help="the reader's output (JSON); required for imessage, whatsapp, "
                           "linkedin and messenger, whose watermark stops at its coverage.through")
        if name == "defer":
            p.add_argument("--reason", required=True)
        if name == "status":
            p.add_argument("--surface", action="append", default=[])
            p.add_argument("--target", action="append", default=[], help="surface:id, repeatable")
            p.add_argument("--targets-from", help='JSON: {"surface": ["id"]} or ["surface:id"]')
            p.add_argument("--since", help=moment_help + ", or run (the last begin)")
            p.add_argument("--max-age", help="90m, 4h, 1d")
    args = parser.parse_args(argv)
    try:
        if args.command == "begin":
            result = begin(args.workspace, args.label, cutoff=args.cutoff)
        elif args.command == "window":
            result = window(args.workspace, args.surface, args.target)
        elif args.command == "advance":
            coverage = json.loads(Path(args.coverage).read_text(encoding="utf-8")) if args.coverage else None
            result = advance(args.workspace, args.surface, args.through, tuple(args.target),
                             surface_level=args.surface_level, coverage=coverage)
        elif args.command == "defer":
            result = defer(args.workspace, args.surface, args.reason, args.target)
        else:
            moment = now_local()
            since = None if not args.since else ("run" if args.since.strip() == "run" else parse_moment(args.since, moment))
            result = status(args.workspace, args.surface, parse_targets(args.target, args.targets_from), since=since,
                            max_age=parse_duration(args.max_age) if args.max_age else None, now=moment)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json or args.command in ("advance", "defer"):
        print(json.dumps(result, indent=2))
    elif args.command == "begin":
        print(f"run started {result['human']}" + (f" ({result['label']})" if result["label"] else "")
              + (f", for the logical day through {human(_stored(result['cutoff']))}" if result["cutoff"] else ""))
    elif args.command == "window":
        print(result["human"])
        print(f"oldest={result['oldest']} latest={result['latest']}" if result["oldest"] else f"latest={result['latest']}")
    else:
        print(f"gate: each read through {human(_stored(result['cutoff']))}, the logical day's cutoff, and recorded in this "
              f"run (since {human(_stored(result['since']))})") if result["cutoff"] else None
        for row in result["surfaces"]:
            for item in [row] + [t for t in row["targets"] if t["state"] != "current"]:
                note = (f" ({item['deferral_reason']})" if item["deferral_reason"]
                        else " (deferral expired)" if item["stale_deferral"] else "")
                print(f"  {'BLOCKING' if item['blocking'] else item['state']:9} {item['key']:30} "
                      f"through {item['through'] or 'never'}{note}")
        if result["blocking"]:
            print(f"{len(result['blocking'])} not re-read this run: {', '.join(result['blocking'])}. Read each now, "
                  "or record a reason with `defer`. A gap in prose is not a closed gap.")
    return 1 if args.command == "status" and result["blocking"] else (2 if args.command == "advance" and not result["recorded"] else 0)


if __name__ == "__main__":
    sys.exit(main())
