#!/usr/bin/env python3
"""The Day Sweep's own parts: what to read and from when, what changed on the calendar, and which recordings lack a transcript.

The principal asked on 2026-11-20, through an operations seat, for a ritual run during the day whenever he asks, more
than once the same day, built on the mid-day sync: what other people rely on first; every declared source from its last
verified read, his sent mail included; the calendar and reminders of today and tomorrow; the dry-run-first inbox
cleanup; the plan changed only where something changed; and no repository fetched, pulled or pushed. He added a private
brief for each newly accepted or self-scheduled meeting, and a transcription started only where the recordings provider
truly lacks one. It reads what it is given and writes nothing; references/day-sweep.md gives the order.

    day_sweep.py plan --workspace W [--root FOLDER] [--concurrent-seats] [--json]
    day_sweep.py actions --day YYYY-MM-DD --plan PLAN.md [--carry-from PRIOR.md] [--read-heading TEXT ...] [--source-count N]
        [--source-actions FILE] [--source-file FILE IDS ...] [--review-list FILE HEADING IDS] [--ask ID ...] [--expect ID STATE ...]
        [--expect-deadline ID WHEN ...] [--review-from FILE] [--json]
    day_sweep.py calendar --events READ.json [--since EARLIER.json ...] --packs FOLDER [--config PREFERENCES]
        [--now YYYY-MM-DDTHH:MM] [--json]
    day_sweep.py recordings --listing LISTING.json --workspace W [--since EARLIER.json] [--holds FILE] [--custody FILE] [--json]

plan: each source the workspace declares (`.agents/`, its ritual settings) or the watermark store holds, as READ from its
last verified read, HELD (deferred within the day: its window stays open from its last read) or NEW (declared, never
read); the two days, the inbox cleanup in scope, the recordings provider and travel; the repositories it leaves alone.
calendar: today and tomorrow against the reads before (a day none covers is first seen): NEW, CHANGED, GONE, UNCLEAR,
CONFLICT, BRIEF (write or refresh, never a second pack), reminders DUE and DONE, a GAP for a calendar not read; exit 1
when something waits, 2 for a gap or an input it cannot read. recordings: the provider's listing (`complete`, and each
recording's `id`, `start` and `transcript`) as READY, KEEP (a job running), START (no transcript and no job), HELD,
OTHER (another workspace's) or GAP; exit 1 while one is to start, running or a gap, 2 when the listing is not complete.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
sys.path.insert(0, str(Path(__file__).resolve().parent))
import decay_sweep  # noqa: E402  (it finds the synthesis runtime, or says that it cannot)
import mailboxes  # noqa: E402
import meeting_briefs as briefs  # noqa: E402
import messenger_messages  # noqa: E402
import repo_state  # noqa: E402
import sync_watermark as watermarks  # noqa: E402

rituals = decay_sweep.rituals
DECLARED = (("slack-sync.yaml", "slack"), ("gchat-sync.yaml", "gchat"), ("meeting-transcripts.yaml", "meetings"))
DISCOVERY = {
    "slack": "List this account's in-scope conversations, including direct and group messages. Read recent replies under older threads.",
    "gchat": "Enumerate this account's direct and group conversations and configured spaces. Report incomplete pages.",
}
SAID = {"accepted": "accepted", "declined": "declined", "tentative": "answered maybe", "needsaction": "invited, not answered",
        "both": "answered both ways", None: "not among its attendees"}
ACTIONS = {"ready": "ready", "done": "ready", "processing": "keep", "running": "keep", "queued": "keep", "pending": "keep",
           "none": "start", "missing": "start", "failed": "start"}


def stop(message: str):
    raise SystemExit(f"day_sweep: {message}")


def load(path) -> dict:
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        stop(f"{path} cannot be read ({exc})")
    return found if isinstance(found, dict) else stop(f"{path} is not one JSON object")


def plan(workspace: str, root: Path, now: datetime, seats: bool) -> dict:
    """Each source a sweep reads, from its last verified read, and what a sweep leaves alone."""
    agents, store = root / ".agents", watermarks.load(workspace)
    if not agents.is_dir():
        stop(f"{agents} is not a folder: a sweep finds what to read in the workspace's own declarations")
    try:
        conf = rituals.settings(rituals.config(), workspace)
        due = [a["address"] for a in mailboxes.due_accounts(mailboxes.load_manifest(agents / "mailboxes.yaml"), workspace, now)
               ] if (agents / "mailboxes.yaml").is_file() else None
    except ValueError as exc:
        stop(f"{exc}; nothing is read on a guess")
    recorder = conf.get("recordings")
    if recorder is not None and not (isinstance(recorder, dict) and str(recorder.get("provider") or "").strip()):
        stop('recordings in the ritual settings is {"provider": "<the recordings provider>"}')
    rows = {}

    def add(surface: str, target=None) -> None:
        key = watermarks._key(surface, target)
        through, _ = watermarks.read_start(store, surface, target)
        deferral = store["deferrals"].get(key) or {}
        at = watermarks._stored(deferral.get("deferred_at"))
        held = at is not None and now - at <= watermarks.DEFERRAL_MAX_AGE
        rows.setdefault(key, {"key": key, "surface": surface, "target": target, "from": through and watermarks.stamp(through),
                              "state": "held" if held else "read" if through else "never read",
                              "deferral": deferral.get("reason") if held else None, "sent_mail": surface == "email"})
    configured = {"email": due} if due is not None else {}
    for surface, reader in (("messenger", messenger_messages),):
        declaration = agents / f"{surface}-sync.yaml"
        if declaration.is_file():
            owner, inboxes = reader.declared_inboxes(declaration)
            if owner != workspace:
                stop(f"{declaration} names workspace {owner}, expected {workspace}")
            configured[surface] = inboxes
    for surface, targets in configured.items():
        for target in targets:
            add(surface, target)
    for surface, entry in sorted(store["surfaces"].items()):
        if surface in configured or surface in watermarks.RETIRED:  # the workspace decides which inboxes are due
            continue
        for target in sorted(entry.get("targets") or {}):
            add(surface, target)
        if not entry.get("targets") and entry.get("through"):
            add(surface)
    declared = {s for name, s in DECLARED if (agents / name).is_file()}
    for surface in sorted(declared | ({"recordings"} if recorder else set())):
        if not (store["surfaces"].get(surface) or {}).get("targets"):
            add(surface)
    try:
        repos = sum(not r["excluded"] for r in repo_state.declared(root)) if (agents / "repos.yaml").is_file() else 0
    except ValueError:
        repos = "unreadable"
    today = now.date()
    swept = [r for r in rituals.read()[0] if r.get("workspace") == workspace and r["direction"] == "day-sweep"
             and r["date"] == today.isoformat()]
    travel = conf.get("travel_check")
    return {"workspace": workspace, "now": watermarks.stamp(now), "sweep": len(swept) + 1,
            "discover": sorted(declared.intersection(DISCOVERY)),
            "last": max((str(r.get("ts")) for r in swept), default=None), "sources": sorted(rows.values(), key=lambda r: r["key"]),
            "days": [today.isoformat(), (today + timedelta(days=1)).isoformat()],
            "cleanup": (Path.home() / ".synthesis" / "inbox-cleanup" / "scopes.yaml").is_file(),
            "recordings": recorder and recorder["provider"].strip(), "concurrent_seats": seats,
            "travel": (int(travel.get("days", 7)) if isinstance(travel, dict) else 7) if travel else None,
            "retired": sorted(s for s in watermarks.RETIRED if (agents / f"{s}-sync.yaml").is_file()),
            "skipped": {"repositories": repos}}


def plan_text(found: dict) -> list:
    when = datetime.fromisoformat(found["now"])
    lines = [f"day sweep {found['sweep']} today for {found['workspace']} at {when:%a %Y-%m-%d %H:%M}"
             + (f" (the last at {found['last'][11:16]})" if found["last"] else "")]
    lines.extend(f"DISCOVER  {surface:<34} {DISCOVERY[surface]}" for surface in found["discover"])
    lines.extend(f"RETIRED   {surface:<34} .agents/{surface}-sync.yaml is still declared; no ritual reads {surface} any more"
                 for surface in found["retired"])
    for row in found["sources"]:
        since = f"from {watermarks.human(datetime.fromisoformat(row['from']))}" if row["from"] else ""
        lines.append(f"{dict(read='READ', held='HELD').get(row['state'], 'NEW'):<9}{row['key']:<34}" + (
            f"{since}; inbound and sent mail" if row["sent_mail"] and row["state"] == "read" else
            f"{since}; deferred: {row['deferral']}; its window stays open from its last read" if row["state"] == "held" else
            since if row["from"] else "declared, never read: read to the workspace's backfill bound and say it"))
    lines += [f"CALENDAR today and tomorrow, {' and '.join(found['days'])}: read live, then day_sweep.py calendar against the "
              "last read", "CLEANUP  " + ("the inbox cleanup over the accounts resolve_scope.py names, dry run first"
                                          if found["cleanup"] else "no inbox-cleanup scopes on this Mac: no inbox is cleaned")]
    lines += [f"RECORDINGS {found['recordings']}: day_sweep.py recordings over its listing"] if found["recordings"] else []
    lines += [f"TRAVEL   travel_check.py over today and the next {found['travel'] - 1} days"] if found["travel"] else []
    lines += ["SEATS    other seats are live: claim each file this sweep writes, advance only what it read, and repair "
              "nothing a live seat holds"] if found["concurrent_seats"] else []
    repos = found["skipped"]["repositories"]
    lines.append(f"SKIP     repositories: {repos if repos != 'unreadable' else 'a manifest that cannot be read, so some'} declared "
                 "for sync; a day sweep fetches, pulls and pushes none")
    states = [row["state"] for row in found["sources"]]
    return lines + [f"sources: {len(states)} ({states.count('read')} to read, {states.count('held')} held, "
                    f"{states.count('never read')} never read)"]


def review_ids(path: Path, section: str, ids: str) -> list[str]:
    """Give every item in one named source list its own ID(s), before looking at the plan."""
    errors, found, level, indents = [], 0, 0, []
    for _, line in decay_sweep.operative_lines(path.read_text(encoding="utf-8"), errors):
        heading = decay_sweep.HEADING.match(line)
        if heading:
            depth = len(line.lstrip()) - len(line.lstrip().lstrip("#"))
            if depth > level > 0:
                raise ValueError("select a flat source list without subsections")
            level = depth if heading[1].strip() == section else 0
            found += int(bool(level))
        elif level:
            listed = decay_sweep.LIST.match(decay_sweep.BOLD_NUMBERED.sub(r"\1\3\2\4\2", line))
            if listed:
                indents.append(len(listed[1]))
            elif line.lstrip().startswith("|"):
                raise ValueError("use a flat list for the source comparison")
    groups = ids.split(",")
    if errors or found != 1 or len(set(indents)) != 1:
        raise ValueError("name one unambiguous section containing a flat list")
    if len(indents) != len(groups):
        raise ValueError(f"{len(indents)} source entries, {len(groups)} ID groups. Give one per entry in order.")
    return [key for group in groups for key in group.split("+")]


def deadline(value: str) -> str:
    """Compare the day and local clock as given. Never guess a week, zone or offset."""
    if value == "none":
        return value
    match = re.fullmatch(r"(?:(?P<weekday>[A-Za-z]+) )?(?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})"
                         r"(?: (?:[01][0-9]|2[0-3]):[0-5][0-9](?: [A-Za-z0-9_+:/.-]+)?)?", value)
    if not match:
        raise ValueError("expected a deadline date, optionally with weekday and time, or none")
    day = decay_sweep.iso_day(match["date"])
    weekday = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[day.weekday()]
    if match["weekday"] and match["weekday"].lower() != weekday.lower():
        raise ValueError(f"the stated weekday disagrees with {day} ({weekday})")
    return value[match.start("date"):]


def source_references(fields, line, label):
    """Compare destinations locally. A link to the inbox cannot recover a particular conversation."""
    links = set(re.findall(r"(?:^|[\s(<])(https://[^\s<>)]+)", label or line))
    navigation = {url for url in links if re.fullmatch(
        r"https://(?:(?:www\.)?linkedin\.com/messaging(?:/thread/new)?"
        r"|(?:www\.)?(?:facebook\.com/messages|messenger\.com)(?:/(?:e2ee/)?t)?"
        r"|(?:[a-z0-9-]+\.)+slack\.com/archives/[A-Z0-9]+"
        r"|mail\.google\.com/mail/(?:u/[^/]+/)?#(?:inbox|all|sent|starred|drafts|trash|spam)"
        r"|outlook\.(?:office|office365|live)\.com/mail(?:/inbox)?)/?(?:\?.*)?", url, re.I)}
    if navigation:
        fields["navigation"] = True
    refs = fields.setdefault("sources", set())
    if label:
        refs.update(links - navigation if links else {label})
        return
    refs.update(url for url in links if re.match(
        r"https://(?:(?:www\.)?linkedin\.com/messaging/thread/(?!new(?:[/?#]|$))[^/?#]+"
        r"|(?:www\.)?(?:facebook\.com/messages|messenger\.com)/(?:e2ee/)?t/[^/?#]+"
        r"|(?:[a-z0-9-]+\.)+slack\.com/archives/[A-Z0-9]+/p[0-9]{16}\b"
        r"|mail\.google\.com/mail/(?:u/[^/]+/)?#(?:inbox|all|sent|starred|drafts|trash|spam)/[^/?#]+"
        r"|outlook\.(?:office|office365|live)\.com/mail/(?:[^/?#]+/)*id/[^/?#]+)", url, re.I))


def action_entries(path, *, prior=False, further=None):
    """Use the commitment reader's boundaries for both dates. Keep private field values off the command line."""
    blocks, entries = [], []
    open_lines = {r["line"] for r in decay_sweep.commitments(path, action_blocks=blocks, further=further)}
    # The plan parser hides inline code examples. A source value may itself be a backticked message reference.
    raw = dict(enumerate(path.read_text(encoding="utf-8").splitlines(), 1))
    for block, held in blocks:
        number, fields = block[0][0], {}
        title = decay_sweep.BOLD_NUMBERED.sub(r"\1\3\2\4\2", raw[number])
        wording = [re.sub(r"^\s*(?:#{1,6}|[-*+]|\d+[.)])\s+", "", title)]  # a heading read as an entry gives its words
        for at, line in block:
            when = re.fullmatch(r"\s*(?:[-*+]\s+)?(?:\*\*Deadline:\*\*|\*\*Deadline\*\*:|Deadline:)\s*(.*)", line, re.I)
            if when:
                fields.setdefault("deadline", []).append(when[1].strip())
            detail = re.fullmatch(r"\s*(?:[-*+]\s+)?(?:\*\*|__)?(owner|who owes|recipient|who expects|source|evidence)"
                                  r"(?:\*\*|__)?:(?:\*\*|__)?(.*)", raw.get(at, ""), re.I)
            source, name = "", ""
            if detail:
                name = detail[1].lower()
                if name in REFERENCES:
                    value = detail[2].strip()
                    fields.setdefault("review_" + name, []).append(value)
                    if name == "source":
                        source = value
                else:
                    name = {"who owes": "owner", "who expects": "recipient"}.get(name, name)
                    fields.setdefault(name, []).append(detail[2].strip())
            if source or ("https://" in line and name != "evidence"):
                source_references(fields, line, source)
            field = decay_sweep.FIELD.search(line)
            if field:
                fields.setdefault(field[1].lower(), []).append(field[2].strip())
            # Keep inline literals and continuations, even after a metadata line.
            if at != number and not (detail or when or decay_sweep.FIELD.match(
                    re.sub(r"^\s*(?:[-*+]\s+)?", "", raw[at]))):
                wording.append(raw[at])
        fields["action"] = " ".join(" ".join(wording).split())
        if "review_source" not in fields:
            request = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\*\*[^*]+\*\*\s+)?(?:Answer|Reply to) "
                               r"((?:WhatsApp|iMessage) [0-9]+)(?=[.,;]?(?:\s|$))", raw[number])
            if request:
                fields["review_source"] = [request[1]]
                source_references(fields, "", request[1])
        active = held and number in open_lines
        if active:
            open_lines.remove(number)
        entries.append((number, active, fields))
    if prior and open_lines:
        raise ValueError(f"check prior plan line {min(open_lines)}: an open entry needs its own Decay ID in a list")
    return entries


def carried_requests(path, further=None):
    entries = action_entries(path, prior=True, further=further)
    counts = Counter(key for _, _, fields in entries for key in fields.get("decay id", []))
    carried = {}
    for number, active, fields in entries:
        if active:
            ids = fields.get("decay id", [])
            if len(ids) != 1 or not decay_sweep.ID.fullmatch(ids[0]) or counts[ids[0]] != 1:
                raise ValueError(f"check prior plan line {number}: each open entry needs one distinct Decay ID")
            carried[ids[0]] = fields
    return carried


ROLES = ("owner", "recipient")
REFERENCES = ("source", "evidence")
LINK = re.compile(r"(\]\(\s*)(?:<([^<>]*)>|([^\s<>()]+))(?=(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\))")


def by_file(sentence: str, folder) -> str:
    """A sentence with each relative link written as the file it leads to from `folder`: two rows read in different
    folders can name one file in two ways (an operations seat, 2026-12-20: seven of ten differences were such links).
    A link's text and title stay as written, and so does a destination that depends on no folder: one with a scheme,
    an anchor, or a path from the root. Each file found is marked with a line break, which no compared sentence can
    hold, so a path written out in full is never taken for one."""
    def target(match):
        path, rest = re.fullmatch(r"([^?#]*)(.*)", match[2] if match[2] is not None else match[3]).groups()
        if not path or path.startswith("/") or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", path):
            return match[0]
        return match[1] + "\n" + os.path.realpath(os.path.join(folder, unquote(path))) + rest
    return LINK.sub(target, sentence)


def reference_set(values):
    """A labeled line identifies one message by destination or by a local record ID."""
    refs = set()
    for value in values:
        fields = {}
        if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value.splitlines()) != 1:
            return None
        source_references(fields, "", value)
        if fields.get("navigation") or len(fields["sources"]) != 1 or refs.intersection(fields["sources"]):
            return None
        refs.update(fields["sources"])
    return refs


def private_mapping(path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError
        return obj

    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise ValueError("review needs valid JSON with unique keys") from None


def read_review(path, expected):
    """Compare each request with the review made from the original conversations."""
    review = private_mapping(path)
    if not isinstance(review, dict) or not review or review.keys() - set(expected):
        raise ValueError("review needs one or more IDs in the comparison")
    for row in review.values():
        if not isinstance(row, dict) or not row or row.keys() - set(ROLES + REFERENCES + ("reviewed_wording",)):
            raise ValueError("review needs roles or message references for each selected ID")
        if any(k in row for k in ROLES) and not all(
                isinstance(v, str) and v.strip() and v == v.strip() and len(v.splitlines()) == 1
                for v in (row.get(k) for k in ROLES)):
            raise ValueError("review needs both owner and recipient, using unknown for an unclear value")
        if "evidence" in row and "source" not in row:
            raise ValueError("review the original source with its answer")
        for key in REFERENCES:
            if key in row:
                value = row[key]
                row[key] = reference_set(value if isinstance(value, list) else [value])
                if not row[key]:
                    raise ValueError("review each message using a distinct destination or local record ID")
    return review


def reviewed_pairs(review, wording, wanted, due):
    """An independently checked paraphrase applies to these two exact sentences and this evidence alone."""
    pairs = {}
    for key, row in review.items():
        if "reviewed_wording" not in row:
            continue
        pair = row["reviewed_wording"]
        if (key not in wording or not {"source", *ROLES} <= row.keys() or not isinstance(pair, dict)
                or pair.keys() != {"request", "entry", "state", "deadline"}
                or any(not isinstance(v, str) or not v.strip() for v in pair.values())):
            raise ValueError("reviewed wording needs the independent action, roles, source, both sentences, state and deadline")
        state, when = pair["state"], deadline(pair["deadline"])
        if (state not in ("open", "resolved") or (state == "resolved") != ("evidence" in row)
                or row["source"].intersection(row.get("evidence", ()))
                or wanted.setdefault(key, state) != state or due.setdefault(key, when) != when):
            raise ValueError("check the reviewed wording against the request, answer, state and deadline")
        request, entry = (" ".join(pair[name].split()) for name in ("request", "entry"))
        if request == entry:
            raise ValueError("use reviewed wording only for two different sentences")
        pairs[key] = request, entry
    return pairs


def carry_gaps(previous, fields, new_deadline, resolved, reviewed_roles):
    gaps = ["source"] if previous.get("sources", set()) - fields.get("sources", set()) else []
    if resolved:
        return gaps
    if not reviewed_roles:
        for role in ROLES:
            old = previous.get(role)
            if old and (len(old) != 1 or not old[0] or old != fields.get(role)):
                gaps.append(role)
    if "deadline" in previous and not new_deadline:
        try:
            old, = previous["deadline"]
            new, = fields.get("deadline", [])
            if deadline(old) != deadline(new):
                gaps.append("deadline")
        except ValueError:
            gaps.append("deadline")
    return sorted(gaps)


def actions(args) -> dict:
    """The source supplies the denominator. A thread can contain several requests and several answers."""
    day = decay_sweep.iso_day(args.day)
    if not decay_sweep.named_plan(args.plan, args.day):
        raise ValueError("use the dated plan or worker plan for the selected day")
    files = [args.plan, *(Path(path) for path, _, _ in args.review_list), *(Path(path) for path, _ in args.source_file)]
    if args.review_from and len(args.review_from) != 1:
        raise ValueError("use --review-from once for all selected requests")
    review_file = args.review_from[0] if args.review_from else None
    if args.source_actions and len(args.source_actions) != 1:
        raise ValueError("use one independent request inventory")
    inventory = args.source_actions[0] if args.source_actions else None
    if args.carry_from:
        prior = args.carry_from[0]
        if (len(args.carry_from) != 1 or not decay_sweep.PLAN.fullmatch(prior.name)
                or decay_sweep.iso_day(prior.stem) >= day or prior.parent.resolve() != args.plan.parent.resolve()):
            raise ValueError("use --carry-from once with an earlier dated plan in this plan's folder")
        files.append(prior)
    versions = {}
    for path in files + (args.review_from or []) + (args.source_actions or []):
        if path in (review_file, inventory):
            if not path.is_file() or path.suffix != ".json" or path.is_symlink():
                raise ValueError("name a regular JSON file directly for the review")
        elif not path.is_file() or path.suffix != ".md" or path.is_symlink():
            raise ValueError("name a regular Markdown file directly")
        stat = path.stat()
        versions[path] = stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
    if any(args.plan.samefile(path) for path in files[1:]):
        raise ValueError("use the original source list, not a copy of the plan being checked")
    listed = [(Path(path), review_ids(Path(path), title, ids)) for path, title, ids in args.review_list]
    expected = [key for _, keys in listed for key in keys] + args.ask
    if (not expected and not args.carry_from) or len(set(expected)) != len(expected) or not all(map(decay_sweep.ID.fullmatch, expected)):
        raise ValueError("give each request a distinct Decay ID, including a later question in the same conversation")
    if args.source_count and (len(args.source_count) != 1 or args.source_count[0] < 1):
        raise ValueError("supply one positive --source-count across all conversations and lists")
    count = args.source_count[0] if args.source_count else None
    if count is not None and count != len(expected):
        raise ValueError(f"source count {count}, IDs supplied {len(expected)}. Check grouped requests and later replies.")

    wording = {}
    if inventory:
        if count is None or any(inventory.samefile(p) for p in files + (args.review_from or [])):
            raise ValueError("keep a separate request inventory and supply the independent --source-count")
        wording = private_mapping(inventory)
        if not isinstance(wording, dict) or not wording or wording.keys() != set(expected):
            raise ValueError("request inventory must match every fresh ID. Recheck later questions and grouped requests.")
        if any(not isinstance(value, str) or not value.strip() for value in wording.values()):
            raise ValueError("each request in the inventory needs the action read from the source")
    # The folder each request's row was read in: that of the list that gives its ID, or of the file named for an asked one.
    folders = {key: path.parent for path, keys in listed for key in keys}
    for path, ids in args.source_file:
        keys = ids.split(",")
        if not inventory or set(keys) - set(args.ask) or folders.keys() & set(keys) or len(set(keys)) != len(keys):
            raise ValueError("use --source-file with --source-actions, once for each ID given with --ask")
        folders.update((key, Path(path).parent) for key in keys)
    asked = {}  # each heading the caller names, by its words, as first given
    for given in args.read_heading:
        asked.setdefault(decay_sweep.heading_name(given), given)
    if "" in asked:
        raise ValueError("name a heading to read by its words")
    found, earlier = ({key: [] for key in asked} for _ in range(2))

    reviewed, carried = set(expected), {}
    if args.carry_from:
        if any(prior.samefile(path) for path in files[1:-1]):
            raise ValueError("a prior plan cannot also supply a source list")
        carried = carried_requests(prior, earlier)
        expected = list(dict.fromkeys([*expected, *carried]))
        if not expected:
            raise ValueError("no source IDs or prior open entries identified, check the selected plan and headings")
    if review_file and any(review_file.samefile(path) for path in files):
        raise ValueError("keep the review separate from the plan and lists")
    review = read_review(review_file, expected) if review_file else {}
    roles = {k: v for k, v in review.items() if "owner" in v}
    references = {k: v for k, v in review.items() if "source" in v}
    saved_entries = {}
    wanted = dict(args.expect)
    if (len(wanted) != len(args.expect) or wanted.keys() - set(expected)
            or any(value not in ("open", "resolved") for value in wanted.values())):
        raise ValueError("use --expect once per reviewed ID with its open or resolved state")
    for key, row in references.items():
        if "evidence" in row and wanted.setdefault(key, "resolved") != "resolved":
            raise ValueError("resolution evidence conflicts with an expected open state")
    due = {}
    for key, value in args.expect_deadline:
        if key in due or key not in expected:
            raise ValueError("use --expect-deadline once per reviewed ID")
        try:
            due[key] = deadline(value)
        except ValueError as exc:
            raise ValueError(f"check the original deadline for {key}: {exc}") from exc
    pairs = reviewed_pairs(review, wording, wanted, due)
    matches, saved, gaps, navigation = {key: [] for key in expected}, {}, [], []
    entries = unlabelled = 0
    read = set()
    for number, active, fields in action_entries(args.plan, further=found):
        read.add(number)
        keys = fields.get("decay id", [])
        entries, unlabelled = entries + 1, unlabelled + (not keys)
        for key in keys:
            if key not in matches:
                continue
            status = "unclear"
            if len(keys) == 1 and active and not fields.get("resolved"):
                status = "open"
            elif len(keys) == 1 and len(fields.get("resolved", [])) == 1 and any(fields.get("evidence", [])):
                stamp = fields["resolved"][0].removeprefix("✅").strip().split()
                if stamp and datetime.fromisoformat(stamp[0].replace("Z", "+00:00")).date() <= day:
                    status = "resolved"
            if (key in review or key in wording) and len(keys) == 1:
                saved_entries[key] = fields
            if key in carried and status != "unclear":
                missing = carry_gaps(carried[key], fields, key in due, status == "resolved", key in roles)
                if missing:
                    gaps.append({"id": key, "fields": missing})
            if fields.get("navigation") and not fields.get("sources") and not carried.get(key, {}).get("sources"):
                navigation.append(key)
            matches[key].append(status)
            if key in due and len(keys) == 1 and len(fields.get("deadline", [])) == 1:
                try:
                    saved[key] = deadline(fields["deadline"][0])
                except ValueError:
                    pass  # never echo unparsed plan text as a deadline
    unread = passed_over(args.plan, {key for key, states in matches.items() if not states}, read)
    for path, before in versions.items():
        stat = path.stat()
        if before != (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns):
            raise ValueError("a review or plan changed during the comparison")
    result = {"open": [], "resolved": [], "missing": [], "unclear": []}
    if args.carry_from:
        result.update(carried=list(carried), carry_gaps=gaps)
    if roles:
        result.update(roles_checked=list(roles), role_gaps=[], clarify=[])
        for key, pair in roles.items():
            entry = saved_entries.get(key, {}) if len(matches[key]) == 1 else {}
            for label, names in (("role_gaps", [r for r in ROLES if entry.get(r) != [pair[r]]]),
                                 ("clarify", [r for r in ROLES if pair[r] == "unknown"])):
                if names:
                    result[label].append({"id": key, "fields": names})
    if references:
        result.update(references_checked=list(references), reference_gaps=[])
        for key, row in references.items():
            entry = saved_entries.get(key, {}) if len(matches[key]) == 1 else {}
            missing = [k for k in REFERENCES if k in row and reference_set(entry.get("review_" + k, [])) != row[k]]
            if (matches[key] == ["resolved"] or key in pairs and entry.get("review_evidence")) and "evidence" not in row:
                missing.append("evidence")
            if missing:
                result["reference_gaps"].append({"id": key, "fields": missing})
    if navigation:
        result.update(source_review=list(dict.fromkeys(navigation)), unverified_sources=sorted(reviewed.intersection(navigation)))
    for key, states in matches.items():
        status = states[0] if len(states) == 1 else "unclear" if states else "missing"
        if status in ("open", "resolved") and key in wanted and status != wanted[key]:
            result.setdefault("mismatches", []).append({"id": key, "expected": wanted[key], "found": status})
        if not any(row["id"] == key for row in unread):
            result[status].append(key)
    if unread:  # in the plan, where the reader does not read: neither open nor missing
        result["unread"] = unread
    if result["missing"]:  # an entry with no ID may hold the request: a missing ID is then not a missed request
        result.update(plan_entries=entries, entries_without_id=unlabelled)
    if asked:  # where each heading the caller named stands, in this plan and in an earlier plan compared with it
        result["headings_read"] = [dict({"heading": asked[key], "lines": found[key]},
                                        **({"prior_lines": earlier[key]} if args.carry_from else {})) for key in asked]
    if due:
        result["deadlines"] = [{"id": key, "expected": value, "found": saved.get(key) if len(matches[key]) == 1 else None}
                               for key, value in due.items()]
    if wording:
        compared = {key: (" ".join(value.split()), saved_entries.get(key, {}).get("action") if len(matches[key]) == 1 else None)
                    for key, value in wording.items()}
        linked = [key for key, (request, entry) in compared.items() if request != entry and entry and key in folders
                  and by_file(request, folders[key]) == by_file(entry, args.plan.parent)]
        differences = [key for key, (request, entry) in compared.items() if request != entry and key not in linked]
        result.update(actions_checked=list(wording), action_gaps=differences)
        if linked:  # each differs from its request only in how a link to one file is written
            result["actions_matched_by_link"] = linked
        if pairs:
            blocked = {r["id"] for group in ("role_gaps", "reference_gaps", "carry_gaps", "mismatches")
                       for r in result.get(group, [])}
            blocked.update(result.get("unverified_sources", []))
            checked = [key for key, pair in pairs.items() if key not in blocked and compared[key] == pair
                       and matches[key] == [wanted[key]] and saved.get(key) == due[key]]
            result.update(action_differences=differences, wording_reviewed=checked,
                          action_gaps=[k for k in wording if (k in differences or k in pairs) and k not in checked])
    if unlabelled and not failing(result):  # a comparison that passes still says how many entries no ID can find
        result.update(plan_entries=entries, entries_without_id=unlabelled)
    return dict(result, expected=len(expected), source_count=count)


def failing(result) -> bool:
    """What the exit status says: a request is missing, unclear or unread, or something differs from what was expected."""
    return bool(any(result.get(name) for name in ("missing", "unclear", "unread", "mismatches", "carry_gaps", "action_gaps",
                                                  "unverified_sources", "role_gaps", "reference_gaps"))
                or any(row["found"] != row["expected"] for row in result.get("deadlines", [])))


def passed_over(path, wanted, read):
    """Where a wanted ID stands in an entry the reader passed over: under a heading it does not read, or above every
    heading. Such a request is in the plan, so it is not a missing one (an owner's day-open plan, 2026-12-20)."""
    found, heading = [], None
    for block in decay_sweep.item_blocks(path.read_text(encoding="utf-8"), []):
        number = block[0][0]
        if decay_sweep.HEADING.match(block[0][1]):
            heading = number
        for _, line in () if number in read else block:
            field = decay_sweep.FIELD.search(line)
            if field and field[1].lower() == "decay id" and field[2].strip() in wanted:
                found.append({"id": field[2].strip(), "line": number, "heading": heading})
    return found


UNREAD = ("An unread entry is in the plan where the check does not read. It reads entries under a heading for tasks, "
          "things waited on or things carried. Rename that heading or move the entry, then compare again.")


def unlabelled_note(result) -> str:
    """Whether a missing ID can be a request the plan holds without its ID (plans older than the IDs, 2026-12-19)."""
    entries, bare = result["plan_entries"], result["entries_without_id"]
    count = f"{bare} of {entries} plan {'entry carries' if entries == 1 else 'entries carry'} no Decay ID."
    if not result["missing"]:  # the comparison passed: the count, so that a caller sees it without a failure
        return count + " Every ID compared has its own entry. An entry with no ID is outside this comparison."
    if not entries:
        return "This plan has no action entry the check can read. Compare it with the request list by reading."
    if not bare:
        return "Every plan entry carries a Decay ID. Each missing ID is a request this plan does not hold."
    return (count + " A missing ID may be one of them, so it does not show a missed request. "
            "Give each entry its request's ID, then compare again.")


def heading_lines(row) -> list:
    """Where a heading the caller named was read: its lines in the plan, and in an earlier plan compared with it."""
    said = []
    for label, lines in (("plan", row["lines"]), ("prior plan", row.get("prior_lines"))):
        if lines:
            said.append(f"also read: {row['heading']} ({label} line{'s' if len(lines) > 1 else ''} {', '.join(map(str, lines))})")
        elif lines is not None:
            said.append(f"no such heading: {row['heading']} ({label})")
    return said


def calendar(args) -> dict:
    """Today and tomorrow against the reads before: what is new, changed or gone, what to brief, what overlaps."""
    mine = Path.home() / ".synthesis" / "chief-of-staff" / "preferences.json"
    prefs = load(args.config or mine) if args.config or mine.exists() else {}
    hold, markers, addresses, zone, now = briefs.principal(prefs, args.now)
    days, read = [now.date(), now.date() + timedelta(days=1)], load(args.events)
    calendars, _ = briefs.checked(read, days, addresses, "today and tomorrow")
    earlier = [load(path) for path in args.since]
    found = {"date": days[0].isoformat(), "now": now.isoformat(), "days": [d.isoformat() for d in days],
             "calendars": {"read": [str(c["id"]) for c in calendars if c.get("read") is True],
                           "not_read": [{"id": str(c["id"]), "why": str(c.get("error") or c.get("why") or "").strip()}
                                        for c in calendars if c.get("read") is not True]},
             "against": len(earlier), "first_seen": [], "new": [], "changed": [], "gone": [], "unclear": [], "conflicts": [],
             "briefs": [], "reminders": reminders(read, earlier, days)}
    for day in days:
        covered = [e for e in earlier if _covers(e, day)]
        before = [rec for e in covered for rec in briefs.read_events(e, zone, day, addresses)]
        found["first_seen"] += [] if covered else [day.isoformat()]
        attended, to_brief, records = [], [], briefs.read_events(read, zone, day, addresses)
        for rec in records:
            group, why = briefs.classify(rec, now, hold, markers)
            if group == "ended":
                continue
            prior = next((p for p in before if _same(p, rec)), None)
            shown = {"title": rec["title"], "day": day.isoformat(), "at": rec["start"] and rec["start"].strftime("%H:%M"),
                     "until": rec["end"] and rec["end"].strftime("%H:%M"), "ids": rec["ids"], "group": group}
            answer, was = briefs.combine(rec["said"], rec["organizer"]), prior and briefs.combine(prior["said"], prior["organizer"])
            what = [] if not prior else (  # what changed since the read before: its time, the principal's answer, a cancellation
                [f"moved from {prior['start'].strftime('%H:%M') if prior['start'] else 'all day'}"] * (
                    (prior["start"], prior["end"]) != (rec["start"], rec["end"])) + [
                    f"now {SAID.get(answer, answer)} (was {SAID.get(was, was)})"] * (was != answer)
                + ["cancelled"] * (rec["cancelled"] and not prior["cancelled"]))
            if covered and not prior:
                found["new"].append({**shown, "organizer": rec["organizer"]})
            elif what:
                found["changed"].append({**shown, "what": "; ".join(what)})
            if group == "unclear" and not (prior and not what):  # a new or changed answer still owed: a decision
                found["unclear"].append({**shown, "why": why})
            if group == "brief":
                attended.append(rec)
                to_brief += [shown] if not prior or what else []
        found["gone"] += [{"title": p["title"], "day": day.isoformat(), "at": p["start"] and p["start"].strftime("%H:%M")}
                          for p in before if (p["end"] or p["start"] or now) > now and not p["cancelled"]
                          and not any(_same(p, r) for r in records)]
        found["conflicts"] += [{"day": day.isoformat(), "titles": [a["title"], b["title"]], "at": [a["start"].strftime("%H:%M"),
                                                                                                   b["start"].strftime("%H:%M")]}
                               for n, a in enumerate(attended) for b in attended[n + 1:]
                               if a["start"] and b["start"] and a["start"] < b["end"] and b["start"] < a["end"]]
        briefs.assign(to_brief, briefs.packs_of(Path(args.packs), day), Path(args.packs), day)
        found["briefs"] += [b for b in to_brief if b["pack"]["action"] in ("write", "refresh")]
    return found


def _same(one: dict, other: dict) -> bool:
    """One meeting in two reads: by its id, else by its title at the same start."""
    return bool(set(one["ids"]) & set(other["ids"])) or (
        briefs.norm(one["title"]) == briefs.norm(other["title"]) and one["start"] == other["start"])


def _covers(read: dict, day) -> bool:
    try:
        return str(read["window"]["from"])[:10] <= day.isoformat() <= str(read["window"]["through"])[:10]
    except (TypeError, KeyError):
        return False


def reminders(read: dict, earlier: list, days: list):
    """The reminders due by tomorrow and still open, and those completed since the reads before; None when the read
    holds none, which is said, never read as none due."""
    items = read.get("reminders")
    if items is None:
        return None
    if not isinstance(items, list) or not all(isinstance(r, dict) and (r.get("id") or r.get("title")) for r in items):
        stop('the read\'s "reminders" is not a list of reminders, each with an id or a title')
    before = {str(r.get("id") or r.get("title")): r for e in earlier for r in e.get("reminders") or [] if isinstance(r, dict)}
    shown = lambda r: {"title": str(r.get("title") or r.get("id")), "due": str(r.get("due") or "")[:10] or None}  # noqa: E731
    return {"due": [shown(r) for r in items if not r.get("completed") and str(r.get("due") or "")[:10]
                    and str(r["due"])[:10] <= days[1].isoformat()],
            "done": [shown(r) for r in items if r.get("completed") and before.get(str(r.get("id") or r.get("title")), {}).get(
                "completed") is False]}


def calendar_text(found: dict) -> list:
    days = " and ".join(f"{datetime.fromisoformat(d):%a %Y-%m-%d}" for d in found["days"])
    lines = [f"calendar: {days} against {found['against']} earlier read(s); calendars read {len(found['calendars']['read'])} of "
             f"{len(found['calendars']['read']) + len(found['calendars']['not_read'])}"]
    lines += [f"GAP      {g['id']}: not read" + (f" ({g['why']})" if g["why"] else "") + "; its meetings are unknown, not none"
              for g in found["calendars"]["not_read"]]
    lines += [f"FIRST SEEN {d}: no earlier read covers it, so each meeting on it is taken as new" for d in found["first_seen"]]
    for word, group in (("NEW", "new"), ("CHANGED", "changed"), ("UNCLEAR", "unclear"), ("GONE", "gone")):
        lines += [f"{word:<9}{e['day']} {e.get('at') or 'all day'} {e['title']}" + (f": {e['what']}" if e.get("what") else "")
                  + (f": {e['why']}" if e.get("why") else "") for e in found[group]]
    lines += [f"CONFLICT {c['day']} {c['at'][0]} {c['titles'][0]} and {c['at'][1]} {c['titles'][1]} overlap" for c in found["conflicts"]]
    lines += [f"BRIEF    {b['day']} {b['at'] or 'all day'} {b['title']} · {b['pack']['action']} {b['pack']['path']}"
              + (f"; moved: {b['pack']['moved']}" if b["pack"]["moved"] else "") for b in found["briefs"]]
    due = found["reminders"]
    lines += ["REMINDERS not in the read: read them, since none read is not none due"] if due is None else [
        f"DUE      reminder: {r['title']} (due {r['due']})" for r in due["due"]] + [f"DONE     reminder: {r['title']}" for r in due["done"]]
    return lines + [f"summary: new {len(found['new'])}, changed {len(found['changed'])}, gone {len(found['gone'])}, unclear "
                    f"{len(found['unclear'])}, conflicts {len(found['conflicts'])}, briefs {len(found['briefs'])}"]


def recordings(args) -> dict:
    """Each recording of the listing, and each one pending at the last sweep, with what the sweep does about it."""
    listing = load(args.listing)
    items = listing.get("recordings")
    if not isinstance(items, list) or not all(isinstance(r, dict) and str(r.get("id") or "").strip() for r in items):
        stop('the listing\'s "recordings" is not a list of recordings, each with its id')
    holds, custody = ({str(k): str(v) for k, v in load(path).items()} if path else {} for path in (args.holds, args.custody))
    earlier = {str(r.get("id")): r for r in (load(args.since).get("recordings") or [] if args.since else []) if isinstance(r, dict)}
    rows = []
    for r in items:
        rid, state, owner = str(r["id"]), str(r.get("transcript") or "none").strip().lower(), custody.get(str(r["id"]))
        action = ("held" if rid in holds else "other" if owner and owner != args.workspace else ACTIONS.get(state, "gap"))
        if action == "start" and state == "failed" and earlier.get(rid, {}).get("action") in ("start", "keep"):
            action = "gap"  # it failed after a sweep started it: said, never started again in a loop
        why = {"held": f"held ({holds.get(rid)}): nothing is started", "other": f"{owner}'s: left to its seat",
               "ready": "its transcript is ready", "keep": "a job is running: keep it and read its state back",
               "start": "no transcript and no job: start the provider's transcription, then read its state back"
                        + ("; its owner is not known yet: decide it from what is said" if not owner else ""),
               "gap": f"its transcription failed after a sweep started it ({r.get('detail') or 'no reason given'}): say it"
                      if state == "failed" else f"its transcript reads {state!r}: read it again"}[action]
        rows.append({"id": rid, "start": r.get("start"), "title": r.get("title"), "owner": owner, "action": action, "why": why})
    pending = {rid for rid, r in earlier.items() if r.get("action") in ("start", "keep", "gap")} - {row["id"] for row in rows}
    rows += [{"id": rid, "start": earlier[rid].get("start"), "title": earlier[rid].get("title"), "owner": earlier[rid].get("owner"),
              "action": "gap", "why": "pending at the last sweep and not in this listing: read it by its id"} for rid in sorted(pending)]
    return {"provider": listing.get("provider"), "complete": listing.get("complete") is True, "recordings": rows}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan", help="each source from its last verified read, and what a sweep leaves alone")
    p.add_argument("--workspace", required=True)
    p.add_argument("--root", type=Path, help="the workspace's folder; defaults to it under SYNTHESIS_WORKSPACES or ~/workspaces")
    p.add_argument("--concurrent-seats", action="store_true", help="other seats are live while the sweep runs")
    c = sub.add_parser("calendar", help="today and tomorrow against the reads before")
    c.add_argument("--events", required=True, type=Path)
    c.add_argument("--since", action="append", default=[], type=Path, help="an earlier read; repeat it")
    c.add_argument("--packs", required=True, help="the workspace's folder of prep packs")
    c.add_argument("--config", type=Path)
    c.add_argument("--now", help="YYYY-MM-DDTHH:MM in the principal's zone; defaults to now")
    r = sub.add_parser("recordings", help="which recordings lack a transcript, and what to do about each")
    r.add_argument("--listing", required=True, type=Path)
    r.add_argument("--workspace", required=True)
    for flag in ("--since", "--holds", "--custody"):
        r.add_argument(flag, type=Path)
    a = sub.add_parser("actions", help="check each source request against the saved plan")
    a.add_argument("--day", required=True)
    a.add_argument("--plan", type=Path, required=True)
    a.add_argument("--carry-from", type=Path, action="append", metavar="PRIOR",
                   help="also check every open commitment in the earlier dated plan, outside the source count")
    a.add_argument("--read-heading", action="append", default=[], metavar="TEXT",
                   help="also read the entries under a heading with this text, as under a heading of tasks; repeat for each")
    a.add_argument("--source-count", type=int, action="append", metavar="N",
                   help="total requests counted in the original conversations before reading the plan")
    a.add_argument("--source-actions", type=Path, action="append", metavar="FILE",
                   help="private independent JSON mapping each fresh ID to its reviewed action wording")
    a.add_argument("--source-file", nargs=2, action="append", default=[], metavar=("FILE", "IDS"),
                   help="the Markdown file in which the requests with these comma-separated --ask IDs were read, "
                        "so that a relative link in one is compared by the file it leads to; repeat for each file")
    a.add_argument("--review-list", nargs=3, action="append", default=[], metavar=("FILE", "HEADING", "IDS"),
                   help="one comma-separated ID group per source row, joining separate asks in one row with +")
    a.add_argument("--ask", action="append", default=[], help="a separate request's Decay ID, repeat for each")
    a.add_argument("--expect", nargs=2, action="append", default=[], metavar=("ID", "STATE"),
                   help="expected open or resolved state from the latest evidence for a reviewed request")
    a.add_argument("--expect-deadline", nargs=2, action="append", default=[], metavar=("ID", "WHEN"),
                   help="source deadline as '[Weekday] YYYY-MM-DD [HH:MM [ZONE]]' or none, separate from a review date")
    a.add_argument("--review-from", type=Path, action="append", metavar="FILE",
                   help="private JSON by ID for roles, message references, answer evidence and explicitly reviewed wording")
    for each in (p, c, r, a):
        each.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "actions":
        try:
            result = actions(args)
        except (ValueError, OSError) as exc:
            stop(str(exc))
        count = result["source_count"]
        scope = f"{count} request{'s' if count != 1 else ''}" if count is not None else "source count unchecked"
        if count is None and "carried" not in result:
            scope = f"IDs only ({result['expected']} supplied, {scope})"
        deadlines = result.get("deadlines", [])
        if "carried" in result:
            scope += f", {len(result['carried'])} carried, {result['expected']} distinct IDs"
        if deadlines:
            scope += f", {len(deadlines)} deadline check{'s' if len(deadlines) != 1 else ''}"
        if "roles_checked" in result:
            scope += f", {len(result['roles_checked'])} checked for owner and recipient"
        if "references_checked" in result:
            scope += f", {len(result['references_checked'])} checked for message references"
        scope += (f", {len(result['actions_checked'])} actions compared" if "actions_checked" in result
                  else ", action wording unchecked")
        if "actions_matched_by_link" in result:
            scope += f", {len(result['actions_matched_by_link'])} matched by the file a link leads to"
        if "wording_reviewed" in result:
            scope += f", {len(result['action_differences'])} differences, {len(result['wording_reviewed'])} reviewed"
        different = [row for row in deadlines if row["found"] != row["expected"]]
        print(json.dumps(result) if args.json else "\n".join(
            [f"{scope}, {len(result['open'])} open, {len(result['resolved'])} resolved"]
            + [line for row in result.get("headings_read", []) for line in heading_lines(row)]
            + [f"{label}: {key}" for label in ("missing", "unclear") for key in result[label]]
            + ([unlabelled_note(result)] if "plan_entries" in result else [])
            + [f"unread: {r['id']} (plan line {r['line']}, "
               + (f"under the heading on line {r['heading']})" if r["heading"] else "above the first heading)")
               for r in result.get("unread", [])] + ([UNREAD] if result.get("unread") else [])
            + [f"{key}: check action" for key in result.get("action_gaps", [])]
            + [f"{r['id']}: check {', '.join(r['fields'])}"
               for r in result.get("carry_gaps", []) + result.get("role_gaps", []) + result.get("reference_gaps", [])]
            + [f"{r['id']}: clarify {', '.join(r['fields'])}" for r in result.get("clarify", [])]
            + [f"{key}: check original message, only navigation found" +
               (" (review incomplete)" if key in result["unverified_sources"] else " (carry only)")
               for key in result.get("source_review", [])]
            + ["{id}: expected {expected}, found {found}".format(**row) for row in result.get("mismatches", [])]
            + [f"{r['id']}: expected deadline {r['expected']}, found {r['found'] or 'no single verified deadline'}"
               for r in different]))
        return int(failing(result))
    if args.command == "plan":
        root = args.root or Path(os.environ.get("SYNTHESIS_WORKSPACES") or Path.home() / "workspaces") / args.workspace
        found = plan(args.workspace, root.expanduser(), datetime.now().astimezone().replace(microsecond=0), args.concurrent_seats)
        print(json.dumps(found, indent=2) if args.json else "\n".join(plan_text(found)))
        return 0
    if args.command == "calendar":
        found = calendar(args)
        print(json.dumps(found, indent=2, default=str) if args.json else "\n".join(calendar_text(found)))
        waits = any(found[k] for k in ("new", "changed", "gone", "unclear", "conflicts", "briefs")) or (found["reminders"] or {}).get("done")
        return 2 if found["calendars"]["not_read"] else 1 if waits else 0
    found = recordings(args)
    counts = {a: sum(row["action"] == a for row in found["recordings"]) for a in ("start", "keep", "ready", "held", "other", "gap")}
    print(json.dumps(found, indent=2) if args.json else "\n".join(
        [f"recordings: {found['provider'] or 'the provider'}, listing {'complete' if found['complete'] else 'NOT complete: '}"
         + ("" if found["complete"] else "recordings past it are unknown, not none") + "; "
         + ", ".join(f"{a} {n}" for a, n in counts.items())]
        + [f"{row['action'].upper():<6} {row['id']} {str(row['start'] or '')[:16]} {row['title'] or ''}: {row['why']}" for row in found["recordings"]]))
    return 2 if not found["complete"] else 1 if counts["start"] or counts["keep"] or counts["gap"] else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(exc.code, file=sys.stderr)
            sys.exit(2)
        raise
