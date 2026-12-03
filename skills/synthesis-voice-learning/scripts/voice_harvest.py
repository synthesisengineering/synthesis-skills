#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rebuild the principal's responses to agent drafts as decision points: each version of a message shown to him, and
what he did with it.

    voice_harvest.py [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--origins FILE] [--preserve FILE --personal WORKSPACE]
                     [--principal-name NAME]... [--gmail [URL]] [--write]

Reads, on this Mac and by program alone, no model: the session archive (`synthesis sessions export` keeps every
harness's transcripts there in one form), each Codex rollout for the calls its code-mode scripts made, the v5 send
records that index them (the sends ledger, the granted codes, batches), and each knowledge root's daily plans and
notes with draft blocks, its synced Slack transcripts and its drafts folder with the folder's git history. With
--gmail, the thread a released Gmail draft's own call names, and his sent mail for his messages in it, through the
workspace-mcp connector (voice_gmail.py).

A version is shown when the send guard held its call for the principal's code. What followed it in the session is
his response: the identical call let through on his code (approved-unchanged), his words then a new version
(edit-requested, or superseded with no words of his between), the same call asked again under a new code once the
first expired or his approval could not be backed (expired-reasked, reasked-unbacked), a send of that conversation by
a batch or a send window (replaced-batch, replaced-window), or nothing (dropped). A batch's entries, a plan's draft
blocks and a drafts folder's versions are shown versions too; a draft he sent himself is paired with the message he
sent (edited-himself where it differs), and one whose sent message is not on this Mac is unresolved.
Only messages to a person count, as the guard judges them (`guards.to_a_person`); calendar, documents and tickets are
counted, not kept. Third parties' words are never copied: a thread is named by its ids, and a line he quoted in a
prompt by its place. Each point goes to the deletion unit of its conversation: the knowledge root of the workspace
its account, its Slack channel or its sent message's transcript names, else of the session or file it came from;
a thread on the --preserve list goes to the --personal workspace's root; a point no single root takes is not kept.

Prints counts only, never a message's words: by source, response, unit, channel and harness, the send records and
what could not be harvested, with why. --write writes each unit's points to <its knowledge root>/voice-learning/
decision-points/<YYYY-MM>.jsonl, adding to what is there and replacing a point only by its own id, moving one routed
elsewhere now, with a receipt beside them; it writes nowhere else, and only to the knowledge roots the config names.
Exit 0 when it ran, 2 when it could not, with one line that quotes no record.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root: holds synthesis/
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from synthesis import approvals, guards, paths, project, sends, sessions  # noqa: E402
except ImportError as exc:  # a collection without the runtime: the one line that says nothing was harvested
    print(f"{__file__} needs the synthesis runtime, which cannot be imported ({exc}), so nothing was harvested. Run it "
          "from the installed synthesis-skills plugin or a checkout of it", file=sys.stderr)
    sys.exit(2)
import voice_codex  # noqa: E402
import voice_gmail  # noqa: E402

FORMAT = 1  # the shape of a decision point; a reader checks it
HOW = approvals.how("0aaaaa")
CODE = re.compile(re.escape(HOW).replace("0aaaaa", r"(\d[0-9a-f]{5})\b"))
MARK = HOW.split(" 0aaaaa")[0].encode()
REFUSED = re.compile(r"\s*(?:PreToolUse:\S+ hook error: |(?:Command|Tool call) blocked by PreToolUse hook: )")
# Where a hold begins in a call's result: the hook's refusal in Claude Code's words or Codex's, anywhere in a code-mode
# script's output, or the messages sender's own report. A hold's words say which hold it is (guards._judged_send,
# _time_without_calendar, approvals.unbacked); the code follows them.
HELD = re.compile(r"PreToolUse:\S+ hook error: |(?:Command|Tool call) blocked by PreToolUse hook: |\"status\": \"needs-approval\"")
KINDS = (("unbacked", "An approval for this call was recorded, but"), ("send-time", "names a time"),
         ("upload", "This call uploads"), ("same-day", "a meeting on today"), ("same-day", "a meeting to today"),
         ("typed", "exact call: show them the exact words"))
FORWARDED = re.compile(r"^(?:From|To|Cc|Bcc|Subject|Date|Sent|Reply-To): ", re.M)
PASTED_CHARS = 1000  # a prompt longer than this carries pasted text, kept only as a pointer
CLOCK = 120  # seconds between a ledger line and the call it records
WORDS_SECONDS, WORDS_MOST = 3600, 5  # his words on a version: his prompts after it until this conversation's next
# version or send, within the hour, at most five (several drafts shown together get one answer)
NOT_WORDS = {*sends.ADDRESS_KEYS, *guards.ACCOUNT_KEYS, "body_format", "content_type", "mime_type", "format", "in_reply_to",
             "references", "attachments", "attachment", "files", "file_path", "path", "url", "link", "thread_key", "action",
             "reply_broadcast", "unfurl_links", "unfurl_media", "parse", "send_at", "post_at", "time_zone", "timezone"}
ID_LIKE = re.compile(r"(?:_id|Id|_ts|_key|_email|_url|_path|_format|_at)$")
PLACE_KEYS = ("channel", "channel_id", "chat_id", "space_id", "space_name")
THREAD_KEYS = ("thread_ts", "thread_id")
PERSON_KEYS = ("to", "recipient", "recipients", "user_id")
DRAFT = re.compile(r"^(#{2,4})\s+(~~)?\s*Draft\s+[A-Za-z0-9]{1,3}\b\s*(?:\([^)\n]*\)\s*)?(?::|—|–|-)")  # Draft 4:, Draft B —
HEADING = re.compile(r"^(#{1,6})\s")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
SENT = re.compile(r"^\s*\*\*\s*Sent\b[^*\n]{0,24}\*\*")  # **Sent:**, **Sent at:**, **Sent message:**
SEND_TO = re.compile(r"^\s*\*\*\s*Send to\s*:?\s*\*\*", re.I)
TS = re.compile(r"\(TS[=:]?\s*(\d{10}\.\d{6})\)")
LINK = re.compile(r"https?://([\w.-]+)/archives/([A-Z][A-Z0-9]+)/p(\d{10})(\d{6})")
BY = re.compile(r"\bby\s+(.+?)\s+(?:in|at|on|to)\b")
MESSAGE = re.compile(r"^#{3,4}\s+(?P<author>.+?)\s+[—–-]\s+(?:\[[^\]]*\]\((?P<link>[^)\s]+)\)|[^\n]*?\(TS:?\s*(?P<ts>\d{10}\.\d{6})\))")
REPLY = re.compile(r"^\s*[-*]\s+(?P<author>.+?)\s+\[[^\]]*\]\((?P<link>[^)\s]+)\):\s*\"(?P<text>.*)\"\s*$")
MESSAGE_ID = re.compile(r"^\s*\*\*Message ID:\*\*\s*([A-Z][A-Z0-9]+):(\d{10}\.\d{6})")
STOP = re.compile(r"^(?:#{1,4}\s|---\s*$|\*\*Thread\b|\*\*Reactions:\*\*|\s*[-*]\s+.+?\s+\[[^\]]*\]\([^)]*\):)")
SKIPPED_FOLDERS = {"drafts", "transcripts", "voice-learning", "node_modules"}


class Refused(Exception):
    """Nothing is written: the request itself, or what it would read or write, cannot be carried out."""


class Partial(Exception):
    """A write that stopped partway, which says how far it got: each file it wrote is whole, the old or the new."""


# --- small readers ------------------------------------------------------------------------------------------------


def holds(text: str) -> list:
    """(code, kind) for each hold the send guard made in a call's result, in order: after a refusal by the hook or the
    messages sender's `needs-approval`, the code it asks for, and which hold it is by its words (send, send-time,
    upload, unbacked, same-day, typed, messages-sender). A hold quoted in a read or a file is none of the call's."""
    text, found = text or "", []
    marks = list(HELD.finditer(text))
    for i, mark in enumerate(marks):
        code = CODE.search(text, mark.end(), marks[i + 1].start() if i + 1 < len(marks) else len(text))
        if code:
            said = text[mark.end():code.start()]
            kind = "messages-sender" if mark.group(0).startswith('"') else next((k for k, w in KINDS if w in said), "send")
            found.append((code.group(1).lower(), kind))
    return found


def hold_code(text: str) -> str:
    """The code of the first hold in a call's result, which marks a version shown to the principal; "" for none."""
    found = holds(text)
    return found[0][0] if found else ""


def pasted(text: str) -> bool:
    """Whether a prompt carries text he pasted rather than wrote: long, or with a mail's headers or a forward in it."""
    return (len(text or "") > PASTED_CHARS or len(FORWARDED.findall(text or "")) >= 2
            or bool(re.search(r"-{2,}\s*(?:Forwarded|Original) [Mm]essage\s*-{2,}|Begin forwarded message:", text or "")))


def words(given) -> str:
    """The prose a call carries: each string under a field that is no address, account, id, time or format, in order."""
    found = []

    def walk(value) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key not in NOT_WORDS and not ID_LIKE.search(str(key)):
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str) and value.strip():
            found.append(value)
    walk(given if isinstance(given, dict) else {})
    return "\n\n".join(found)


def typed_words(text: str) -> tuple:
    """(his lines, the line ranges he quoted): a line that opens with `>` is someone's words he quoted, kept by its place."""
    kept, quoted = [], []
    for number, line in enumerate((text or "").split("\n"), 1):
        if line.lstrip().startswith(">"):
            if quoted and quoted[-1][1] == number - 1:
                quoted[-1][1] = number
            else:
                quoted.append([number, number])
        else:
            kept.append(line)
    return "\n".join(kept).strip("\n"), quoted


def _strings(value):
    """Each populated string of a call, as the guard's ledger summary reads them (guards._strings)."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key not in ("attachments", "attachment"):
                yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)
    elif isinstance(value, str) and value.strip():
        yield value


def _summary(tool: str, given) -> str:
    return (f"{tool}: " + " ".join(_strings(given))[:160])[:200]


def _when(value) -> float:
    """Seconds since the epoch of a record's time: ISO text with any fraction, Z or an offset, or a number."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) / (1e6 if value > 1e14 else 1e3 if value > 1e11 else 1)
    text = re.sub(r"\.(\d+)", lambda m: "." + (m[1] + "000000")[:6], str(value or "").strip().replace("Z", "+00:00"), count=1)
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return 0.0
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()


def _iso(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _same(one: str, other: str) -> bool:
    return " ".join((one or "").split()) == " ".join((other or "").split())


def _input(given):
    """A call's input as an object: Codex keeps a direct call's arguments as JSON text, and the archive a long input."""
    if isinstance(given, str) and given.lstrip().startswith("{"):
        try:
            given = json.loads(given)
        except ValueError:
            return None
    return given if isinstance(given, dict) else None


def _conversation(given: dict) -> dict:
    """The ids that name a message's conversation: its place and thread, or, with neither, its recipients."""
    place = {k: given[k] for k in (*PLACE_KEYS, *THREAD_KEYS) if isinstance(given.get(k), str) and given[k]}
    return place or {k: given[k] for k in PERSON_KEYS if given.get(k)}


def _key(tool: str, given) -> tuple:
    """What makes two versions one message's: its channel and its conversation (its place and thread, else its
    recipients), whatever its subject, so a subject he asks to change keeps the chain. None for a call whose input is
    not known, which is no conversation's."""
    return (sends.channel(tool, given), json.dumps(_conversation(given), sort_keys=True)) if isinstance(given, dict) else None


def _digest(event: dict) -> str:
    return approvals.digest("send", {"tool": event["tool"], "input": event["input"]})


def _ident(source: str, pointer: dict) -> str:
    return "dp-" + hashlib.sha256(json.dumps([source, pointer], sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _draft_tool(tool: str) -> bool:
    return bool(re.search(r"draft", str(tool).rsplit("__", 1)[-1], re.I))


def _person(name: str, author: str) -> bool:
    """Whether a sender named in a sent marker ("by Pat") is the author a transcript names ("Pat Principal")."""
    said, wrote = set(re.findall(r"\w+", name.lower())), set(re.findall(r"\w+", author.lower()))
    return bool(said) and said <= wrote


# --- the shared records -------------------------------------------------------------------------------------------


class Records:
    """What every source is read against: the config, the send records, each knowledge root and what its files say."""

    def __init__(self, since: str, until: str, names=(), personal: str = "", preserve=()):
        self.config, self.since, self.until = paths.config(), since, until
        self.names, self.preserve = [n for n in names if n], set(preserve)
        self.counts = collections.defaultdict(collections.Counter)
        self.codes, self.sub_codes = {}, set()  # code -> harness, for every hold in a main session; codes in sub-agents
        self.roots = {}  # workspace -> [knowledge root]
        for root in project.roots():
            if root.is_dir():
                self.roots.setdefault(sessions.workspace_of(str(root)), []).append(root)
        self.units = {}  # a unit is named by its root's folder: two roots of one name would be one unit
        for root in (root for found in self.roots.values() for root in found):
            if root.name in self.units and self.units[root.name].resolve() != root.resolve():
                raise Refused(f"knowledge roots {self.units[root.name]} and {root} share the folder name {root.name}, which "
                              "names a deletion unit, so a point of one could be written into the other")
            self.units[root.name] = root
        if personal and len(self.roots.get(personal, [])) != 1:
            raise Refused(f"--personal names {personal}, which holds {len(self.roots.get(personal, []))} knowledge roots; "
                          "it must hold exactly one")
        self.personal = self.roots[personal][0].name if personal else ""
        routing = self.config.get("account_routing") if isinstance(self.config.get("account_routing"), dict) else {}
        spaces = routing.get("workspaces") if isinstance(routing.get("workspaces"), dict) else {}
        self.accounts = {}
        for folder, meta in spaces.items():
            for address in [meta.get("account"), *(meta.get("aliases") or [])] if isinstance(meta, dict) else []:
                if address:
                    self.accounts[str(address).strip().lower()] = sessions.workspace_of(os.path.expanduser(str(folder)))
        slack = self.config.get("slack_workspaces") if isinstance(self.config.get("slack_workspaces"), dict) else {}
        self.domains = {str(meta.get("domain")).lower(): space for space, meta in (slack.get("workspaces") or {}).items()
                        if isinstance(meta, dict) and meta.get("domain")}
        self.ledger, self.by_session = [], collections.defaultdict(list)
        sent_folder = paths.approvals() / "sends"
        for file in sorted(sent_folder.glob("*.jsonl")) if sent_folder.is_dir() else []:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", file.stem):
                for row in sends.ledger(file.stem):
                    row = {**row, "day": file.stem}
                    self.ledger.append(row)
                    self.by_session[str(row.get("session") or "")].append(row)
        self.grants = {}
        granted = paths.approvals() / "granted.jsonl"
        for line in granted.read_text(encoding="utf-8").splitlines() if granted.is_file() else []:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and str(row.get("kind", "")).startswith("send") and row.get("code"):
                self.grants.setdefault(str(row["code"]).lower(), set()).add(str(row.get("digest")))
        self.batches = {}
        for file in sorted((sent_folder / "batches").glob("*.json")) if (sent_folder / "batches").is_dir() else []:
            data = paths.read_json(file)
            if isinstance(data.get("entries"), list) and data.get("digest") == file.stem:
                self.batches[file.stem] = data
        self.messages, self.channels, self.behalf = collections.defaultdict(list), collections.defaultdict(set), set()
        self.mentioned = set()  # every TS a transcript names, in the sync's message format or not
        self.plan_ts = set()  # the TSes plans' sent markers name
        for root in self.units.values():
            self._read_transcripts(root)

    def within(self, seconds: float) -> bool:
        """Whether a moment falls on a day of the window, as this Mac's clock dates it: the principal's day."""
        day = datetime.fromtimestamp(seconds).strftime("%Y-%m-%d") if seconds else ""
        return bool(day) and (not self.since or day >= self.since) and (not self.until or day <= self.until)

    def _read_transcripts(self, root: Path) -> None:
        """Each message of the root's synced Slack transcripts by its TS, and the roots that hold each channel."""
        for file in _markdown(root / "transcripts" / "slack", self.counts):
            lines = _lines(file, self.counts)
            for number, line in enumerate(lines, 1):
                for found in LINK.finditer(line):
                    self.channels[found.group(2)].add(root.name)
                    self.mentioned.add(f"{found.group(3)}.{found.group(4)}")
                self.mentioned |= set(re.findall(r"(?<![\d.])(\d{10}\.\d{6})(?!\d)", line))
                head, reply = MESSAGE.match(line), REPLY.match(line)
                found = head or reply
                if not found or found.group("author").startswith("Thread update"):
                    continue
                link = LINK.search(found.group("link") or "") if found.group("link") else None
                channel, ts = (link.group(2), f"{link.group(3)}.{link.group(4)}") if link else ("", "")
                ts = ts or (found.group("ts") if head and found.group("ts") else "")
                if head:
                    body, at = [], number
                    while at < len(lines) and not STOP.match(lines[at]):
                        ident = MESSAGE_ID.match(lines[at])
                        if ident:
                            channel, ts = channel or ident.group(1), ts or ident.group(2)
                        else:
                            body.append(lines[at])
                        at += 1
                    text = "\n".join(body).strip()
                else:
                    text = found.group("text")
                if ts:
                    self.messages[ts].append({"root": root.name, "path": file.relative_to(root).as_posix(), "line": number,
                                              "author": found.group("author").strip(), "text": text, "channel": channel})
                    if channel:
                        self.channels[channel].add(root.name)

    def unit(self, workspace: str) -> str:
        found = self.roots.get(workspace, [])
        return found[0].name if len(found) == 1 else ""

    def route(self, workspace: str, given: dict | None, conversation: dict, channel: str = "", extra=()) -> tuple:
        """(unit, how it was decided) for a point of this session's workspace and this call. An account that names a
        workspace decides: that workspace's unit, else none. A Slack conversation goes to the one root whose synced
        transcripts hold its channel, else to none until one does. Neither falls back to the session's unit, which
        would keep a client's conversation in another unit once the client's own is gone."""
        given = given or {}
        named = {str(v) for v in [*conversation.values(), *(given.get(k) for k in THREAD_KEYS), *extra] if isinstance(v, str)}
        if self.preserve & named:
            return (self.personal, "preserve") if self.personal else ("", "unrouted")
        account = next((str(given[k]).strip().lower() for k in guards.ACCOUNT_KEYS if isinstance(given.get(k), str)), "")
        if account in self.accounts:
            return (self.unit(self.accounts[account]), "account") if self.unit(self.accounts[account]) else ("", "unrouted")
        holders = {r for key in PLACE_KEYS if isinstance(conversation.get(key), str) for r in self.channels.get(conversation[key], ())}
        if len(holders) == 1:
            return holders.pop(), "slack-channel"
        if holders or channel == "slack":  # a channel no root holds, or several: counted, not written, until one does
            return "", "unrouted"
        return (self.unit(workspace), "session") if self.unit(workspace) else ("", "unrouted")

    def ledger_unit(self, row: dict, spaces: dict) -> str:
        space = spaces.get(str(row.get("session") or ""))
        return (self.unit(space) or "no knowledge root") if space else "no session in the archive"


# --- guarded sessions ---------------------------------------------------------------------------------------------


def _codex_items(native: str) -> list:
    """Each call a Codex code-mode script made that ran, from the rollout itself (the archive keeps no copy): its time,
    the name Codex's hook gives it, its arguments and its line."""
    found, path = [], Path(native)
    try:
        handle = path.open("rb")
    except OSError:
        return found
    with handle:
        for number, raw in enumerate(handle, 1):
            if b'"McpToolCall"' not in raw:
                continue
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            body = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            item = body.get("item") if isinstance(body.get("item"), dict) else {}
            if body.get("type") == "item_completed" and item.get("type") == "McpToolCall" and item.get("status") == "completed":
                name = "mcp__" + re.sub(r"\W", "_", str(item.get("server") or "")) + "__" + re.sub(
                    r"\W", "_", str(item.get("tool") or "").replace(".", "__"))  # as guards._mcp_name names it
                found.append({"t": _when(row.get("timestamp")), "tool": name, "input": _input(item.get("arguments")),
                              "pointer": {"record": "~/" + os.path.relpath(path, Path.home()) if str(path).startswith(str(Path.home())) else str(path),
                                          "line": number}})
    return found


def _candidate(meta: dict, wanted: set) -> bool:
    """Whether a session can hold a version or a send: a hold's words in its records or in a long result it keeps
    beside them, or a send the ledger names."""
    if str(meta.get("session")) in wanted:
        return True
    folder = Path(meta["folder"])
    for segment in sorted(folder.glob("transcript-*.jsonl")):
        data = segment.read_bytes()
        if MARK in data:
            return True
        for line in data.split(b"\n") if b'"text_blob"' in data else ():
            if b'"tool_result"' in line and b'"text_blob"' in line:
                try:
                    digest = str(json.loads(line).get("text_blob") or "")
                except (ValueError, AttributeError):  # a line torn by a cut write is no record
                    continue
                blob = folder.parent.parent / "blobs" / digest[:2] / f"{digest}.txt"
                if blob.is_file() and MARK in blob.read_bytes():
                    return True
    return False


def _harvest_session(meta: dict, records: Records, main: bool = True) -> list:
    """The decision points of one session; for a sub-agent's, none: its held codes are counted (the principal answers
    a sub-agent's hold in its parent's session, so its versions cannot be told from its own record)."""
    harness, sid = str(meta.get("harness")), str(meta.get("session"))
    space = Path(meta["folder"]).parts[-3]
    rows = sessions.in_time(sessions.records(meta["folder"], whole=True))
    items = _codex_items(str(meta.get("native") or "")) if harness == "codex" else []
    prompts, calls, held, versions = [], {}, set(), []
    for rec in rows:
        kind, at, seq = rec.get("kind"), _when(rec.get("at")), rec.get("seq")
        if kind == "user":
            prompts.append({"t": at, "seq": seq, "text": str(rec.get("text") or "")})
        elif kind == "tool_call":
            calls[str(rec.get("id") or "")] = {"t": at, "seq": seq, "tool": str(rec.get("tool") or ""), "input": rec.get("input")}
        elif kind == "tool_result" and str(rec.get("id") or "") in calls:
            call, text = calls[str(rec.get("id"))], str(rec.get("text") or "")
            found, counted = holds(text), main and records.within(call["t"])
            if not found:
                if counted and REFUSED.match(text) and sends.says(call["tool"], records.config):
                    records.counts["not harvested"]["refused by the guard's own rules before it was shown"] += 1
                continue
            held.add(str(rec.get("id")))
            for code, _ in found if records.within(call["t"]) else ():
                (records.codes.setdefault(code, harness) if main else records.sub_codes.add(code))
            for version in _held(call, at, found, items, records, counted):
                if not any(v["code"] == version["code"] and v["input"] == version["input"] for v in versions):
                    versions.append({**version, "t": call["t"], "seq": call["seq"]})
    if not main:
        return []
    rans = _ran(sid, calls, held, items, records)
    _recover(versions, prompts, rans, records)
    events = sorted([("hold", v["t"], v["seq"] or 0, v) for v in versions] + [("ran", r["t"], 0, r) for r in rans],
                    key=lambda e: (e[1], e[2]))
    answers = _answers(prompts, events, lambda event: _placed(records, space, event))
    points, made = [], {}
    for v in versions:
        if not records.within(v["t"]):
            continue
        if v["input"] is None:
            records.counts["not harvested"][_unread(v["tool"], v["why"])] += 1
            continue
        if not guards.to_a_person(v["tool"], v["input"], records.config):
            records.counts["not harvested"][_not_a_message(v["tool"], v["input"])] += 1
            continue
        point = _session_point(v, harness, sid, space, prompts, answers, events, records)
        made[id(v)] = point
        points.append(point)
    for point in points:  # the version a chain goes on to, once every point of the session has its id
        after = point.pop("_next")
        point["next"] = made[id(after)]["id"] if after is not None and id(after) in made else None
    return points


def _answers(prompts: list, events: list, place) -> dict:
    """For each prompt, the conversations of the holds and sends that came right after it, each with the unit it routes
    to (`place`): the first run of them after it, up to his next prompt."""
    times, found = sorted(p["t"] for p in prompts), {}
    for p in prompts:
        later = [e for e in events if e[1] > p["t"]]
        upto = next((t for t in times if later and t > later[0][1]), float("inf"))
        found[id(p)] = {place(e[3]) for e in later if e[1] < upto}
    return found


def _placed(records: Records, space: str, event: dict) -> tuple:
    """(conversation, unit) of a held or sent call from a session of `space`: a call whose input is not known is a
    conversation of its own, in no unit any version is in."""
    given = event["input"]
    if not isinstance(given, dict):
        return ("unknown", id(event)), ("unknown", id(event))
    return _key(event["tool"], given), records.route(space, given, _conversation(given), sends.channel(event["tool"], given))[0]


def _once(points: list, records: Records) -> list:
    """One point per version: a session resumed or forked into another record copies the versions shown before, under
    the same codes. Of the copies, the one something followed is kept (its record goes on past the version), then
    the one with more of his words; a chain that led to a copy leads to the one kept."""
    best, gone = {}, {}
    for point in points:
        key = (point["shown"]["code"], point["shown"]["digest"])
        held = best.get(key)
        rank = (point["response"] != "dropped", len(point["his_words"]), point["id"])
        if held is None or rank > (held["response"] != "dropped", len(held["his_words"]), held["id"]):
            if held is not None:
                gone[held["id"]] = key
            best[key] = point
        else:
            gone[point["id"]] = key
    for point in best.values():
        point["next"] = best[gone[point["next"]]]["id"] if point["next"] in gone else point["next"]
    records.counts["not harvested"]["the same version in another session's copied record"] += len(gone)
    return [p for p in points if p["id"] not in gone]


def _unread(tool: str, why: str) -> str:
    return ("shown in a script, its text not in the record" if why else "shown, its call's input not an object")


def _not_a_message(tool: str, given: dict) -> str:
    """Why a held version is kept out, as the report counts it: the guard does not take it for a message to a person."""
    short = tool.rsplit("__", 1)[-1]
    if guards.shell_tool(tool):
        return ("an iMessage held in a shell command, not read: its text is in a file the command names"
                if "messages_send" in json.dumps(given) else "a shell command held as a send (a post or a comment), not read")
    if tool.startswith("mcp__claude-in-chrome__") or "computer" in short or short in ("js", "browser_batch"):
        return "typed into a page or an app by the browser or computer use, not read: its words are typed actions"
    return f"not a message to a person ({sends.channel(tool, given)})"


def _held(call: dict, at: float, found: list, items: list, records: Records, counted: bool = True) -> list:
    """The versions a held call showed, one for each hold in its result: the call's own input, or in a Codex code-mode
    script each send it names that did not run, read from the script's literals (voice_codex.py), taking the holds in
    order. Where a script holds more holds than such sends, none of them is guessed."""
    if call["tool"] != "exec" or not isinstance(call["input"], str):
        return [{"tool": call["tool"], "input": _input(call["input"]), "why": "", "code": code, "hold": kind} for code, kind in found]
    ran = [i for i in items if call["t"] - 1 <= i["t"] <= at + 1]
    unrun = [(tool, value, why) for tool, value, why in voice_codex.calls(call["input"], lambda name: sends.says(name, records.config))
             if value is None or not any(i["tool"] == tool and i["input"] == value for i in ran)]
    if not unrun:
        records.counts["not harvested"]["a held script that names no send of its own"] += counted * len(found)
        return []
    if len(found) > len(unrun):
        return [{"tool": unrun[0][0], "input": None, "why": "more holds than the sends its script names", "code": code,
                 "hold": kind} for code, kind in found]
    return [{"tool": tool, "input": value, "why": why, "code": code, "hold": kind} for (code, kind), (tool, value, why) in zip(found, unrun)]


def _ran(sid: str, calls: dict, held: set, items: list, records: Records) -> list:
    """Each send the ledger records for this session, with the call that made it: of the record's own calls (or, for a
    code-mode script, the events of the calls it made) of that tool near the ledger's time, the nearest whose words
    give exactly the ledger's summary; for a batch's send with no such call, the batch's entry. A line no call's words
    give is a send whose call this record does not hold (a sub-agent's, a shell's): it is counted, never guessed."""
    used, found = set(), []
    pool = [(c["t"], c["tool"], _input(c["input"]), {"seq": c["seq"]}, key) for key, c in calls.items() if key not in held] \
        + [(i["t"], i["tool"], i["input"], i["pointer"], f"item:{i['pointer']['line']}") for i in items]
    for row in records.by_session.get(sid, []):
        at, tool, how = float(row.get("at") or 0), str(row.get("tool") or ""), str(row.get("how") or "")
        near = sorted((p for p in pool if p[1] == tool and abs(p[0] - at) <= CLOCK and p[4] not in used and p[2] is not None
                       and _summary(tool, p[2]) == row.get("summary")), key=lambda p: abs(p[0] - at))
        given, pointer = (near[0][2], near[0][3]) if near else (None, {})
        if near:
            used.add(near[0][4])
        elif how.startswith("batch:"):
            digest, _, entry = how[len("batch:"):].partition(":")
            batch = next((b for d, b in records.batches.items() if d.startswith(digest)), None)
            given = batch["entries"][int(entry)].get("input") if batch and entry.isdigit() and int(entry) < len(batch["entries"]) else None
            pointer = {"batch": next(d for d in records.batches if d.startswith(digest)), "entry": int(entry)} if given else {}
        if given is None and records.within(at):
            records.counts["not harvested"]["a send by a shell command, not read (a post or a comment)" if tool == "shell"
                                            else "an iMessage by the messages sender, not read: its text is in a file"
                                            if tool in ("imessage_send", "messages_send")
                                            else "a send the ledger records with no call in the record"] += 1
        found.append({"t": at, "tool": tool, "input": given, "how": how, "ledger": f"{row['day']}/{row.get('id', '')}",
                      "pointer": pointer})
    return found


def _recover(versions: list, prompts: list, rans: list, records: Records) -> None:
    """A version whose script settled no text takes the text of the send its code let through, and only that: of every
    send of its tool after the prompt that typed its code, the one whose digest the grant of that code holds. With no
    grant recorded for the code, its text stays unknown."""
    for v in (v for v in versions if v["input"] is None):
        typed = next((p for p in prompts if p["t"] >= v["t"] and v["code"] in approvals.typed_codes(p["text"])), None)
        grants = records.grants.get(v["code"], set())
        for r in (r for r in rans if typed and grants and r["t"] >= typed["t"] and r["tool"] == v["tool"] and r["input"] is not None):
            if any(approvals.digest(kind, {"tool": r["tool"], "input": r["input"]}) in grants for kind in ("send", "send-time", "send-same-day")):
                v.update(input=r["input"], verified="grant")
                break


def _session_point(v: dict, harness: str, sid: str, space: str, prompts: list, answers: dict, events: list, records: Records) -> dict:
    tool, given, at = v["tool"], v["input"], v["t"]
    conversation, channel, key = _conversation(given), sends.channel(tool, given), _key(tool, given)
    digest = approvals.digest("send", {"tool": tool, "input": given})
    went = any(kind == "ran" and when >= at and e["input"] is not None and _digest(e) == digest for kind, when, _, e in events)
    after = None  # the next version of this message, or the send that took its place
    for kind, when, _, event in events:
        if when < at or event is v or event["input"] is None or _key(event["tool"], event["input"]) != key:
            continue
        if kind == "hold" and event["code"] == v["code"]:
            continue  # the same version shown again under its own code: a retry
        if went and _digest(event) != digest:
            continue  # another message to the same people, shown or sent while this one waited: this one went as shown
        after = (kind, event)
        break
    unit, routed = records.route(space, given, conversation, channel)
    upto = min(after[1]["t"] if after else float("inf"), at + WORDS_SECONDS)
    his, asked = [], False
    for p in [p for p in prompts if at < p["t"] < upto][:WORDS_MOST]:
        pointer, heard = {"session": sid, "harness": harness, "seq": p["seq"]}, answers.get(id(p), set())
        answers_it = after is not None and key in {k for k, _ in heard}  # what came right after it went on with this message
        reason = ("nothing followed it" if not heard else "another conversation" if not answers_it
                  else "another unit" if any(u != unit for _, u in heard) else "pasted text" if pasted(p["text"]) else None)
        kept, quoted = typed_words(p["text"])
        asked = asked or (answers_it and (pasted(p["text"]) or bool(approvals.CODE.sub("", kept).strip(" \t\n.,;:!"))))
        his.append({"text": None if reason else kept, "reason": reason, "quoted_lines": [] if reason else quoted, "pointer": pointer})
    response, sent, draft, nxt = "dropped", None, None, None
    if after and after[0] == "hold":
        nxt = after[1]
        same = approvals.digest("send", {"tool": nxt["tool"], "input": nxt["input"]}) == digest
        response = ("reasked-unbacked" if nxt.get("hold") == "unbacked" else "expired-reasked") if same else (
            "edit-requested" if asked else "superseded")
    elif after:
        event = after[1]
        record = {"text": words(event["input"]), "input": event["input"], "how": event["how"], "at": _iso(event["t"]),
                  "ledger": event["ledger"], "pointer": {**event["pointer"], **({"session": sid, "harness": harness}
                                                                                if "seq" in event["pointer"] else {})}}
        same, how = approvals.digest("send", {"tool": event["tool"], "input": event["input"]}) == digest, event["how"]
        response = ("approved-unchanged" if how == "approval" and same else "replaced-window" if how == "window"
                    else "replaced-batch" if how.startswith("batch:") else "edit-requested" if asked else "superseded")
        if not _draft_tool(tool):
            sent = record
        elif same:  # the guard released a draft, not a message: what he sent from it is in his mail (voice_gmail.py)
            draft, response = record, "unresolved"
    pointer = {"session": sid, "harness": harness, "seq": v["seq"]}
    return {"format": FORMAT, "id": _ident("session", pointer), "source": "session", "harness": harness, "session": sid,
            "workspace": space, "unit": unit or None, "routed_by": routed, "lane": "principal" if _draft_tool(tool) else "agent",
            "channel": channel, "tool": tool, "person_facing": True, "conversation": conversation, "relation": None,
            "shown": {"text": words(given), "input": given, "code": v["code"], "digest": digest, "at": _iso(at),
                      "pointer": pointer, "verified": v.get("verified", "record"), "hold": v.get("hold", "send")},
            "response": response, "his_words": his, "next": None, "_next": nxt, "sent": sent, "draft": draft,
            "rule_origin": None, "context": []}


# --- batches ------------------------------------------------------------------------------------------------------


def _batch_points(records: Records, spaces: dict) -> list:
    """Each entry of a batch the principal opened: shown with the batch's code in its listing, and sent once if spent."""
    points, spent = [], {}
    for row in records.ledger:
        how = str(row.get("how") or "")
        if how.startswith("batch:"):
            spent[how[len("batch:"):]] = row
    for digest, data in sorted(records.batches.items()):
        asked = float(data.get("asked") or data.get("granted") or 0)
        for i, entry in enumerate(data["entries"]):
            tool = str(entry.get("tool") or f"{entry.get('channel', 'browser')}_send")
            given = entry.get("input") if isinstance(entry.get("input"), dict) else {k: v for k, v in entry.items() if k != "tool"}
            if not records.within(asked):
                continue
            if "tool" in entry and not guards.to_a_person(tool, given, records.config):
                records.counts["not harvested"][f"not a message to a person ({sends.channel(tool, given)})"] += 1
                continue
            row = spent.get(f"{digest[:12]}:{i}")
            pointer = {"batch": digest, "entry": i}
            conversation = _conversation(given)
            space = spaces.get(str(data.get("session") or ""), "")
            unit, routed = records.route(space, given, conversation, sends.channel(tool, given))
            went = {"text": words(given), "input": given, "how": row["how"], "at": _iso(float(row["at"])),
                    "ledger": f"{row['day']}/{row.get('id', '')}", "pointer": pointer} if row else None
            drafted = _draft_tool(tool)  # a draft spent from a batch is his to send: what he sent is in his mail
            points.append({"format": FORMAT, "id": _ident("batch", pointer), "source": "batch", "harness": None,
                           "session": str(data.get("session") or "") or None, "workspace": space or None, "unit": unit or None,
                           "routed_by": routed, "lane": "principal" if drafted else "agent", "channel": sends.channel(tool, given), "tool": tool,
                           "person_facing": True, "conversation": conversation, "relation": None,
                           "shown": {"text": words(given) or str(entry.get("text") or ""), "input": given, "code": str(data.get("code") or ""),
                                     "digest": approvals.digest("send", {"tool": tool, "input": given}), "at": _iso(asked),
                                     "pointer": pointer, "verified": "record"},
                           "response": ("unresolved" if drafted else "approved-unchanged") if row else "dropped", "his_words": [],
                           "next": None, "sent": None if drafted else went, "draft": went if drafted else None, "rule_origin": None,
                           "context": []})
    return points


# --- daily plans, Slack transcripts and drafts folders ------------------------------------------------------------


def _markdown(folder: Path, counts) -> list:
    """The Markdown files under a folder, in order: a folder named like one (a site capture's `agents.md/`) is none."""
    found = []
    for path in sorted(folder.rglob("*.md")) if folder.is_dir() else []:
        try:
            if path.is_file():
                found.append(path)
        except OSError:
            counts["not harvested"]["a file that could not be looked at"] += 1
    return found


def _lines(path: Path, counts) -> list:
    try:
        return path.read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError:
        counts["not harvested"]["a file that could not be read"] += 1
        return []


def _fenced(lines: list) -> list:
    """The text of each fenced block among these lines."""
    blocks, opened, body = [], None, []
    for line in lines:
        found = FENCE.match(line)
        if opened is None and found:
            opened, body = found.group(1), []
        elif opened is not None and found and found.group(1)[0] == opened[0] and len(found.group(1)) >= len(opened) and not found.group(2).strip():
            blocks.append("\n".join(body))
            opened = None
        elif opened is not None:
            body.append(line)
    return blocks


def _sent_marker(lines: list) -> dict:
    """What a draft's sent marker says: whether it is marked sent, the sent message's TS and channel, and who sent it."""
    found = {"sent": False}
    for line in lines:
        if SENT.match(line) or (DRAFT.match(line) and ("~~" in line or "SENT" in line)):
            found["sent"] = True
            if SENT.match(line) or "SENT" in line:
                ts, link, by = TS.search(line), LINK.search(line), BY.search(line)
                found.update({k: v for k, v in (("ts", ts.group(1) if ts else (f"{link.group(3)}.{link.group(4)}" if link else "")),
                                                ("channel", link.group(2) if link else ""), ("domain", link.group(1).lower() if link else ""),
                                                ("by", by.group(1).strip() if by else "")) if v and not found.get(k)})
    return found


def _pair(marker: dict, shown: str, records: Records) -> tuple:
    """(response, sent, lane) for a draft by its sent marker: the message at its TS, where its author is who sent it."""
    if not marker.get("sent"):
        return "dropped", None, "unknown"
    lane = "agent" if marker.get("ts") in records.behalf else "principal"
    for message in records.messages.get(marker.get("ts", ""), []):
        if any(_person(name, message["author"]) for name in [marker.get("by", ""), *records.names] if name):
            sent = {"text": message["text"], "input": None, "how": "agent" if lane == "agent" else "by-hand",
                    "at": _iso(float(marker["ts"])), "ledger": None,
                    "pointer": {"ts": marker["ts"], "channel": message["channel"] or marker.get("channel", ""),
                                "repo": message["root"], "path": message["path"], "line": message["line"]}}
            changed = "superseded" if lane == "agent" else "edited-himself"  # an agent's other words are no edit of his
            return ("approved-unchanged" if _same(message["text"], shown) else changed), sent, lane
    ts = marker.get("ts", "")
    records.counts["not harvested"][
        "marked sent with no Slack TS (kept as unresolved)" if not ts
        else "marked sent, the message at its TS not the sender's (kept as unresolved)" if records.messages.get(ts)
        else "marked sent, its TS in a transcript but not in the sync's message format (kept as unresolved)"
        if ts in records.mentioned else "marked sent, its TS in no transcript (kept as unresolved)"] += 1
    return "unresolved", None, lane


def _file_route(root: Path, marker: dict, send_to: list, records: Records) -> tuple:
    """(unit, how) for a draft in a file: its sent message's transcript, else its links' Slack workspace, else its root."""
    named = {str(v) for v in [marker.get("ts", ""), *(ts for ts, _, _ in send_to), *(c for _, c, _ in send_to)] if v}
    if records.preserve & named:
        return (records.personal, "preserve") if records.personal else ("", "unrouted")
    holders = {m["root"] for m in records.messages.get(marker.get("ts", ""), [])}
    if len(holders) == 1:
        return holders.pop(), "conversation"
    for domain in [marker.get("domain", ""), *(host for _, _, host in send_to)]:
        space = records.domains.get(domain)
        if space and records.unit(space):
            return records.unit(space), "conversation"
    return root.name, "file"


def _plan_drafts(root: Path, records: Records) -> list:
    """Each draft block of the root's plans and notes, read before any is paired: the TSes an agent's sends were
    logged under in "On your behalf", in any file of any root, say whose hands sent a draft."""
    found = []
    for file in _markdown(root, records.counts):
        rel = file.relative_to(root)
        if any(part.startswith(".") or part in SKIPPED_FOLDERS for part in rel.parts[:-1]):
            continue
        lines = _lines(file, records.counts)
        behalf_level = 0
        for line in lines:  # the TSes an agent's sends were logged under in "On your behalf"
            heading = HEADING.match(line)
            if heading:
                behalf_level = len(heading.group(1)) if re.search(r"on your behalf", line, re.I) else (
                    behalf_level if behalf_level and len(heading.group(1)) > behalf_level else 0)
            elif behalf_level:
                records.behalf |= set(TS.findall(line)) | {f"{a}.{b}" for _, _, a, b in LINK.findall(line)}
        day = re.search(r"\d{4}-\d{2}-\d{2}", file.name)
        for number, line in enumerate(lines, 1):
            heading = DRAFT.match(line)
            if not heading:
                continue
            end = number
            while end < len(lines) and not re.match(r"^#{1,4}\s", lines[end]):
                end += 1
            section = lines[number - 1:end]
            when = _when(day.group(0)) if day else _file_time(root, rel)
            if not records.within(when):
                continue
            blocks, marker = _fenced(section[1:]), _sent_marker(section)
            records.counts["daily plans"]["draft blocks"] += 1
            records.counts["daily plans"]["marked sent"] += marker["sent"]
            records.counts["daily plans"]["with a Slack TS"] += bool(marker.get("ts"))
            records.plan_ts.add(marker.get("ts", ""))
            if not blocks:
                records.counts["daily plans"]["with no fenced draft"] += 1
                continue
            send_to = [(f"{a}.{b}", c, host.lower()) for s in section if SEND_TO.match(s) for host, c, a, b in LINK.findall(s)]
            found.append({"root": root, "rel": rel, "line": number, "when": when, "shown": blocks[0], "send_to": send_to,
                          "marker": marker})
    return found


def _plan_point(draft: dict, records: Records) -> dict:
    """A plan's draft as a decision point, paired with the message its sent marker names."""
    root, marker, send_to = draft["root"], draft["marker"], draft["send_to"]
    response, sent, lane = _pair(marker, draft["shown"], records)
    records.counts["daily plans"]["paired with the message he sent"] += sent is not None
    unit, routed = _file_route(root, marker, send_to, records)
    pointer = {"repo": root.name, "path": draft["rel"].as_posix(), "line": draft["line"]}
    return {"format": FORMAT, "id": _ident("daily-plan", pointer), "source": "daily-plan", "harness": None, "session": None,
            "workspace": sessions.workspace_of(str(root)), "unit": unit or None, "routed_by": routed, "lane": lane,
            "channel": "slack" if send_to or marker.get("ts") else "unknown", "tool": None, "person_facing": True,
            "conversation": {"channel_id": send_to[0][1]} if send_to else {}, "relation": None,
            "shown": {"text": draft["shown"], "input": None, "code": None, "digest": None, "at": _iso(draft["when"]),
                      "pointer": pointer, "verified": "record"},
            "response": response, "his_words": [], "next": None, "sent": sent, "draft": None, "rule_origin": None,
            "context": [{"ts": ts, "channel": c} for ts, c, _ in send_to]}


def _file_time(root: Path, rel: Path) -> float:
    """When a file was last committed, else last changed."""
    try:
        done = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%cI", "--", rel.as_posix()], capture_output=True,
                              encoding="utf-8", errors="replace", timeout=60)
        if done.returncode == 0 and done.stdout.strip():
            return _when(done.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return (root / rel).stat().st_mtime


def _versions(root: Path, rel: Path) -> list:
    """(commit or None, when, text) for each version of a file, oldest first: from git, following renames, else the file."""
    try:
        log = subprocess.run(["git", "-C", str(root), "log", "--follow", "--format=%x00%H %cI", "--name-only", "--",
                              rel.as_posix()], capture_output=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.SubprocessError):
        log = None
    found = []
    for chunk in (log.stdout.split("\x00")[1:] if log and log.returncode == 0 else []):
        head, *names = [line for line in chunk.split("\n") if line.strip()]
        commit, when = head.split(" ", 1)
        shown = subprocess.run(["git", "-C", str(root), "show", f"{commit}:{(names or [rel.as_posix()])[-1]}"],
                               capture_output=True, encoding="utf-8", errors="replace", timeout=60)  # a revision of any bytes
        if shown.returncode == 0:
            found.append((commit, _when(when), shown.stdout))
    if not found:
        found = [(None, (root / rel).stat().st_mtime, (root / rel).read_text(encoding="utf-8", errors="replace"))]
    return found[::-1]


def _drafts_points(root: Path, records: Records) -> list:
    """A drafts folder's files as chains of their versions: each version a later one replaced, and the last paired with
    the message its sent marker names."""
    points = []
    for file in _markdown(root / "drafts", records.counts):
        rel = file.relative_to(root)
        records.counts["drafts folders"]["files"] += 1
        chain = []
        for commit, when, content in _versions(root, rel):
            blocks = _fenced(content.split("\n"))
            text = "\n\n".join(blocks) if blocks else "\n".join(l for l in content.split("\n") if not SENT.match(l)).strip()
            if text and (not chain or not _same(chain[-1][2], text)):
                chain.append((commit, when, text, content))
            elif chain:
                chain[-1] = (chain[-1][0], chain[-1][1], chain[-1][2], content)  # a later commit of the same words: its marker counts
        marker = _sent_marker(chain[-1][3].split("\n")) if chain else {"sent": False}
        if len(chain) < 2 and not marker["sent"]:
            records.counts["not harvested"]["a drafts-folder file with one version and no sent marker"] += 1
            continue
        records.counts["drafts folders"]["files kept"] += 1
        channel = "slack" if "slack" in file.name.lower() else "email" if re.search(r"e-?mail", file.name, re.I) else "unknown"
        made = []
        for i, (commit, when, text, content) in enumerate(chain):
            if not records.within(when):
                continue
            last = i == len(chain) - 1
            response, sent, lane = _pair(marker, text, records) if last else ("superseded", None, "unknown")
            unit, routed = _file_route(root, marker if last else {"sent": False}, [], records)
            pointer = {"repo": root.name, "path": rel.as_posix(), "commit": commit} if commit else {"repo": root.name, "path": rel.as_posix()}
            made.append({"format": FORMAT, "id": _ident("drafts-folder", pointer), "source": "drafts-folder", "harness": None,
                         "session": None, "workspace": sessions.workspace_of(str(root)), "unit": unit or None, "routed_by": routed,
                         "lane": lane, "channel": channel, "tool": None, "person_facing": None, "conversation": {},
                         "relation": None, "shown": {"text": text, "input": None, "code": None, "digest": None, "at": _iso(when),
                                                     "pointer": pointer, "verified": "record"},
                         "response": response if not last or marker["sent"] else "unresolved", "his_words": [], "next": None,
                         "sent": sent, "draft": None, "rule_origin": None, "context": []})
        for one, other in zip(made, made[1:]):
            one["next"] = other["id"]
        points += made
    return points


# --- the whole harvest --------------------------------------------------------------------------------------------


def _origins(path: str) -> list:
    rows = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines() if path else [], 1):
        if line.strip():
            try:
                row = json.loads(line)
            except ValueError:
                raise Refused(f"{path}:{number} is no JSON line") from None
            if not isinstance(row, dict) or not row.get("rule"):
                raise Refused(f"{path}:{number}: each line names a rule and what it came from")
            rows.append(row)
    return rows


def _marks(point: dict, rows: list) -> str:
    shown, sent = point["shown"], point.get("sent") or {}
    for row in rows:
        if ((row.get("ts") and row["ts"] in (shown["pointer"].get("ts"), (sent.get("pointer") or {}).get("ts")))
                or (row.get("code") and row["code"] == shown.get("code"))
                or (row.get("digest") and row["digest"] == shown.get("digest"))
                or (row.get("message_id") and row["message_id"] == (sent.get("pointer") or {}).get("message_id"))
                or (row.get("session") and (row.get("session"), row.get("seq")) == (shown["pointer"].get("session"), shown["pointer"].get("seq")))
                or (row.get("path") and (row.get("path"), row.get("line")) == (shown["pointer"].get("path"), shown["pointer"].get("line")))):
            return str(row["rule"])
    return None


def harvest(since: str = "", until: str = "", origins: str = "", preserve: str = "", personal: str = "", names=(),
            gmail=None) -> dict:
    """{"points": every decision point, oldest first; "counts": what was read and kept, by kind; "roots": unit -> root;
    "archive": when the session archive was last exported}. Reads only."""
    try:
        kept = json.loads(Path(preserve).read_text(encoding="utf-8")) if preserve else []
    except ValueError:
        raise Refused(f"{preserve} is no JSON") from None
    if preserve and not personal:
        raise Refused("--preserve needs --personal: the workspace whose knowledge root keeps those threads")
    if not isinstance(kept, list) or not all(isinstance(k, str) for k in kept):
        raise Refused(f"{preserve} holds no list of thread, channel or address ids")
    records = Records(since, until, names, personal, kept)
    rules = _origins(origins)
    metas = sessions.catalog(local_only=True)
    spaces = {str(m.get("session")): Path(m["folder"]).parts[-3] for m in metas}
    wanted = {str(r.get("session") or "") for r in records.ledger} | {str(b.get("session") or "") for b in records.batches.values()}
    points = []
    for meta in metas:
        main = meta.get("role") not in ("subagent", "reviewer") and "-agent-" not in str(meta.get("session"))
        if not meta.get("folder") or not _candidate(meta, wanted):
            continue
        records.counts["sessions"]["read whole" if main else "sub-agent sessions read for their holds"] += 1
        points += _harvest_session(meta, records, main)
    points = _once(points, records)
    points += _batch_points(records, spaces)
    drafts = [draft for root in records.units.values() for draft in _plan_drafts(root, records)]
    points += [_plan_point(draft, records) for draft in drafts]
    for root in records.units.values():
        points += _drafts_points(root, records)
    if gmail is not None:
        points, said = voice_gmail.complete(points, gmail, _principal(records))
        records.counts["gmail"].update(said)
    for point in points:
        point["rule_origin"] = _marks(point, rules)
        for key in ("source", "response", "channel", "harness", "routed_by"):
            records.counts[key][str(point[key])] += 1
        records.counts["source and response"][f"{point['source']} {point['response']}"] += 1
        records.counts["unit"][point["unit"] or "unrouted"] += 1
    in_window = [r for r in records.ledger if records.within(float(r.get("at") or 0))]
    records.counts["send records"].update({"sends": len(in_window)})
    records.counts["send how"].update("batch" if str(r.get("how")).startswith("batch:") else str(r.get("how")) for r in in_window)
    records.counts["send unit"].update(records.ledger_unit(r, spaces) for r in in_window)
    records.counts["versions shown"].update(records.codes.values())
    stamp = paths.read_json(sessions.root() / ".state" / "export.json")
    return {"points": sorted(points, key=lambda p: (p["shown"]["at"], p["id"])), "counts": records.counts,
            "roots": records.units, "archive": stamp.get("exported", ""), "sub_codes": len(records.sub_codes - set(records.codes)),
            "plan_ts": (len(records.plan_ts - {""}), len((records.plan_ts - {""}) & records.mentioned))}


def _principal(records: Records) -> set:
    """The principal's own addresses: account_routing's default, each workspace's account and its aliases."""
    routing = records.config.get("account_routing") if isinstance(records.config.get("account_routing"), dict) else {}
    return {str(a).strip().lower() for a in [routing.get("default_account"), *records.accounts] if a}


def report(result: dict, wrote: bool) -> str:
    counts = result["counts"]

    def line(title: str, counter) -> str:
        return f"  {title}: " + (", ".join(f"{k} {v}" for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))) or "none")
    shown = counts["versions shown"]
    plans, folders = counts["daily plans"], counts["drafts folders"]
    out = [f"voice-learning harvest, format {FORMAT} ({'written' if wrote else 'dry run: nothing written'})",
           f"session archive: exported {result['archive'] or 'never'}; {counts['sessions']['read whole']} main sessions read whole",
           f"versions shown with a code: {sum(shown.values())} distinct codes"
           + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(shown.items())) + ")" if shown else "")
           + f"; codes held only in sub-agent sessions, not harvested: {result['sub_codes']}",
           f"send records: {counts['send records']['sends']} sends", line("by how", counts["send how"]),
           line("by unit of the sending session", counts["send unit"]),
           f"daily plans: {plans['draft blocks']} draft blocks, {plans['with no fenced draft']} with no fenced draft; "
           f"{plans['marked sent']} marked sent, {plans['with a Slack TS']} with a Slack TS ({result['plan_ts'][0]} distinct, "
           f"{result['plan_ts'][1]} named in a transcript), {plans['paired with the message he sent']} paired with the message he sent",
           f"drafts folders: {folders['files']} files, {folders['files kept']} with more than one version or a sent marker",
           f"decision points: {sum(counts['source'].values())}"]
    for title, key in (("by source", "source"), ("by response", "response"), ("by source and response", "source and response"),
                       ("by unit", "unit"), ("by channel", "channel"), ("by harness", "harness"), ("routed by", "routed_by")):
        out.append(line(title, counts[key]))
    if counts["gmail"]:
        out.append(line("gmail", counts["gmail"]))
    out.append(line("not harvested", counts["not harvested"]))
    return "\n".join(out)


def write(result: dict) -> dict:
    """Each unit's points into <root>/voice-learning/decision-points/<YYYY-MM>.jsonl, with harvest.json beside them. A
    point stays where it was written unless this harvest routes it elsewhere, then it moves; one this harvest routes
    to no unit leaves every unit. Every unit's files are read and checked before any is written: a file that cannot be
    read, a line that is no decision point or a folder that leads out of its root refuses the whole write, with nothing
    written. Each file is written whole beside itself first. Returns the counts it wrote."""
    placed, plans, moved, withdrawn = {p["id"]: p["unit"] for p in result["points"]}, [], set(), set()
    for unit, root in sorted(result["roots"].items()):
        folder = root / "voice-learning" / "decision-points"
        for made in (root / "voice-learning", folder):
            if os.path.lexists(made) and not paths.inside(os.path.realpath(made), os.path.realpath(root)):
                raise Refused(f"{made} leads out of {root}")
        months = {}
        for file in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
            months[file.stem] = {}
            try:
                lines = file.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeError) as exc:
                raise Refused(f"{file} cannot be read ({exc})") from None
            for number, line in enumerate(lines, 1):
                try:
                    old = json.loads(line)
                    ident, at = old["id"], old["shown"]["at"]
                except (ValueError, KeyError, TypeError):
                    raise Refused(f"{file}:{number} holds no decision point") from None
                if not (isinstance(ident, str) and isinstance(at, str)):
                    raise Refused(f"{file}:{number} holds no decision point")
                if ident in placed and placed[ident] != unit:  # routed elsewhere now, or to no unit
                    (moved if placed[ident] else withdrawn).add(ident)
                    continue
                months[file.stem][ident] = old
        for point in (p for p in result["points"] if p["unit"] == unit):
            months.setdefault(point["shown"]["at"][:7], {})[point["id"]] = point
        plans.append((unit, root, folder, months))
    total, files = {"points": 0, "units": 0, "moved": len(moved), "withdrawn": len(withdrawn)}, []
    for unit, root, folder, months in plans:
        if not months:
            continue
        for month, held in sorted(months.items()):  # a month none of whose points stays here is removed
            files.append((folder / f"{month}.jsonl", "".join(json.dumps(p, sort_keys=True, ensure_ascii=False) + "\n" for p in sorted(
                held.values(), key=lambda p: (p["shown"]["at"], p["id"]))) if held else None))
        kept = collections.Counter(p["source"] for held in months.values() for p in held.values())
        files.append((root / "voice-learning" / "harvest.json", json.dumps(
            {"format": FORMAT, "unit": unit, "points": sum(kept.values()), "by_source": dict(sorted(kept.items())),
             "archive": result["archive"]}, sort_keys=True, indent=2) + "\n"))
        total["points"] += sum(kept.values())
        total["units"] += 1
    for done, (target, text) in enumerate(files):
        try:
            if text is None:
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                _replace(target, text)
        except OSError as exc:
            raise Partial(f"writing stopped at {target} ({exc.strerror or exc}); {done} of {len(files)} files were written or "
                          "removed before it, each whole: the same command writes the rest") from None
    return total


def _replace(target: Path, text: str) -> None:
    """The file written whole beside itself, then moved into place; on a failure nothing is left beside it."""
    made = target.with_name(f".{target.name}.{os.getpid()}")
    try:
        made.write_text(text, encoding="utf-8")
        os.replace(made, target)
    except BaseException:
        made.unlink(missing_ok=True)
        raise


def _local(url: str) -> bool:
    """Whether a connector's address is this Mac's own: http or https to localhost, 127.0.0.1 or [::1], with no user
    in it. The harvest hands it his accounts and thread ids, and takes back what it writes as his words."""
    from urllib.parse import urlsplit
    try:
        found = urlsplit(url)
        return (found.scheme in ("http", "https") and found.hostname in ("localhost", "127.0.0.1", "::1")
                and found.username is None and found.password is None)
    except ValueError:
        return False


def _where(exc: BaseException) -> str:
    """An error's type and the line of the harvester's own scripts it was raised from, never its words."""
    import traceback
    here = Path(__file__).resolve().parent
    frames = [f for f in traceback.extract_tb(exc.__traceback__) if Path(f.filename).resolve().parent == here]
    return type(exc).__name__ + (f" at {Path(frames[-1].filename).name}:{frames[-1].lineno}" if frames else "")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Rebuild the principal's responses to agent drafts as decision points; "
                                                 "prints counts only, and writes only with --write.")
    parser.add_argument("--since", default="", help="the first day, YYYY-MM-DD")
    parser.add_argument("--until", default="", help="the last day, YYYY-MM-DD")
    parser.add_argument("--origins", default="", help="JSON lines, each a rule and the pair it came from (ts, code, digest, "
                                                      "session and seq, message_id, or path and line)")
    parser.add_argument("--preserve", default="", help="a JSON list of thread, channel or address ids kept in --personal")
    parser.add_argument("--personal", default="", help="the workspace whose knowledge root keeps --preserve's threads")
    parser.add_argument("--principal-name", action="append", default=[], help="a name the principal sends Slack messages as")
    parser.add_argument("--gmail", nargs="?", const=voice_gmail.URL, default=None,
                        help="read each Gmail thread holding a draft the guard released, through the workspace-mcp connector")
    parser.add_argument("--write", action="store_true", help="write each unit's points; without it nothing is written")
    args = parser.parse_args(argv)
    for day in (args.since, args.until):
        if day and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            print(f"NOT HARVESTED: {day} is no YYYY-MM-DD date", file=sys.stderr)
            return 2
    if args.gmail and not _local(args.gmail):
        print(f"NOT HARVESTED: --gmail {args.gmail} is not this Mac's own connector; it takes only http or https to "
              "localhost, 127.0.0.1 or [::1]; nothing was read or written", file=sys.stderr)
        return 2
    try:
        if args.write and not paths.config().get("knowledge_roots"):  # with none, every ~/workspaces/*/ai-knowledge-*
            raise Refused("--write needs its units named: list each knowledge root a point may go to in the synthesis "
                          "config's knowledge_roots (a repository shared with others is never one)")
        result = harvest(args.since, args.until, args.origins, args.preserve, args.personal, args.principal_name,
                         voice_gmail.connector(args.gmail) if args.gmail else None)
        wrote = write(result) if args.write else None
    except Partial as exc:
        print(f"PARTLY WRITTEN: {exc}", file=sys.stderr)
        return 2
    except (Refused, OSError) as exc:  # its words are the harvester's own, or a file's path and the system's reason
        print(f"NOT HARVESTED: {exc}; nothing was written", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001  any other, by its type and place alone: its words may be a record's
        print(f"NOT HARVESTED: {_where(exc)}, which the harvester does not expect; nothing was written", file=sys.stderr)
        return 2
    print(report(result, bool(wrote)))
    if wrote:
        print(f"written: {wrote['points']} points in {wrote['units']} units; moved between units: {wrote['moved']}; "
              f"withdrawn, no single unit takes them now: {wrote['withdrawn']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
