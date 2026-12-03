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
and prerequisites through readiness.py's commands (references/briefs.md). An item keeps the question asked whole, and an
answer that covers less stands only as an interim milestone beside the full outcome (A63).

    brief.py restrict --store DIR --subject ID --terms T,... --people EMAIL,... --source TEXT [common]
    brief.py source --store DIR --key OCC [--artifact NAME] --id ID --kind KIND --supports FACT (--read-at TIME |
        --expected [--due TIME]) [--source-version V] [--access ok|partial|none] [--range R] [--provider WHO]
        [--account ACCOUNT] [--link URL] [--query Q] [--item ID,...] [--scope SCOPE] [--subject ID] [--context] [--quoted]
    brief.py item --store DIR --key OCC --id ID --question Q --decider WHO --due TIME (--asked-by WHO --request TEXT
        --asked-on DATE [--relayed-from WHO] | --inferred) ([--population WHO] [--systems S,...] [--proof WHAT] |
        --names-none) [--needs KIND] [--deliverable NAME] [--dependents WHO;...] [--scope SCOPE] [--subject ID] [common]
    brief.py fact --store DIR --key OCC --id ID --item ID --kind KIND [--measure NAME] --says TEXT --source ID
        [--scope SCOPE] [--subject ID] [--date DATE | --undated --owner WHO --missing WHAT --settle-by DATE]
        [--population WHO] [--systems S,...] [--proof WHAT] [--interim] [common]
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
the file; status prints UPDATE, EARLY, CURRENT or UNWRITTEN for each brief, then REFUSE, HELD, APPROVE, OPEN and SEARCH
lines for what waits. Exit 0; 1 when held, or when status finds something waiting; 2 when it refuses, said in one line.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "synthesis-chief-of-staff" / "scripts")]
import occurrences as inv  # noqa: E402  the inventory, and the journals' format and fold
import prep_lint  # noqa: E402  the share check, as the linter reads a pack
import conflicts as ledger  # noqa: E402  the calendar conflicts a brief carries until they are settled (A62)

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
HEADER = re.compile(r"^[ \t]*(?:\*\*)?(?:When|Who|Event|Briefed):(?:\*\*)?")  # a header line of a pack written before the blocks
NAMELESS = "no address: "  # a guest the calendar names with no address: a reader no scope or subject admits
LAST_LOOK = timedelta(minutes=30)
SHOWN = 3  # entries one line of the core shows; the rest are listed under Evidence
ROWS = ("Conflict", "Held for your send", "For your approval", "Waiting on", "Carried from")  # built from records besides its facts
LABEL = {"changed": "UPDATE", "early": "EARLY", "current": "CURRENT", "unwritten": "UNWRITTEN"}
DIMS = ("population", "systems", "proof")  # what an asked question covers, each answer matched to it (A63)
PLACEHOLDER = re.compile(r"\W*(?:t\W?b\W?[acd]|to be (?:announced|confirmed|decided|determined)|unknown|unclear|n/?a|none|nobody|no one|"
                         r"someone|anyone|pending|todo|to do|\?+|-+|x+)\W*", re.I)  # an owner or missing evidence that names nothing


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


def day(value, what: str) -> str:
    """A day the caller gives, YYYY-MM-DD, kept as a day."""
    try:
        return date.fromisoformat(str(value).strip()).isoformat()
    except ValueError:
        stop(f"{what} reads {value!r}: write YYYY-MM-DD")


def on(value: str) -> str:
    """A day kept as YYYY-MM-DD, with its weekday."""
    return f"{date.fromisoformat(value):%a %Y-%m-%d}"


def folded(text) -> str:
    """Words compared as a reader compares them: case and spacing aside."""
    return " ".join(str(text or "").casefold().split())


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


def written(versions: list) -> tuple:
    """A deliverable's latest version and its file's bytes as they are now: what an approval is of."""
    if not versions:
        return None, None
    try:
        return versions[-1][0], hashlib.sha256(Path(versions[-1][1]["path"]).read_bytes()).hexdigest()
    except OSError:
        return versions[-1][0], None


def stale(a: dict, art: str, versions: list) -> bool:
    """Whether an action's approval is of another version of its deliverable than the one there now: what goes is the
    version the principal approved. The principal's own brief goes to no one, so an action it carries is approved once."""
    approval = next((h for h in reversed(a.get("history") or []) if h["state"] == "approved"), None)
    return bool(approval) and art != "pack" and (approval.get("version"), approval.get("sha")) != written(versions)


def latest(recs: dict, okey: tuple, art: str):
    """The record of the last version this script wrote of a brief or pack: what it was built from."""
    built = sorted((int(k[3]), v) for k, v in recs.items() if k[:3] == (*okey, art) and k[4] == "built")
    return {**built[-1][1], "version": built[-1][0]} if built else None


def put(ctx: dict, key: tuple, op: str, sets: dict, artifact: str = "", clears: tuple = ()) -> tuple:
    """Append one entry for one record when it changes it, under the journal's lock: (exit code, result). An option not
    given keeps what is recorded; a deliverable another seat claims in the readiness records is left as it is (exit 1)."""
    with inv.held(ctx["store"], JOURNAL) as append:
        return append_change(ctx, append, records(ctx).get(key, {}), key, op, sets, artifact, clears)


def append_change(ctx, append, rec, key, op, sets, artifact, clears):
    """Compare and append using the caller's locked journal view."""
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


def plain(hidden: list, text: str, instead: str = "restricted matter, kept out of this brief") -> str:
    """What the brief shows of a record, or what stands in its place when it carries a word of a restricted matter whose
    people are not all of this room: the script writes no such word, so no record a command cannot re-word (a change, a
    loop carried in, a dependency, an approved action) ever holds the brief back (requirement 8)."""
    return instead if any(carries(text, terms) for terms in hidden) else text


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
    if args.inferred and (args.asked_by or args.request or args.asked_on or args.relayed_from):
        stop("--inferred is a contribution no one asked for: it takes no --asked-by, --request, --asked-on or --relayed-from")
    if not args.inferred and not (args.asked_by or args.request):
        stop("say whether the item was asked for (--asked-by, and --request quoted with when) or is an --inferred contribution")
    if not args.inferred and not (args.asked_by and args.request and args.asked_on):
        stop("a request names who asked (--asked-by), where, quoted with when (--request), and the day it was asked (--asked-on)")
    asked_on = args.asked_on and day(args.asked_on, "--asked-on")
    if asked_on and asked_on > f"{ctx['now']:%Y-%m-%d}":
        stop(f"--asked-on {asked_on} is after today: a question is recorded once it has been asked")
    rec, named, given = records(ctx).get(part(okey, "item", iid), {}), [d for d in DIMS if getattr(args, d)], listed(args.systems)
    systems = [s for n, s in enumerate(given) if folded(s) not in {folded(x) for x in given[:n]}]  # each once, case and spacing aside
    held = named or [d for d in DIMS if rec.get(d)]
    if args.names_none and held:
        stop(f"--names-none says the question names no population, systems or proof, and this item records {and_list(held)}")
    if not (args.inferred or held or args.names_none or rec.get("names_none")):
        stop("an asked question keeps what it covers: the population it covers (--population), the systems it names "
             "(--systems) and the proof asked for (--proof), or --names-none when it names none of them")
    deliverable = args.deliverable and slug(args.deliverable, "--deliverable")
    if deliverable and (*okey, deliverable, "", "") not in inv.records(ctx["store"]):
        stop(f"{deliverable} is no deliverable recorded for {args.key}: promise it first (readiness.py promise)")
    sets = {"question": words(args.question, "--question"), "decider": words(args.decider, "--decider"),
            "due": at(ctx, words(args.due, "--due"), "--due"), "needs": needed(args.needs), "deliverable": deliverable,
            "dependents": listed(args.dependents, ";") or None, "inferred": bool(args.inferred),
            "request": {} if args.inferred else {"asked_by": words(args.asked_by, "--asked-by"), "source": words(args.request, "--request"),
                                                 "asked_on": asked_on, **({"relayed_from": words(args.relayed_from, "--relayed-from")}
                                                                          if args.relayed_from else {})},
            "population": args.population and words(args.population, "--population"), "systems": systems or None,
            "proof": args.proof and words(args.proof, "--proof"), "names_none": args.names_none, "scope": scope(args.scope),
            "subject": known(ctx, args.subject)}
    return put(ctx, part(okey, "item", iid), "item", sets, artifact="pack", clears=("names_none",) if named else ())


def fact(ctx: dict, args) -> tuple:
    okey, r, seen = meeting(ctx, args.key)
    fid = slug(args.id, "--id")
    if args.kind not in FACTS:
        stop(f"--kind reads {args.kind!r}: one of {', '.join(FACTS)}")
    if (args.kind == "measure") != bool(str(args.measure or "").strip()):
        stop("--measure names what a measure counts (sales, clicks), and only a measure takes one")
    with inv.held(ctx["store"], JOURNAL) as append:
        recs = records(ctx)
        for name, ident, how in (("item", args.item, "brief.py item"), ("source", args.source, "brief.py source")):
            if part(okey, name, str(ident or "")) not in recs:
                stop(f"no {name} {ident} is recorded for {args.key}: {how} first")
        it = recs[part(okey, "item", args.item)]
        rec = recs.get(part(okey, "fact", fid), {})
        answer, cleared = outcome(ctx, args, rec)
        sets = {"item": args.item, "kind": args.kind, "measure": args.measure and args.measure.strip().lower(),
                "says": words(args.says, "--says"), "source": args.source, "scope": scope(args.scope), "subject": known(ctx, args.subject),
                **answer}
        clears = (() if args.kind == "measure" else ("measure",)) + cleared
        after = {k: v for k, v in {**rec, **{k: v for k, v in sets.items() if v is not None}}.items() if k not in clears}
        stray = [d for d in DIMS if after.get(d) and not it.get(d)]
        if stray:
            stop(f"item {args.item} records no {and_list(stray)}: keep the fact with its question, record the scope actually asked "
                 "on the destination item, or add a separate evidence fact there without claiming an outcome")
        if after.get("interim") and not asks(it):
            stop(f"item {args.item} names no population, systems or proof for an interim milestone to cover less of: record its scope")
        mine = [(i, f) for i, f in of(recs, okey, "fact").items() if i != fid and f["item"] == args.item]
        w = whole(it, sorted(mine + [(fid, after)]), of(recs, okey, "source"))
        twice = [(s, [i for i in ids if i != fid]) for s, ids in (w["by"] if w else {}).items() if fid in ids and len(ids) > 1]
        if twice:  # a settled or moved outcome is the same fact restated, so the reply gives one outcome for each part
            stop(f"{twice[0][1][0]} already gives the full outcome" + (f" for {twice[0][0]}" if twice[0][0] else "") + f": restate "
                 f"{twice[0][1][0]} with what changed (brief.py fact --id {twice[0][1][0]}), never a second fact for it")
        return append_change(ctx, append, rec, part(okey, "fact", fid), "fact", sets, "pack", clears)


def outcome(ctx: dict, args, rec: dict) -> tuple:
    """An answer's outcome and what it covers (A63): its date, or undated with who owns it, the evidence still missing
    and the next date to settle it, an interim milestone labelled so, and the population, systems and proof it covers;
    (what to set, what to clear). A fact with none of them is evidence, not an answer. Its owner and missing evidence name
    something, and its next date to settle it is still to come."""
    if args.date and (args.undated or args.owner or args.missing or args.settle_by):
        stop("an answer gives its --date, or is --undated with its --owner, --missing and --settle-by: not both")
    for flag, value, names in (("--owner", args.owner, "who owns it"), ("--missing", args.missing, "the evidence still missing")):
        if value is not None and PLACEHOLDER.fullmatch(value.strip()):
            stop(f"{flag} reads {value!r}, a placeholder: name {names}")
    settle = args.settle_by and day(args.settle_by, "--settle-by")
    if settle and settle < f"{ctx['now']:%Y-%m-%d}":
        stop(f"--settle-by {settle} has passed: the next date to settle it is today or later, so ask its owner for it")
    sets = {"date": args.date and day(args.date, "--date"), "undated": args.undated, "owner": args.owner and words(args.owner, "--owner"),
            "missing": args.missing and words(args.missing, "--missing"), "settle_by": settle,
            "interim": args.interim, "population": args.population and words(args.population, "--population"),
            "systems": listed(args.systems) or None, "proof": args.proof and words(args.proof, "--proof")}
    clears = (("undated", "owner", "missing", "settle_by") if args.date else ("date",) if args.undated else ()) + (
        ("interim",) if (args.date or args.undated) and not args.interim else ())
    after = {k: v for k, v in {**rec, **{k: v for k, v in sets.items() if v is not None}}.items() if k not in clears}
    if after.get("undated") and not all(after.get(k) for k in ("owner", "missing", "settle_by")):
        stop("an undated answer names who owns it (--owner), the evidence still missing (--missing) and the next date to settle "
             "it (--settle-by)")
    if not after.get("undated") and any(after.get(k) for k in ("owner", "missing", "settle_by")):
        stop("--owner, --missing and --settle-by describe an --undated answer")
    if not (after.get("date") or after.get("undated")) and any(after.get(k) for k in ("population", "systems", "proof", "interim")):
        stop("--population, --systems, --proof and --interim say what an answer covers: give its --date, or say it is --undated")
    return sets, clears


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


def reach(ctx: dict, okey: tuple, r: dict, seen: dict, art: str, to: list) -> None:
    """A send or share goes only to the readers its pack was written for, only while the pack is as its records stand,
    and never carries what they may not see."""
    if art == "pack":
        stop("the pack is the principal's own brief, sent or shared to no one: write a room's pack with --for room")
    recs, work = records(ctx), inv.records(ctx["store"])
    readers = (latest(recs, okey, art) or {}).get("readers")
    if readers == ["principal"]:
        stop(f"the {art} was written for the principal alone: it is sent or shared to no one")
    strangers = [p for p in to if readers and p not in readers]
    if strangers:
        stop(f"{', '.join(strangers)} is not among the readers the {art} was written for ({', '.join(readers)}): write a pack "
             "for those readers, or leave them out")
    versions = versions_of(work, okey, art)
    path = versions and Path(versions[-1][1]["path"])
    found = path and path.is_file() and shareable(ctx, path.read_text(encoding="utf-8"), to)
    if found:
        stop(f"the {art} carries what its readers may not see: line {found[0].line}: {found[0].message}")
    st = standing(ctx, okey, r, seen, art, recs, work) if readers else None
    if st and st["changes"]:
        stop(f"the {art} is out of date with its records ({', '.join(c['id'] for c in st['changes'])}): write it again before it is "
             "sent or shared")
    narrower(art, (st["view"] if st else assemble(ctx, okey, r, seen, art, sorted(to), recs, work, None, 0))["refused"])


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
    if was in ("approved", "sent", "done", "acknowledged"):  # what the principal approved, or the source showed, stays as it was
        given = {"kind": args.kind, "to": listed(args.to, lower=True) or None, "what": args.what and words(args.what, "--what"),
                 "deadline": args.deadline and at(ctx, args.deadline, "--deadline"), "review_hours": args.review_hours,
                 "principal_only": args.principal_only or None}
        moved = [k for k, v in given.items() if v is not None and v != rec.get(k)]
        if moved:
            stop(f"{aid} is {was} as it stands, so its {', '.join(moved)} cannot change: a changed action is staged again under a "
                 "new id")
    history, step = list(rec.get("history") or []), {"state": state, "at": ctx["at"]}
    versions = versions_of(inv.records(ctx["store"]), okey, art)
    again = was == "approved" and stale(rec, art, versions)  # its deliverable was written again since it was approved
    if state == "approved" and (was != state or again):
        if only:
            stop(f"{aid} is principal-only: the principal makes it, so it goes from staged to sent when its source shows "
                 "it, and no one approves it")
        if was != "staged" and not again:
            stop(f"{aid} is {was}: only a staged action, its exact text and readers prepared, is approved")
        step["evidence"] = words(args.evidence, "--evidence")
        step.update({} if art == "pack" else dict(zip(("version", "sha"), written(versions))))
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
        if state != "acknowledged" and again:
            stop(f"{aid} was approved for version {history[-1].get('version')} of the {art}, which has changed since (version "
                 f"{written(versions)[0]} now): what goes is the version the principal approved, so it is approved again first")
        since = history[-1]["read_at"] if state == "acknowledged" else history[-1]["at"]
        if read > ctx["now"] or read < moment(ctx, since):
            stop(f"the source was read {read:%Y-%m-%d %H:%M}, " + ("after now" if read > ctx["now"] else
                 f"before {aid} was {was} ({shown(ctx, since)}): a read from before cannot show it"))
        step.update(source=words(args.source, "--source"), read_at=read.isoformat())
    to = listed(args.to, lower=True) or rec.get("to") or []
    if kind in ("send", "share") and state in ("draft", "staged", "approved"):
        reach(ctx, okey, r, seen, art, to)
    sets = {"kind": kind, "to": to or None, "what": args.what and words(args.what, "--what"),
            "deadline": args.deadline and at(ctx, args.deadline, "--deadline"), "review_hours": args.review_hours,
            "principal_only": only or None, "state": state, "history": history + [step] if was != state or state == "approved" and again else None}
    code, result = put(ctx, key, "action", sets, artifact=art)
    sent = next((h for h in (result.get("record") or {}).get("history") or [] if h["state"] == "sent"), None)
    settled = (inv.records(ctx["store"]).get((*okey, art, "", "")) or {}).get("delivery") in SETTLED
    if not code and sent and kind in ("send", "share") and not settled:  # the delivery is the readiness records', once its source shows it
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


def effective(fact_: dict, sources: dict, items: dict) -> dict:
    """A fact's readers: its own scope or its source's, and the restricted subject of the fact, its item or its source."""
    src, it = sources.get(fact_["source"], {}), items.get(fact_["item"], {})
    return {"scope": fact_.get("scope") or src.get("scope"),
            "subject": fact_.get("subject") or it.get("subject") or src.get("subject")}


def room_of(r: dict) -> list:
    """The meeting's people as readers: each by address, and a guest with none as one no scope or subject admits."""
    return sorted(p["email"] or NAMELESS + p["name"] for p in r["people"])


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


def usable(ctx: dict, r: dict, seen: dict, hidden: list = ()) -> dict:
    """The meeting's minutes the principal can use: what is left of it, less what other planned meetings overlap."""
    if r["all_day"]:
        return {"minutes": None, "of": None, "text": "all day"}
    zone, start, end = ctx["zone"], moment(ctx, r["start"]), moment(ctx, r["end"])
    begin, lost, why = max(start, ctx["now"]), 0.0, []
    edge = begin
    for lo, hi, title in sorted((max(begin, moment(ctx, x["start"])), min(end, moment(ctx, x["end"])), x["title"])
                                for x in (seen["occurrences"][k] for k in r["conflicts"])):
        if hi > lo:
            why.append(f"{plain(hidden, title, 'another meeting')} overlaps {lo.astimezone(zone):%H:%M}-{hi.astimezone(zone):%H:%M}")
            lost += max(0.0, (hi - max(lo, edge)).total_seconds())
            edge = max(edge, hi)
    total, left = int((end - start).total_seconds() // 60), max(0, int(((end - begin).total_seconds() - lost) // 60))
    why += [f"under way since {start.astimezone(zone):%H:%M}"] if ctx["now"] > start else []
    return {"minutes": left, "of": total, "text": f"{left} of {total} minutes" + (f" ({'; '.join(why)})" if why else "")}


def deadlines(ctx: dict) -> dict:
    """Each step's dates as the rituals last planned them (lead_times.py's schedule), by key."""
    return {tuple(e["key"]): e for e in inv.entries(ctx["store"], "schedule") if e.get("kind") == "deadline"}


def support_gap(it: dict, f: dict, sources: dict) -> str:
    """Why a fact cannot establish the requested outcome, even when its date and coverage match."""
    actual = "measure:" + f["measure"] if f["kind"] == "measure" else f["kind"]
    if asks(it) and not it.get("needs"):
        return "unspecified"
    if any(f.get(d) and not it.get(d) for d in DIMS):
        return "scope"
    if it.get("needs") and it["needs"] != actual and not (asks(it) and f.get("undated") and actual == "statement"):
        return "kind"
    src = sources.get(f["source"])
    if not src or not src.get("read_at") or src.get("expected") or src.get("access") == "none":
        return "unread"
    if src.get("access") == "partial":
        return "partial"
    return "quoted" if src.get("quoted") else ""


def judged(iid: str, it: dict, facts: dict, sources: dict, searches: dict) -> dict:
    """An item, its evidence, and whether that evidence answers its question: a fact of the kind it needs, from a source
    read whole; a failed search stays open until a bounded read or a named gap. An item that asks about a population,
    systems or a proof is answered only by its full outcome, dated, and an undated fact answers nothing (A63)."""
    kind, _, measure = (it.get("needs") or "").partition(":")
    need = measure or FACTS.get(kind, "evidence")
    mine = sorted((fid, f) for fid, f in facts.items() if f["item"] == iid)
    answers = whole(it, mine, sources)
    good, why, other = [], [], {}
    for fid, f in mine:
        if answers is not None and not f.get("date"):
            continue  # whole already describes undated outcomes and missing dates for a scoped question
        problem = support_gap(it, f, sources)
        if problem == "kind":
            other.setdefault(f.get("measure") if f["kind"] == "measure" == kind else FACTS[f["kind"]], []).append(fid)
        elif problem == "unspecified":
            continue  # the item names the missing kind once below
        elif problem == "scope":
            why.append(f"{fid} has coverage outside this question; keep it as evidence or correct its item")
        elif problem == "partial":
            why.append(f"{fid} rests on a partial read of {f['source']}; read the whole source")
        elif problem == "quoted":
            why.append(f"{fid} is seen only quoted in a reply ({f['source']}): read the original message")
        elif problem == "unread":
            why.append(f"{fid} rests on {f['source']}, which is not read")
        elif f.get("undated"):
            why.append(f"{fid} is undated ({unsettled(f)})")
        elif answers is None or fid in answers["full"]:
            good.append(fid)
    why = [f"{and_list(ids)} " + (f"count{'s' if len(ids) == 1 else ''} {word}, never a stand-in for {need}" if kind == "measure" else
                                  f"{'is' if len(ids) == 1 else 'are each'} {word}, not {need}") for word, ids in sorted(other.items())] + why
    if answers is not None and not it.get("needs"):
        why.append("record the kind of outcome this question asks for with --needs")
    why += [f"{sid} has no access" + (f": {s['provider']} can provide it" if s.get("provider") else "")
            for sid, s in sorted(sources.items()) if iid in (s.get("items") or []) and s.get("access") == "none"]
    for sid, s in sorted(searches.items()):
        if s.get("item") == iid and not s.get("found"):
            why.append(f"{sid}: a named gap: {s['gap']}" if s.get("gap") else f"{sid} read directly: {s['read']}" if s.get("read")
                       else f"{sid} found nothing in {s['where']}: make a bounded read or name the gap")
    answered = bool(good) if answers is None else bool(answers["full"]) and not answers["refused"] and set(answers["full"]) <= set(good)
    why = why if answers is None else answers["refused"] + answers["why"] + why
    return {"id": iid, **{k: it.get(k) for k in ("question", "decider", "needs", "deliverable", "due", "scope", "subject", "population",
                                                 "systems", "proof", "names_none")},
            "dependents": it.get("dependents") or [], "request": it.get("request") or None, "inferred": bool(it.get("inferred")),
            "evidence": [fid for fid, _ in mine], "answered": answered, "refused": answers["refused"] if answers else [],
            "asks": answers is not None, "full": answers["full"] if answers else [], "milestones": answers["milestones"] if answers else [],
            "why": None if answered else f"missing {'a dated full outcome' if answers else need}: " + ("; ".join(why) or "no fact of it recorded")}


def whole(it: dict, mine: list, sources: dict):
    """A63: the answers to an item matched to the population, systems and proof it asks about. An answer (a fact with its
    outcome: a date, or undated) that covers less cannot stand as the answer: it is an interim milestone, labelled so,
    beside the full outcome for each system named, one each, dated, or undated with its owner, the evidence still missing
    and the next date to settle it. A fact with no outcome is evidence, shown after the answers and labelled so. None for
    an item that asks about none of them: judged as before."""
    asked = [d for d in DIMS if it.get(d)]
    answers = [(fid, f) for fid, f in mine if (f.get("date") or f.get("undated")) and not support_gap(it, f, sources)]
    if not asked:
        return None
    parts, refused, by, later = it.get("systems") or [None], [], {}, []
    for fid, f in answers:
        theirs = {folded(s) for s in f.get("systems") or []}
        hit = [s for s in parts if s is None or folded(s) in theirs]
        short = [f"{f.get(d) or 'no ' + d} where {it[d]} was asked" for d in ("population", "proof")
                 if d in asked and folded(f.get(d)) != folded(it[d])] + ([] if hit else [
                     f"{and_list(f.get('systems') or ['no system'])}, none of {and_list(parts)}"])
        if short and not f.get("interim"):
            refused.append(f"{fid} covers {'; '.join(short)}: it cannot stand as the answer; restate it with --interim, beside the full "
                           "outcome")
        elif not short and f.get("interim"):
            refused.append(f"{fid} covers all that was asked" + (f" of {and_list(hit)}" if it.get("systems") else "")
                           + ": it is the full outcome, not an interim milestone; restate it with its --date, or --undated, and without "
                           "--interim: the label clears only with its outcome restated")
        elif f.get("interim"):
            later.append(f"{fid} is an interim milestone, " + (on(f["date"]) if f.get("date") else "undated"))
        else:
            for s in hit:
                by.setdefault(s, []).append(fid)
    for s in parts:
        named = f" for {s}" if s else ""
        if len(by.get(s, [])) > 1:
            refused.append(f"{and_list(by[s])} each give the full outcome{named}: restate the one that stands, and each other with "
                           "--interim and the narrower coverage it gives")
        elif answers and s not in by:
            carry = " ".join(f'--{d} "{v}"' for d, v in (("population", it.get("population")), ("systems", s), ("proof", it.get("proof"))) if v)
            refused.append(f"the full outcome{named} is missing: record it with {carry} and its --date, or --undated with its owner, the "
                           "missing evidence and the next date to settle it")
    full = sorted({ids[0] for ids in by.values() if len(ids) == 1})
    undated = [fid + (f" ({and_list(s for s in parts if s and by.get(s) == [fid])})" if it.get("systems") else "")
               + f" is undated ({unsettled(f)})" for fid, f in answers if fid in full and f.get("undated")]
    return {"refused": refused, "full": full, "by": by, "milestones": [fid for fid, f in answers if f.get("interim")],
            "why": undated + later + ([] if answers else ["no fact gives the outcome yet"])}


def asks(it: dict) -> bool:
    """Whether an item's question names its scope: a population, systems or a proof (A63)."""
    return any(it.get(d) for d in DIMS)


def covered(x: dict) -> str:
    """What an item asks about, or an answer covers: its population, its systems and its proof (A63)."""
    return "; ".join(v for v in (x.get("population"), and_list(x["systems"]) if x.get("systems") else "", x.get("proof")) if v)


def unsettled(f: dict) -> str:
    """An undated outcome's owner, the evidence still missing and the next date to settle it (A63)."""
    return f"owner: {f['owner']}; missing: {f['missing']}; next date to settle it: {on(f['settle_by'])}"


def told(fid: str, f: dict, item: dict) -> str:
    """A fact as a brief or a room's pack says it, with its date, or undated with its owner, the evidence still missing and
    the next date to settle it; under a question that names its scope, an answer with its label, an interim milestone or
    the full outcome, and what it covers, and any other fact labelled evidence (A63)."""
    if not (f.get("date") or f.get("undated")):
        return f"Evidence: {f['says']}" if item["asks"] else f["says"]
    if fid not in item["full"] and fid not in item["milestones"]:
        label = f"Evidence ({FACTS[f['kind']]}): " if item["asks"] else ""
        return label + (f"{on(f['date'])}: {f['says']}" if f.get("date") else f"Undated: {f['says']} ({unsettled(f)})")
    head = ("Interim milestone, less than asked" if f.get("interim") else "Full outcome") + (f" ({covered(f)})" if covered(f) else "")
    return f"{head}, {on(f['date'])}: {f['says']}" if f.get("date") else f"{head}, undated: {f['says']} ({unsettled(f)})"


def narrower(art: str, refused: list) -> None:
    """A brief or reply that would answer less than was asked is refused (A63): its first such answer, and how many more."""
    if refused:
        stop(f"the {art} would answer less than was asked about {refused[0][0]}: {refused[0][1]}"
             + (f" ({len(refused) - 1} more: brief.py status names each)" if len(refused) > 1 else ""))


def pending(ctx: dict, okey: tuple, recs: dict, work: dict) -> list:
    """Each staged action of the meeting: held for the principal's own send, or staged for the principal's approval, as
    is one approved for a version of its deliverable other than the one there now."""
    rows = []
    for key, a in sorted(recs.items()):
        if key[:2] != tuple(okey) or not key[4].startswith("action:"):
            continue
        versions, done = versions_of(work, okey, key[2]), a["state"] in ("sent", "done", "acknowledged")
        again = a["state"] == "approved" and stale(a, key[2], versions)
        review = a.get("deadline") and (moment(ctx, a["deadline"]) - timedelta(hours=a.get("review_hours") or 0)).isoformat()
        rows.append({"id": key[4].split(":", 1)[1], "artifact": key[2], **{k: a.get(k) for k in ("kind", "state", "to", "what", "deadline")},
                     "principal_only": bool(a.get("principal_only")), "review_from": review, "history": a.get("history") or [],
                     "held": bool(a.get("principal_only")) and a["state"] in ("draft", "staged"),
                     "waiting": "your approval" if again else None if done or a["state"] != "staged" else
                     "your send" if a.get("principal_only") else "your approval",
                     "late": not done and bool(a.get("deadline")) and ctx["now"] > moment(ctx, a["deadline"]),
                     "finished": versions[-1][1]["path"] if versions else None})
    return rows


def prep(ctx: dict, okey: tuple, art: str, sources: dict, work: dict, version: int, live: bool = False, hidden: list = (),
         conflicts: list = ()) -> str:
    """The prep status: what keeps the deliverable open, in the readiness records' own terms (references/readiness.md).
    In the file itself (`live` false) a check of this very deliverable, a review, approval, legal check or test done
    for one version, is named without its state: stating its state would change the text it checked. A calendar
    conflict the meeting is a side of keeps it open until the conflict is settled: nothing is open is never said then."""
    prereqs = {k[4]: v for k, v in sorted(work.items()) if k[:3] == (*okey, art) and k[4] and not k[3]}
    decision = next((p for p in prereqs.values() if p.get("kind") == "decision" and p.get("status", "open") not in SETTLED), None)
    if decision:
        return plain(hidden, f"waiting for {decision['owner']}'s decision: {decision['owes']}", "waiting for a decision of restricted "
                     "matter, kept out of this brief")
    missing = sorted(sid for sid, s in sources.items() if s.get("expected"))
    reasons = [f"the calendar conflict {c['id']} is {c['state']}, not settled" for c in conflicts]
    reasons += [f"early: {len(missing)} source{'s' if len(missing) > 1 else ''} not read yet ({', '.join(missing)})"] if missing else []
    own = [f"{pid} ({p.get('owner')})" for pid, p in prereqs.items() if p.get("kind") in CONTENT and not live]
    for pid, p in prereqs.items():
        status, bound = p.get("status", "open"), p.get("for_version")
        if pid.startswith("read-") or p.get("kind") in CONTENT and not live:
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
    reasons, own = [plain(hidden, x) for x in reasons], [plain(hidden, x) for x in own]
    text = ("work in progress: " + "; ".join(reasons) if reasons else "nothing else open" if own else
            "nothing open: each source read and each prerequisite settled")
    return text + (f"; its own checks, kept in its records and not here: {', '.join(own)}" if own else "")


def own_open(k: tuple, p: dict, okey: tuple, art: str, live: bool = False) -> bool:
    """An open prerequisite of this deliverable that its own text may show: not a read the early brief waits for, which
    shows as a missing source, and not a check of the text itself, which its state would change; `status` (`live`)
    counts that check too."""
    return (k[:3] == (*okey, art) and k[4] and not k[3] and not k[4].startswith("read-") and (live or p.get("kind") not in CONTENT)
            and p.get("status", "open") not in SETTLED)


def next_check(ctx: dict, r: dict, okey: tuple, art: str, sources: dict, work: dict, actions: list, sched: dict, live: bool = False,
               hidden: list = ()) -> dict:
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
        if own_open(k, p, okey, art, live):
            due = (sched.get(k) or {}).get("due") or p.get("need_by")
            found += [(moment(ctx, due), f"{k[4]} is due from {p.get('owner')}")] if due else []
    for a in actions:
        if a["waiting"]:
            found += [(moment(ctx, a["review_from"]), f"{a['id']} opens for {a['waiting']}"), (moment(ctx, a["deadline"]), f"{a['id']} is due")]
    found = [(t, plain(hidden, why)) for t, why in found]
    future = sorted(((t, why) for t, why in found if t and t > ctx["now"]), key=lambda f: f[0])
    if future:
        return {"at": future[0][0].isoformat(), "why": future[0][1], "text": f"{shown(ctx, future[0][0].isoformat())}, {future[0][1]}"}
    undated = [why for t, why in found if t is None]
    return {"at": None, "why": undated[0] if undated else None, "text": undated[0] if undated else "none: the meeting is under way or over"}


def conflicts_of(ctx: dict) -> list:
    """The calendar conflicts not settled, as the Chief of Staff's ledger keeps them (conflicts.py), read once a run."""
    if "conflicts" not in ctx:
        ctx["conflicts"] = ledger.report({**ctx, "notice": ledger.notice_of(ctx["prefs"]), "given": []})["conflicts"]
    return ctx["conflicts"]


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


def diff(was: dict, now: dict, skip=()) -> list:
    return sorted(k for k in set(was) | set(now) if k not in skip and not k.startswith("_") and was.get(k) != now.get(k))


def changes_since(ctx: dict, r: dict, okey: tuple, prior: dict, recs: dict, shown: dict, rows: dict) -> list:
    """What changed since a version was written, for its readers: a record they may read added, changed in any field
    (a fact's words, kind or item, a source's words, version, access or scope), or taken from them, a missing source
    read, a row of the principal's brief built from other records (what waits for the principal's send or approval, who
    it waits on, a loop carried in, a search for one of its items, the meetings that overlap it), and the meeting changed
    after the last write that confirmed the brief. A record taken from its readers is named by its id alone, so its
    words never reach them, and in the brief itself by count."""
    sources, facts, items = (of(recs, okey, n) for n in ("source", "fact", "item"))
    then, found = prior.get("shown") or {}, []
    for what, now_, kept in (("fact", shown["facts"], prior.get("said") or {}), ("item", shown["items"], prior.get("asked") or {}),
                             ("source", shown["sources"], prior.get("basis") or {})):
        pool = {"fact": facts, "item": items, "source": sources}[what]
        cited = {c["now"]["source"] for c in found if c["what"] == "fact" and c["now"]}  # a source a changed fact cites is shown with it
        for ident in sorted(set(now_) | set(then.get(what + "s") or [])):
            rec, was = pool.get(ident) if ident in now_ else None, kept.get(ident) if ident in (then.get(what + "s") or []) else None
            if what == "source" and ((rec or was or {}).get("kind") == "sweep" or ident in cited
                                     or (rec or {}).get("context") and (was or {}).get("context")):
                continue
            moved = diff(was, rec, skip=("read_at",)) if rec and was else ["shown"] if rec else ["no longer shown"]
            if not moved:
                continue
            item_ids = ([rec["item"]] if what == "fact" else [ident] if what == "item" else
                        [f["item"] for f in facts.values() if f["source"] == ident] + list(rec.get("items") or [])) if rec else []
            change = {"id": ident, "what": what, "fields": moved, "affects": bearing({i: items[i] for i in shown["items"]}, item_ids)}
            if what == "fact":
                change.update(was=was and {"says": was["says"], "source": was["source"]}, now=rec and {
                    "says": rec["says"], "source": rec["source"], "read_at": sources.get(rec["source"], {}).get("read_at")})
            elif what == "item":
                change.update(was=was and {"question": was["question"]}, now=rec and {"question": rec["question"]})
            else:
                change.update(missing=bool(was and was.get("expected") and rec and not rec.get("expected")),
                              was=None if not was or was.get("expected") else {"supports": was["supports"], "read_at": was.get("read_at")},
                              now=rec and {"supports": rec["supports"], "read_at": rec.get("read_at"), "source_version": rec.get("source_version")})
            found.append(change)
    before = prior.get("rows") or {}
    found += [{"id": label, "what": "row", "fields": [], "was": None, "affects": [], "now": {"shown": label in rows}}
              for label in sorted(set(before) | set(rows)) if before.get(label) != rows.get(label)]
    if moment(ctx, r["changed_at"]) > moment(ctx, prior.get("checked") or prior["at"]):
        found.append({"id": "meeting", "what": "meeting", "fields": r["changed"], "was": None, "affects": [],
                      "now": {"changed": r["changed"], "at": r["changed_at"]}})
    return found


def assemble(ctx: dict, okey: tuple, r: dict, seen: dict, art: str, readers: list, recs: dict, work: dict, prior, version: int,
             live: bool = False) -> dict:
    """What a brief or pack holds for its readers now: each record they may read, what changed since its last version,
    what it lacks, and what waits. `version` is the version its prep status is judged for."""
    private, room = readers == ["principal"], room_of(r)
    ours, subs = inv.domains(ctx["addresses"], seen["occurrences"]), subjects(ctx, recs)
    hidden = [s["terms"] for _, s in sorted(subs.items()) if private and any(p not in s["people"] for p in room)]
    sources, facts, items, searches = (of(recs, okey, n) for n in ("source", "fact", "item", "search"))
    open_to = lambda rec: admits(rec, readers, room, ours, subs)  # noqa: E731
    items_in = {iid: i for iid, i in items.items() if open_to(i)}
    facts_in = {fid: f for fid, f in facts.items() if f["item"] in items_in and open_to(effective(f, sources, items))}  # with its question
    sources_in = {sid: s for sid, s in sources.items() if open_to(s)}
    named = {s.get("subject") for s in [*sources.values(), *items.values()]} | {effective(f, sources, items)["subject"] for f in facts.values()}
    held_out = sorted(s for s in named if s and private and not open_to({"subject": s}))
    shown = {"sources": sorted(sources_in), "facts": sorted(facts_in), "items": sorted(items_in)}
    actions = pending(ctx, okey, recs, work)
    standing = [c for c in conflicts_of(ctx) if any("|".join(okey) in s["keys"] for s in c["sides"])] if private else []
    weighed = {iid: judged(iid, i, facts_in, sources_in, searches) for iid, i in items_in.items()}
    view = {"private": private, "readers": readers, "ours": ours, "room": room, "hidden": hidden, "sources_in": sources_in, "conflicts": standing,
            "facts_in": facts_in, "items": weighed,
            "refused": [(iid, why) for iid, j in weighed.items() for why in j["refused"]],
            "searches": searches, "held_out": held_out, "actions": actions,
            "missing": [{"id": sid, "supports": s["supports"], "due": s.get("due")} for sid, s in sorted(sources_in.items()) if s.get("expected")],
            "read": {sid: s for sid, s in sources.items() if not s.get("expected")}, "shown": shown,
            "basis": {sid: clean(s) for sid, s in sources.items()}, "said": {fid: clean(f) for fid, f in facts.items()},
            "asked": {iid: clean(i) for iid, i in items.items()}, "usable": usable(ctx, r, seen, hidden), "carried": carried(recs, okey),
            "next": next_check(ctx, r, okey, art, sources_in, work, actions, deadlines(ctx), live, hidden),
            "prep": prep(ctx, okey, art, sources_in, work, version, live, hidden, standing)}
    overlaps = sorted([x["start"], x["end"], x["title"]] for x in (seen["occurrences"][k] for k in r["conflicts"]))
    searched = {sid: clean(s) for sid, s in searches.items() if s.get("item") in items_in}
    view["rows"] = {**{label: digest(line) for label, line in lines_of(ctx, view, work, okey, art, r, []) if label in ROWS},
                    "Searches": digest(json.dumps(searched, sort_keys=True)), "Overlapping meetings": digest(json.dumps(overlaps))} if private else {}
    view["changes"] = changes_since(ctx, r, okey, prior, recs, shown, view["rows"]) if prior else []
    return view


# ---- the text of a brief or pack --------------------------------------------------------------------------------------

def names(r: dict, emails, ours: set) -> str:
    """People by name, each outside the principal's own organization with the domain they come from, and a guest the
    calendar gives no address marked so."""
    known_ = {p["email"]: p["name"] for p in r["people"] if p["email"]}
    return ", ".join(sorted(e[len(NAMELESS):] + " (no address)" if e.startswith(NAMELESS) else known_.get(e, e) + (
        "" if e.split("@")[-1] in ours else f" ({e.split('@')[-1]})") for e in emails))


def change_text(ctx: dict, c: dict, hidden: list = ()) -> str:
    """One change, in words; in the brief (`hidden` given) a record's old words that carry a restricted matter's are left out."""
    now = c["now"]
    other = [] if c.get("missing") else [f for f in c.get("fields") or [] if f not in ("says", "source", "supports", "question", "shown")]
    if c["what"] == "meeting":
        text = f"the meeting changed ({', '.join(now['changed']) or 'its record'}) at {shown(ctx, now['at'])}, after its sources were read"
    elif c["what"] == "file":
        text = f"the file changed since version {now['version']} was recorded: record it or restore it"
    elif c["what"] == "row":
        text = f"{c['id']} changed" if now["shown"] else f"{c['id']}: none now"
    elif now is None:
        text = f"{c['id']}: no longer for these readers"
    elif c["what"] == "fact":
        was = c["was"] and '"{}" ({}) → '.format(c["was"]["says"], c["was"]["source"])
        was = "new: " if not was else plain(hidden, was, "now ")
        text = f'{c["id"]}: {was}"{now["says"]}" ({now["source"]}' + (f", read {shown(ctx, now['read_at'])}" if now.get("read_at") else "") + ")"
    elif c["what"] == "item":
        text = f"{c['id']}: " + ("" if c["was"] else "new: ") + now["question"]
    else:
        was = f', was "{c["was"]["supports"]}"' if c["was"] and c["was"]["supports"] != now["supports"] else ""
        text = c["id"] + (" (was missing)" if c.get("missing") else "") + f': "{now["supports"]}"' + (
            f" (read {shown(ctx, now['read_at'])})" if now.get("read_at") else "") + plain(hidden, was, "")
    return (text + (f" ({', '.join(other)} changed)" if other and now is not None else "")
            + "".join(f"; affects {a['item']}: {a['question']} ({a['decider']} decides)" for a in c["affects"]))


def capped(entries: list, overflow: list, label: str) -> str:
    overflow += [f"{label}: {e}" for e in entries[SHOWN:]]
    return "; ".join(entries[:SHOWN]) + (f"; and {len(entries) - SHOWN} more under Evidence" if len(entries) > SHOWN else "")


def header(ctx: dict, r: dict, view: dict, briefed) -> str:
    zone, readers = ctx["zone"], view["readers"]
    when = (shown(ctx, r["start"]) + ", all day" if r["all_day"] else
            f"{shown(ctx, r['start'])}-{moment(ctx, r['end']).astimezone(zone):%H:%M}")
    people = view["room"] if view["private"] else readers
    rows = [f"**When:** {when}", f"**{'Who' if view['private'] else 'Shared with'}:** {names(r, people, view['ours']) or 'no one else'}",
            f"**Event:** `{r['id']}`"]
    return "\n".join(rows + ([f"**Briefed:** {briefed}"] if view["private"] else []))


def status_block(ctx: dict, view: dict, prior, overflow: list, work: dict, okey: tuple, art: str, r: dict) -> str:
    rows = [f"**Usable time:** {view['usable']['text']}", f"**Prep status:** {view['prep']}", f"**Next check:** {view['next']['text']}"]
    if view["changes"]:  # a record taken from the principal's brief is restricted matter now, so it is counted, never named
        gone = sum(c["now"] is None for c in view["changes"])
        entries = [plain(view["hidden"], change_text(ctx, c, view["hidden"])) for c in view["changes"] if c["now"] is not None]
        rows.append(f"**Changed since version {prior['version']} ({shown(ctx, prior['at'])}):** " + capped(
            entries + ([f"{gone} record{'s' if gone > 1 else ''} now restricted matter, kept out of this brief"] if gone else []), overflow, "changed"))
    return "\n".join(rows + [line for _, line in lines_of(ctx, view, work, okey, art, r, overflow)])


def lines_of(ctx: dict, view: dict, work: dict, okey: tuple, art: str, r: dict, overflow: list) -> list:
    """The status block's other rows, as (label, line): the missing sources, what is held for the principal's send or
    approval, who it waits on, the open items, what stays out, and what a closed loop carried in. What carries a word of
    a restricted matter whose people are not all of this room stands in its place, never the word."""
    rows, veil = [], lambda text: plain(view["hidden"], text)
    if view.get("conflicts"):  # until each is settled: the other meeting, where the conflict stands and what it waits on
        rows.append(("Conflict", "**Conflict:** " + capped([veil(c["summary"]) for c in view["conflicts"]], overflow, "conflict")))
    if view["missing"]:
        dues = [m["due"] for m in view["missing"] if m["due"]]
        rows.append(("Missing sources", "**Missing sources:** " + ", ".join(veil(f"{m['id']} ({m['supports']})") for m in view["missing"])
                     + ": not read yet" + (f"; the full sweep reads {'it' if len(view['missing']) == 1 else 'them'} by {shown(ctx, max(dues))}"
                                           if dues else "")))
    for word, label in (("your send", "Held for your send"), ("your approval", "For your approval")):
        entries = [veil(f"{a['id']}: " + (a["artifact"] if word == "your send" else a["what"]) + f" to {names(r, a['to'], view['ours'])}, by "
                        f"{shown(ctx, a['deadline'])}; review it from {shown(ctx, a['review_from'])}"
                        + (f"; the finished {a['artifact']}: {a['finished']}" if a["finished"] else "")) for a in view["actions"] if a["waiting"] == word]
        rows += [(label, f"**{label}:** " + capped(entries, overflow, label.lower()))] if entries else []
    owed, sched = {}, deadlines(ctx)
    for k, p in sorted(work.items()):
        if own_open(k, p, okey, art):
            due = (sched.get(k) or {}).get("due") or p.get("need_by")
            owed.setdefault(veil(str(p.get("owner"))), []).append(veil(f"{k[4]} ({p.get('owes')}) by {shown(ctx, due)}"))
            overflow.append(veil(f"{k[4]}: {p.get('owner')} owes {p.get('owes')}, {p.get('status', 'open')}, by {shown(ctx, due)}; if "
                                 f"missed, {p.get('consequence')}; meanwhile, {p.get('meanwhile')}; from {p.get('source')}"))
    rows += [("Waiting on", "**Waiting on:** " + capped([f"{who}: " + "; ".join(rest) for who, rest in sorted(owed.items())], [],
                                                          "waiting on"))] if owed else []
    entries = [veil(f"{i['id']}: {i['question']} ({i['decider']} decides by {shown(ctx, i['due'])}; {i['why']})")
               for i in view["items"].values() if not i["answered"]]
    rows += [("Open", "**Open:** " + capped(entries, overflow, "open"))] if entries else []
    if view["held_out"]:
        n = len(view["held_out"])
        rows.append(("Restricted", f"**Restricted:** {n} matter{'s' if n > 1 else ''} bear{'' if n > 1 else 's'} on this meeting and stay"
                     f"{'' if n > 1 else 's'} out of this brief: {'their' if n > 1 else 'its'} people are not all of this room"))
    loop = view["carried"]
    if loop:
        owed_ = "; ".join(f"{c} ({v['owner']} by {shown(ctx, v['due'])})" for c, v in sorted(loop["owed"].items()))
        rows.append(("Carried from", plain(view["hidden"], f"**Carried from {shown(ctx, loop['start'])} {loop['title']}:** decided "
                                           f"{', '.join(loop['decisions']) or 'nothing'}" + (f"; owed {owed_}" if owed_ else ""),
                                           f"**Carried from {shown(ctx, loop['start'])}:** restricted matter, kept out of this brief "
                                           f"({len(loop['decisions'])} decided, {len(loop['owed'])} owed)")))
    return rows


def room_block(ctx: dict, view: dict) -> str:
    """A room's pack: each question its readers may read, and under it its facts; under a question that names its scope,
    its full outcome first, then each interim milestone, then the evidence, and that it has no full outcome yet (A63)."""
    rows = []
    for i in view["items"].values():
        rows += [f"- {i['id']}: {i['question']} ({i['decider']} decides by {shown(ctx, i['due'])})"]
        rows += [f"  - No full outcome yet ({covered(i)})"] if i["asks"] and not i["full"] else []
        for _, fid, f in sorted((0 if fid in i["full"] or not i["asks"] else 1 if fid in i["milestones"] else 2, fid, f)
                                for fid, f in view["facts_in"].items() if f["item"] == i["id"]):
            link = view["sources_in"].get(f["source"], {}).get("link")
            rows.append(f"  - {told(fid, f, i)}" + (" ([{}]({}))".format(f["source"], link) if link else ""))
    return "\n".join(["## Agenda", "", *rows]) if rows else "Nothing is recorded for this room yet."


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
        rows += [f"- fact {fid} for {f['item']}: {told(fid, f, view['items'][f['item']])} "
                 f"({FACTS[f['kind']] if f['kind'] != 'measure' else f.get('measure')}, from {f['source']})" for fid, f in view["facts_in"].items()]
    return "\n".join(plain(view["hidden"], line, "- restricted matter, kept out of this brief") for line in rows + [f"- {x}" for x in overflow])


def wrap(name: str, body: str) -> str:
    return f"<!-- brief:{name} -->\n{body}\n<!-- /brief:{name} -->\n"


def blocks_of(text: str) -> dict:
    return {m.group(1): digest(m.group(2)) for m in BLOCK.finditer(text)}


def compose(ctx: dict, r: dict, view: dict, old, prior, pending, args, title: str, briefed, path: Path, work: dict, okey: tuple,
            art: str) -> str:
    """The brief's or pack's file: a new one, or the one there with its blocks written again and every other line kept.
    A block is this script's when it is as the last version recorded it, or as a write cut off after replacing the file
    left it (`pending`); any other text in it is a hand edit, never written over."""
    overflow, private, middle = [], view["private"], "status" if view["private"] else "room"
    body = {"header": header(ctx, r, view, briefed),
            middle: status_block(ctx, view, prior, overflow, work, okey, art, r) if private else room_block(ctx, view)}
    body["evidence"] = evidence_block(ctx, view, overflow)
    if old is None:
        lead = f"**Purpose:** {words(args.purpose, '--purpose')}\n**Decision or ask:** {words(args.ask, '--ask')}\n\n" if private else "\n"
        return (f"# {title}\n\n" + wrap("header", body["header"]) + lead + wrap(middle, body[middle]) + "\n"
                + f"## {'Evidence' if private else 'Sources'}\n\n" + wrap("evidence", body["evidence"]))
    present = {m.group(1): m.group(2) for m in BLOCK.finditer(old)}
    ours = [(prior or {}).get("blocks") or {}, (pending or {}).get("blocks") or {}]
    edited = [n for n, text in present.items() if any(n in o for o in ours) and digest(text) not in {o.get(n) for o in ours}]
    if edited:
        stop(f"the {edited[0]} block of {path} was edited by hand since version {(prior or {}).get('version')}: brief.py writes "
             "that block, so move the text out of it, or restore it")
    text, close_ = old, "<!-- /brief:header -->\n"
    if "header" not in present:  # a pack written before these blocks: the header lines under its title become the block
        h1 = re.search(r"(?m)^# .*\n", text)
        start = h1.end() if h1 else 0
        rest = text[start:].split("\n")
        n = next((i for i, line in enumerate(rest) if line.strip() and not HEADER.match(line)), len(rest) - 1)
        text = text[:start] + "\n" + wrap("header", "") + "\n".join(rest[n:])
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
    named = room_of(r) if value == "room" else listed(value, lower=True)
    if not named or value != "room" and not all("@" in p for p in named):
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
    prior = latest(recs, okey, art)
    given = args.readers and (args.readers if args.readers in ("principal", "room") else ",".join(sorted(listed(args.readers, lower=True))))
    chosen = given or (prior or {}).get("for") or ("principal" if art == "pack" else "room")
    if (art == "pack") != (chosen == "principal"):  # one brief a meeting, so the day-start never takes another file for it
        stop("the pack is the principal's own brief, written for the principal alone, and every other deliverable is a pack for "
             "others: a pack for others is promised under its own name (readiness.py promise) and written with --for room or "
             "their addresses")
    if (prior or {}).get("for") and chosen != prior["for"]:
        stop(f"the {art} was written for {prior['for']}: a pack for other readers is a deliverable of its own, promised under "
             "another name")
    readers = prior["readers"] if (prior or {}).get("readers") else audience(r, chosen)  # a file keeps its first readers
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
    current = versions[-1][0] if versions else 0
    title = work[(*okey, art, "", "")].get("title") or r["title"]
    old = path.read_text(encoding="utf-8") if path.is_file() else None
    if old is None and readers == ["principal"] and not (args.purpose and args.ask):
        stop("a new brief leads with the principal's purpose and the exact decision or ask: give --purpose and --ask")
    pending = recs.get(part(okey, "pending", artifact=art))
    briefed = re.search(r"(?m)^\*\*Briefed:\*\* (.*)$", old or "")
    view = assemble(ctx, okey, r, seen, art, readers, recs, work, prior, current)  # as the version there is
    narrower(art, view["refused"])
    text = compose(ctx, r, view, old, prior, pending, args, title, briefed and briefed.group(1), path, work, okey, art)
    if text != old:  # a new version: its Briefed line and its prep status are the new version's
        view = assemble(ctx, okey, r, seen, art, readers, recs, work, prior, current + 1)
        text = compose(ctx, r, view, old, prior, pending, args, title, f"{ctx['now']:%Y-%m-%d %H:%M}", path, work, okey, art)
    hidden = [(sid, s["terms"]) for sid, s in sorted(subjects(ctx, recs).items()) if any(p not in s["people"] for p in view["room"])]
    term = view["private"] and next(((sid, carries(text, terms)) for sid, terms in hidden if carries(text, terms)), None)
    if term:  # the script writes none, so the word is in the text written around its blocks
        stop(f"the brief carries {term[1]!r}, a term of the restricted subject {term[0]}, into a room whose people are not all "
             "its own, in the text written around its blocks (its title, purpose, ask or notes): keep the word out of it")
    found = [] if view["private"] else shareable(ctx, text, readers)
    if found:
        stop(f"the {art} carries what its readers may not see: line {found[0].line}: {found[0].message}")
    if text != old:  # its blocks are recorded first, so a write cut off after the file is replaced is finished, not refused
        code, result = put(ctx, part(okey, "pending", artifact=art), "write", {"blocks": blocks_of(text)}, artifact=art)
        if code:
            return code, result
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
    same = bool(prior) and prior["version"] == n
    checked = prior.get("checked") or prior["at"] if same else ctx["at"]
    checked = ctx["at"] if moment(ctx, r["changed_at"]) > moment(ctx, checked) else checked  # the meeting's change, read again
    snap = {"at": prior["at"] if same else ctx["at"], "checked": checked, "path": str(path), "readers": readers, "for": chosen,
            "basis": view["basis"], "said": view["said"], "asked": view["asked"], "shown": view["shown"], "rows": view["rows"],
            "blocks": blocks_of(text)}
    code, result = put(ctx, part(okey, "built", artifact=art, version=str(n)), "write", snap, artifact=art)
    return code, {"recorded": text != old or result["recorded"], "wrote": text != old, "path": str(path), "version": n,
                  "key": [*okey, art, "", ""], "readers": readers, "changes": view["changes"], "missing": view["missing"]}


def standing(ctx: dict, okey: tuple, r: dict, seen: dict, art: str, recs: dict, work: dict) -> dict:
    """Where a brief or pack stands against its records and its file, for the readers it was written for: what changed
    since it was written (its file's own change among them) and the word for it: changed, early, current or unwritten."""
    prior, versions = latest(recs, okey, art), versions_of(work, okey, art)
    view = assemble(ctx, okey, r, seen, art, (prior or {}).get("readers") or ["principal"], recs, work, prior,
                    versions[-1][0] if versions else 0, live=True)
    changes = list(view["changes"])
    if versions:
        n, v = versions[-1]
        try:
            same = hashlib.sha256(Path(v["path"]).read_bytes()).hexdigest() == v["sha"]
        except OSError:
            same = False
        changes += [] if same else [{"id": "file", "what": "file", "fields": [], "was": None, "affects": [], "now": {"version": n}}]
    evidence = "unwritten" if not (prior and versions) else "changed" if changes else "early" if view["missing"] else "current"
    return {"view": view, "changes": changes, "evidence": evidence, "versions": versions}


def status(ctx: dict, args) -> dict:
    """Where each brief stands against its evidence, never its file's time: changed since it was written, early (sources
    not read yet), current or unwritten; and each item, source, search and action of its meeting."""
    seen = inv.view(ctx["store"], ctx["prefs"], ctx["zone"])
    found, recs, work = seen["occurrences"], records(ctx), inv.records(ctx["store"])
    only = meeting(ctx, args.key)[0] if args.key else None
    keys = {k[:2] for k in recs if k[0]} | {tuple(v["next"].split("|", 1)) for k, v in recs.items() if k[4] == "loop" and v.get("next")}
    out = {"now": ctx["at"], "briefs": [], "items": [], "sources": [], "searches": [], "actions": [], "gaps": [], "lapsed": []}
    for okey in sorted(k for k in keys if not only or k == only):
        rec = found.get("|".join(okey))
        if not rec:
            out["gaps"].append(f"{'|'.join(okey)}: not in the inventory: reconcile the calendar first (occurrences.py)")
            continue
        r = found[rec["primary"]]
        base = {"occurrence": "|".join(okey), "title": r["title"], "start": r["start"]}
        if not only and inv.ends(r, ctx["zone"]) <= ctx["now"]:  # the meeting is over: what is left of it is the debrief's
            out["actions"] += [{**base, **a} for a in pending(ctx, okey, recs, work) if a["state"] not in ("sent", "done", "acknowledged")]
            continue  # (references/debrief-loop.md), but for what still waits to be sent, approved or done, until its source shows it
        for art in sorted({"pack"} | {k[2] for k in recs if k[:2] == okey and k[4] == "built"}):
            if (*okey, art, "", "") not in work:
                continue
            st = standing(ctx, okey, r, seen, art, recs, work)
            view, versions, evidence = st["view"], st["versions"], st["evidence"]
            left = int((moment(ctx, r["start"]) - ctx["now"]).total_seconds() // 60)
            surface = None if evidence != "changed" else {"minutes_before": left, "text": f"surface it now: {left} minutes before the meeting"} if (
                left > 0) else {"minutes_before": None, "text": f"the meeting began {shown(ctx, r['start'])}: raise it in its follow-up"}
            out["briefs"].append({**base, "key": [*okey, art, "", ""], "artifact": art, "readers": view["readers"], "evidence": evidence,
                                  "path": versions[-1][1]["path"] if versions else None, "version": versions[-1][0] if versions else None,
                                  "changes": st["changes"], "missing": view["missing"], "surface": surface, "usable": view["usable"],
                                  "refresh": refresh(ctx, r, of(recs, okey, "source")), "next_check": view["next"],
                                  "prep_status": view["prep"], "carried": view["carried"],
                                  "refused": [{"item": iid, "why": why} for iid, why in view["refused"]]})
        full = standing(ctx, okey, r, seen, "pack", recs, work)["view"]
        out["items"] += [{**base, **i} for i in full["items"].values()]
        out["lapsed"] += [{**base, "id": fid, "item": f["item"], "owner": f["owner"], "settle_by": f["settle_by"]}  # its next date passed
                          for fid, f in full["facts_in"].items() if f.get("undated") and f["settle_by"] < f"{ctx['now']:%Y-%m-%d}"]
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
    lines += [f"{'REFUSE':<13}{x['item']} · {b['title']} · {b['artifact']}: {x['why']}" for b in out["briefs"] for x in b["refused"]]
    lines += [f"{'LAPSED':<13}{x['item']} · {x['title']} · {x['id']}: its next date to settle it, {shown(ctx, x['settle_by'])}, has "
              f"passed: ask {x['owner']} and restate it" for x in out["lapsed"]]
    for a in out["actions"]:
        if a["waiting"]:
            lines.append(f"{'HELD' if a['held'] else 'APPROVE':<13}{a['id']} · {a['title']} · {a['artifact']} to {', '.join(a['to'] or [])}, "
                         + ("held for your send" if a["held"] else "staged for your approval") + f" by {shown(ctx, a['deadline'])}; "
                         f"review it from {shown(ctx, a['review_from'])}" + ("; past its deadline and not shown sent" if a["late"] else ""))
    lines += [f"{'OPEN':<13}{i['id']} · {i['title']} · {i['question']} · {i['decider']} decides by {shown(ctx, i['due'])} · {i['why']}"
              for i in out["items"] if not i["answered"] and not i["refused"]]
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
    clears = ("quote", "said_by") if args.record != "transcript" else ()  # words said come from a transcript alone
    return put(ctx, part(okey, "capture", cid), "capture", sets, clears=clears)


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
            said = f"; {c['said_by']} said: \"{c['quote']}\"" if c.get("quote") and c["record"] == "transcript" else ""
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
    path = project / "resources" / "meetings" / filename(ctx, r, "pack")  # its day, its time and its title, as its brief's
    if any(k[:2] != okey and v.get("path") == str(path) for k, v in recs.items() if k[4] == "loop"):
        path = path.with_name(f"{path.stem}-{inv.briefs.slug(r['id'])}.md")  # two meetings of one title at one time
    path = Path(loop["path"]) if loop.get("path") else path  # the record it wrote first, however the meeting is renamed or moved
    whose = taken(ctx, path)
    if whose:
        return 1, {"recorded": False, "held_by": whose, "key": list(part(okey, "loop"))}
    kept = loop.get("next") and seen["occurrences"].get(loop["next"])
    kept = kept and seen["occurrences"][kept["primary"]]
    if kept and kept["attendance"] in ("planned", "conditional") and loop.get("carried"):  # carried there: they stay there
        if args.next and meeting(ctx, args.next)[0] != tuple(loop["next"].split("|", 1)):
            stop(f"{r['title']} carried its commitments into {loop['next']} already: they stay with that meeting while it is planned")
        nxt = kept
    else:
        nxt = following(ctx, args.next, r, seen)
    nkey, work = nxt and nxt["work_key"], inv.records(ctx["store"])
    owed = {cid: c for cid, c in sorted(caps.items()) if c["kind"] == "commitment"}
    if nxt and owed and (*nkey.split("|", 1), "pack", "", "") not in work:
        readiness(ctx, "discover")  # the next meeting's pack, as the rituals discover it
        work = inv.records(ctx["store"])
    can, carried_, moved = bool(nxt) and (*nkey.split("|", 1), "pack", "", "") in work, [], False
    origin = f"{r['title']}, {shown(ctx, r['start'])}: "  # how a dependency carried from this meeting names its source
    ours = {c for c in owed if loop.get("next") == nkey and c in (loop.get("carried") or []) or str(
        (work.get((*str(nkey).split("|", 1), "pack", "", c)) or {}).get("source") or "").startswith(origin)}
    clash = next((c for c in owed if can and (*nkey.split("|", 1), "pack", "", c) in work and c not in ours), None)
    if clash:
        stop(f"{clash} is already a dependency of {nkey}, carried from another meeting or recorded by hand: capture this "
             "commitment under another id")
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
    return code, {**result, "recorded": text != old or moved or result["recorded"], "wrote": text != old, "path": str(path),
                  "next": nkey, "carried": carried_}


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
                 "--subject", "--asked-on", "--relayed-from", "--population", "--systems", "--proof"):
        commands["item"].add_argument(flag)
    commands["item"].add_argument("--inferred", action="store_true", help="a useful contribution no one asked for")
    commands["item"].add_argument("--names-none", action="store_true", default=None, help="its question names no population, systems or proof")
    for flag in ("--item", "--kind", "--measure", "--says", "--source", "--scope", "--subject", "--date", "--owner", "--missing",
                 "--settle-by", "--population", "--systems", "--proof"):
        commands["fact"].add_argument(flag)
    for flag in ("--undated", "--interim"):
        commands["fact"].add_argument(flag, action="store_true", default=None)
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
        return 1 if (out["gaps"] or out["lapsed"] or any(b["evidence"] != "current" or b["refused"] for b in out["briefs"])
                     or any(a["waiting"] for a in out["actions"]) or any(not i["answered"] for i in out["items"])
                     or any(s["state"] == "open" for s in out["searches"])) else 0
    code, result = {"restrict": restrict, "source": source, "item": item, "fact": fact, "search": search, "action": action,
                    "write": write, "capture": capture, "close": close}[args.command](ctx, args)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    elif result.get("held_by"):
        print(f"{'HELD':<13}{'|'.join(result.get('key') or []).rstrip('|')}: claimed by {result['held_by']}; contribute through "
              f"that seat (synthesis msg {result['held_by']}), never over its claim")
    elif args.command in ("write", "close"):
        print(f"{'WROTE' if result['wrote'] else 'UNCHANGED':<13}{result['path']}"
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
