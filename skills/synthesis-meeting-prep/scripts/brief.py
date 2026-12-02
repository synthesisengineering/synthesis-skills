#!/usr/bin/env python3
"""The brief pipeline: each meeting's brief built from sources read and recorded, and each pack scoped to its readers.

The principal asked on 2026-11-30, through the operations seat (R13, requirements 3 to 9), that a brief opened just
before a meeting say what the room can decide, carry what it needs, and name what still needs attention: the sources
read again before drafting, each with its version or read time and the fact it supports; an early brief that marks what
it has not read and is updated in place once the full sweep reads it; each agenda item's question, decision maker,
evidence, deliverable, dependents and due time kept apart; the preparatory work done and what needs the principal
staged, a send recorded as sent only when its source shows it; a private brief for the room, its core on one screen,
and nothing principal-only or restricted in a pack others read; and the meeting's decisions and commitments written
once to the owning project and carried into the next meeting. Meeting prep owns the brief, so this script keeps its
records in the workspace's readiness folder, in a journal of its own, and keeps each deliverable's versions, sources
and prerequisites through readiness.py's commands (references/briefs.md).

    brief.py restrict --store DIR --subject ID --terms T,... --people EMAIL,... --source TEXT [common]
    brief.py source --store DIR --key OCC [--artifact NAME] --id ID --kind KIND --supports FACT (--read-at TIME |
        --expected [--due TIME]) [--source-version V] [--access ok|partial|none] [--range R] [--provider WHO]
        [--account ACCOUNT] [--link URL] [--query Q] [--item ID,...] [--scope SCOPE] [--subject ID] [--context] [--quoted]
    brief.py item --store DIR --key OCC --id ID --question Q --decider WHO --due TIME (--asked-by WHO --request TEXT |
        --inferred) [--needs KIND] [--deliverable NAME] [--dependents WHO;...] [--scope SCOPE] [--subject ID] [common]
    brief.py fact --store DIR --key OCC --id ID --item ID --kind KIND [--measure NAME] --says TEXT --source ID
        [--scope SCOPE] [--subject ID] [common]
    brief.py search --store DIR --key OCC --id ID (--item ID --in WHERE --query Q --found N [--outside] | --read RANGE
        --source ID | --gap TEXT) [common]
    brief.py action --store DIR --key OCC --artifact NAME --id ID --state STATE [--kind KIND --to EMAIL,... --what TEXT
        --deadline TIME [--review-hours N] [--principal-only]] [--evidence TEXT] [--source WHERE --read-at TIME] [common]
    brief.py write --store DIR --key OCC [--artifact NAME] [--for principal|room|EMAIL,...] [--path FILE]
        [--purpose TEXT] [--ask TEXT] [--fresh-hours 24] [common]
    brief.py status --store DIR [--key OCC] [--fresh-hours 24] [common]
    brief.py capture --store DIR --key OCC --id ID --kind decision|commitment --text TEXT --record transcript|notes|summary
        --at WHERE [--quote WORDS --said-by WHO] [--owner WHO --due DATE --consequence TEXT --meanwhile TEXT] [common]
    brief.py close --store DIR --key OCC --project DIR [--next OCC] [--present NAME,...] [common]

common: [--config PREFS] [--now YYYY-MM-DDTHH:MM] [--by SEAT] [--json]. A record prints RECORDED, UNCHANGED (a retry:
nothing written) or HELD (another seat's claim: nothing written, exit 1); write and close print WROTE or UNCHANGED with
the file; status prints UPDATE, EARLY, CURRENT or UNWRITTEN for each brief, then HELD, APPROVE, OPEN and SEARCH lines
for what waits. Exit 0; 1 when held, or when status finds something waiting; 2 when it refuses, said in one line.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "synthesis-chief-of-staff" / "scripts")]
import occurrences as inv  # noqa: E402  the inventory, and the journals' format and fold
import prep_lint  # noqa: E402  the share check, as the linter reads a pack

inv.NAME = "brief"
stop = inv.stop
JOURNAL = "briefs"
KINDS = ("sweep", "occurrence", "thread", "messages", "document", "tab", "attachment", "comments", "tracker", "deck",
         "transcript", "knowledge", "operational", "external")
SIGNED_IN = KINDS[1:11]  # read through an account, which must be this workspace's own (requirement 3)
DIRECT = ("occurrence", "thread", "messages")  # read again after the latest completed sweep, before a draft
FACTS = {"permission": "a permission", "proposal": "a proposed outcome", "estimate": "a cost estimate",
         "planned-release": "a planned release", "spend": "actual spend", "acceptance": "an acceptance",
         "publication": "a publication", "measure": "a measure", "statement": "a statement"}
SCOPES = ("room", "internal", "principal")
DONE = {"send": "sent", "share": "sent", "spend": "done", "file": "done", "deploy": "done", "credentials": "done"}
ORDER = {"draft": 0, "staged": 1, "approved": 2, "sent": 3, "done": 3, "acknowledged": 4}
RECORDS = {"transcript": "the transcript", "notes": "notes", "summary": "a summary"}
SETTLED = ("done", "verified", "waived")
CONTENT = ("review", "approval", "legal", "test")  # checked in the document itself, so done for one version (readiness.py)
SELF = ("assistant", "the assistant", "principal", "the principal")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,49}")
BLOCK = re.compile(r"<!-- brief:(\w+) -->\n(.*?)<!-- /brief:\1 -->(?:\n|\Z)", re.S)
HEADER = re.compile(r"(?m)^[ \t]*(?:\*\*)?(?:When|Who|Event|Briefed):(?:\*\*)?.*\n")
LAST_LOOK = timedelta(minutes=30)
SHOWN = 3  # entries one line of the core shows; the rest are listed under Evidence
LABEL = {"changed": "UPDATE", "early": "EARLY", "current": "CURRENT", "unwritten": "UNWRITTEN"}


# ---- helpers ----------------------------------------------------------------------------------------------------------

def context(args) -> dict:
    prefs = inv.preferences(args.config)
    _, _, addresses, zone, now = inv.principal(prefs, args.now)
    store = Path(args.store).absolute()
    return {"store": store, "root": store.parent, "prefs": prefs, "zone": zone, "now": now, "at": now.isoformat(),
            "by": inv.seat(args.by), "addresses": addresses, "fresh": timedelta(hours=getattr(args, "fresh_hours", 24.0)),
            "config": ["--config", str(Path(args.config).absolute())] if args.config else []}


def slug(value, what: str) -> str:
    if not SLUG.fullmatch(str(value or "")):
        stop(f"{what} reads {value!r}: lower-case letters, digits and dashes, at most 50")
    return str(value)


def words(value, what: str) -> str:
    if not str(value or "").strip():
        stop(f"{what} is missing")
    return " ".join(str(value).split())


def listed(value, sep: str = ",", lower: bool = False) -> list:
    found = [" ".join(v.split()) for v in str(value or "").split(sep) if v.strip()]
    return [v.lower() for v in found] if lower else found


def at(ctx: dict, value, what: str) -> str:
    return inv.when(value, ctx["zone"], what).isoformat()


def moment(ctx: dict, value) -> datetime:
    return inv.moment(value, ctx["zone"])


def shown(ctx: dict, value) -> str:
    return inv.shown(value, ctx["zone"]) if value else "no date"


def opt(flag: str, value) -> list:
    return [flag, str(value)] if value not in (None, "", False) else []


def and_list(names) -> str:
    names = list(names)
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 2 else names) if names else "none"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def scope(value):
    if value not in (None, *SCOPES):
        stop(f"--scope reads {value!r}: room, internal or principal")
    return value


def meeting(ctx: dict, text) -> tuple:
    """(the meeting's work key, the copy that stands for it now, the inventory): any copy names the meeting, whose
    records are kept under the copy first seen, as readiness.py keeps them."""
    account, sep, ident = str(text or "").partition("|")
    if not (sep and account and ident):
        stop(f"--key reads {text!r}: write <calendar account>|<provider occurrence id>, as the inventory shows it")
    seen = inv.view(ctx["store"], ctx["prefs"], ctx["zone"])
    found = seen["occurrences"].get(f"{account}|{ident}")
    if not found:
        stop(f"the inventory holds no occurrence {text}: reconcile the calendar first (occurrences.py)")
    return tuple(found["work_key"].split("|", 1)), seen["occurrences"][found["primary"]], seen


def records(ctx: dict) -> dict:
    return inv.records(ctx["store"], JOURNAL)


def part(okey: tuple, name: str, ident: str = "", artifact: str = "", version: str = "") -> tuple:
    return (*okey, artifact, version, f"{name}:{ident}" if ident else name)


def of(recs: dict, okey: tuple, name: str) -> dict:
    """One meeting's records of one kind, by id."""
    return {k[4].split(":", 1)[1]: v for k, v in sorted(recs.items()) if k[:2] == tuple(okey) and k[4].startswith(name + ":")}


def clean(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if not k.startswith("_")}


def versions_of(work: dict, okey: tuple, art: str) -> list:
    return sorted((int(k[3]), v) for k, v in work.items() if k[:3] == (*okey, art) and k[3] and not k[4])


def latest(recs: dict, okey: tuple, art: str):
    """The record of the last version this script wrote of a brief or pack: what it was built from."""
    built = sorted((int(k[3]), v) for k, v in recs.items() if k[:3] == (*okey, art) and k[4] == "built")
    return {**built[-1][1], "version": built[-1][0]} if built else None


def put(ctx: dict, key: tuple, op: str, sets: dict, artifact: str = "", clears: tuple = ()) -> tuple:
    """Append one entry for one record when it changes it, under the journal's lock: (exit code, result). An option not
    given keeps what is recorded; a deliverable another seat claims in the readiness records is left as it is (exit 1)."""
    with inv.held(ctx["store"], JOURNAL) as append:
        rec = records(ctx).get(key, {})
        changes = {k: v for k, v in sets.items() if v is not None and rec.get(k) != v}
        changes.update({k: None for k in clears if rec.get(k) is not None and k not in changes})
        if not changes:
            return 0, {"recorded": False, "key": list(key), "record": clean(rec)}
        whose = artifact and claimed(ctx, key[:2], artifact)
        if whose:
            return 1, {"recorded": False, "held_by": whose, "key": list(key)}
        append([{"v": 1, "at": ctx["at"], "by": ctx["by"], "op": op, "key": list(key), "set": changes}])
        return 0, {"recorded": True, "key": list(key), "record": clean({**rec, **changes})}


def claimed(ctx: dict, okey: tuple, artifact: str):
    """The seat whose claim in the readiness records holds a deliverable, when it is another seat."""
    whose = inv.holder(inv.records(ctx["store"]), (*okey, artifact, "", ""), ctx["by"])
    return whose and whose["by"]


def readiness(ctx: dict, command: str, *args) -> dict:
    """One readiness.py command, run through its interface (references/readiness.md) and never around it: its answer
    and exit code, and its refusal said as this script's own."""
    done = subprocess.run([sys.executable, "-s", str(HERE / "readiness.py"), command, "--store", str(ctx["store"]),
                           *ctx["config"], "--now", ctx["at"], "--by", ctx["by"], "--json", *map(str, args)],
                          capture_output=True, text=True)
    if done.returncode not in (0, 1) or not done.stdout.lstrip().startswith("{"):
        stop((done.stderr.strip().splitlines() or ["readiness.py gave no answer"])[-1].split(": ", 1)[-1])
    return {**json.loads(done.stdout), "exit": done.returncode}


def waits(found: dict) -> tuple:
    return 1, {"recorded": False, "held_by": found.get("held_by"), "key": found.get("key")}


def taken(ctx: dict, path: Path):
    """Another live session's board claim over a file this writes (binding rule 12): its seat, or None. A board that
    cannot be read leaves nothing written."""
    for base in (HERE.parents[2], Path(os.environ.get("SYNTHESIS_HOME") or Path.home() / ".synthesis" / "v5") / "current"):
        if (base / "synthesis" / "board.py").is_file():
            sys.path.insert(0, str(base))
            break
    try:
        from synthesis import board
    except ImportError as exc:
        stop(f"the board cannot be read ({exc}), so another session's claim on {path} cannot be ruled out: run this from "
             "the installed synthesis-skills plugin or a checkout of it")
    found = board.holders(str(path), exclude=ctx["by"])
    return found[0].session if found else None


def inside(ctx: dict, path: Path, what: str) -> Path:
    if ctx["root"].resolve() not in path.resolve().parents:
        stop(f"{path} is outside this workspace's records ({ctx['root']}): {what} stay in the owning workspace")
    return path


def write_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    spare.write_text(text, encoding="utf-8")
    os.replace(spare, path)


def subjects(ctx: dict, recs: dict = None) -> dict:
    recs = records(ctx) if recs is None else recs
    return {k[4].split(":", 1)[1]: v for k, v in recs.items() if k[:4] == ("", "", "", "") and k[4].startswith("subject:")}


def known(ctx: dict, value):
    if value and value not in subjects(ctx):
        stop(f"no restricted subject {value} is recorded: brief.py restrict first")
    return value


def carries(text, terms):
    return next((t for t in terms if re.search(rf"(?i)(?<!\w){re.escape(t)}(?!\w)", text or "")), None)


def outside(ctx: dict, query) -> None:
    """A search outside the workspace never carries a restricted subject's words (requirement 3)."""
    for sid, subject in sorted(subjects(ctx).items()):
        term = carries(query, subject["terms"])
        if term:
            stop(f"the query carries {term!r}, a term of the restricted subject {sid}: a search outside the workspace "
                 "carries no restricted or private context; search with public words only")


def shareable(ctx: dict, text: str, readers: list) -> list:
    """The linter's share check, with the terms of each restricted subject not open to every one of these readers."""
    terms = [t for s in subjects(ctx).values() if any(p not in s["people"] for p in readers) for t in s["terms"]]
    return prep_lint.check_share(text.splitlines(), terms)


# ---- the records ----------------------------------------------------------------------------------------------------

def restrict(ctx: dict, args) -> tuple:
    sid = slug(args.subject, "--subject")
    terms = listed(args.terms) or stop("--terms is empty: name the words that mark the matter")
    people = listed(args.people, lower=True)
    if not people or not all("@" in p for p in people):
        stop("--people names by address each person the matter is open to")
    return put(ctx, ("", "", "", "", f"subject:{sid}"), "restrict",
               {"terms": terms, "people": sorted(people), "source": words(args.source, "--source")})


def source(ctx: dict, args) -> tuple:
    okey, r, seen = meeting(ctx, args.key)
    sid, art = slug(args.id, "--id"), slug(args.artifact, "--artifact")
    if args.kind not in KINDS:
        stop(f"--kind reads {args.kind!r}: one of {', '.join(KINDS)}")
    if args.access not in (None, "ok", "partial", "none"):
        stop(f"--access reads {args.access!r}: ok, partial or none")
    supports = words(args.supports, "--supports")
    if bool(args.read_at) == bool(args.expected):
        stop("give --read-at, when the source was read, or --expected for one the brief still lacks")
    read = args.read_at and inv.when(args.read_at, ctx["zone"], "--read-at")
    if read and read > ctx["now"]:
        stop(f"--read-at {read:%Y-%m-%d %H:%M} is after now: a source is recorded once it has been read")
    account = str(args.account or "").strip().lower() or None
    if read and args.kind in SIGNED_IN and not account:
        stop(f"--account is missing: a {args.kind} is read through an account, and only this workspace's own may read it")
    own = sorted(seen["calendars"])
    if account and "@" in account and account not in own:
        stop(f"{account} is not this workspace's account ({', '.join(own) or 'none read yet'}): read the source with the "
             "workspace's own account")
    if args.kind == "external":
        outside(ctx, args.query)
    recs, items = records(ctx), listed(args.item)
    for iid in items:
        if part(okey, "item", iid) not in recs:
            stop(f"no item {iid} is recorded for {args.key}: brief.py item first")
    prior = recs.get(part(okey, "source", sid), {})
    sets = {"kind": args.kind, "supports": supports, "read_at": read and read.isoformat(), "expected": bool(args.expected),
            "due": args.due and at(ctx, args.due, "--due"), "source_version": args.source_version, "account": account,
            "access": args.access or ("ok" if read else None), "range": args.range, "provider": args.provider, "link": args.link,
            "query": args.query, "items": items or None, "scope": scope(args.scope), "subject": known(ctx, args.subject),
            "context": args.context, "quoted": args.quoted}
    clears = {"ok": ("provider", "range"), "partial": ("provider",), "none": ("range",)}.get(sets["access"], ()) + (
        ("due",) if read else ())
    if args.expected:  # the read an early brief waits for is a prerequisite, so readiness never says ready without it
        done = readiness(ctx, "require", "--key", args.key, "--artifact", art, "--id", f"read-{sid}", "--kind", "input",
                         "--owner", "the assistant", "--owes", f"a read of {sid}: {supports}", "--source", "the brief's focused sweep",
                         "--consequence", f"the brief may miss what {sid} says", "--meanwhile", f"the brief names {sid} as a missing source",
                         "--days", "0", "--before", "meeting", *opt("--need-by", sets["due"]))
    else:
        done = readiness(ctx, "source", "--key", args.key, "--artifact", art, "--id", sid, "--supports", supports,
                         "--read-at", sets["read_at"], "--access", sets["access"], *opt("--source-version", args.source_version),
                         *opt("--range", args.range), *opt("--provider", args.provider), *opt("--account", account),
                         *(["--context"] if args.context or args.kind == "sweep" else []))
        if not done["exit"] and prior.get("expected"):
            done = readiness(ctx, "mark", "--key", args.key, "--artifact", art, "--id", f"read-{sid}", "--status", "done",
                             "--evidence", f"read {shown(ctx, sets['read_at'])}: {supports}")
    if done["exit"]:
        return waits(done)
    return put(ctx, part(okey, "source", sid), "source", sets, artifact=art, clears=clears)


def needed(value):
    """What answers an item: a fact of one kind, or a measure of one name (measure:sales)."""
    if not value:
        return None
    kind, _, name = str(value).partition(":")
    if kind not in FACTS or (kind == "measure") != bool(name.strip()):
        stop(f"--needs reads {value!r}: one of {', '.join(k for k in FACTS if k != 'measure')}, or measure:<what it counts>")
    return f"{kind}:{name.strip().lower()}" if name.strip() else kind


def item(ctx: dict, args) -> tuple:
    okey, r, seen = meeting(ctx, args.key)
    iid = slug(args.id, "--id")
    if args.inferred and (args.asked_by or args.request):
        stop("--inferred is a contribution no one asked for: it takes no --asked-by or --request")
    if not args.inferred and not (args.asked_by or args.request):
        stop("say whether the item was asked for (--asked-by, and --request quoted with when) or is an --inferred contribution")
    if not args.inferred and not (args.asked_by and args.request):
        stop("a request names who asked (--asked-by) and where, quoted with when (--request)")
    deliverable = args.deliverable and slug(args.deliverable, "--deliverable")
    if deliverable and (*okey, deliverable, "", "") not in inv.records(ctx["store"]):
        stop(f"{deliverable} is no deliverable recorded for {args.key}: promise it first (readiness.py promise)")
    sets = {"question": words(args.question, "--question"), "decider": words(args.decider, "--decider"),
            "due": at(ctx, words(args.due, "--due"), "--due"), "needs": needed(args.needs), "deliverable": deliverable,
            "dependents": listed(args.dependents, ";") or None, "inferred": bool(args.inferred),
            "request": {} if args.inferred else {"asked_by": words(args.asked_by, "--asked-by"), "source": words(args.request, "--request")},
            "scope": scope(args.scope), "subject": known(ctx, args.subject)}
    return put(ctx, part(okey, "item", iid), "item", sets, artifact="pack")


def fact(ctx: dict, args) -> tuple:
    okey, r, seen = meeting(ctx, args.key)
    fid = slug(args.id, "--id")
    if args.kind not in FACTS:
        stop(f"--kind reads {args.kind!r}: one of {', '.join(FACTS)}")
    if (args.kind == "measure") != bool(str(args.measure or "").strip()):
        stop("--measure names what a measure counts (sales, clicks), and only a measure takes one")
    recs = records(ctx)
    for name, ident, how in (("item", args.item, "brief.py item"), ("source", args.source, "brief.py source")):
        if part(okey, name, str(ident or "")) not in recs:
            stop(f"no {name} {ident} is recorded for {args.key}: {how} first")
    sets = {"item": args.item, "kind": args.kind, "measure": args.measure and args.measure.strip().lower(),
            "says": words(args.says, "--says"), "source": args.source, "scope": scope(args.scope), "subject": known(ctx, args.subject)}
    return put(ctx, part(okey, "fact", fid), "fact", sets, artifact="pack", clears=() if args.kind == "measure" else ("measure",))


def search(ctx: dict, args) -> tuple:
    okey, r, seen = meeting(ctx, args.key)
    key, recs = part(okey, "search", slug(args.id, "--id")), records(ctx)
    if args.read or args.gap:
        if key not in recs:
            stop(f"no search {args.id} is recorded for {args.key}: record it first, with where it looked and what it found")
        if args.read and args.gap:
            stop("a search ends in a bounded read (--read, with --source) or a named gap (--gap), not both")
        if args.read and part(okey, "source", str(args.source or "")) not in recs:
            stop("--read names the bounded range read directly, and --source the source recorded for that read (brief.py source)")
        sets = {"read": args.read and words(args.read, "--read"), "via": args.source, "gap": args.gap and words(args.gap, "--gap")}
        clears = ("gap",) if args.read else ("read", "via")
    else:
        if args.found is None or args.found < 0 or not (args.item and args.where and args.query):
            stop("a search names its --item, where it looked (--in), its --query and how many it --found")
        if part(okey, "item", args.item) not in recs:
            stop(f"no item {args.item} is recorded for {args.key}: brief.py item first")
        if args.outside:
            outside(ctx, args.query)
        sets, clears = {"item": args.item, "where": words(args.where, "--in"), "query": words(args.query, "--query"),
                        "found": args.found, "outside": args.outside}, ()
    return put(ctx, key, "search", sets, artifact="pack", clears=clears)


def reach(ctx: dict, okey: tuple, art: str, to: list) -> None:
    """A send or share goes only to the readers its pack was written for, and never carries what they may not see."""
    if art == "pack":
        stop("the pack is the principal's own brief, sent or shared to no one: write a room's pack with --for room")
    readers = (latest(records(ctx), okey, art) or {}).get("readers")
    if readers == ["principal"]:
        stop(f"the {art} was written for the principal alone: it is sent or shared to no one")
    strangers = [p for p in to if readers and p not in readers]
    if strangers:
        stop(f"{', '.join(strangers)} is not among the readers the {art} was written for ({', '.join(readers)}): write a pack "
             "for those readers, or leave them out")
    versions = versions_of(inv.records(ctx["store"]), okey, art)
    path = versions and Path(versions[-1][1]["path"])
    found = path and path.is_file() and shareable(ctx, path.read_text(encoding="utf-8"), to)
    if found:
        stop(f"the {art} carries what its readers may not see: line {found[0].line}: {found[0].message}")


def action(ctx: dict, args) -> tuple:
    okey, r, seen = meeting(ctx, args.key)
    art, aid = slug(args.artifact, "--artifact"), slug(args.id, "--id")
    if (*okey, art, "", "") not in inv.records(ctx["store"]):
        stop(f"no {art} is recorded for {args.key}: promise it first (readiness.py promise)")
    key = part(okey, "action", aid, artifact=art)
    rec, state = records(ctx).get(key, {}), args.state
    kind, was, only = rec.get("kind") or args.kind, rec.get("state"), bool(rec.get("principal_only") or args.principal_only)
    if state not in ORDER:
        stop(f"--state reads {state!r}: one of {', '.join(ORDER)}")
    if not rec and (kind not in DONE or not (args.to and args.what and args.deadline)):
        stop(f"a new action names its --kind ({', '.join(DONE)}), who it goes --to, --what exactly is done and its --deadline")
    if not rec and state not in ("draft", "staged"):
        stop("a new action starts as a draft or staged: nothing is approved, sent or done before it is staged")
    if state in ("sent", "done", "acknowledged") and (state == "done") != (DONE[kind] == "done"):
        stop(f"a {kind} ends {DONE[kind]}" + (", then acknowledged" if DONE[kind] == "sent" else "") + f", never {state}")
    if was and ORDER[state] < ORDER[was]:
        stop(f"{aid} is {was}: no state goes back")
    history, step = list(rec.get("history") or []), {"state": state, "at": ctx["at"]}
    if state == "approved" and was != state:
        if only:
            stop(f"{aid} is principal-only: the principal makes it, so it goes from staged to sent when its source shows "
                 "it, and no one approves it")
        if was != "staged":
            stop(f"{aid} is {was}: only a staged action, its exact text and readers prepared, is approved")
        step["evidence"] = words(args.evidence, "--evidence")
    if state in ("sent", "done", "acknowledged") and was != state:
        if not (args.source and args.read_at):
            stop(f"--source and --read-at are missing: {aid} is {state} only when its source shows it, read after it was {was}")
        read = inv.when(args.read_at, ctx["zone"], "--read-at")
        if state == "acknowledged" and was != "sent":
            stop(f"{aid} is {was}: an acknowledgement follows a send")
        if state != "acknowledged" and was in (None, "draft"):
            stop(f"{aid} is a draft: it is {DONE[kind]} only once staged" + ("" if only else " and approved"))
        if state != "acknowledged" and not only and was != "approved":
            stop(f"{aid} waits for the principal's approval of the exact action: it is {DONE[kind]} only once approved")
        since = history[-1]["read_at"] if state == "acknowledged" else history[-1]["at"]
        if read > ctx["now"] or read < moment(ctx, since):
            stop(f"the source was read {read:%Y-%m-%d %H:%M}, " + ("after now" if read > ctx["now"] else
                 f"before {aid} was {was} ({shown(ctx, since)}): a read from before cannot show it"))
        step.update(source=words(args.source, "--source"), read_at=read.isoformat())
    to = listed(args.to, lower=True) or rec.get("to") or []
    if kind in ("send", "share") and state in ("draft", "staged", "approved"):
        reach(ctx, okey, art, to)
    sets = {"kind": kind, "to": to or None, "what": args.what and words(args.what, "--what"),
            "deadline": args.deadline and at(ctx, args.deadline, "--deadline"), "review_hours": args.review_hours,
            "principal_only": only or None, "state": state, "history": history + [step] if was != state else None}
    code, result = put(ctx, key, "action", sets, artifact=art)
    sent = next((h for h in (result.get("record") or {}).get("history") or [] if h["state"] == "sent"), None)
    if not code and sent and kind in ("send", "share"):  # the delivery is the readiness records' to keep, once its source shows it
        done = readiness(ctx, "mark", "--key", args.key, "--artifact", art, "--id", "delivery", "--status", "done",
                         "--evidence", f"{sent['source']}, read {shown(ctx, sent['read_at'])}")
        if done["exit"]:
            return waits(done)
    return code, result


# ---- what a brief holds ---------------------------------------------------------------------------------------------

def admits(rec: dict, readers: list, room: list, ours: set, subs: dict) -> bool:
    """Whether every reader may read a record: its scope (the principal alone unless it says otherwise; the principal's
    own organization; the meeting's room) and its restricted subject's people. The principal's own brief keeps out a
    restricted matter whose people are not all of this room, so it never reaches a mixed room."""
    subject = rec.get("subject")
    kind = rec.get("scope") or ("room" if subject else "principal")
    if readers != ["principal"] and (kind == "principal" or kind == "internal" and any(p.split("@")[-1] not in ours for p in readers)
                                     or kind == "room" and any(p not in room for p in readers)):
        return False
    people = (subs.get(subject) or {}).get("people", [])
    return not subject or all(p in people for p in (room if readers == ["principal"] else readers))


def effective(fact_: dict, sources: dict) -> dict:
    src = sources.get(fact_["source"], {})
    return {"scope": fact_.get("scope") or src.get("scope"), "subject": fact_.get("subject") or src.get("subject")}


def refresh(ctx: dict, r: dict, sources: dict) -> list:
    """What the refresh before a draft still lacks (requirement 3): the latest completed sweep, then the occurrence, its
    live thread and the participants' recent messages read again after it and after the meeting last changed."""
    sweeps = [moment(ctx, s["read_at"]) for s in sources.values() if s["kind"] == "sweep" and s.get("read_at")]
    if not sweeps:
        return ["no sweep is recorded (the latest completed workspace sweep, as --kind sweep)",
                "the occurrence, its thread and the participants' messages read after it"]
    anchor, changed, lacking = max(sweeps), moment(ctx, r["changed_at"]), []
    for kind in DIRECT:
        last = max((moment(ctx, s["read_at"]) for s in sources.values() if s["kind"] == kind and s.get("read_at")), default=None)
        if last is None or last < anchor:
            lacking.append(f"no {kind} read after the sweep of {shown(ctx, anchor.isoformat())}")
        elif last < changed:
            lacking.append(f"the meeting changed ({', '.join(r['changed']) or 'its record'}) at {shown(ctx, r['changed_at'])}, "
                           f"after the {kind} was read")
    return lacking


def usable(ctx: dict, r: dict, seen: dict) -> dict:
    """The meeting's minutes the principal can use: what is left of it, less what other planned meetings overlap."""
    if r["all_day"]:
        return {"minutes": None, "of": None, "text": "all day"}
    zone, start, end = ctx["zone"], moment(ctx, r["start"]), moment(ctx, r["end"])
    begin, lost, why = max(start, ctx["now"]), 0.0, []
    edge = begin
    for lo, hi, title in sorted((max(begin, moment(ctx, x["start"])), min(end, moment(ctx, x["end"])), x["title"])
                                for x in (seen["occurrences"][k] for k in r["conflicts"])):
        if hi > lo:
            why.append(f"{title} overlaps {lo.astimezone(zone):%H:%M}-{hi.astimezone(zone):%H:%M}")
            lost += max(0.0, (hi - max(lo, edge)).total_seconds())
            edge = max(edge, hi)
    total, left = int((end - start).total_seconds() // 60), max(0, int(((end - begin).total_seconds() - lost) // 60))
    why += [f"under way since {start.astimezone(zone):%H:%M}"] if ctx["now"] > start else []
    return {"minutes": left, "of": total, "text": f"{left} of {total} minutes" + (f" ({'; '.join(why)})" if why else "")}


def deadlines(ctx: dict) -> dict:
    """Each step's dates as the rituals last planned them (lead_times.py's schedule), by key."""
    return {tuple(e["key"]): e for e in inv.entries(ctx["store"], "schedule") if e.get("kind") == "deadline"}


def judged(iid: str, it: dict, facts: dict, sources: dict, searches: dict) -> dict:
    """An item, its evidence, and whether that evidence answers its question: a fact of the kind it needs, from a source
    read whole; a failed search stays open until a bounded read or a named gap."""
    kind, _, measure = (it.get("needs") or "").partition(":")
    need = measure or FACTS.get(kind, "evidence")
    mine = sorted((fid, f) for fid, f in facts.items() if f["item"] == iid)
    good, why, other = [], [], {}
    for fid, f in mine:
        src = sources.get(f["source"], {})
        if kind and (f["kind"] != kind or kind == "measure" and f.get("measure") != measure):
            other.setdefault(f.get("measure") if f["kind"] == "measure" == kind else FACTS[f["kind"]], []).append(fid)
        elif src.get("quoted"):
            why.append(f"{fid} is seen only quoted in a reply ({f['source']}): read the original message")
        elif src.get("expected") or src.get("access") == "none":
            why.append(f"{fid} rests on {f['source']}, which is not read")
        else:
            good.append(fid)
    why = [f"{and_list(ids)} " + (f"count{'s' if len(ids) == 1 else ''} {word}, never a stand-in for {need}" if kind == "measure" else
                                  f"{'is' if len(ids) == 1 else 'are each'} {word}, not {need}") for word, ids in sorted(other.items())] + why
    why += [f"{sid} has no access" + (f": {s['provider']} can provide it" if s.get("provider") else "")
            for sid, s in sorted(sources.items()) if iid in (s.get("items") or []) and s.get("access") == "none"]
    for sid, s in sorted(searches.items()):
        if s.get("item") == iid and not s.get("found"):
            why.append(f"{sid}: a named gap: {s['gap']}" if s.get("gap") else f"{sid} read directly: {s['read']}" if s.get("read")
                       else f"{sid} found nothing in {s['where']}: make a bounded read or name the gap")
    return {"id": iid, **{k: it.get(k) for k in ("question", "decider", "needs", "deliverable", "due", "scope", "subject")},
            "dependents": it.get("dependents") or [], "request": it.get("request") or None, "inferred": bool(it.get("inferred")),
            "evidence": [fid for fid, _ in mine], "answered": bool(good),
            "why": None if good else f"missing {need}: " + ("; ".join(why) or "no fact of it recorded")}


def pending(ctx: dict, okey: tuple, recs: dict, work: dict) -> list:
    """Each staged action of the meeting: held for the principal's own send, or staged for the principal's approval."""
    rows = []
    for key, a in sorted(recs.items()):
        if key[:2] != tuple(okey) or not key[4].startswith("action:"):
            continue
        versions, done = versions_of(work, okey, key[2]), a["state"] in ("sent", "done", "acknowledged")
        review = a.get("deadline") and (moment(ctx, a["deadline"]) - timedelta(hours=a.get("review_hours") or 0)).isoformat()
        rows.append({"id": key[4].split(":", 1)[1], "artifact": key[2], **{k: a.get(k) for k in ("kind", "state", "to", "what", "deadline")},
                     "principal_only": bool(a.get("principal_only")), "review_from": review, "history": a.get("history") or [],
                     "held": bool(a.get("principal_only")) and a["state"] in ("draft", "staged"),
                     "waiting": None if done or a["state"] != "staged" else "your send" if a.get("principal_only") else "your approval",
                     "late": not done and bool(a.get("deadline")) and ctx["now"] > moment(ctx, a["deadline"]),
                     "finished": versions[-1][1]["path"] if versions else None})
    return rows


def prep(ctx: dict, okey: tuple, art: str, sources: dict, work: dict, version: int) -> str:
    """The prep status the brief shows: what keeps it open, in the readiness records' own terms (references/readiness.md)."""
    prereqs = {k[4]: v for k, v in sorted(work.items()) if k[:3] == (*okey, art) and k[4] and not k[3]}
    decision = next((p for p in prereqs.values() if p.get("kind") == "decision" and p.get("status", "open") not in SETTLED), None)
    if decision:
        return f"waiting for {decision['owner']}'s decision: {decision['owes']}"
    missing = sorted(sid for sid, s in sources.items() if s.get("expected"))
    reasons = [f"early: {len(missing)} source{'s' if len(missing) > 1 else ''} not read yet ({', '.join(missing)})"] if missing else []
    for pid, p in prereqs.items():
        status, bound = p.get("status", "open"), p.get("for_version")
        if pid.startswith("read-"):
            continue
        if status not in SETTLED:
            reasons.append(f"{pid} {status} ({p.get('owner')} owes {p.get('owes')})")
        elif p.get("kind") in CONTENT and status != "waived" and bound is not None and bound != version:
            reasons.append(f"{pid} {status} for version {bound}, not this version {version}")
    reasons += [f"no access to {sid}" + (f" ({s['provider']} can provide it)" if s.get("provider") else "")
                for sid, s in sorted(sources.items()) if not s.get("context") and (
                    s.get("access") == "none" or s.get("access") == "partial" and not s.get("range"))]
    old = [sid for sid, s in sorted(sources.items()) if s.get("read_at") and s["kind"] != "sweep" and not s.get("context")
           and ctx["now"] - moment(ctx, s["read_at"]) > ctx["fresh"]]
    reasons += [f"read again: {', '.join(old)}, past the freshness window"] if old else []
    return "work in progress: " + "; ".join(reasons) if reasons else "nothing open: each source read and each prerequisite settled"


def next_check(ctx: dict, r: dict, okey: tuple, art: str, sources: dict, work: dict, actions: list, sched: dict) -> dict:
    """When the brief is looked at again: the earliest of the full sweep's read, the last look before the meeting, the
    oldest source leaving its freshness window, a prerequisite's due time and an action's review time or deadline."""
    found = []
    missing = sorted((sid, s) for sid, s in sources.items() if s.get("expected"))
    if missing:
        dues = [moment(ctx, s["due"]) for _, s in missing if s.get("due")]
        found.append((min(dues) if dues else None, f"when the full sweep has read {and_list(sid for sid, _ in missing)}"))
    if not r["all_day"]:
        found.append((moment(ctx, r["start"]) - LAST_LOOK, "the last look before the meeting"))
    reads = [moment(ctx, s["read_at"]) for s in sources.values() if s.get("read_at") and not s.get("context") and s["kind"] != "sweep"]
    found += [(min(reads) + ctx["fresh"], "the oldest source leaves its freshness window")] if reads else []
    for k, p in sorted(work.items()):
        if k[:3] == (*okey, art) and k[4] and not k[3] and not k[4].startswith("read-") and p.get("status", "open") not in SETTLED:
            due = (sched.get(k) or {}).get("due") or p.get("need_by")
            found += [(moment(ctx, due), f"{k[4]} is due from {p.get('owner')}")] if due else []
    for a in actions:
        if a["waiting"]:
            found += [(moment(ctx, a["review_from"]), f"{a['id']} opens for {a['waiting']}"), (moment(ctx, a["deadline"]), f"{a['id']} is due")]
    future = sorted(((t, why) for t, why in found if t and t > ctx["now"]), key=lambda f: f[0])
    if future:
        return {"at": future[0][0].isoformat(), "why": future[0][1], "text": f"{shown(ctx, future[0][0].isoformat())}, {future[0][1]}"}
    undated = [why for t, why in found if t is None]
    return {"at": None, "why": undated[0] if undated else None, "text": undated[0] if undated else "none: the meeting is under way or over"}


def bearing(items: dict, ids) -> list:
    return [{"item": i, "question": items[i]["question"], "decider": items[i]["decider"]} for i in sorted(set(ids)) if i in items]


def carried(recs: dict, okey: tuple):
    """What a closed loop carried into this meeting: from which meeting, its decisions and its commitments."""
    loops = sorted(((v.get("start") or "", k[:2], v) for k, v in recs.items() if k[4] == "loop" and v.get("next") == "|".join(okey)),
                   key=lambda x: x[0])
    if not loops:
        return None
    _, src, loop = loops[-1]
    caps = of(recs, src, "capture")
    return {"from": "|".join(src), "title": loop.get("title"), "start": loop.get("start"),
            "decisions": sorted(c for c, v in caps.items() if v["kind"] == "decision"),
            "commitments": sorted(c for c, v in caps.items() if v["kind"] == "commitment"),
            "owed": {c: {"owner": v["owner"], "due": v["due"]} for c, v in caps.items() if v["kind"] == "commitment"}}


def assemble(ctx: dict, okey: tuple, r: dict, seen: dict, art: str, readers: list, recs: dict, work: dict, prior) -> dict:
    """What a brief or pack holds for its readers now: each record they may read, what changed since its last version,
    what it lacks, and what waits."""
    private, room = readers == ["principal"], sorted(p["email"] for p in r["people"] if p["email"])
    ours, subs = inv.domains(ctx["addresses"], seen["occurrences"]), subjects(ctx, recs)
    sources, facts, items, searches = (of(recs, okey, n) for n in ("source", "fact", "item", "search"))
    open_to = lambda rec: admits(rec, readers, room, ours, subs)  # noqa: E731
    facts_in = {fid: f for fid, f in facts.items() if open_to(effective(f, sources))}
    sources_in = {sid: s for sid, s in sources.items() if open_to(s)}
    items_in = {iid: i for iid, i in items.items() if open_to(i)}
    named = {s.get("subject") for s in [*sources.values(), *items.values()]} | {effective(f, sources)["subject"] for f in facts.values()}
    held_out = sorted(s for s in named if s and private and not open_to({"subject": s}))
    basis, said, changes = (prior or {}).get("basis") or {}, (prior or {}).get("said") or {}, []
    for fid, f in sorted(facts_in.items()):
        was = said.get(fid)
        if prior and was != {"says": f["says"], "source": f["source"]}:
            changes.append({"id": fid, "what": "fact", "was": was, "affects": bearing(items_in, [f["item"]]),
                            "now": {"says": f["says"], "source": f["source"], "read_at": sources.get(f["source"], {}).get("read_at")}})
    shown_with = {c["now"]["source"] for c in changes}  # a source a changed fact now cites is shown with that fact
    for sid, s in sorted(sources_in.items()):
        was = basis.get(sid)
        if not prior or sid in shown_with or s.get("expected") or s.get("context") or s["kind"] == "sweep" or was and not was.get("expected") and (
                was["supports"], was.get("source_version"), was.get("access")) == (s["supports"], s.get("source_version"), s.get("access")):
            continue
        cited = [f["item"] for f in facts_in.values() if f["source"] == sid] + list(s.get("items") or [])
        changes.append({"id": sid, "what": "source", "missing": bool(was and was.get("expected")), "affects": bearing(items_in, cited),
                        "was": None if not was or was.get("expected") else {"supports": was["supports"], "read_at": was.get("read_at")},
                        "now": {"supports": s["supports"], "read_at": s["read_at"], "source_version": s.get("source_version")}})
    if prior and moment(ctx, r["changed_at"]) > moment(ctx, prior["at"]):
        changes.append({"id": "meeting", "what": "meeting", "was": None, "affects": [], "now": {"changed": r["changed"], "at": r["changed_at"]}})
    versions, actions = versions_of(work, okey, art), pending(ctx, okey, recs, work)
    return {"private": private, "readers": readers, "ours": ours, "sources_in": sources_in, "facts_in": facts_in,
            "items": {iid: judged(iid, i, facts_in, sources_in, searches) for iid, i in items_in.items()}, "searches": searches,
            "changes": changes, "held_out": held_out, "actions": actions,
            "missing": [{"id": sid, "supports": s["supports"], "due": s.get("due")} for sid, s in sorted(sources_in.items()) if s.get("expected")],
            "read": {sid: s for sid, s in sources.items() if not s.get("expected")}, "basis": {
                sid: {k: s.get(k) for k in ("kind", "supports", "read_at", "source_version", "access", "expected")} for sid, s in sources.items()},
            "said": {fid: {"says": f["says"], "source": f["source"]} for fid, f in facts.items()},
            "usable": usable(ctx, r, seen), "carried": carried(recs, okey),
            "next": next_check(ctx, r, okey, art, sources_in, work, actions, deadlines(ctx)),
            "prep": prep(ctx, okey, art, sources_in, work, (versions[-1][0] if versions else 0) + 1)}


# ---- the text of a brief or pack --------------------------------------------------------------------------------------

def names(r: dict, emails, ours: set) -> str:
    """People by name, each outside the principal's own organization with the domain they come from."""
    known_ = {p["email"]: p["name"] for p in r["people"] if p["email"]}
    return ", ".join(sorted(known_.get(e, e) + ("" if e.split("@")[-1] in ours else f" ({e.split('@')[-1]})") for e in emails))


def change_text(ctx: dict, c: dict) -> str:
    now = c["now"]
    if c["what"] == "fact":
        was = '"{}" ({}) → '.format(c["was"]["says"], c["was"]["source"]) if c["was"] else "new: "
        text = f'{c["id"]}: {was}"{now["says"]}" ({now["source"]}' + (f", read {shown(ctx, now['read_at'])}" if now.get("read_at") else "") + ")"
    elif c["what"] == "source":
        text = c["id"] + (" (was missing)" if c.get("missing") else "") + f': "{now["supports"]}" (read {shown(ctx, now["read_at"])})' + (
            f', was "{c["was"]["supports"]}"' if c["was"] and c["was"]["supports"] != now["supports"] else "")
    elif c["what"] == "meeting":
        text = f"the meeting changed ({', '.join(now['changed']) or 'its record'}) at {shown(ctx, now['at'])}, after its sources were read"
    else:
        text = f"the file changed since version {now['version']} was recorded: record it or restore it"
    return text + "".join(f"; affects {a['item']}: {a['question']} ({a['decider']} decides)" for a in c["affects"])


def capped(entries: list, overflow: list, label: str) -> str:
    overflow += [f"{label}: {e}" for e in entries[SHOWN:]]
    return "; ".join(entries[:SHOWN]) + (f"; and {len(entries) - SHOWN} more under Evidence" if len(entries) > SHOWN else "")


def header(ctx: dict, r: dict, view: dict, briefed) -> str:
    zone, readers = ctx["zone"], view["readers"]
    when = (shown(ctx, r["start"]) + ", all day" if r["all_day"] else
            f"{shown(ctx, r['start'])}-{moment(ctx, r['end']).astimezone(zone):%H:%M}")
    people = [p["email"] for p in r["people"] if p["email"]] if view["private"] else readers
    rows = [f"**When:** {when}", f"**{'Who' if view['private'] else 'Shared with'}:** {names(r, people, view['ours']) or 'no one else'}",
            f"**Event:** `{r['id']}`"]
    return "\n".join(rows + ([f"**Briefed:** {briefed}"] if view["private"] else []))


def status_block(ctx: dict, view: dict, prior, overflow: list, work: dict, okey: tuple, art: str, r: dict) -> str:
    rows = [f"**Usable time:** {view['usable']['text']}", f"**Prep status:** {view['prep']}", f"**Next check:** {view['next']['text']}"]
    if view["changes"]:
        rows.append(f"**Changed since version {prior['version']} ({shown(ctx, prior['at'])}):** "
                    + capped([change_text(ctx, c) for c in view["changes"]], overflow, "changed"))
    if view["missing"]:
        dues = [m["due"] for m in view["missing"] if m["due"]]
        rows.append("**Missing sources:** " + ", ".join(f"{m['id']} ({m['supports']})" for m in view["missing"]) + ": not read yet"
                    + (f"; the full sweep reads {'it' if len(view['missing']) == 1 else 'them'} by {shown(ctx, max(dues))}" if dues else ""))
    for word, label in (("your send", "Held for your send"), ("your approval", "For your approval")):
        entries = [f"{a['id']}: " + (a["artifact"] if word == "your send" else a["what"]) + f" to {names(r, a['to'], view['ours'])}, by "
                   f"{shown(ctx, a['deadline'])}; review it from {shown(ctx, a['review_from'])}"
                   + (f"; the finished {a['artifact']}: {a['finished']}" if a["finished"] else "") for a in view["actions"] if a["waiting"] == word]
        rows += [f"**{label}:** " + capped(entries, overflow, label.lower())] if entries else []
    owed, sched = {}, deadlines(ctx)
    for k, p in sorted(work.items()):
        if k[:3] == (*okey, art) and k[4] and not k[3] and not k[4].startswith("read-") and p.get("status", "open") not in SETTLED:
            due = (sched.get(k) or {}).get("due") or p.get("need_by")
            owed.setdefault(str(p.get("owner")), []).append(f"{k[4]} ({p.get('owes')}) by {shown(ctx, due)}")
            overflow.append(f"{k[4]}: {p.get('owner')} owes {p.get('owes')}, {p.get('status', 'open')}, by {shown(ctx, due)}; if missed, "
                            f"{p.get('consequence')}; meanwhile, {p.get('meanwhile')}; from {p.get('source')}")
    rows += ["**Waiting on:** " + capped([f"{who}: " + "; ".join(rest) for who, rest in sorted(owed.items())], [], "waiting on")] if owed else []
    entries = [f"{i['id']}: {i['question']} ({i['decider']} decides by {shown(ctx, i['due'])}; {i['why']})"
               for i in view["items"].values() if not i["answered"]]
    rows += ["**Open:** " + capped(entries, overflow, "open")] if entries else []
    if view["held_out"]:
        n = len(view["held_out"])
        rows.append(f"**Restricted:** {n} matter{'s' if n > 1 else ''} bear{'' if n > 1 else 's'} on this meeting and stay"
                    f"{'' if n > 1 else 's'} out of this brief: {'their' if n > 1 else 'its'} people are not all of this room")
    loop = view["carried"]
    if loop:
        owed_ = "; ".join(f"{c} ({v['owner']} by {shown(ctx, v['due'])})" for c, v in sorted(loop["owed"].items()))
        rows.append(f"**Carried from {shown(ctx, loop['start'])} {loop['title']}:** decided {', '.join(loop['decisions']) or 'nothing'}"
                    + (f"; owed {owed_}" if owed_ else ""))
    return "\n".join(rows)


def room_block(ctx: dict, view: dict) -> str:
    agenda = [f"- {i['id']}: {i['question']} ({i['decider']} decides by {shown(ctx, i['due'])})" for i in view["items"].values()]
    facts = []
    for f in view["facts_in"].values():
        link = view["sources_in"].get(f["source"], {}).get("link")
        facts.append(f"- {f['says']}" + (" ([{}]({}))".format(f["source"], link) if link else ""))
    rows = (["## Agenda", "", *agenda, ""] if agenda else []) + (["## What the room has", "", *facts, ""] if facts else [])
    return "\n".join(rows).rstrip("\n") or "Nothing is recorded for this room yet."


def evidence_block(ctx: dict, view: dict, overflow: list) -> str:
    """The basis behind the core: each source with its read time or version, account and access, and each fact with
    its source; in a room's pack only the sources its facts cite."""
    shows = view["sources_in"] if view["private"] else {
        sid: s for sid, s in view["sources_in"].items() if any(f["source"] == sid for f in view["facts_in"].values())}
    reads = [s["read_at"] for s in shows.values() if s.get("read_at")]
    sweep = max((s["read_at"] for s in shows.values() if s["kind"] == "sweep" and s.get("read_at")), default=None)
    rows = [f"Basis: {len(shows)} source{'s' if len(shows) != 1 else ''}" + (f", the newest read {shown(ctx, max(reads))}" if reads else "")
            + (f"; the latest sweep {shown(ctx, sweep)}" if sweep else "") + ".", ""]
    for sid, s in sorted(shows.items()):
        how = s["kind"] + (f", {s['source_version']}" if s.get("source_version") else "")
        if s.get("expected"):
            state = "not read yet" + (f" (the full sweep reads it by {shown(ctx, s['due'])})" if s.get("due") else "")
        else:
            access = (", no access" + (f" ({s['provider']} can provide it)" if s.get("provider") else "") if s.get("access") == "none" else
                      f", read in part ({s.get('range') or 'no range named'})" if s.get("access") == "partial" else "")
            state = (f"read {shown(ctx, s['read_at'])}" + (f" with {s['account']}" if s.get("account") and view["private"] else "")
                     + access + (", seen only quoted in a reply" if s.get("quoted") else ""))
        name = "[{}]({})".format(sid, s["link"]) if s.get("link") else sid
        rows.append(f"- {name}: {how}, {state}: {s['supports']}")
    if view["private"]:
        rows += [f"- fact {fid} for {f['item']}: {f['says']} ({FACTS[f['kind']] if f['kind'] != 'measure' else f.get('measure')}, "
                 f"from {f['source']})" for fid, f in view["facts_in"].items()]
    return "\n".join(rows + [f"- {line}" for line in overflow])


def wrap(name: str, body: str) -> str:
    return f"<!-- brief:{name} -->\n{body}\n<!-- /brief:{name} -->\n"


def compose(ctx: dict, r: dict, view: dict, old, prior, args, title: str, briefed, path: Path, work: dict, okey: tuple, art: str) -> str:
    """The brief's or pack's file: a new one, or the one there with its blocks written again and every other line kept."""
    overflow, private, middle = [], view["private"], "status" if view["private"] else "room"
    body = {"header": header(ctx, r, view, briefed),
            middle: status_block(ctx, view, prior, overflow, work, okey, art, r) if private else room_block(ctx, view)}
    body["evidence"] = evidence_block(ctx, view, overflow)
    if old is None:
        lead = f"**Purpose:** {words(args.purpose, '--purpose')}\n**Decision or ask:** {words(args.ask, '--ask')}\n\n" if private else "\n"
        return (f"# {title}\n\n" + wrap("header", body["header"]) + lead + wrap(middle, body[middle]) + "\n"
                + f"## {'Evidence' if private else 'Sources'}\n\n" + wrap("evidence", body["evidence"]))
    present = {m.group(1): m.group(2) for m in BLOCK.finditer(old)}
    edited = [n for n, text in present.items() if prior and (prior.get("blocks") or {}).get(n) not in (None, digest(text))]
    if edited:
        stop(f"the {edited[0]} block of {path} was edited by hand since version {prior['version']}: brief.py writes that block, "
             "so move the text out of it, or restore it")
    text, close_ = old, "<!-- /brief:header -->\n"
    if "header" not in present:  # a pack written before these blocks: its header lines become the header block
        text = HEADER.sub("", text)
        h1 = re.search(r"(?m)^# .*\n", text)
        text = text[:h1.end()] + "\n" + wrap("header", "") + text[h1.end():] if h1 else wrap("header", "") + text
    for word, value, flag in (("Purpose", args.purpose, "--purpose"), ("Decision or ask", args.ask, "--ask")):
        line = value and f"**{word}:** {words(value, flag)}"
        if line and re.search(rf"(?m)^\*\*{word}:\*\*.*$", text):
            text = re.sub(rf"(?m)^\*\*{word}:\*\*.*$", lambda m: line, text, count=1)
        elif line:
            anchor = re.search(r"(?m)^\*\*Purpose:\*\*.*\n", text) if word != "Purpose" else None
            cut = anchor.end() if anchor else text.index(close_) + len(close_)
            text = text[:cut] + line + "\n" + text[cut:]
    if private and not all(re.search(rf"(?m)^\*\*{w}:\*\*\s*\S", text) for w in ("Purpose", "Decision or ask")):
        stop("the brief leads with the principal's purpose and the exact decision or ask: give --purpose and --ask")
    if middle not in present:
        anchor = re.search(r"(?m)^\*\*Decision or ask:\*\*.*\n", text) if private else None
        cut = anchor.end() if anchor else text.index(close_) + len(close_)
        text = text[:cut] + "\n" + wrap(middle, "") + text[cut:]
    if "evidence" not in present:
        heading = re.search(r"(?m)^#{2,3} (?:Evidence|Sources)\s*\n", text)
        text = (text[:heading.end()] + "\n" + wrap("evidence", "") + text[heading.end():] if heading else
                text.rstrip("\n") + f"\n\n## {'Evidence' if private else 'Sources'}\n\n" + wrap("evidence", ""))
    for name, content in body.items():
        text = re.sub(rf"<!-- brief:{name} -->\n.*?<!-- /brief:{name} -->(?:\n|\Z)", lambda m: wrap(name, content), text, count=1, flags=re.S)
    return text


# ---- writing a brief or pack, and where each stands -------------------------------------------------------------------

def audience(r: dict, value: str) -> list:
    if value == "principal":
        return ["principal"]
    named = sorted(p["email"] for p in r["people"] if p["email"]) if value == "room" else listed(value, lower=True)
    if not named or not all("@" in p for p in named):
        stop(f"{r['title']} has no one else on it: no room to write a pack for" if value == "room" else
             "--for reads principal, room, or the readers' addresses")
    return sorted(named)


def filename(ctx: dict, r: dict, art: str) -> str:
    """As the day-start names a pack (meeting_briefs.py): its day, its time and its title, and a room's pack its artifact."""
    start = moment(ctx, r["start"]).astimezone(ctx["zone"])
    stem = f"{start:%Y-%m-%d}-" + ("" if r["all_day"] else f"{start:%H%M}-") + inv.briefs.slug(r["title"])
    return stem + ("" if art == "pack" else f"-{art}") + ".md"


def write(ctx: dict, args) -> tuple:
    okey, r, seen = meeting(ctx, args.key)
    art = slug(args.artifact, "--artifact")
    work, recs = inv.records(ctx["store"]), records(ctx)
    if (*okey, art, "", "") not in work:
        stop(f"no {art} is recorded for {args.key}: discover or promise it first (readiness.py)")
    readers = audience(r, args.readers or ("principal" if art == "pack" else "room"))
    if readers != ["principal"] and (args.purpose or args.ask):
        stop("a pack others read carries no --purpose or --ask: those lead the principal's own brief")
    whose = claimed(ctx, okey, art)
    if whose:
        return 1, {"recorded": False, "held_by": whose, "key": [*okey, art, "", ""]}
    versions = versions_of(work, okey, art)
    recorded = Path(versions[-1][1]["path"]) if versions else None
    path = Path(args.path).absolute() if args.path else recorded or ctx["root"] / "meeting-preps" / filename(ctx, r, art)
    if recorded and path != recorded:
        stop(f"the {art} lives at {recorded}: it is updated in place, never written a second time")
    inside(ctx, path, "a brief and its packs")
    whose = taken(ctx, path)
    if whose:
        return 1, {"recorded": False, "held_by": whose, "key": [*okey, art, "", ""]}
    lacking = refresh(ctx, r, of(recs, okey, "source"))
    if lacking:
        stop("refresh the sources first: " + "; ".join(lacking))
    prior = latest(recs, okey, art)
    view = assemble(ctx, okey, r, seen, art, readers, recs, work, prior)
    title = work[(*okey, art, "", "")].get("title") or r["title"]
    old = path.read_text(encoding="utf-8") if path.is_file() else None
    if old is None and view["private"] and not (args.purpose and args.ask):
        stop("a new brief leads with the principal's purpose and the exact decision or ask: give --purpose and --ask")
    briefed = re.search(r"(?m)^\*\*Briefed:\*\* (.*)$", old or "")
    text = compose(ctx, r, view, old, prior, args, title, briefed and briefed.group(1), path, work, okey, art)
    if text != old:  # the Briefed line moves only with what the brief says
        text = compose(ctx, r, view, old, prior, args, title, f"{ctx['now']:%Y-%m-%d %H:%M}", path, work, okey, art)
    found = [] if view["private"] else shareable(ctx, text, readers)
    if found:
        stop(f"the {art} carries what its readers may not see: line {found[0].line}: {found[0].message}")
    if text != old:
        write_file(path, text)
    done = readiness(ctx, "version", "--key", args.key, "--artifact", art, "--path", path)
    if done["exit"]:
        return waits(done)
    n = int(done["key"][3])
    for sid, s in sorted(view["read"].items()):  # what this version was built from, with each source's own read time
        done = readiness(ctx, "source", "--key", args.key, "--artifact", art, "--version", n, "--id", sid, "--supports", s["supports"],
                         "--read-at", s["read_at"], "--access", s.get("access") or "ok", *opt("--source-version", s.get("source_version")),
                         *opt("--range", s.get("range")), *opt("--provider", s.get("provider")), *opt("--account", s.get("account")),
                         *(["--context"] if s.get("context") or s["kind"] == "sweep" else []))
        if done["exit"]:
            return waits(done)
    snap = {"at": prior["at"] if prior and prior["version"] == n else ctx["at"], "path": str(path), "readers": readers,
            "basis": view["basis"], "said": view["said"], "blocks": {m.group(1): digest(m.group(2)) for m in BLOCK.finditer(text)}}
    code, result = put(ctx, part(okey, "built", artifact=art, version=str(n)), "write", snap, artifact=art)
    return code, {"recorded": text != old or result["recorded"], "path": str(path), "version": n, "key": [*okey, art, "", ""],
                  "readers": readers, "changes": view["changes"], "missing": view["missing"]}


def status(ctx: dict, args) -> dict:
    """Where each brief stands against its evidence, never its file's time: changed since it was written, early (sources
    not read yet), current or unwritten; and each item, source, search and action of its meeting."""
    seen = inv.view(ctx["store"], ctx["prefs"], ctx["zone"])
    found, recs, work = seen["occurrences"], records(ctx), inv.records(ctx["store"])
    only = meeting(ctx, args.key)[0] if args.key else None
    keys = {k[:2] for k in recs if k[0]} | {tuple(v["next"].split("|", 1)) for k, v in recs.items() if k[4] == "loop" and v.get("next")}
    out = {"now": ctx["at"], "briefs": [], "items": [], "sources": [], "searches": [], "actions": [], "gaps": []}
    for okey in sorted(k for k in keys if not only or k == only):
        rec = found.get("|".join(okey))
        if not rec:
            out["gaps"].append(f"{'|'.join(okey)}: not in the inventory: reconcile the calendar first (occurrences.py)")
            continue
        r = found[rec["primary"]]
        base = {"occurrence": "|".join(okey), "title": r["title"], "start": r["start"]}
        for art in sorted({"pack"} | {k[2] for k in recs if k[:2] == okey and k[4] == "built"}):
            if (*okey, art, "", "") not in work:
                continue
            prior, versions = latest(recs, okey, art), versions_of(work, okey, art)
            view = assemble(ctx, okey, r, seen, art, (prior or {}).get("readers") or ["principal"], recs, work, prior)
            changes = list(view["changes"])
            if versions:
                n, v = versions[-1]
                try:
                    same = hashlib.sha256(Path(v["path"]).read_bytes()).hexdigest() == v["sha"]
                except OSError:
                    same = False
                changes += [] if same else [{"id": "file", "what": "file", "was": None, "affects": [], "now": {"version": n}}]
            evidence = "unwritten" if not (prior and versions) else "changed" if changes else "early" if view["missing"] else "current"
            left = int((moment(ctx, r["start"]) - ctx["now"]).total_seconds() // 60)
            surface = None if evidence != "changed" else {"minutes_before": left, "text": f"surface it now: {left} minutes before the meeting"} if (
                left > 0) else {"minutes_before": None, "text": f"the meeting began {shown(ctx, r['start'])}: raise it in its follow-up"}
            out["briefs"].append({**base, "key": [*okey, art, "", ""], "artifact": art, "readers": view["readers"], "evidence": evidence,
                                  "path": versions[-1][1]["path"] if versions else None, "version": versions[-1][0] if versions else None,
                                  "changes": changes, "missing": view["missing"], "surface": surface, "usable": view["usable"],
                                  "refresh": refresh(ctx, r, of(recs, okey, "source")), "next_check": view["next"],
                                  "prep_status": view["prep"], "carried": view["carried"]})
        full = assemble(ctx, okey, r, seen, "pack", ["principal"], recs, work, latest(recs, okey, "pack"))
        out["items"] += [{**base, **i} for i in full["items"].values()]
        out["sources"] += [{**base, "id": sid, **clean(s)} for sid, s in of(recs, okey, "source").items()]
        out["searches"] += [{**base, "id": sid, **clean(s), "state": "found" if s.get("found") else "gap" if s.get("gap") else (
            "read" if s.get("read") else "open")} for sid, s in of(recs, okey, "search").items()]
        out["actions"] += [{**base, **a} for a in full["actions"]]
    out["counts"] = {s: sum(b["evidence"] == s for b in out["briefs"]) for s in LABEL}
    return out


def status_text(ctx: dict, out: dict) -> list:
    lines = [f"briefs at {shown(ctx, out['now'])}: {len(out['briefs'])} brief{'s' if len(out['briefs']) != 1 else ''}; "
             + ", ".join(f"{LABEL[s].lower()} {n}" for s, n in out["counts"].items())]
    lines += [f"{'GAP':<13}{g}" for g in out["gaps"]]
    for b in out["briefs"]:
        lines.append(f"{LABEL[b['evidence']]:<13}{shown(ctx, b['start'])} {b['title']} · {b['artifact']}"
                     + (f" v{b['version']} · {b['path']}" if b["version"] else ": not written yet"))
        lines += [" " * 13 + "changed: " + change_text(ctx, c) for c in b["changes"]]
        lines += [" " * 13 + "missing: " + ", ".join(f"{m['id']} ({m['supports']})" for m in b["missing"])] if b["missing"] else []
        lines += [" " * 13 + b["surface"]["text"]] if b["surface"] else []
    for a in out["actions"]:
        if a["waiting"]:
            lines.append(f"{'HELD' if a['held'] else 'APPROVE':<13}{a['id']} · {a['title']} · {a['artifact']} to {', '.join(a['to'] or [])}, "
                         + ("held for your send" if a["held"] else "staged for your approval") + f" by {shown(ctx, a['deadline'])}; "
                         f"review it from {shown(ctx, a['review_from'])}" + ("; past its deadline and not shown sent" if a["late"] else ""))
    lines += [f"{'OPEN':<13}{i['id']} · {i['title']} · {i['question']} · {i['decider']} decides by {shown(ctx, i['due'])} · {i['why']}"
              for i in out["items"] if not i["answered"]]
    return lines + [f"{'SEARCH':<13}{s['id']} · {s['title']} · for {s['item']}: nothing found in {s['where']}: a search that finds "
                    "nothing proves nothing; make a bounded read or name the gap" for s in out["searches"] if s["state"] == "open"]


# ---- closing the loop -------------------------------------------------------------------------------------------------

def end_of(ctx: dict, value) -> str:
    """A due date as the end of that working day in the principal's zone; a due time as given."""
    text = str(value).strip()
    end = str((ctx["prefs"].get("working_hours") or {}).get("end") or "17:00")
    end = end if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", end) else "17:00"
    return at(ctx, f"{text}T{end}" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else text, "--due")


def capture(ctx: dict, args) -> tuple:
    okey, r, seen = meeting(ctx, args.key)
    cid = slug(args.id, "--id")
    if args.kind not in ("decision", "commitment"):
        stop(f"--kind reads {args.kind!r}: decision or commitment")
    if args.record not in RECORDS:
        stop(f"--record reads {args.record!r}: transcript, notes or summary")
    if ctx["now"] < moment(ctx, r["start"]):
        stop(f"{r['title']} starts {shown(ctx, r['start'])}: what it decides is captured once it has met")
    if args.quote and args.record != "transcript":
        stop(f"--quote is words as said, which only a verbatim transcript holds: {RECORDS[args.record]} holds no one's words, "
             "so record what it says without a quote")
    if args.quote and not args.said_by:
        stop("--said-by names who said the quoted words")
    owner = due = consequence = meanwhile = None
    if args.kind == "commitment":
        owner = words(args.owner, "--owner") if args.owner else stop("--owner is missing: no commitment without an owner")
        due = end_of(ctx, args.due) if args.due else stop("--due is missing: no commitment without a date")
        consequence, meanwhile = words(args.consequence, "--consequence"), words(args.meanwhile, "--meanwhile")
    sets = {"kind": args.kind, "text": words(args.text, "--text"), "record": args.record, "where": words(args.where, "--at"),
            "quote": args.quote and words(args.quote, "--quote"), "said_by": args.said_by, "owner": owner, "due": due,
            "consequence": consequence, "meanwhile": meanwhile}
    return put(ctx, part(okey, "capture", cid), "capture", sets)


def following(ctx: dict, given, r: dict, seen: dict):
    """The meeting a loop carries into: the one named, or the next of the same series the inventory holds."""
    if given:
        return meeting(ctx, given)[1]
    later = [x for x in seen["occurrences"].values() if r["series"] and x["series"] == r["series"] and x["key"] == x["primary"]
             and moment(ctx, x["start"]) > moment(ctx, r["start"]) and x["attendance"] not in ("cancelled", "gone", "declined")]
    return min(later, key=lambda x: (moment(ctx, x["start"]), x["key"]), default=None)


def loop_text(ctx: dict, r: dict, okey: tuple, caps: dict, present: list, nxt, carried_: list, can: bool, work: dict) -> str:
    """The meeting's record in its owning project: what was decided and committed, from which record, and who the
    record shows there; a summary's account is never the words said, and a calendar's word proves no attendance."""
    kinds = {c["record"] for c in caps.values()}
    others = and_list(sorted(RECORDS[k] for k in kinds - {"transcript"}))
    record = ("the transcript, verbatim" if kinds == {"transcript"} else f"the transcript, and {others} for the items marked from it"
              if "transcript" in kinds else f"{others} only: the items below are its account, not the words said")
    if "transcript" in kinds:
        there = f"the transcript shows {and_list(present)} speaking" if present else "as the transcript shows it"
    else:
        why = "the invitation was never answered" if r["response"] in (None, "needsaction") else r["why"]
        there = (f"unknown: {why}" if r["attendance"] == "conditional" else
                 f"not shown: the calendar says {r['attendance']}, which proves no attendance") + (
            f", and only {others} exists, which shows neither who attended nor the words said")
    to = (f"{shown(ctx, nxt['start'])} {nxt['title']}: {', '.join(carried_) or 'no commitments'}" if nxt and can else
          f"{shown(ctx, nxt['start'])} {nxt['title']}: not carried, as its pack is not recorded (the meeting is not planned)" if nxt
          else "none: no later meeting of this series is in the inventory, and none was named (--next)")
    nkey = nxt and tuple(nxt["work_key"].split("|", 1))
    rows = [f"**Meeting:** {shown(ctx, r['start'])} {r['title']} (`{'|'.join(okey)}`)", f"**Record:** {record}",
            f"**Attendance:** {there}.", f"**Carried to:** {to}"]
    for kind, heading in (("decision", "Decisions"), ("commitment", "Commitments")):
        rows += ["", f"## {heading}", ""]
        for cid, c in sorted(caps.items()):
            if c["kind"] != kind:
                continue
            said = f"; {c['said_by']} said: \"{c['quote']}\"" if c.get("quote") else ""
            tail = "" if c["record"] == "transcript" else f": from {RECORDS[c['record']]}, not the words said"
            owed = (nkey and work.get((*nkey, "pack", "", cid))) or {}
            rows.append(f"- {cid}: " + (f"{c['owner']}: {c['text']}, by {shown(ctx, c['due'])}" if kind == "commitment" else c["text"])
                        + f" · {RECORDS[c['record']]}, at {c['where']}{said}{tail}"
                        + (f" · carried to {shown(ctx, nxt['start'])} {nxt['title']}" if cid in carried_ else "")
                        + (f" · delivered: {owed['evidence']}" if owed.get("status") in SETTLED and owed.get("evidence") else ""))
        rows += [] if any(c["kind"] == kind for c in caps.values()) else ["- none recorded"]
    return "\n".join(rows)


def close(ctx: dict, args) -> tuple:
    okey, r, seen = meeting(ctx, args.key)
    recs = records(ctx)
    caps = of(recs, okey, "capture")
    if not caps:
        stop(f"nothing is captured for {args.key}: brief.py capture each decision and commitment first")
    project, loop = Path(args.project).absolute(), recs.get(part(okey, "loop"), {})
    if loop.get("project") and loop["project"] != str(project):
        stop(f"{r['title']} was closed into {loop['project']}: its decisions and commitments live in one project")
    if not project.is_dir():
        stop(f"{project} is no folder: name the owning project's folder")
    inside(ctx, project, "a meeting's decisions and commitments")
    start = moment(ctx, r["start"]).astimezone(ctx["zone"])
    path = project / "resources" / "meetings" / f"{start:%Y-%m-%d}-{inv.briefs.slug(r['title'])}.md"
    whose = taken(ctx, path)
    if whose:
        return 1, {"recorded": False, "held_by": whose, "key": list(part(okey, "loop"))}
    nxt = following(ctx, args.next, r, seen)
    nkey, work = nxt and nxt["work_key"], inv.records(ctx["store"])
    owed = {cid: c for cid, c in sorted(caps.items()) if c["kind"] == "commitment"}
    if nxt and owed and (*nkey.split("|", 1), "pack", "", "") not in work:
        readiness(ctx, "discover")  # the next meeting's pack, as the rituals discover it
        work = inv.records(ctx["store"])
    can, carried_, moved = bool(nxt) and (*nkey.split("|", 1), "pack", "", "") in work, [], False
    for cid, c in owed.items() if can else ():  # each commitment becomes a dependency of the next meeting's pack
        done = readiness(ctx, "require", "--key", nkey, "--artifact", "pack", "--id", cid, "--kind",
                         "work" if c["owner"].casefold() in SELF else "input", "--owner", c["owner"], "--owes", c["text"],
                         "--source", f"{r['title']}, {shown(ctx, r['start'])}: {RECORDS[c['record']]}, at {c['where']}",
                         "--consequence", c["consequence"], "--meanwhile", c["meanwhile"], "--need-by", c["due"])
        if done["exit"]:
            return waits(done)
        carried_.append(cid)
        moved = moved or done["recorded"]
    present = listed(args.present) or loop.get("present") or []
    block = loop_text(ctx, r, okey, caps, present, nxt, carried_, can, inv.records(ctx["store"]))
    old = path.read_text(encoding="utf-8") if path.is_file() else None
    there = old and {m.group(1): m.group(2) for m in BLOCK.finditer(old)}.get("loop")
    if there is not None and loop.get("block") not in (None, digest(there)):
        stop(f"the record in {path} was edited by hand inside its block since it was written: move that text out of it, or "
             "restore it")
    text = (re.sub(r"<!-- brief:loop -->\n.*?<!-- /brief:loop -->(?:\n|\Z)", lambda m: wrap("loop", block), old, count=1, flags=re.S)
            if there is not None else (old.rstrip("\n") + "\n\n" if old else f"# {r['title']}: decisions and commitments\n\n")
            + wrap("loop", block))
    if text != old:
        write_file(path, text)
    sets = {"project": str(project), "path": str(path), "next": nkey, "present": present or None, "carried": carried_ or None,
            "title": r["title"], "start": r["start"], "block": digest(block + "\n")}
    code, result = put(ctx, part(okey, "loop"), "close", sets)
    return code, {**result, "recorded": text != old or moved or result["recorded"], "path": str(path), "next": nkey,
                  "carried": carried_}


# ---- the command line -------------------------------------------------------------------------------------------------

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {name: sub.add_parser(name) for name in ("restrict", "source", "item", "fact", "search", "action", "write",
                                                        "status", "capture", "close")}
    for name, each in commands.items():
        each.add_argument("--store", required=True, help="the workspace's readiness folder, in its private records")
        each.add_argument("--config", help="the principal's preferences (default ~/.synthesis/chief-of-staff/preferences.json)")
        each.add_argument("--now", help="YYYY-MM-DDTHH:MM in the principal's zone; defaults to now")
        each.add_argument("--by", default="", help="the seat that writes; defaults to the harness's session")
        each.add_argument("--json", action="store_true")
        if name != "restrict":
            each.add_argument("--key", required=name != "status", help="the occurrence: <calendar account>|<provider occurrence id>")
        if name in ("source", "item", "fact", "search", "action", "capture"):
            each.add_argument("--id", required=True)
    for flag in ("--subject", "--terms", "--people", "--source"):
        commands["restrict"].add_argument(flag, required=True)
    for name in ("source", "write"):
        commands[name].add_argument("--artifact", default="pack", help="the deliverable; pack, the principal's own brief, at first")
    commands["action"].add_argument("--artifact", required=True, help="the deliverable the action carries")
    for flag in ("--kind", "--supports", "--read-at", "--due", "--source-version", "--access", "--range", "--provider", "--account",
                 "--link", "--query", "--item", "--scope", "--subject"):
        commands["source"].add_argument(flag)
    for flag in ("--expected", "--context", "--quoted"):
        commands["source"].add_argument(flag, action="store_true", default=None)
    for flag in ("--question", "--decider", "--due", "--needs", "--deliverable", "--dependents", "--asked-by", "--request", "--scope",
                 "--subject"):
        commands["item"].add_argument(flag)
    commands["item"].add_argument("--inferred", action="store_true", help="a useful contribution no one asked for")
    for flag in ("--item", "--kind", "--measure", "--says", "--source", "--scope", "--subject"):
        commands["fact"].add_argument(flag)
    for flag in ("--item", "--query", "--read", "--source", "--gap"):
        commands["search"].add_argument(flag)
    commands["search"].add_argument("--in", dest="where", help="where it looked")
    commands["search"].add_argument("--found", type=int)
    commands["search"].add_argument("--outside", action="store_true", default=None, help="a search outside the workspace")
    for flag in ("--state", "--kind", "--to", "--what", "--deadline", "--evidence", "--source", "--read-at"):
        commands["action"].add_argument(flag, required=flag == "--state")
    commands["action"].add_argument("--review-hours", type=float, help="the principal's hours to review it before its deadline")
    commands["action"].add_argument("--principal-only", action="store_true", default=None, help="the principal makes it, no one else")
    commands["write"].add_argument("--for", dest="readers", help="principal (the brief, at first), room, or the readers' addresses")
    for flag in ("--path", "--purpose", "--ask"):
        commands["write"].add_argument(flag)
    for name in ("write", "status"):
        commands[name].add_argument("--fresh-hours", type=float, default=24.0, help="how old a source may be and still count")
    for flag in ("--kind", "--text", "--record", "--quote", "--said-by", "--owner", "--due", "--consequence", "--meanwhile"):
        commands["capture"].add_argument(flag)
    commands["capture"].add_argument("--at", dest="where", help="where in the record: its timestamp or section")
    commands["close"].add_argument("--project", required=True, help="the owning project's folder, in this workspace's records")
    for flag in ("--next", "--present"):
        commands["close"].add_argument(flag)
    args = parser.parse_args(argv)
    ctx = context(args)
    if args.command == "status":
        out = status(ctx, args)
        print(json.dumps(out, indent=2, sort_keys=True) if args.json else "\n".join(status_text(ctx, out)))
        return 1 if (out["gaps"] or any(b["evidence"] != "current" for b in out["briefs"]) or any(a["waiting"] for a in out["actions"])
                     or any(not i["answered"] for i in out["items"]) or any(s["state"] == "open" for s in out["searches"])) else 0
    code, result = {"restrict": restrict, "source": source, "item": item, "fact": fact, "search": search, "action": action,
                    "write": write, "capture": capture, "close": close}[args.command](ctx, args)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    elif result.get("held_by"):
        print(f"{'HELD':<13}{'|'.join(result.get('key') or []).rstrip('|')}: claimed by {result['held_by']}; contribute through "
              f"that seat (synthesis msg {result['held_by']}), never over its claim")
    elif args.command in ("write", "close"):
        print(f"{'WROTE' if result['recorded'] else 'UNCHANGED':<13}{result['path']}"
              + (f" (version {result['version']})" if result.get("version") else ""))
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
        print(f"brief: this could not be judged ({exc!r})", file=sys.stderr)
        sys.exit(2)
