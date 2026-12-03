#!/usr/bin/env python3
"""Calendar conflicts carried until they are settled: each overlap of two meetings, one of them accepted or organized
by the principal, from first sight to its close on the calendar's evidence or the principal's own words.

The operations seat's report of 2026-12-02 (A62): a Monday plan named an overlap between a Wednesday workshop and the
principal's standing 1:1, in prose. Both stayed on the calendar, he told the other person a minute before the start,
and the Wednesday brief showed nothing open for the missed meeting. This keeps each conflict the forward inventory
shows (occurrences.py) as a record in the workspace's readiness folder, `conflicts/<host>.jsonl`, written only here:
both events by id with their people, what each side allows, the people a proposal affects, a recommended disposition
with a time the slot check passes, an owner and a decision deadline before the earlier start. A conflict closes only on
a calendar change read back, with the consent of each person a move asks, or on the principal's own words. Offered,
sent, applied and confirmed are each a stage of their own, and an overlap that came with both meetings still on the
calendar is missed: each side then needs its disposition (attended, replaced or let go), each with its evidence.

    conflicts.py scan --store DIR [--read READ.json ...] [--owner SEAT] [--config PREFS] [--now YYYY-MM-DDTHH:MM] [--by SEAT]
        [--json]
    conflicts.py show --store DIR [--all] [--through YYYY-MM-DD] [common options]
    conflicts.py propose --store DIR --conflict ID --side KEY --action move|cancel|decline|ask
        [--start TIME --end TIME --read READ.json ...] --why TEXT [common options]
    conflicts.py step --store DIR --conflict ID --step STEP [--side KEY] [--who EMAIL] --evidence TEXT [common options]

scan runs after each reconcile, given the read the reconcile took: it records each new conflict and what the calendar
now shows of each open one. show prints the unsettled ones, and with --all the settled too. STEP is approved, told,
offered, sent, confirmed, attended, let-go or decided. Exit 0 when nothing is unsettled, 1 when something is, 2 for a
gap (the report still prints) or a refusal, said in one line.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
sys.path.insert(0, str(Path(__file__).resolve().parent))
import occurrences as inv  # noqa: E402  the inventory, and the journals' format and fold
import slot_check  # noqa: E402  an alternative is a time the slot check passes

inv.NAME = "conflicts"
stop = inv.stop
LIVE = inv.MEETINGS[:2]  # planned or conditional: a meeting that takes the principal's time
OWN, THEIRS = ("move", "cancel"), ("decline", "ask")
STEPS = ("approved", "told", "offered", "sent", "confirmed", "attended", "let-go", "decided")
WORDS = {"open": "OPEN", "applied": "APPLIED", "missed": "MISSED", "settled": "SETTLED"}


def notice_of(prefs: dict) -> timedelta:
    """The notice a move gives the people it asks: the principal's own minimum notice, 24 hours where none is set."""
    given = (prefs.get("meeting_defaults") if isinstance(prefs.get("meeting_defaults"), dict) else {}).get("minimum_notice_hours", 24)
    if type(given) not in (int, float) or given < 0:
        stop(f"meeting_defaults.minimum_notice_hours reads {given!r}: the hours of notice a move gives, a number of 0 or more")
    return timedelta(hours=given)


def context(args) -> dict:
    prefs = inv.preferences(args.config)
    hold, markers, addresses, zone, now = inv.principal(prefs, args.now)
    return {"store": Path(args.store), "prefs": prefs, "zone": zone, "now": now, "at": now.isoformat(), "by": inv.seat(args.by),
            "notice": notice_of(prefs), "hold": hold, "markers": markers, "addresses": addresses, "given": []}


def reopens(last, overlap: dict) -> bool:
    """Whether a conflict seen starts an episode: none yet, the last one closed by a change the calendar showed and its
    overlap back, or settled and now at another time. Another Mac's sight of one still open is the same episode."""
    seen = {o["what"] for o in last["observed"]} if last else set()
    return not last or bool(seen & {"applied", "settled"}) and ("applied" in seen or tuple(
        inv.moment(last["detected"]["overlap"][k], None) for k in ("start", "end")) != tuple(inv.moment(overlap[k], None) for k in ("start", "end")))


def fold(store: Path, upto=None) -> tuple:
    """Each conflict's episodes in the order they were seen, the newest last, each with its proposals, steps and what
    the calendar showed; and the scans. A detection another Mac wrote before the journals met joins the open episode."""
    found, scans = {}, []
    for e in inv.entries(store, "conflicts", upto):
        if e.get("kind") == "scan":
            scans.append(e)
        elif e.get("kind") == "conflict" and reopens((found.get(e["id"]) or [None])[-1], e["overlap"]):
            found.setdefault(e["id"], []).append({"detected": e, "proposal": [], "step": [], "observed": []})
        elif e.get("kind") in ("proposal", "step", "observed") and found.get(e.get("id")):
            found[e["id"]][-1][e["kind"]].append(e)
    return found, scans


def names(people: list, emails) -> str:
    known = {p["email"]: p["name"] for p in people}
    return ", ".join(known.get(e, e) for e in emails) or "no one else"


def side_of(r: dict, recs: dict) -> dict:
    """One meeting of a conflict as the inventory shows it, with what the principal can do about it: move or cancel
    their own; decline another's, which moves no one, or ask its organizer to move it."""
    people = [{k: p[k] for k in ("email", "name", "response", "optional")} for p in r["people"] if p["email"]]
    required, boss = [p["email"] for p in people if not p["optional"]], r["organizer"]["name"] or r["organizer"]["email"] or "its organizer"
    org = [r["organizer"]["email"]] if r["organizer"]["email"] else []
    options = ([{"action": "move", "affected": required, "says": f"move this occurrence: asks {names(people, required)}"},
                {"action": "cancel", "affected": required, "says": f"cancel this occurrence: tells {names(people, required)}"}]
               if r["organizer"]["self"] else
               [{"action": "decline", "affected": org, "says": "an answer not yet given: declining moves no one" if r["attendance"] ==
                 "conditional" else f"decline this occurrence: moves no one, and its {len(people)} people keep their time"},
                {"action": "ask", "affected": org, "says": f"ask {boss} to move it, with its {len(people)} people"}])
    return {"work_key": r["work_key"], "key": r["key"], "keys": sorted(x["key"] for x in recs.values() if x["group"] == r["group"]),
            "account": r["account"], "id": r["id"], "title": r["title"], "start": r["start"], "end": r["end"], "organizer": r["organizer"],
            "people": people, "attendance": r["attendance"], "series": r["series"], "options": options, "disposition": None}


def overlap(a, b, zone):
    """When two meetings that take the principal's time run at once, or None."""
    if not (a and b) or a["attendance"] not in LIVE or b["attendance"] not in LIVE or a["all_day"] or b["all_day"]:
        return None
    lo, hi = max(inv.moment(a["start"], zone), inv.moment(b["start"], zone)), min(inv.ends(a, zone), inv.ends(b, zone))
    return (lo, hi) if lo < hi else None


def now_of(key: str, recs: dict):
    """The copy that stands for a meeting now, by any of its keys."""
    return recs[recs[key]["primary"]] if key in recs else None


def read_after(state: dict, given: list, sides: list, moment, zone):
    """When a read made at or after the moment shows both meetings still there: a read the scan follows that holds them
    both, or else the latest of each account's first whole read since that the inventory recorded; None while there is
    none. The inventory records an unchanged read once a day, so a scan is given the read it follows."""
    day, found = moment.astimezone(zone).date(), []
    for r in given:  # one with no read_at may be an earlier read passed again: it proves nothing after a start
        if r["at"] and r["at"] >= moment and r["window"][0] <= day <= r["window"][1] and all(
                s["account"] in r["read"] and set(s["keys"]) & r["keys"] for s in sides):
            return r["at"]
    for acct in {s["account"] for s in sides}:
        hits = [inv.moment(r["read_at"], zone) for r in state["reads"].get(acct, []) if r.get("whole", True) and r["read"]
                and r["window"]["from"] <= day.isoformat() <= r["window"]["through"] and inv.moment(r["read_at"], zone) >= moment]
        if not hits:
            return None
        found.append(min(hits))
    return max(found)


def detect(recs: dict, known: dict, owner: str, ctx: dict) -> list:
    """Each conflict the inventory shows that involves a meeting the principal accepted or organizes and is not over:
    recorded once, and again only when the overlap returns after a change read back, or at another time."""
    new, done, zone = [], set(), ctx["zone"]
    for r in inv.ordered((x for x in recs.values() if x["primary"] == x["key"]), zone):
        for x in (recs[k] for k in r["conflicts"]):
            pair, lap = sorted({r["work_key"], x["work_key"]}), overlap(r, x, zone)
            cid = "cf-" + hashlib.sha256("|".join(pair).encode("utf-8")).hexdigest()[:8]
            if cid in done or len(pair) < 2 or not lap or lap[1] <= ctx["now"] or "planned" not in (r["attendance"], x["attendance"]):
                continue
            if inv.briefs.norm(r["title"]) == inv.briefs.norm(x["title"]) and (r["start"], r["end"]) == (x["start"], x["end"]):
                continue  # one title at one time, linked by no id: reconcile names the pair as looking alike
            done.add(cid)
            span_ = {"start": lap[0].isoformat(), "end": lap[1].isoformat()}
            if not reopens((known.get(cid) or [None])[-1], span_):
                continue  # open or missed: carried by its record, never recorded again
            entry = {"v": 1, "at": ctx["at"], "by": ctx["by"], "kind": "conflict", "id": cid, "pair": pair, "owner": owner,
                     "overlap": span_, "sides": [side_of(now_of(w, recs), recs) for w in pair]}
            new.append(entry)
            known.setdefault(cid, []).append({"detected": entry, "proposal": [], "step": [], "observed": []})
    return new


def progress(proposal, steps: list):
    """How far a proposal has gone before the calendar shows it: proposed, approved, offered or sent."""
    if not proposal:
        return None
    said = {s["step"] for s in steps if s.get("proposal") == proposal["pid"]}
    return next((w for w in ("sent", "offered", "approved") if w in said), "proposed")


def consent_of(owed: list, recs: dict, steps: list, requests: dict, proposal, new: bool) -> list:
    """Each person a change asks, and where their consent stands: confirmed by an acceptance the calendar shows after the
    change (any acceptance of a new meeting), by their reply to the proposal while the calendar shows the meeting at the
    proposal's time (the time the reply agreed to), or in a change request's record; declined; carried over (an
    acceptance that may be from before the change: ask again); or awaiting."""
    out, slot = [], (proposal or {}).get("slot")
    for o in owed:
        occ = now_of(o["side"], recs) or {}
        person = next((p for p in occ.get("people", []) if p["email"] == o["email"]), {})
        said, at_slot = person.get("response"), bool(occ and slot) and all(inv.moment(occ[k], None) == inv.moment(slot[k], None)
                                                                          for k in ("start", "end"))
        replied = [s for s in steps if s["step"] == "confirmed" and s.get("who") == o["email"] and at_slot and s.get("proposal") == proposal["pid"]]
        asked = any(q["key"] in {x["key"] for x in recs.values() if x["group"] == occ.get("group")} and (q["to"]["start"], q["to"]["end"])
                    == (occ.get("start"), occ.get("end")) and (q["consent"].get(o["email"]) or {}).get("state") == "confirmed"
                    for q in requests.values())
        state = ("declined" if said == "declined" else "confirmed" if replied or asked or said == "accepted" and (new or o["response"] != "accepted")
                 else "carried over" if said == "accepted" else "awaiting")
        out.append({"email": o["email"], "name": person.get("name") or o["email"], "state": state, "response": said,
                    "evidence": replied[-1]["evidence"] if replied else "accepted on the calendar" if state == "confirmed" and not asked
                    else "confirmed in its change request" if asked else None})
    return out


def owed_by(occ: dict, side: str) -> list:
    """The people whose consent a change of the principal's own meeting needs, with what each had answered when it was
    read back; none for another organizer's meeting, whose change is theirs."""
    return [{"email": p["email"], "response": p["response"], "side": side} for p in occ["people"]
            if occ["organizer"]["self"] and p["email"] and not p["optional"]]


def judge(cid: str, ep: dict, seen: dict, state: dict, ctx: dict) -> dict:
    """One conflict as it stands now, and the observations the calendar gives it that are not recorded yet."""
    recs, zone, now = seen["occurrences"], ctx["zone"], ctx["now"]
    det, steps, observed = ep["detected"], ep["step"], ep["observed"]
    pair, then = det["pair"], {s["work_key"]: s for s in det["sides"]}
    cur = {w: now_of(w, recs) for w in pair}
    gone = [w for w in pair if not cur[w] or cur[w]["attendance"] == "gone"]
    lap = None if gone else overlap(cur[pair[0]], cur[pair[1]], zone)
    sides = [side_of(cur[w], recs) if cur[w] else dict(then[w]) for w in pair]
    earlier = min(inv.moment(s["start"], zone) for s in (sides if lap else det["sides"]))
    deadline = max(earlier - ctx["notice"], inv.moment(det["at"], zone))
    proposal = ep["proposal"][-1] if ep["proposal"] else None
    got = {o["what"]: o for o in observed if o["what"] in ("applied", "missed", "settled")}
    decided = [s for s in steps if s["step"] == "decided"]
    observe, consent, how, stale = [], [], None, False

    def note(what: str, **more) -> dict:
        entry = {"v": 1, "at": ctx["at"], "by": ctx["by"], "kind": "observed", "id": cid, "what": what, **more}
        observe.append(entry)
        return entry

    def confirmed(found: list, side: str, read_at) -> None:  # each acceptance the calendar shows, recorded once
        for c in found:
            if c["evidence"] == "accepted on the calendar" and not any(o["what"] == "confirmed" and o.get("who") == c["email"]
                                                                     and o.get("side") == side for o in observed + observe):
                note("confirmed", side=side, who=c["email"], evidence=f"{c['name']} accepted on the calendar, read {read_at}")
    after = lap and now >= lap[0] and read_after(state, ctx["given"], sides, lap[0], zone)
    changes = [] if lap or gone else [c for c in ({"side": w, "change": "cancelled" if cur[w]["attendance"] == "cancelled" else
                                                   "declined" if cur[w]["attendance"] == "declined" else "moved" if (
                                                       cur[w]["start"], cur[w]["end"]) != (then[w]["start"], then[w]["end"]) else
                                                   None if cur[w]["attendance"] in LIVE else "no longer a meeting"} for w in pair) if c["change"]]
    missed = got.get("missed") or (after and not got.get("settled") and not decided and note(
        "missed", missed={"at": lap[0].isoformat(), "read_at": after.isoformat()})) or None
    for s in sides if missed else ():
        s["disposition"] = disposition(s, ep, seen, missed, observe, note, confirmed, zone, now)
    if got.get("settled"):
        status, how = "settled", got["settled"]["how"]
    elif decided:
        status, how = "settled", f"the principal's decision: {decided[-1]['evidence']}"
    elif missed:
        status = "missed"
        if all(s["disposition"]["closed"] for s in sides):
            status, how = "settled", "each side has its disposition: " + "; ".join(f"{s['title']} {s['disposition']['said']}" for s in sides)
    elif got.get("applied") or changes:
        applied = got.get("applied")
        if not applied:  # the overlap is gone by a change the calendar shows: when it was read back is when the inventory saw it
            for c in changes:
                c["to"] = {"start": cur[c["side"]]["start"], "end": cur[c["side"]]["end"]} if c["change"] == "moved" else None
            applied = note("applied", changes=changes, read_at=max((cur[c["side"]]["last_change"]["at"] for c in changes),
                                                                   key=lambda t: inv.moment(t, zone)),
                           owed=[o for c in changes if c["change"] == "moved" for o in owed_by(cur[c["side"]], c["side"])])
        consent = consent_of(applied["owed"], recs, steps, seen["requests"], proposal, False)
        confirmed(consent, None, applied["read_at"])
        status = "settled" if all(c["state"] == "confirmed" for c in consent) else "applied"
        what = "; ".join(f"{then[c['side']]['title']} " + (f"moved to {span(cur[c['side']], zone)}" if c["to"] else c["change"])
                         for c in applied["changes"])  # where it stands now, which may differ from where the change first put it
        how = (f"{what} (read back {inv.shown(applied['read_at'], zone)}): " + (
            "; ".join(f"{c['name']} confirmed ({c['evidence']})" for c in consent) or "no one's consent is needed")) if status == "settled" else None
    else:
        status = "open"
        stale = bool(lap and now >= lap[0])  # past its start, its day read only before it
    if status == "settled" and not got.get("settled"):
        note("settled", how=how)
    applied = got.get("applied") or next((o for o in observe if o["what"] == "applied"), None)
    stage = ("confirmed" if applied and applied["owed"] and status == "settled" else "applied" if applied else progress(proposal, steps))
    approved = any(s["step"] == "approved" and proposal and s.get("proposal") == proposal["pid"] for s in steps)
    late = (status == "open" and now > deadline and not approved or status == "missed"
            and any(s["disposition"].get("late") for s in sides))  # a replacement whose time passed off the calendar
    out = {"id": cid, "state": status, "stage": stage, "late": late, "stale": stale, "gone": gone, "owner": det["owner"],
           "first_seen": det["at"], "overlap": {"start": lap[0].isoformat(), "end": lap[1].isoformat()} if lap else det["overlap"],
           "deadline": deadline.isoformat(), "sides": sides, "proposal": proposal, "steps": steps, "consent": consent,
           "applied": applied and {k: applied[k] for k in ("changes", "read_at")}, "missed": missed and missed["missed"],
           "settled": {"how": how, "at": (got.get("settled") or {}).get("at") or ctx["at"]} if status == "settled" else None}
    out["waits"], out["summary"] = said(out, zone)
    return {**out, "observe": [] if got.get("settled") else observe}  # a settled conflict takes no further record


def disposition(s: dict, ep: dict, seen: dict, missed: dict, observe: list, note, confirmed, zone, now) -> dict:
    """What became of one side of a missed overlap: attended or let go, in someone's words; or its replacement, from its
    proposal through the calendar's showing it (applied) to the acceptance of each person it owes (confirmed). A move
    proposed for it after the overlap began is its replacement: the missed occurrence moved there, or a new meeting."""
    recs, steps, wk = seen["occurrences"], ep["step"], s["work_key"]
    done = [x for x in steps if x.get("side") == wk and x["step"] in ("attended", "let-go")]
    if done:
        word = "attended" if done[-1]["step"] == "attended" else "let go"
        return {"state": word, "closed": True, "evidence": done[-1]["evidence"], "said": f"{word} ({done[-1]['evidence']})"}
    began = inv.moment(missed["missed"]["at"], zone)
    asked = [p for p in ep["proposal"] if p["side"] == wk and p["action"] in ("move", "ask") and inv.moment(p["at"], zone) >= began]
    if not asked:
        return {"state": "owed", "closed": False, "said": "owed: a replacement, attended, or let go in the principal's words"}
    p = asked[-1]
    rep = next((o for o in reversed(ep["observed"] + observe) if o["what"] == "replaced" and o["proposal"] == p["pid"]), None)
    if not rep:
        want = (inv.moment(p["slot"]["start"], zone), inv.moment(p["slot"]["end"], zone))
        occ = next((r for r in inv.ordered(recs.values(), zone) if r["primary"] == r["key"] and r["attendance"] == "planned"
                    and (inv.moment(r["start"], zone), inv.ends(r, zone)) == want and set(p["affected"]) <= (
                        {x["email"] for x in r["people"]} | {r["organizer"]["email"]})), None)
        rep = occ and note("replaced", side=wk, proposal=p["pid"], key=occ["key"], new=occ["work_key"] != wk,
                           owed=owed_by(occ, occ["work_key"]), read_at=occ["last_change"]["at"])
    if not rep:
        stage, gone_by = progress(p, steps), inv.moment(p["slot"]["start"], zone) <= now
        return {"state": stage, "closed": False, "proposal": p["pid"], "key": None, "consent": [], "late": gone_by,
                "said": f"a replacement {stage}, {span(p['slot'], zone)}" + (", and that time has passed with it not on the calendar: "
                                                                             "propose another, or record what the principal decided"
                                                                             if gone_by else "; not on the calendar yet")}
    consent = consent_of(rep["owed"], recs, steps, seen["requests"], p, rep["new"])
    confirmed(consent, wk, rep["read_at"])
    ok = all(c["state"] == "confirmed" for c in consent)
    return {"state": "confirmed" if ok else "applied", "closed": ok, "proposal": p["pid"], "key": rep["key"], "consent": consent,
            "said": f"replaced on {span(p['slot'], zone)} (read back {inv.shown(rep['read_at'], zone)})" + (
                "; " + "; ".join(f"{c['name']} {c['state']}" for c in consent) if consent else "")}


def span(slot: dict, zone) -> str:
    return f"{inv.shown(slot['start'], zone)}-{inv.moment(slot['end'], zone).astimezone(zone):%H:%M}"


def plan_of(c: dict, zone) -> str:
    """The conflict's recommended disposition, in words."""
    p = c["proposal"]
    s = next((s for s in c["sides"] if s["work_key"] == (p or {}).get("side")), {"title": "", "people": []})
    return (f"{p['action']} {s['title']}" + (f" to {span(p['slot'], zone)}" if p["slot"] else "") + f", affects {names(s['people'], p['affected'])}"
            if p else "no recommended disposition yet")


def said(c: dict, zone) -> tuple:
    """(what the conflict waits for, its one line for a brief)."""
    titles = {s["work_key"]: s["title"] for s in c["sides"]}
    p, by = c["proposal"], inv.moment(c["deadline"], zone).astimezone(zone).strftime("%a %Y-%m-%d %H:%M")
    if c["state"] == "settled":
        waits = ""
    elif c["state"] == "missed":
        waits = "; ".join(f"{s['title']} ({names(s['people'], s['options'][0]['affected'])}): {s['disposition']['said']}"
                          for s in c["sides"] if not s["disposition"]["closed"])  # whom each side owes: its people, or its organizer
    elif c["state"] == "applied":
        waits = "; ".join(f"{x['name']}'s confirmation of the new time" + (", whose acceptance may be from before the change: ask "
                                                                            "again" if x["state"] == "carried over" else
                                                                            " (they declined it: propose another)" if x["state"] == "declined"
                                                                            else "") for x in c["consent"] if x["state"] != "confirmed")
    elif c["gone"]:
        waits = (f"{', '.join(titles[w] for w in c['gone'])} is missing from a read of its days: look it up by its id before "
                 "anything is decided")
    elif c["stale"]:
        waits = (f"a read of {c['overlap']['start'][:10]} made after {c['overlap']['start'][11:16]}, saved with its read_at, "
                 "reconciled and given to the scan (--read), so what stood at the start is known")
    else:
        waits = ("a recommended disposition (conflicts.py propose)" if not p else "the principal's approval of the proposal"
                 if c["stage"] in ("proposed", "offered") and not any(s["step"] == "approved" and s.get("proposal") == p["pid"]
                                                                      for s in c["steps"])
                 else "the change to go out, under the send guard's code" if c["stage"] != "sent"
                 else "the calendar to show the change, read back") + f", by {by}"
        waits = ("past its decision deadline: " if c["late"] else "") + waits
    plan = plan_of(c, zone)
    head = (f"open past its start, its day read only before it: read {c['overlap']['start'][:10]} again, save that read with "
            "its read_at, reconcile it and give it to the scan" if c["stale"]  # what to do, for a brief: a bare read proves nothing
            else f"open{' past its decision deadline' if c['late'] else ''}")
    state = {"open": f"{head}; {plan} ({c['stage'] or 'not proposed'}); decide by "
                     f"{by}; owner {c['owner']}", "applied": f"applied; waits for {waits}; owner {c['owner']}",
             "missed": f"missed; {waits}; owner {c['owner']}",
             "settled": f"settled: {(c['settled'] or {}).get('how')}"}[c["state"]]
    return waits, f"{c['id']} {span(c['overlap'], zone)}: {' and '.join(s['title'] for s in c['sides'])}: {state}"


def through(ctx: dict, text):
    """The end of a past day, YYYY-MM-DD, in the principal's zone (what was known by then judges that day), or None for
    today or a day ahead, which the conflicts as they stand judge."""
    if not text:
        return None
    try:
        end = datetime.combine(date.fromisoformat(str(text)) + timedelta(days=1), time.min, ctx["zone"])
    except ValueError:
        stop(f"--through reads {text!r}: write the day YYYY-MM-DD")
    return end if end <= ctx["now"] else None


def inventory(store: Path, state: dict, zone) -> tuple:
    """(what marks the inventory as it stands, its latest whole read, its latest whole read tried, failed or not): a scan
    covers the inventory while it holds the same mark, and any entry since, on any Mac, is a read or a change it has not
    seen."""
    tried = [(e["read_at"], e["read"]) for rows in state["reads"].values() for e in rows if e.get("whole", True)]
    latest = max((t for t, ok in tried if ok), default=None, key=lambda t: inv.moment(t, zone))
    attempted = max((t for t, _ in tried), default=None, key=lambda t: inv.moment(t, zone))
    return f"{len(inv.entries(store, 'occurrences'))}:{latest or ''}", latest, attempted


def report(ctx: dict, everything: bool = False, only=None, upto=None) -> dict:
    """The conflicts as they stand, the calendars whose reads leave them unknown, and whether the last scan covers the
    inventory as it stands; with `upto`, the end of a past day, the conflicts and reads known by then, as of then."""
    store, zone = ctx["store"], ctx["zone"]
    state = inv.fold(store)
    marker, latest, attempted = inventory(store, state, zone)
    known, scans = fold(store)
    if upto:  # what the last scan covers is the inventory as it stands; what the day carried is what was known by its end
        ctx = {**ctx, "now": min(ctx["now"], upto - timedelta(minutes=1))}
        state, known = inv.fold(store, upto), fold(store, upto)[0]
    now = ctx["now"]
    seen = inv.view(store, ctx["prefs"], zone, state)
    found = [judge(cid, eps[-1], seen, state, ctx) for cid, eps in sorted(known.items()) if not only or cid == only]
    for c in found:
        c.pop("observe")
    gaps = [] if seen["calendars"] else ["no calendar has been read whole into the inventory: reconcile a day-start, day-close, "
                                         "weekly-review or sweep read first (occurrences.py)"]
    for acct, e in sorted(seen["calendars"].items()):
        if not e["read"]:
            gaps.append(f"{acct}: not read ({e['why'] or 'no reason given'}): its conflicts are unknown, not none")
        elif inv.moment(e["read_at"], zone).astimezone(zone).date() < now.date():
            gaps.append(f"{acct}: last read {inv.shown(e['read_at'], zone)}, before today: read it again before its conflicts are trusted")
    shown = [c for c in found if everything or only or c["state"] != "settled"]
    return {"now": ctx["at"], "inventory": {"marker": marker, "read_at": latest, "attempted": attempted},
            "scanned": scans[-1]["at"] if scans else None,
            "fresh": bool(scans) and scans[-1]["inventory"] == marker, "gaps": gaps,
            "conflicts": sorted(shown, key=lambda c: (inv.moment(c["overlap"]["start"], zone), c["id"])),
            "counts": {s: sum(c["state"] == s for c in found) for s in ("open", "applied", "missed")}}


def scan(args) -> dict:
    ctx = context(args)
    owner = str(args.owner or "").strip() or ctx["by"]
    for path in args.read:  # what each read the scan follows holds, and when it was made: its read_at, or unknown
        read = inv.load_read(path, ctx)
        ctx["given"].append({"at": read["read_at"] and inv.when(read["read_at"], ctx["zone"], "the read's read_at"), "window": read["window"],
                             "read": {str(c["id"]) for c in read["calendars"] if c.get("read") is True},
                             "keys": {e["key"] for e in read["events"]}})
    with inv.held(ctx["store"], "conflicts") as append:
        state = inv.fold(ctx["store"])
        seen = inv.view(ctx["store"], ctx["prefs"], ctx["zone"], state)
        known, scans = fold(ctx["store"])
        new, settled = detect(seen["occurrences"], known, owner, ctx), []
        for cid, eps in sorted(known.items()):
            observe = judge(cid, eps[-1], seen, state, ctx)["observe"]
            new += observe
            settled += [cid] if any(o["what"] == "settled" for o in observe) else []
        marker = inventory(ctx["store"], state, ctx["zone"])[0]
        new += [] if scans and scans[-1]["inventory"] == marker else [{"v": 1, "at": ctx["at"], "by": ctx["by"], "kind": "scan",
                                                                       "inventory": marker}]
        append(new)
    out = report(ctx)
    out["settled_now"] = [c for c in report(ctx, everything=True)["conflicts"] if c["id"] in settled]
    return out


def chosen(ctx: dict, cid: str) -> tuple:
    """(the conflict's latest episode, the conflict as it stands now), or a refusal: none by that id, or settled."""
    known, _ = fold(ctx["store"])
    if cid not in known:
        stop(f"no conflict {cid}: conflicts.py scan, and take its id from what it prints")
    c = report(ctx, only=cid)["conflicts"][0]
    if c["state"] == "settled":
        stop(f"{cid} is settled ({c['settled']['how']}): nothing more is recorded for it")
    return known[cid][-1], c


def checked(start, end, side: dict, people: list, reads: list, ctx: dict, recs: dict) -> tuple:
    """(the verdict, its notes) of the slot check on a proposed time, over the calendar reads given, with the moving
    meeting's own copies and what the principal declined or was cancelled left out. A time it refuses, one that runs
    into another entry or stands at exactly its hours (which slot_check, for its other callers, takes for the slot
    itself), and one outside working hours are no alternative."""
    events, windows = [], []
    for path in reads:
        try:
            read = json.loads(Path(path).read_text(encoding="utf-8"))
            windows.append((str(read["window"]["from"])[:10], str(read["window"]["through"])[:10]))
            cals = [str(c["id"]) for c in read.get("calendars") or [] if isinstance(c, dict)]
            for e in read["events"]:
                key = f"{e.get('calendar') or (cals[0] if len(cals) == 1 else '')}|{e.get('id')}"
                rec = recs.get(key)
                if not (key in side["keys"] or str(e.get("status") or "").lower() == "cancelled" or rec and rec["attendance"] in (
                        "declined", "cancelled")):
                    events.append(e)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            stop(f"the calendar read {path} cannot be read ({exc!r}): a time is checked against the calendar as it was read")
    there = next((e for e in events if str(e.get("summary") or "").strip().lower() != ctx["hold"].strip().lower() and (
        slot_check.moment(e.get("start"), ctx["zone"]), slot_check.moment(e.get("end"), ctx["zone"])) == (start, end)), None)
    if there:  # the slot check takes one entry at the slot's own hours for the slot itself; its copies gone, it is another's
        stop(f"{start:%a %Y-%m-%d %H:%M}-{end:%H:%M} is no alternative: {there.get('summary') or 'an entry'} stands at exactly those "
             "hours: propose a time the slot check passes")
    probe = argparse.Namespace(start=start.isoformat(), end=end.isoformat(), today=ctx["now"].date().isoformat(), attendee=people,
                               requester=None, deadline=None, in_person=False, travel_before=0, travel_after=0)
    try:
        found = slot_check.judge(probe, ctx["prefs"], {"window": {"from": max(w[0] for w in windows), "through": min(
            w[1] for w in windows)}, "events": events})
    except SystemExit as exc:
        stop(f"the slot check cannot judge {start:%a %Y-%m-%d %H:%M}: {str(exc.code).split(': ', 1)[-1]}")
    blocking = [c for c in found["checks"] if c["level"] == "REFUSE" or c["level"] == "REVIEW" and (
        c["check"] == "working hours" or c["check"] == "placement" and c["detail"].startswith(("it overlaps", "it falls on")))]
    if blocking:
        stop(f"{start:%a %Y-%m-%d %H:%M}-{end:%H:%M} is no alternative: " + "; ".join(f"{c['check']}: {c['detail']}" for c in blocking)
             + ": propose a time the slot check passes")
    return found["verdict"], [f"{c['check']}: {c['detail']}" for c in found["checks"] if c["level"] != "OK"]


def propose(args) -> dict:
    ctx = context(args)
    why = str(args.why or "").strip() or stop("--why is empty: say why this side and this action")
    if args.action not in OWN + THEIRS:
        stop(f"--action reads {args.action!r}: move or cancel the principal's own meeting, decline another's or ask its organizer")
    with inv.held(ctx["store"], "conflicts") as append:
        _, c = chosen(ctx, args.conflict)
        side = next((s for s in c["sides"] if args.side in (s["work_key"], s["key"], *s["keys"])), None) or stop(
            f"{args.side} is neither side of {args.conflict} ({', '.join(s['key'] for s in c['sides'])})")
        boss = side["organizer"]["name"] or side["organizer"]["email"] or "its organizer"
        if c["state"] == "missed" and args.action in ("cancel", "decline"):
            stop(f"{side['title']} has passed: propose its replacement (move, or ask {boss}), or record what happened with conflicts.py step")
        if args.action in OWN and not side["organizer"]["self"]:
            stop(f"{side['title']} is {boss}'s: the principal cannot {args.action} it; decline this occurrence, which moves no one and "
                 f"leaves its group where it is, or ask {boss} to move it")
        if args.action in THEIRS and side["organizer"]["self"]:
            stop(f"{side['title']} is the principal's own: move or cancel it")
        slot = verdict = None
        notes = []
        if args.action in ("move", "ask"):
            if not (args.start and args.end and args.read):
                stop(f"a {args.action} needs the new time and the calendar read it is checked against: --start, --end and --read")
            start, end = inv.when(args.start, ctx["zone"], "--start"), inv.when(args.end, ctx["zone"], "--end")
            if not ctx["now"] < start < end:
                stop("--start and --end give a time ahead, its end after its start")
            people = [p["email"] for p in side["people"]]
            verdict, notes = checked(start, end, side, people, args.read, ctx, inv.view(ctx["store"], ctx["prefs"], ctx["zone"])["occurrences"])
            slot = {"start": start.isoformat(), "end": end.isoformat()}
        elif args.start or args.end:
            stop(f"a {args.action} moves no meeting: give no new time")
        entry = {"v": 1, "at": ctx["at"], "by": ctx["by"], "kind": "proposal", "id": args.conflict, "side": side["work_key"],
                 "action": args.action, "slot": slot, "verdict": verdict, "notes": notes, "why": why,
                 "affected": next(o["affected"] for o in side["options"] if o["action"] == args.action)}
        entry["pid"] = "pr-" + hashlib.sha256(json.dumps(entry, sort_keys=True).encode("utf-8")).hexdigest()[:8]
        append([entry])
    return report(ctx, only=args.conflict)["conflicts"][0]


def step(args) -> dict:
    ctx = context(args)
    evidence = str(args.evidence or "").strip() or stop("--evidence is empty: a step is recorded with what shows it, quoted with when")
    if args.step not in STEPS:
        stop(f"--step reads {args.step!r}: one of {', '.join(STEPS)}")
    with inv.held(ctx["store"], "conflicts") as append:
        ep, c = chosen(ctx, args.conflict)
        keys, who = ", ".join(s["key"] for s in c["sides"]), None
        side = args.side and (next((s["work_key"] for s in c["sides"] if args.side in (s["work_key"], s["key"], *s["keys"])), None)
                              or stop(f"--side names neither side of {args.conflict} ({keys})"))
        if args.step in ("attended", "let-go"):
            if c["state"] != "missed":
                stop(f"{args.step} is said of a side of a missed overlap, and {args.conflict} is {c['state']}")
            side or stop(f"--side names the meeting {args.step} is said of ({keys})")
        standing = {p["side"] for p in ep["proposal"] if c["missed"] and inv.moment(p["at"], ctx["zone"]) >= inv.moment(
            c["missed"]["at"], ctx["zone"])}  # a replacement for each side stands at once only after a missed overlap
        if args.step in ("approved", "offered", "sent", "confirmed") and not side and len(standing) > 1:
            stop(f"a replacement is proposed for each meeting of {args.conflict}: name the one this step is for with --side ({keys})")
        mine = [p for p in ep["proposal"] if not side or p["side"] == side]
        proposal = mine[-1] if mine else None
        if args.step == "approved" and not proposal:
            stop(f"{args.conflict} has no proposal{' for that meeting' if side else ''} to approve: conflicts.py propose first")
        if args.step == "confirmed":
            who = str(args.who or "").strip().lower() or stop("--who names the person whose reply confirms the new time")
            asked = set((proposal or {}).get("affected") or []) | {x["email"] for x in c["consent"]} | {
                x["email"] for s in c["sides"] for x in (s["disposition"] or {}).get("consent") or []}
            if who not in asked:
                stop(f"{who} is not among those the change asks ({', '.join(sorted(asked)) or 'no one'})")
        entry = {"v": 1, "at": ctx["at"], "by": ctx["by"], "kind": "step", "id": args.conflict, "step": args.step,
                 "evidence": evidence, "side": side, "who": who, "proposal": proposal and proposal["pid"]}
        if not any(all(s.get(k) == entry[k] for k in ("step", "evidence", "side", "who", "proposal")) for s in ep["step"]):
            append([entry])  # the same step again records nothing
    return report(ctx, only=args.conflict)["conflicts"][0]


def text(result: dict, zone, settled=()) -> list:
    counts = result["counts"]
    lines = [f"conflicts at {inv.shown(result['now'], zone)}: open {counts['open']}, applied {counts['applied']}, missed "
             f"{counts['missed']}" + (f"; settled this run {len(settled)}" if settled else "")]
    lines += [f"GAP       {g}" for g in result["gaps"]]
    for c in result["conflicts"]:
        a, b = c["sides"]
        lines.append(f"{WORDS[c['state']]:<10}{c['id']} {span(c['overlap'], zone)}: {a['title']} [{a['key']}] and {b['title']} [{b['key']}]")
        for s in c["sides"]:
            whose = "the principal's" if s["organizer"]["self"] else f"{s['organizer']['name'] or s['organizer']['email']}'s"
            lines.append(" " * 10 + f"{s['title']} {span(s, zone)[-11:]}, {whose}, with " + (
                ", ".join(f"{p['name']} ({p['email']}, {p['response']})" for p in s["people"][:3]) + (
                    f" and {len(s['people']) - 3} more" if len(s["people"]) > 3 else "") or "no one else") + ": " + (
                "; ".join(o["says"] for o in s["options"]) if c["state"] == "open" else (s["disposition"] or {}).get("said", s["attendance"])))
        p = c["proposal"]
        lines.append(" " * 10 + ("proposal: none yet: record one with conflicts.py propose" if not p else
                                 f"proposal: {plan_of(c, zone)} ({c['stage']}): {p['why']}"
                                 + (f"; slot check {p['verdict']}" + (f" ({'; '.join(p['notes'])})" if p["notes"] else "") if p["slot"] else "")))
        lines += [" " * 10 + "steps: " + "; ".join(f"{s['step']} {inv.shown(s['at'], zone)} ({s['evidence']})" for s in c["steps"])] if c["steps"] else []
        lines.append(" " * 10 + (f"settled: {c['settled']['how']}" if c["settled"] else (
            f"decide by {inv.moment(c['deadline'], zone).astimezone(zone):%a %Y-%m-%d %H:%M} · " if c["state"] == "open" else "")
            + f"owner {c['owner']} · waits: {c['waits']}"))
    return lines + [f"SETTLED   {c['summary']}" for c in settled]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {name: sub.add_parser(name, help=words) for name, words in (
        ("scan", "record each conflict the inventory shows, and what the calendar shows of each open one"),
        ("show", "the conflicts as they stand"), ("propose", "a recommended disposition, with its time checked"),
        ("step", "one step of a conflict's follow-through, with its evidence"))}
    for each in commands.values():
        each.add_argument("--store", required=True, help="the workspace's readiness folder, in its private records")
        each.add_argument("--config", help="the principal's preferences (default ~/.synthesis/chief-of-staff/preferences.json)")
        each.add_argument("--now", help="YYYY-MM-DDTHH:MM in the principal's zone; defaults to now")
        each.add_argument("--by", default="", help="the seat that writes; defaults to the harness's session")
        each.add_argument("--json", action="store_true")
    commands["scan"].add_argument("--owner", help="the seat responsible for a conflict first seen now; defaults to --by")
    commands["scan"].add_argument("--read", action="append", default=[], help="the calendar read the reconcile before it took")
    commands["show"].add_argument("--all", action="store_true", help="the settled conflicts too")
    commands["show"].add_argument("--through", help="YYYY-MM-DD: a past day, judged by what was known by its end")
    for name in ("propose", "step"):
        commands[name].add_argument("--conflict", required=True)
        commands[name].add_argument("--side", default="", help="<calendar account>|<provider occurrence id>, either copy")
    commands["propose"].add_argument("--action", required=True, help="move, cancel, decline or ask")
    commands["propose"].add_argument("--why", required=True)
    for flag in ("--start", "--end"):
        commands["propose"].add_argument(flag)
    commands["propose"].add_argument("--read", action="append", default=[], help="the calendar read the time is checked against")
    commands["step"].add_argument("--step", required=True, help=", ".join(STEPS))
    commands["step"].add_argument("--who", help="the person a reply confirms, for confirmed")
    commands["step"].add_argument("--evidence", required=True)
    args = parser.parse_args(argv)
    if args.command == "propose" and not args.side:
        stop("--side names the meeting the proposal is for")
    result = {"scan": scan, "show": lambda a: report(context(a), everything=a.all, upto=through(context(a), a.through)),
              "propose": propose, "step": step}[args.command](args)
    zone = context(args)["zone"]
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    elif args.command in ("scan", "show"):
        print("\n".join(text(result, zone, result.get("settled_now") or ())))
    else:
        print("\n".join(text({"now": context(args)["at"], "gaps": [], "conflicts": [result],
                              "counts": {s: int(result["state"] == s) for s in ("open", "applied", "missed")}}, zone)))
    if args.command not in ("scan", "show"):
        return 0
    return 2 if result["gaps"] or any(c["stale"] for c in result["conflicts"]) else 1 if any(
        c["state"] != "settled" for c in result["conflicts"]) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
            sys.exit(2)
        raise
    except Exception as exc:  # noqa: BLE001  what it cannot make sense of was not shown enough: never 0 or 1
        print(f"conflicts: this could not be judged ({exc!r})", file=sys.stderr)
        sys.exit(2)
