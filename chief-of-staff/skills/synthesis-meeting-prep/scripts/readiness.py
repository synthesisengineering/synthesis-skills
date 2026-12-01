#!/usr/bin/env python3
"""The readiness API: each meeting deliverable's records, and an honest word for where its work stands.

The principal asked on 2026-11-30, through the operations seat (R13, requirements 7, 11 and 12), that every open
dependency carry who can act, what they owe, when it is needed, its source and status, the consequence of missing it
and what can be done meanwhile; that progress read discovered, researching, work in progress, waiting for a named
decision, ready or superseded; that "ready" mean a current check of the material sources and every due prerequisite
done, verified or waived by the principal; that a usable brief with one unresolved input stay available with that
input named; and that a missing account, attachment or attendance stay in the evidence and the summary. Meeting prep
owns deliverables and the pack, so this script keeps their records, keyed by calendar account, occurrence id,
artifact version and prerequisite, in the workspace's readiness folder; a retry writes nothing new and keeps
hand-edited text and another seat's claim. It reads the Chief of Staff's inventory (occurrences.py) and writes only
its own journal.

    readiness.py discover --store DIR [common]
    readiness.py promise --store DIR --key OCC --artifact NAME --to WHO --source TEXT [--promised-by WHO] [--inferred]
        [--read-days N] [--zone ZONE] [--decide-by TIME] [--holidays DATE,...] [common]
    readiness.py require --store DIR --key OCC --artifact NAME --id ID --kind KIND --owner WHO --owes TEXT --source TEXT
        --consequence TEXT --meanwhile TEXT [--days N] [--before ID] [--zone ZONE] [--need-by TIME] [--holidays DATE,...]
        [--status STATUS] [common]
    readiness.py mark --store DIR --key OCC --artifact NAME --id ID --status STATUS --evidence TEXT [--for-version N] [common]
    readiness.py waive --store DIR --key OCC --artifact NAME --id ID --evidence TEXT [common]
    readiness.py source --store DIR --key OCC --artifact NAME [--version N] --id ID --supports FACT --read-at TIME
        [--source-version X] [--access ok|partial|none] [--range TEXT] [--provider WHO] [--account ACCOUNT] [--context]
    readiness.py version --store DIR --key OCC --artifact NAME --path FILE [common]
    readiness.py edit --store DIR --key OCC --artifact NAME [--id ID] --field FIELD --text TEXT [common]
    readiness.py claim|release|reopen --store DIR --key OCC --artifact NAME [--id ID] [--why TEXT] [common]
    readiness.py status --store DIR [--key OCC] [--fresh-hours 24] [--record] [common]

common: [--config PREFS] [--now YYYY-MM-DDTHH:MM] [--by SEAT] [--json]. OCC is the inventory's key, <calendar
account>|<provider occurrence id>. A write prints RECORDED, UNCHANGED (a retry: nothing written) or HELD (another
seat's claim: nothing written, exit 1); status prints one line per deliverable, READY, WAITING, WORKING, RESEARCHING,
DISCOVERED or SUPERSEDED, with what keeps it from ready, and a GAP line for a calendar not read. Exit 0; 1 when a
write is held; 2 when it refuses, said in one line.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "synthesis-chief-of-staff" / "scripts"))
import occurrences as inv  # noqa: E402  the inventory, and the journals' format and fold

inv.NAME = "readiness"
stop = inv.stop
KINDS = ("review", "approval", "input", "decision", "test", "legal", "interview", "access", "work")
STATUSES = ("open", "requested", "in-progress", "done", "verified", "missed")  # waived only through `waive`
SETTLED = ("done", "verified", "waived")
ACCESS = ("ok", "partial", "none")
EDITABLE = {"artifact": ("title", "note"), "prerequisite": ("owes", "consequence", "meanwhile", "note")}
STEPS = ("delivery", "meeting")  # every deliverable has these two; no prerequisite takes their names
CONTENT = ("review", "approval", "legal", "test")  # what a reader checks in the document itself: done for one version
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
LABEL = {"discovered": "DISCOVERED", "researching": "RESEARCHING", "work in progress": "WORKING",
         "waiting for a named decision": "WAITING", "ready": "READY", "superseded": "SUPERSEDED"}
STOPS = {"declined": "the principal declined the meeting", "cancelled": "the meeting was cancelled"}  # these end generated work


def context(args) -> dict:
    prefs = inv.preferences(args.config)
    _, _, _, zone, now = inv.principal(prefs, args.now)
    return {"store": Path(args.store), "prefs": prefs, "zone": zone, "now": now, "at": now.isoformat(), "by": inv.seat(args.by)}


def slug(text, what: str) -> str:
    if not SLUG.fullmatch(str(text or "")):
        stop(f"{what} reads {text!r}: lower-case letters, digits and dashes")
    return str(text)


def occurrence(ctx: dict, text) -> tuple:
    """(calendar account, occurrence id) under which a meeting's work is kept, for the inventory key of any of its
    copies: the copy first seen (`work_key`), so that one meeting on two calendars is prepared once."""
    account, sep, ident = str(text or "").partition("|")
    if not (sep and account and ident):
        stop(f"--key reads {text!r}: write <calendar account>|<provider occurrence id>, as the inventory shows it")
    found = inv.view(ctx["store"], ctx["prefs"], ctx["zone"])["occurrences"].get(f"{account}|{ident}")
    if not found:
        stop(f"the inventory holds no occurrence {text}: reconcile the calendar first (occurrences.py)")
    return tuple(found["work_key"].split("|", 1))


def entry(ctx: dict, op: str, key: tuple, sets: dict, manual: bool = True) -> dict:
    return {"v": 1, "at": ctx["at"], "by": ctx["by"], "op": op, "key": list(key), "set": sets, "manual": manual}


def public(key: tuple, rec: dict, recorded: bool) -> dict:
    """What a write answers: whether it wrote, the record's key and the record as it now stands."""
    return {"recorded": recorded, "key": list(key), "record": {**{k: v for k, v in rec.items() if not k.startswith("_")},
                                                                "claimed_by": (rec.get("_claim") or {}).get("by"),
                                                                "hand_edited": sorted(rec.get("_edited") or [])}}


def write(ctx: dict, key: tuple, op: str, sets: dict, needs: tuple = (), defaults: dict = None, clears: tuple = ()) -> tuple:
    """Append one entry for one record when it changes anything, under the journal's lock: (exit code, result).
    `needs` are records that must exist first, `clears` fields emptied. A field edited by hand keeps its text against
    any write but another edit; a record another seat holds is left as it is (exit 1); a write that changes nothing
    writes nothing."""
    with inv.held(ctx["store"], "work") as append:
        found = inv.records(ctx["store"])
        for need, why in needs:
            if need not in found:
                stop(why)
        rec, changes = found.get(key, {}), {}
        given = {k: v for k, v in sets.items() if v is not None}
        for name, value in {**((defaults or {}) if key not in found else {}), **given}.items():
            if name in rec.get("_edited", []) and op != "edit":
                continue
            if name == "sources":
                value = {sid: s for sid, s in value.items() if (rec.get("sources") or {}).get(sid) != s}
            if (name == "sources" and value) or (name != "sources" and (name not in rec or rec[name] != value)):
                changes[name] = value
        changes.update({name: None for name in clears if rec.get(name) is not None})
        claim = rec.get("_claim")
        moved = {"claim": not (claim and claim["by"] == ctx["by"]), "release": bool(claim)}.get(op, bool(changes))
        if not moved:
            return 0, public(key, rec, False)
        whose = inv.holder(found, key, ctx["by"])
        if whose:
            return 1, {"recorded": False, "held_by": whose["by"], "since": whose["at"], "key": list(key)}
        append([entry(ctx, op, key, changes)])
        return 0, public(key, inv.records(ctx["store"])[key], True)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def text(value, what: str) -> str:
    if not str(value or "").strip():
        stop(f"{what} is missing: each open dependency carries who can act, what they owe, its source, the consequence "
             "of missing it and what can be done meanwhile (R13, requirement 7)")
    return str(value).strip()


def zone_of(value, what: str):
    if value is None:
        return None
    try:
        ZoneInfo(str(value))
    except (KeyError, ValueError):
        stop(f"{what} reads {value!r}, which is no time zone this system knows")
    return str(value)


def holidays(value) -> list:
    days = [d.strip() for d in str(value or "").split(",") if d.strip()]
    for d in days:
        try:
            date.fromisoformat(d)
        except ValueError:
            stop(f"--holidays holds {d!r}, which is no day written YYYY-MM-DD")
    return sorted(days) or None


# ---- the commands that write ----------------------------------------------------------------------------------------

def discover(ctx: dict, args) -> tuple:
    """A pack for each meeting the principal plans to attend; the generated work of a declined or cancelled meeting
    superseded, and restored when the meeting is planned again; a deliverable promised for one put to the principal,
    never dropped; a meeting missing from a read of its days named, its work kept until it is found."""
    found = inv.view(ctx["store"], ctx["prefs"], ctx["zone"])["occurrences"]
    out = {"discovered": [], "superseded": [], "restored": [], "decisions": [], "missing": [], "held": []}
    with inv.held(ctx["store"], "work") as append:
        recs, new = inv.records(ctx["store"]), []
        for r in inv.ordered(found.values(), ctx["zone"]):  # one meeting, one pack: kept under the copy first seen
            key, live = (r["account"], r["id"], "pack", "", ""), found[r["primary"]]
            if r["work_key"] == r["key"] and live["attendance"] == "planned" and key not in recs and inv.ends(live, ctx["zone"]) > ctx["now"]:
                new.append(entry(ctx, "discover", key, {"generated": True}, manual=False))
                out["discovered"].append({"occurrence": r["key"], "artifact": "pack", "title": r["title"], "start": live["start"]})
        for key, rec in sorted(recs.items()):
            r = found.get(f"{key[0]}|{key[1]}")
            if key[3] or key[4] or not r:
                continue
            r = found[r["primary"]]  # the copy that stands for the meeting now
            if rec.get("superseded") and r["attendance"] == "planned" and not inv.holder(recs, key, ctx["by"]):
                new.append(entry(ctx, "supersede", key, {"superseded": None}, manual=False))  # its answer or the meeting came back
                out["restored"].append({"occurrence": r["key"], "artifact": key[2], "title": r["title"]})
            if r["attendance"] == "gone":
                out["missing"].append({"occurrence": r["key"], "artifact": key[2], "why": r["why"]})
            if rec.get("superseded") or r["attendance"] not in STOPS:
                continue
            whose = inv.holder(recs, key, ctx["by"])
            if rec.get("explicit"):
                out["decisions"].append({"occurrence": r["key"], "artifact": key[2], "why": decision(r, key[2])})
            elif whose:
                out["held"].append({"occurrence": r["key"], "artifact": key[2], "held_by": whose["by"]})
            else:
                why = f"{r['attendance']} on {r['last_change']['at'][:10]}"
                new.append(entry(ctx, "supersede", key, {"superseded": why}, manual=False))
                out["superseded"].append({"occurrence": r["key"], "artifact": key[2], "why": why})
        append(new)
    return (1 if out["held"] else 0), out


def decision(r: dict, artifact: str) -> str:
    return (f"{STOPS[r['attendance']]} ({r['attendance']} on {r['last_change']['at'][:10]}): is the {artifact} still owed? "
            "The principal decides; nothing is sent or dropped before that")


def promise(ctx: dict, args) -> tuple:
    account, ident = occurrence(ctx, args.key)
    sets = {"explicit": not args.inferred, "to": text(args.to, "--to"), "promised_by": args.promised_by,
            "source": text(args.source, "--source"), "read_days": args.read_days, "zone": zone_of(args.zone, "--zone"),
            "decide_by": args.decide_by and inv.when(args.decide_by, ctx["zone"], "--decide-by").isoformat(),
            "holidays": holidays(args.holidays)}
    if args.read_days is not None and args.read_days < 0:
        stop("--read-days is the readers' working days with the material: 0 or more")
    return write(ctx, (account, ident, slug(args.artifact, "--artifact"), "", ""), "promise", sets,
                 defaults={"promised_by": "the principal", "read_days": 0},  # set once; a later call without them keeps them
                 clears=() if args.inferred else ("superseded",))  # a promise is kept: if its meeting is off, the principal decides


def bound(ctx: dict, key: tuple, kind, status, given) -> tuple:
    """(the version a check is of, the fields to clear) for a status a write sets. A review, approval, legal check or
    test reads one version: the one current when its round starts (its first status past open, or the first after it
    was settled), 0 when none is recorded yet, so that version 1 is read too. A round in progress keeps its version, so
    a pack changed while its reader reads it needs that reader again; --for-version names another; open unbinds it."""
    if given is not None:
        return given, ()
    recs = inv.records(ctx["store"])
    rec = recs.get(key) or {}
    if (kind or rec.get("kind")) not in CONTENT or status is None:
        return None, ()
    if status == "open":
        return None, ("for_version",)
    if rec.get("for_version") is not None and not (rec.get("status", "open") in SETTLED and status not in SETTLED):
        return None, ()
    known = sorted(int(k[3]) for k in recs if k[:3] == key[:3] and k[3] and not k[4])
    return (known[-1] if known else 0), ()


def require(ctx: dict, args) -> tuple:
    account, ident = occurrence(ctx, args.key)
    artifact, pid = slug(args.artifact, "--artifact"), slug(args.id, "--id")
    if pid in STEPS:
        stop(f"--id {pid} names a step every deliverable has: give the prerequisite its own name")
    if args.kind not in KINDS:
        stop(f"--kind reads {args.kind!r}: one of {', '.join(KINDS)}")
    if args.status is not None and args.status not in STATUSES:
        stop(f"--status reads {args.status!r}: one of {', '.join(STATUSES)} (a waiver is the principal's: readiness.py waive)")
    if args.days is not None and args.days < 0:
        stop("--days is the owner's working days for it: 0 or more")
    sets = {"kind": args.kind, "owner": text(args.owner, "--owner"), "owes": text(args.owes, "--owes"),
            "source": text(args.source, "--source"), "consequence": text(args.consequence, "--consequence"),
            "meanwhile": text(args.meanwhile, "--meanwhile"), "days": args.days,
            "before": args.before if args.before in STEPS + (None,) else slug(args.before, "--before"), "zone": zone_of(args.zone, "--zone"),
            "need_by": args.need_by and inv.when(args.need_by, ctx["zone"], "--need-by").isoformat(),
            "holidays": holidays(args.holidays), "status": args.status}
    artifact_key, key = (account, ident, artifact, "", ""), (account, ident, artifact, "", pid)
    sets["for_version"], clears = bound(ctx, key, args.kind, args.status, None)
    return write(ctx, key, "require", sets, defaults={"status": "open", "days": 1, "before": "delivery"}, clears=clears,
                 needs=((artifact_key, f"no {artifact} is recorded for {args.key}: discover or promise it first"),))


def mark(ctx: dict, args, waive: bool = False) -> tuple:
    account, ident = occurrence(ctx, args.key)
    artifact, pid = slug(args.artifact, "--artifact"), args.id
    evidence = str(args.evidence or "").strip() or stop("--evidence is empty: say what shows it, quoted with when")
    artifact_key = (account, ident, artifact, "", "")
    if not waive and args.status == "waived":
        stop("only the principal waives a prerequisite: readiness.py waive, with the principal's own words and when")
    if not waive and args.status not in STATUSES:
        stop(f"--status reads {args.status!r}: one of {', '.join(STATUSES)}")
    if pid == "delivery" and not waive:
        return write(ctx, artifact_key, "mark", {"delivery": args.status, "delivery_evidence": evidence},
                     needs=((artifact_key, f"no {artifact} is recorded for {args.key}"),))
    key = (account, ident, artifact, "", slug(pid, "--id"))
    given = None if waive else args.for_version  # a waiver holds for every version
    if given is not None and given < 1:
        stop("--for-version names a recorded version: 1 or more")
    version, clears = (None, ()) if waive else bound(ctx, key, None, args.status, given)
    sets = ({"status": "waived", "waived_by": "principal", "evidence": evidence} if waive else
            {"status": args.status, "evidence": evidence, "for_version": version})
    return write(ctx, key, "waive" if waive else "mark", sets, clears=clears,
                 needs=((key, f"no prerequisite {pid} is recorded for the {artifact} of {args.key}"),))


def source(ctx: dict, args) -> tuple:
    account, ident = occurrence(ctx, args.key)
    artifact, sid = slug(args.artifact, "--artifact"), slug(args.id, "--id")
    if args.access not in ACCESS:
        stop(f"--access reads {args.access!r}: ok, partial or none")
    version = "" if args.version is None else str(args.version)
    found = {"supports": text(args.supports, "--supports"), "read_at": inv.when(args.read_at, ctx["zone"], "--read-at").isoformat(),
             "access": args.access, **{k: v for k, v in (("source_version", args.source_version), ("range", args.range),
                                                          ("provider", args.provider), ("account", args.account)) if v}}
    found.update({"context": True} if args.context else {})
    key = (account, ident, artifact, version, "")
    need = (key, f"no version {version} of the {artifact} is recorded for {args.key}: readiness.py version first") if version else (
        key, f"no {artifact} is recorded for {args.key}: discover or promise it first")
    return write(ctx, key, "source", {"sources": {sid: found}}, needs=(need,))


def version(ctx: dict, args) -> tuple:
    account, ident = occurrence(ctx, args.key)
    artifact, path = slug(args.artifact, "--artifact"), Path(args.path).expanduser().absolute()
    try:
        digest = sha(path)
    except OSError as exc:
        stop(f"the {artifact} at {path} cannot be read ({exc})")
    with inv.held(ctx["store"], "work") as append:
        recs = inv.records(ctx["store"])
        if (account, ident, artifact, "", "") not in recs:
            stop(f"no {artifact} is recorded for {args.key}: discover or promise it first")
        known = sorted(int(k[3]) for k in recs if k[:3] == (account, ident, artifact) and k[3] and not k[4])
        if known and recs[(account, ident, artifact, str(known[-1]), "")]["sha"] == digest:
            key = (account, ident, artifact, str(known[-1]), "")
            return 0, public(key, recs[key], False)
        key = (account, ident, artifact, str((known[-1] if known else 0) + 1), "")
        whose = inv.holder(recs, key, ctx["by"])
        if whose:
            return 1, {"recorded": False, "held_by": whose["by"], "since": whose["at"], "key": list(key)}
        append([entry(ctx, "version", key, {"path": str(path), "sha": digest, "recorded_at": ctx["at"]})])
    return 0, public(key, inv.records(ctx["store"])[key], True)


def edit(ctx: dict, args) -> tuple:
    account, ident = occurrence(ctx, args.key)
    artifact = slug(args.artifact, "--artifact")
    which = "prerequisite" if args.id else "artifact"
    if args.field not in EDITABLE[which]:
        stop(f"--field reads {args.field!r}: an {which}'s {', '.join(EDITABLE[which])}")
    key = (account, ident, artifact, "", slug(args.id, "--id") if args.id else "")
    return write(ctx, key, "edit", {args.field: text(args.text, "--text")}, needs=((key, f"no such record for {args.key}"),))


def hold(ctx: dict, args, op: str) -> tuple:
    account, ident = occurrence(ctx, args.key)
    pid = getattr(args, "id", None)  # reopen takes the deliverable alone
    key = (account, ident, slug(args.artifact, "--artifact"), "", slug(pid, "--id") if pid else "")
    if op == "claim" and ctx["by"] == "unknown":
        stop("a claim needs the seat that holds it: --by, or a harness session")
    if op == "reopen":
        return write(ctx, key, op, {"reopened_at": ctx["at"], "reopen_why": text(args.why, "--why")},
                     needs=((key, f"no such record for {args.key}"),))
    return write(ctx, key, op, {}, needs=((key, f"no such record for {args.key}"),))


# ---- status: where each deliverable stands ----------------------------------------------------------------------------

def assess(ctx: dict, only, fresh: float) -> dict:
    zone, now = ctx["zone"], ctx["now"]
    seen = inv.view(ctx["store"], ctx["prefs"], zone)
    found, recs, items = seen["occurrences"], inv.records(ctx["store"]), []
    for key in sorted(k for k in recs if not k[3] and not k[4]):
        rec, okey = recs[key], f"{key[0]}|{key[1]}"
        if only and okey != only:
            continue
        r, art = found.get(okey), key[2]
        r = r and found[r["primary"]]  # the copy that stands for the meeting now
        family = {k: v for k, v in recs.items() if k[:3] == key[:3] and k != key}
        versions = sorted((int(k[3]), v) for k, v in family.items() if k[3] and not k[4])
        prereqs = sorted((k[4], v) for k, v in family.items() if k[4] and not k[3])
        current = versions[-1] if versions else None
        not_ready, unresolved = [], []
        research = {sid: s for sid, s in sorted((rec.get("sources") or {}).items()) if not s.get("context")}
        if current:
            n, vrec = current
            try:
                if sha(Path(vrec["path"])) != vrec["sha"]:
                    not_ready.append(f"the {art} changed since version {n} was recorded (a hand edit or a write not recorded): "
                                     "record it as a version, or restore it")
            except OSError:
                not_ready.append(f"the {art} file {vrec['path']} cannot be read")
            material = {sid: s for sid, s in sorted((vrec.get("sources") or {}).items()) if not s.get("context")}
            checked = min((inv.moment(s["read_at"], zone) for s in material.values()), default=None)
            if checked is None:
                not_ready.append(f"version {n}: no source checked for it")
            else:
                if r and inv.moment(r["changed_at"], zone) > checked:
                    not_ready.append("the meeting changed after its sources were checked"
                                     + (f" ({', '.join(r['changed'])})" if r["changed"] else "") + ": read them again")
                if rec.get("reopened_at") and inv.moment(rec["reopened_at"], zone) > checked:
                    not_ready.append(f"reopened: {rec['reopen_why']}: read the sources again")
                if now - checked > timedelta(hours=fresh):
                    not_ready.append(f"sources last checked {checked.astimezone(zone):%a %Y-%m-%d %H:%M}, over {fresh:g} hours ago: "
                                     "read them again")
        else:
            material = {}
            not_ready.append(f"no version of the {art} is recorded yet")
        unresolved = [{"id": sid, "supports": s["supports"], "access": s["access"], "provider": s.get("provider")}  # research's gaps too
                      for sid, s in sorted({**research, **material}.items()) if s["access"] == "none" or (
                          s["access"] == "partial" and not s.get("range"))]
        not_ready += [f"{u['id']}: " + ("no access" if u["access"] == "none" else "part of it read, with no range named")
                      + (f"; {u['provider']} can provide it" if u["provider"] else "") for u in unresolved]
        if not r or r["attendance"] == "gone":  # ready for a meeting no read can place is no ready
            not_ready.append("the meeting is not in the inventory" if not r else "the meeting is missing from a read of its days: "
                             "look it up by its id")
        shown = []
        for pid, p in prereqs:
            status, fv = p.get("status", "open"), p.get("for_version")
            if status not in SETTLED:
                not_ready.append(f"{pid}: {status} ({p.get('owner')} owes {p.get('owes')})")
            elif status != "waived" and fv is not None and current and fv != current[0]:
                not_ready.append(f"{pid}: {status} " + (f"for version {fv}" if fv else "before any version was recorded")
                                 + f"; the {art} is at version {current[0]}: have version {current[0]} checked (a new request "
                                 "binds to it, or mark it with --for-version) or have the principal waive it")
            shown.append({"id": pid, **{k: p.get(k) for k in ("kind", "owner", "owes", "source", "consequence", "meanwhile", "days",
                                                             "before", "need_by", "holidays", "for_version", "evidence", "waived_by")},
                          "status": status, "zone": p.get("zone") or str(zone), "claimed_by": (p.get("_claim") or {}).get("by")})
        waiting = next(({"id": p["id"], "owner": p["owner"], "owes": p["owes"]} for p in shown
                        if p["kind"] == "decision" and p["status"] not in SETTLED), None)
        researching = bool(rec.get("sources")) or any(p["status"] != "open" for p in shown)
        state = ("superseded" if rec.get("superseded") else "ready" if not not_ready else "waiting for a named decision" if waiting
                 else "work in progress" if current else "researching" if researching else "discovered")
        gaps = [] if r else ["the meeting is not in the inventory: reconcile the calendar (occurrences.py)"]
        gaps += [f"attendance unconfirmed: {r['why']}"] if r and r["attendance"] == "conditional" else []
        gaps += [f"the meeting is {r['why']}"] if r and r["attendance"] == "gone" else []
        cal = r and seen["calendars"].get(r["account"])
        gaps += [f"its calendar {r['account']} was not read at the last reconcile: its time and people may have changed"] if cal and not cal["read"] else []
        gaps += [f"no access to {u['id']} ({u['supports']})" + (f"; {u['provider']} can provide it" if u["provider"] else "") for u in unresolved]
        items.append({"key": list(key), "occurrence": okey, "artifact": art, "title": rec.get("title") or (r and r["title"]) or key[1],
                      "calendar_title": r and r["title"], "start": r and r["start"], "attendance": r and r["attendance"], "state": state,
                      "usable": bool(current) and state != "superseded", "ready": state == "ready",
                      "not_ready": [] if state in ("ready", "superseded") else not_ready, "version": current and current[0],
                      "path": current and current[1].get("path"), "explicit": bool(rec.get("explicit")), "to": rec.get("to"),
                      "promised_by": rec.get("promised_by"), "source": rec.get("source"), "read_days": rec.get("read_days", 0),
                      "waiting_for": waiting if state == "waiting for a named decision" else None, "unresolved": unresolved,
                      "gaps": gaps, "prerequisites": shown, "claimed_by": (rec.get("_claim") or {}).get("by"),
                      "hand_edited": sorted(rec.get("_edited") or []), "superseded": rec.get("superseded"),
                      "reopened": rec.get("reopened") if rec.get("ready_state") is False else None,
                      "decision": decision(r, art) if r and r["attendance"] in STOPS and rec.get("explicit") and not rec.get("superseded") else None})
    calendars = [f"{acct}: not read ({e['why'] or 'no reason given'}): its meetings are unknown, not none"
                 for acct, e in sorted(seen["calendars"].items()) if not e["read"]]
    return {"now": ctx["at"], "items": items, "gaps": calendars,
            "counts": {s: sum(i["state"] == s for i in items) for s in LABEL}}


def record(ctx: dict, result: dict) -> None:
    """Keep each determination that changed: ready, with its time and version, or reopened, with why (what keeps it
    from ready now). One another seat holds waits for that seat, as any write would."""
    with inv.held(ctx["store"], "work") as append:
        recs, new = inv.records(ctx["store"]), []
        for item in result["items"]:
            key = tuple(item["key"])
            rec = recs[key]
            if item["ready"] and rec.get("ready_state") is not True:
                sets = {"ready_state": True, "ready_at": ctx["at"], "ready_version": item["version"]}
            elif not item["ready"] and rec.get("ready_state") is True and item["state"] != "superseded":
                sets = {"ready_state": False, "reopened": {"was_ready_at": rec["ready_at"], "why": item["not_ready"], "at": ctx["at"]}}
            else:
                continue
            whose = inv.holder(recs, key, ctx["by"])
            if whose:
                result.setdefault("held", []).append({"occurrence": item["occurrence"], "artifact": item["artifact"], "held_by": whose["by"]})
                continue
            item["reopened"] = sets.get("reopened", item["reopened"])
            new.append(entry(ctx, "determine", key, sets, manual=False))
        append(new)


def item_text(i: dict, zone) -> str:
    when = inv.shown(i["start"], zone) if i["start"] else "no time"
    parts = [i["artifact"] + (f" v{i['version']}" if i["version"] else "") + (", usable" if i["usable"] and not i["ready"] else "")]
    if i["waiting_for"]:
        parts.append(f"waiting for {i['waiting_for']['owner']}'s decision: {i['waiting_for']['owes']}")
    if i["unresolved"]:
        parts.append("unresolved: " + "; ".join(f"{u['id']} (" + ("no access" if u["access"] == "none" else "part read, no range named")
                                                 + (f"; {u['provider']} can provide it" if u["provider"] else "") + ")" for u in i["unresolved"]))
    parts += [g for g in i["gaps"] if not g.startswith("no access to ")]
    parts += [f"open: {', '.join(p['id'] for p in i['prerequisites'] if p['status'] not in SETTLED)}"] if any(
        p["status"] not in SETTLED for p in i["prerequisites"]) and i["state"] != "superseded" else []
    parts += [i["superseded"]] if i["superseded"] else []
    parts += [i["decision"]] if i["decision"] else []
    parts += [f"claimed by {i['claimed_by']}"] if i["claimed_by"] else []
    return f"{LABEL[i['state']]:<13}{when} {i['title']} · " + " · ".join(parts)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    names = ("discover", "promise", "require", "mark", "waive", "source", "version", "edit", "claim", "release", "reopen", "status")
    commands = {name: sub.add_parser(name) for name in names}
    for name, each in commands.items():
        each.add_argument("--store", required=True, help="the workspace's readiness folder, in its private records")
        each.add_argument("--config", help="the principal's preferences (default ~/.synthesis/chief-of-staff/preferences.json)")
        each.add_argument("--now", help="YYYY-MM-DDTHH:MM in the principal's zone; defaults to now")
        each.add_argument("--by", default="", help="the seat that writes; defaults to the harness's session")
        each.add_argument("--json", action="store_true")
        if name not in ("discover", "status"):
            each.add_argument("--key", required=True, help="the occurrence: <calendar account>|<provider occurrence id>")
            each.add_argument("--artifact", required=True, help="the deliverable, such as pack")
        if name in ("require", "mark", "waive", "source", "edit", "claim", "release"):
            each.add_argument("--id", required=name in ("require", "mark", "waive", "source"), help="the prerequisite or source")
    for flag in ("--to", "--source", "--promised-by", "--zone", "--decide-by", "--holidays"):
        commands["promise"].add_argument(flag)
    commands["promise"].add_argument("--inferred", action="store_true", help="a useful contribution no one asked for")
    commands["promise"].add_argument("--read-days", type=int, help="the readers' working days with it before the meeting (0 at first)")
    for flag in ("--kind", "--owner", "--owes", "--source", "--consequence", "--meanwhile", "--zone", "--need-by", "--holidays", "--status"):
        commands["require"].add_argument(flag)
    commands["require"].add_argument("--days", type=int, help="the owner's working days for it (1 at first)")
    commands["require"].add_argument("--before", help="the step it must be done before (delivery at first)")
    commands["mark"].add_argument("--status", required=True)
    commands["mark"].add_argument("--for-version", type=int)
    for name in ("mark", "waive"):
        commands[name].add_argument("--evidence", required=True)
    for flag in ("--supports", "--read-at", "--source-version", "--range", "--provider", "--account"):
        commands["source"].add_argument(flag)
    commands["source"].add_argument("--version", type=int)
    commands["source"].add_argument("--access", default="ok")
    commands["source"].add_argument("--context", action="store_true", help="context only: not material to the decision")
    commands["version"].add_argument("--path", required=True)
    for flag in ("--field", "--text"):
        commands["edit"].add_argument(flag, required=True)
    commands["reopen"].add_argument("--why", required=True)
    commands["status"].add_argument("--key", help="one occurrence's deliverables only")
    commands["status"].add_argument("--fresh-hours", type=float, default=24.0, help="how old a source check may be and still count")
    commands["status"].add_argument("--record", action="store_true", help="keep each determination that changed")
    args = parser.parse_args(argv)
    ctx = context(args)
    if args.command == "status":
        result = assess(ctx, args.key and "|".join(occurrence(ctx, args.key)), args.fresh_hours)
        if args.record:
            record(ctx, result)
        print(json.dumps(result, indent=2, sort_keys=True) if args.json else "\n".join(
            [f"readiness at {inv.shown(result['now'], ctx['zone'])}: {len(result['items'])} items; "
             + ", ".join(f"{LABEL[s].lower()} {n}" for s, n in result["counts"].items())]
            + [f"{'GAP':<13}{g}" for g in result["gaps"]] + [item_text(i, ctx["zone"]) for i in result["items"]]
            + [f"{'HELD':<13}{h['occurrence']} {h['artifact']}: claimed by {h['held_by']}; its determination waits" for h in result.get("held", [])]))
        return 0
    call = {"discover": lambda: discover(ctx, args), "promise": lambda: promise(ctx, args), "require": lambda: require(ctx, args),
            "mark": lambda: mark(ctx, args), "waive": lambda: mark(ctx, args, waive=True), "source": lambda: source(ctx, args),
            "version": lambda: version(ctx, args), "edit": lambda: edit(ctx, args), "claim": lambda: hold(ctx, args, "claim"),
            "release": lambda: hold(ctx, args, "release"), "reopen": lambda: hold(ctx, args, "reopen")}[args.command]
    code, result = call()
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    elif args.command == "discover":
        print("\n".join([f"DISCOVERED   {d['occurrence']} {d['artifact']}: {d['title']}" for d in result["discovered"]]
                        + [f"SUPERSEDED   {d['occurrence']} {d['artifact']}: {d['why']}" for d in result["superseded"]]
                        + [f"RESTORED     {d['occurrence']} {d['artifact']}: the meeting is planned again" for d in result["restored"]]
                        + [f"DECISION     {d['occurrence']} {d['artifact']}: {d['why']}" for d in result["decisions"]]
                        + [f"MISSING      {d['occurrence']} {d['artifact']}: {d['why']}" for d in result["missing"]]
                        + [f"HELD         {d['occurrence']} {d['artifact']}: claimed by {d['held_by']}" for d in result["held"]]
                        + [f"discover: {len(result['discovered'])} new, {len(result['superseded'])} superseded, "
                           f"{len(result['decisions'])} for the principal to decide"]))
    elif "held_by" in result:
        print(f"HELD         {'|'.join(result['key']).rstrip('|')}: claimed by {result['held_by']} since {result['since']}; "
              f"contribute through that seat (synthesis msg {result['held_by']}), never over its claim")
    else:
        print(f"{'RECORDED' if result['recorded'] else 'UNCHANGED':<13}{args.command} {'|'.join(result['key']).rstrip('|')}"
              + ("" if result["recorded"] else ": already recorded, nothing written"))
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
            sys.exit(2)
        raise
    except Exception as exc:  # noqa: BLE001  what it cannot make sense of was not shown enough: never 0 or 1
        print(f"readiness: this could not be judged ({exc!r})", file=sys.stderr)
        sys.exit(2)
