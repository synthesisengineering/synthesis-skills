#!/usr/bin/env python3
"""Backward planning: the latest practical start of each piece of a meeting's work, from when others need it.

The principal asked on 2026-11-30, through the operations seat (R13, requirements 2, 7 and 11), that the rituals plan
backward from when others need the work: scan at least the next week daily and several weeks at the weekly review,
reaching further for the longest known dependency; derive each latest practical start from the decision date, the
readers' reading time, time zones, holidays, review or approval windows and any dependency; recalculate on new
evidence; give each open dependency an owner and a clock; surface a live blocker early, grouped for one decision where
possible; and never nudge twice for the same thing. A meeting booked tomorrow may need a decision today; a board packet
due in three weeks may need a request today. This reads the Chief of Staff's inventory and meeting prep's records
(occurrences.py, readiness.py) and the workspace's working days, and writes only its own schedule: each step's dates
when they change, and each nudge sent.

    lead_times.py plan --store DIR --workspace W --trigger TRIGGER [--days N] [--config PREFS] [--now YYYY-MM-DDTHH:MM]
        [--by SEAT] [--json]
    lead_times.py nudged --store DIR --key OCC --artifact NAME --id ID --to WHO --due TIME --evidence TEXT [common options]

TRIGGER is a ritual's (day-start, day-close, sweep, weekly-review) or invitation or amendment; the weekly review
scans 42 days, every other 7 (--days, at least 7), each extended by the longest known chain of steps. plan prints the
FIRST action with its owner and dated handoff, then LATE, DUE, NUDGE, NUDGED, MOVED, DECISION, STEP and GAP lines. Exit
0; 1 when something is late, due, to nudge, moved or to decide; 2 for a coverage gap or a refusal, said in one line.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
for _root in (Path(__file__).resolve().parents[3], Path(os.environ.get("SYNTHESIS_HOME") or Path.home() / ".synthesis" / "v5") / "current"):
    if (_root / "synthesis" / "rituals.py").is_file():
        sys.path.insert(0, str(_root))
        break
try:
    from synthesis import rituals  # noqa: E402
except ImportError as exc:  # no runtime beside this copy; one that fails otherwise as it loads keeps its traceback
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing ran. Run it from the "
          "installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "synthesis-chief-of-staff" / "scripts"))
import occurrences as inv  # noqa: E402  the inventory, and the journals' format and fold

inv.NAME = "lead_times"
stop = inv.stop
DAILY, WEEKLY = 7, 42
SETTLED = ("done", "verified", "waived")
SELF = ("assistant", "the assistant", "principal", "the principal")  # no nudge goes to the principal's own side
HHMM = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")


def working(day: date, cal: dict) -> bool:
    return day.weekday() in cal["weekdays"] and day.isoformat() not in cal["holidays"]


def earlier(day: date, cal: dict) -> date:
    for _ in range(400):
        day -= timedelta(days=1)
        if working(day, cal):
            return day
    stop("the ritual settings leave no working day in a year: their weekdays and holidays cannot be planned against")


def back(due: datetime, days: int, zone, cal: dict, hours: tuple) -> datetime:
    """The latest start that leaves `days` whole working days of the owner's, in the owner's zone, before `due`: a
    day counts only when its working hours end by the due time."""
    if days <= 0:
        return due
    local = due.astimezone(zone)
    day = local.date()
    if not (working(day, cal) and local >= datetime.combine(day, hours[1], zone)):
        day = earlier(day, cal)
    for _ in range(days - 1):
        day = earlier(day, cal)
    return datetime.combine(day, hours[0], zone)


def hours_of(prefs: dict) -> tuple:
    given = prefs.get("working_hours") if isinstance(prefs.get("working_hours"), dict) else {}
    found = [HHMM.fullmatch(str(given.get(k) or default)) for k, default in (("start", "09:00"), ("end", "17:00"))]
    if not all(found) or found[0].group(0) >= found[1].group(0):
        stop("the preferences' working_hours must be a start before an end, each HH:MM")
    return tuple(time(int(m[1]), int(m[2])) for m in found)


def decay_id(key: list) -> str:
    return "lt-" + hashlib.sha256("|".join(key).encode("utf-8")).hexdigest()[:8]


def steps_of(found: dict, recs: dict, conf: dict, zone, now: datetime, hours: tuple) -> tuple:
    """(each step of each live deliverable, the decisions owed, the steps that cannot be dated, the longest chain)."""
    steps, decisions, undated, longest = [], [], [], None
    for akey in sorted(k for k in recs if not k[3] and not k[4]):
        art, okey = recs[akey], f"{akey[0]}|{akey[1]}"
        r = found[found[okey]["primary"]] if okey in found else None  # the copy that stands for the meeting now
        if not r or art.get("superseded"):
            continue
        if r["attendance"] == "gone":  # perhaps moved past the read: its steps wait until it is found, and it is said
            undated.append(f"{r['title']}, {akey[2]}: the meeting is {r['why']}")
            continue
        if r["attendance"] in ("declined", "cancelled"):
            decisions += [{"occurrence": okey, "artifact": akey[2], "title": r["title"], "why": (
                f"the meeting is {r['attendance']} ({r['last_change']['at'][:10]}): is the {akey[2]} still owed? The principal "
                "decides; nothing is sent or dropped before that")}] if art.get("explicit") else []
            continue
        if r["attendance"] not in ("planned", "conditional") or (r["attendance"] == "conditional" and not art.get("explicit")):
            continue
        anchor = (inv.moment(art["decide_by"], zone) if art.get("decide_by") else inv.moment(r["start"], zone) if not r["all_day"]
                  else datetime.combine(date.fromisoformat(r["start"]), hours[0], zone))
        if inv.moment(r["end"], zone) + (timedelta(days=1) if r["all_day"] else timedelta(0)) <= now:
            continue  # the meeting is over: its work is the debrief's
        readers = ZoneInfo(art.get("zone") or str(zone))
        cal = {"weekdays": set(conf["weekdays"]), "holidays": set(conf["non_working_dates"])}
        delivery = back(anchor, int(art.get("read_days") or 0), readers, {**cal, "holidays": cal["holidays"] | set(art.get("holidays") or [])}, hours)
        prereqs = {k[4]: v for k, v in recs.items() if k[:3] == akey[:3] and k[4] and not k[3]}
        starts, dues = {"meeting": anchor, "delivery": delivery}, {"delivery": delivery}
        owners = {"meeting": "the meeting", "delivery": art.get("promised_by") or "the principal"}

        def start_of(pid: str, path: tuple):
            if pid in starts:
                return starts[pid]
            if pid in path or pid not in prereqs:
                undated.append(f"{r['title']}, {akey[2]}: {path[-1]} comes before {pid}, which " + (
                    "comes before it in turn: a cycle has no date" if pid in path else "no record holds: it has no date until that step is recorded"))
                return None
            p = prereqs[pid]
            due = start_of(p.get("before") or "delivery", path + (pid,))
            if due is not None and p.get("need_by"):
                due = min(due, inv.moment(p["need_by"], zone))
            owner_cal = {**cal, "holidays": cal["holidays"] | set(p.get("holidays") or [])}
            starts[pid] = None if due is None else back(due, int(p.get("days") or 0), ZoneInfo(p.get("zone") or str(zone)), owner_cal, hours)
            dues[pid] = due
            return starts[pid]
        for pid in sorted(prereqs):
            start_of(pid, ())
        to = art.get("to") or "the meeting's people"
        rows = [("delivery", {"kind": "delivery", "owner": owners["delivery"], "owes": f"the {akey[2]} to {to}",
                              "source": art.get("source") or "the calendar", "status": art.get("delivery") or "open",
                              "consequence": f"{to} meet without their reading time",
                              "meanwhile": "send what is ready and name what is still missing", "zone": str(readers)})]
        rows += [(pid, {**p, "status": p.get("status", "open"), "zone": p.get("zone") or str(zone)}) for pid, p in sorted(prereqs.items())]
        for pid, p in rows:
            before = "meeting" if pid == "delivery" else p.get("before") or "delivery"
            key = [akey[0], akey[1], akey[2], "", pid]
            start, due = starts.get(pid), dues.get(pid)
            steps.append({"key": key, "occurrence": okey, "title": r["title"], "meeting": anchor.isoformat(), "artifact": akey[2],
                          "id": pid, "kind": p.get("kind"), "owner": p.get("owner"), "owes": p.get("owes"), "source": p.get("source"),
                          "status": p["status"], "consequence": p.get("consequence"), "meanwhile": p.get("meanwhile"), "zone": p["zone"],
                          "start": start and start.astimezone(zone).isoformat(), "due": due and due.astimezone(zone).isoformat(),
                          "handoff": {"to": to if pid == "delivery" else owners.get(before) or (prereqs.get(before) or {}).get("owner"),
                                      "step": before, "by": due and due.astimezone(zone).isoformat()}, "decay_id": decay_id(key)})
        dated = [s for s in starts.values() if s is not None and s != anchor]
        span = math.ceil((anchor - min(dated)).total_seconds() / 86400) if dated else 0
        if span and (longest is None or span > longest["days"]):
            longest = {"occurrence": okey, "artifact": akey[2], "title": r["title"], "days": span}
    far = datetime.max.replace(tzinfo=zone)
    steps.sort(key=lambda s: (inv.moment(s["start"], zone) if s["start"] else far, inv.moment(s["due"], zone) if s["due"] else far, s["key"]))
    return steps, decisions, undated, longest


def plan(args) -> dict:
    prefs = inv.preferences(args.config)
    _, _, _, zone, now = inv.principal(prefs, args.now)
    trigger = args.trigger if args.trigger in inv.TRIGGERS else stop(f"--trigger reads {args.trigger!r}: one of {', '.join(inv.TRIGGERS)}")
    base = args.days if args.days is not None else WEEKLY if trigger == "weekly-review" else DAILY
    if base < DAILY:
        stop(f"--days {base}: a scan reaches at least 7 days ahead, the week the principal asked for")
    try:
        conf = rituals.settings(rituals.config(), args.workspace)
        conf = {"weekdays": [int(d) for d in conf["weekdays"]], "non_working_dates": [str(d) for d in conf.get("non_working_dates") or []]}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        stop(f"the ritual settings of {args.workspace} cannot be read ({exc}); no lead time is planned on a guess")
    hours, store = hours_of(prefs), Path(args.store)
    seen = inv.view(store, prefs, zone)
    steps, decisions, undated, longest = steps_of(seen["occurrences"], inv.records(store), conf, zone, now, hours)
    days = base + (longest["days"] if longest else 0)
    through = now.date() + timedelta(days=days)
    gaps = [] if seen["calendars"] else ["no calendar has been read whole into the inventory: reconcile a day-start, day-close, "
                                         "weekly-review or sweep read first (occurrences.py)"]
    for acct, e in sorted(seen["calendars"].items()):
        if not e["read"]:
            gaps.append(f"{acct}: not read ({e['why'] or 'no reason given'}): its meetings are unknown, not none")
        elif inv.moment(e["read_at"], zone).astimezone(zone).date() < now.date():  # a read from before today is not current now
            gaps.append(f"{acct}: last read {inv.shown(e['read_at'], zone)}, before today: read it again before the plan is trusted")
        elif e["reach"] < through.isoformat():
            gaps.append(f"{acct}: read through {e['reach']}; the horizon reaches {through}" + (
                f" (the longest known chain, {longest['days']} days: {longest['title']}, {longest['artifact']})" if longest else "")
                        + f": read it through {through}")
    gaps += sorted(set(undated))
    window = now.date() + timedelta(days=1)
    principals = {"weekdays": set(conf["weekdays"]), "holidays": set(conf["non_working_dates"])}
    while not working(window, principals):
        window += timedelta(days=1)
    soon = datetime.combine(window, hours[1], zone)  # by the end of the next working day
    open_ = [s for s in steps if s["status"] not in SETTLED and s["start"]]
    late = [s for s in open_ if inv.moment(s["start"], zone) < now]
    due = [s for s in open_ if now <= inv.moment(s["start"], zone) <= soon]
    with inv.held(store, "schedule") as append:
        deadlines, nudges = {}, {}
        for e in inv.entries(store, "schedule"):
            (deadlines if e.get("kind") == "deadline" else nudges)[tuple(e["key"])] = e
        moved, new = [], []
        for s in (s for s in steps if s["start"]):
            prior = deadlines.get(tuple(s["key"]))
            if prior and (prior["start"], prior["due"]) == (s["start"], s["due"]):
                continue
            moved += [{"key": s["key"], "occurrence": s["occurrence"], "title": s["title"], "id": s["id"],
                       "from": {"start": prior["start"], "due": prior["due"]}, "to": {"start": s["start"], "due": s["due"]}}] if prior else []
            new.append({"v": 1, "at": now.isoformat(), "by": inv.seat(args.by), "kind": "deadline", "key": s["key"],
                        "start": s["start"], "due": s["due"], "trigger": trigger})
        append(new)
    groups, sent = {}, []
    for s in (s for s in open_ if inv.moment(s["start"], zone) <= soon and str(s["owner"]).casefold() not in SELF):
        told = nudges.get(tuple(s["key"]))
        if told and told["due"] == s["due"]:
            sent.append({"owner": s["owner"], "occurrence": s["occurrence"], "id": s["id"], "due": s["due"], "at": told["at"], "title": s["title"]})
        else:
            groups.setdefault(s["owner"], []).append({"occurrence": s["occurrence"], "artifact": s["artifact"], "id": s["id"],
                                                      "title": s["title"], "start": s["start"], "due": s["due"], "key": s["key"]})
    first = next((s for s in open_), None)
    return {"trigger": trigger, "now": now.isoformat(), "workspace": args.workspace,
            "horizon": {"base_days": base, "days": days, "through": through.isoformat(), "longest": longest},
            "coverage": [{"account": acct, "read": e["read"], "through": e["reach"]} for acct, e in sorted(seen["calendars"].items())],
            "gaps": gaps, "first": first, "steps": steps, "late": late, "due": due, "moved": moved,
            "nudges": [{"owner": o, "items": items} for o, items in sorted(groups.items())], "nudged": sent, "decisions": decisions}


def plan_text(result: dict, zone) -> list:
    def at(text) -> str:
        return inv.moment(text, zone).astimezone(zone).strftime("%a %Y-%m-%d %H:%M") if text else "no date"

    def handoff(s) -> str:
        h = s["handoff"]
        return f"deliver to {h['to']} by {at(h['by'])}" if s["id"] == "delivery" else f"hand to {h['to']} ({h['step']}) by {at(h['by'])}"

    def owed(s) -> str:
        return (f"{s['owner']} owes {s['owes']} by {at(s['due'])} · if missed: {s['consequence']} · meanwhile: {s['meanwhile']}"
                f" · source: {s['source']}")
    h, longest = result["horizon"], result["horizon"]["longest"]
    lines = [f"lead times at {at(result['now'])} ({result['trigger']}): horizon {h['days']} days through "
             f"{date.fromisoformat(h['through']):%a %Y-%m-%d}" + (f" ({h['base_days']}, and {longest['days']} for the longest known chain: "
                                                                f"{longest['title']}, {longest['artifact']})" if longest else "")]
    lines += [f"GAP      {g}" for g in result["gaps"]]
    first = result["first"]
    lines += [f"FIRST    {at(first['start'])} {first['id']} · {first['title']}, {at(first['meeting'])} · owner {first['owner']} · "
              + handoff(first)] if first else ["FIRST    none: no open step on any deliverable"]
    lines += [f"LATE     {at(s['start'])} {s['id']} · {s['title']}, {at(s['meeting'])} · {owed(s)}" for s in result["late"]]
    lines += [f"DUE      {at(s['start'])} {s['id']} · {s['title']}, {at(s['meeting'])} · {owed(s)}" for s in result["due"]]
    lines += [f"NUDGE    {n['owner']}: " + "; ".join(f"{i['id']} for {i['title']} by {at(i['due'])}" for i in n["items"])
              + " (one message, sent on the principal's approval)" for n in result["nudges"]]
    lines += [f"NUDGED   {n['owner']}: {n['id']} for {n['title']} on {at(n['at'])}; not again unless its date moves" for n in result["nudged"]]
    lines += [f"MOVED    {m['id']} · {m['title']}: start {at(m['from']['start'])} → {at(m['to']['start'])}, due {at(m['from']['due'])} "
              f"→ {at(m['to']['due'])}" for m in result["moved"]]
    lines += [f"DECISION {d['title']}, {d['artifact']}: {d['why']}" for d in result["decisions"]]
    ahead = date.fromisoformat(h["through"])
    lines += [f"STEP     {at(s['start'])} {s['id']} · {s['title']} · owner {s['owner']} · {handoff(s)} · {s['decay_id']}"
              for s in result["steps"] if s["start"] and s["status"] not in SETTLED and inv.moment(s["start"], zone).date() <= ahead]
    return lines + [f"summary: steps {len(result['steps'])} (late {len(result['late'])}, due {len(result['due'])}), moved "
                    f"{len(result['moved'])}, nudges {len(result['nudges'])}, decisions {len(result['decisions'])}, gaps {len(result['gaps'])}"]


def nudged(args) -> dict:
    prefs = inv.preferences(args.config)
    _, _, _, zone, now = inv.principal(prefs, args.now)
    account, sep, ident = str(args.key).partition("|")
    if not (sep and account and ident):
        stop(f"--key reads {args.key!r}: write <calendar account>|<provider occurrence id>")
    if not (str(args.to).strip() and str(args.evidence).strip()):
        stop("--to and --evidence say whom the nudge went to and what shows it went: neither may be empty")
    key = [account, ident, args.artifact, "", args.id]
    due = inv.when(args.due, zone, "--due").isoformat()
    with inv.held(Path(args.store), "schedule") as append:
        prior = next((e for e in reversed(inv.entries(Path(args.store), "schedule")) if e.get("kind") == "nudged" and e["key"] == key), None)
        recorded = not (prior and prior["due"] == due)
        if recorded:
            append([{"v": 1, "at": now.isoformat(), "by": inv.seat(args.by), "kind": "nudged", "key": key, "to": args.to,
                     "due": due, "evidence": args.evidence}])
    return {"recorded": recorded, "key": key, "to": args.to, "due": due}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p, n = sub.add_parser("plan", help="each deliverable's steps, back from when others need them"), sub.add_parser(
        "nudged", help="record a nudge sent, so it is not proposed again for the same date")
    for each in (p, n):
        each.add_argument("--store", required=True, help="the workspace's readiness folder, in its private records")
        each.add_argument("--config", help="the principal's preferences (default ~/.synthesis/chief-of-staff/preferences.json)")
        each.add_argument("--now", help="YYYY-MM-DDTHH:MM in the principal's zone; defaults to now")
        each.add_argument("--by", default="", help="the seat that writes; defaults to the harness's session")
        each.add_argument("--json", action="store_true")
    p.add_argument("--workspace", required=True, help="the workspace whose ritual settings give its working days")
    p.add_argument("--trigger", required=True, help=", ".join(inv.TRIGGERS))
    p.add_argument("--days", type=int, help="the base horizon in days, at least 7; the weekly review's default is 42")
    for flag in ("--key", "--artifact", "--id", "--to", "--due", "--evidence"):
        n.add_argument(flag, required=True)
    args = parser.parse_args(argv)
    if args.command == "nudged":
        result = nudged(args)
        print(json.dumps(result, indent=2, sort_keys=True) if args.json else
              f"{'NUDGED' if result['recorded'] else 'UNCHANGED':<9}{'|'.join(result['key']).rstrip('|')} to {result['to']} for {result['due']}")
        return 0
    result = plan(args)
    zone = inv.principal(inv.preferences(args.config), args.now)[3]
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else "\n".join(plan_text(result, zone)))
    waits = any(result[k] for k in ("late", "due", "nudges", "moved", "decisions"))
    return 2 if result["gaps"] else 1 if waits else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
            sys.exit(2)
        raise
    except Exception as exc:  # noqa: BLE001  what it cannot make sense of was not shown enough: never 0 or 1
        print(f"lead_times: this could not be judged ({exc!r})", file=sys.stderr)
        sys.exit(2)
