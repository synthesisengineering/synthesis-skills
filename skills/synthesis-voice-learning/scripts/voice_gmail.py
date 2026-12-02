# SPDX-License-Identifier: Apache-2.0
"""For a Gmail draft the send guard released into a thread of its own, the one message the principal sent there after
it, paired with the draft he was shown.

An agent's Gmail draft is a version shown to the principal with a code; he then sends it himself, edited or not, so
what went out is in his mail, not on this Mac. This reads, through the workspace-mcp connector the harnesses use,
only the thread a released draft's own call names (its `thread_id`), and pairs the draft only where that pairing is
proven: exactly one message from one of his addresses (the config's, and the account the draft was made in), dated at
or after the draft was made, that his sent mail holds. A draft still unsent sits in its thread as a message of his
too, and the thread's text names no labels, so each such message is looked for in his sent mail by its own
Message-ID, a search whose listing names ids only. Anything else (no thread of its own, no message of his after it,
none in his sent mail, more than one) leaves the draft's point as it was, counted, and no thread is searched for.
Workspace-mcp 2.1.0 writes a thread as `Thread ID`, `Subject` and `Messages` lines, then `=== Message N ===` blocks of
headers, a blank line and the body (format "text"). His message's words are kept up to the quoted or forwarded
history; every other message is a pointer (the thread, its place, its Message-ID), never its words. Nothing here
writes.
"""

from __future__ import annotations

import html
import importlib.util
import re
import sys
from datetime import datetime, timezone
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

sys.dont_write_bytecode = True  # an installed plugin must stay byte-identical; Muse verifies its bundle

URL = "http://localhost:8765/mcp"  # where synthesis-meeting-transcripts' launcher serves the connector
CLIENT = Path(__file__).resolve().parents[2] / "synthesis-meeting-transcripts" / "optional-workspace-mcp" / "mcp_client.py"
HEADER = re.compile(r"^(From|Date|Reply-To|To|Cc|Message-ID|In-Reply-To|References|Subject): ?(.*)$")
NOT_PRESENT = "[not present in Gmail response]"
STARTS = re.compile(r"^=== Message (\d+) ===$")
LISTED_THREAD = re.compile(r"^\s*Thread ID: (\S+)\s*$", re.M)  # a search result's line naming its message's thread
MESSAGE_ID = re.compile(r"[^\s\"<>()]+@[^\s\"<>()]+")  # one a Gmail search can name exactly
# Where his own words end: a quote's attribution, a quoted line, Outlook's original-message block, Gmail's and Apple
# Mail's forwarded-message lines. What follows them is someone else's.
HISTORY = re.compile(r"^\s*(?:>|-{2,}\s*Original Message\s*-{2,}\s*$|-{2,}\s*Forwarded message\s*-{2,}\s*$|Begin forwarded message:\s*$)", re.I)


def parse(text: str) -> dict:
    """{"thread", "subject", "messages": [{"index", "from", "date", "to", "cc", "message_id", "in_reply_to",
    "references", "subject", "body"}]} from a thread as get_gmail_thread_content returns it."""
    lines, found, at = (text or "").split("\n"), {"thread": "", "subject": "", "messages": []}, 0
    while at < len(lines) and not STARTS.match(lines[at]):
        head = re.match(r"^(Thread ID|Subject): (.*)$", lines[at])
        if head:
            found["thread" if head.group(1) == "Thread ID" else "subject"] = head.group(2).strip()
        at += 1
    while at < len(lines):
        start = STARTS.match(lines[at])
        message = {"index": int(start.group(1)), "from": "", "date": "", "to": "", "cc": "", "message_id": "", "in_reply_to": "",
                   "references": "", "subject": found["subject"], "body": ""}
        at += 1
        while at < len(lines) and lines[at].strip():
            header = HEADER.match(lines[at])
            if header:
                key = header.group(1).lower().replace("-", "_")
                message[key] = "" if header.group(2).strip() == NOT_PRESENT else header.group(2).strip()
            at += 1
        body = []
        while at < len(lines) and not STARTS.match(lines[at]) and lines[at] != "--- ATTACHMENTS ---":
            body.append(lines[at])
            at += 1
        while at < len(lines) and not STARTS.match(lines[at]):  # the attachments listing is no part of the body
            at += 1
        message["body"] = "\n".join(body).strip()
        found["messages"].append(message)
    return found


def own_words(body: str) -> str:
    """His words in a message he sent: up to the history it carries (a quote's attribution or a quoted line, an
    original-message block, a forwarded message), which holds others' words."""
    lines = (body or "").split("\n")
    for i, line in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if (HISTORY.match(line) or re.match(r"^\s*On\s.+wrote:\s*$", line) or (re.match(r"^\s*On\s", line) and re.search(r"wrote:\s*$", nxt))
                or (re.match(r"^\s*From:\s", line) and any(re.match(r"^\s*Sent:\s", later) for later in lines[i + 1:i + 4]))):
            return "\n".join(lines[:i]).strip()
    return (body or "").strip()


def _text(markup: str) -> str:
    """A body's words, for comparing a draft with what was sent: tags out, entities read, spaces made one."""
    plain = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|h\d)>", "\n", markup or "")
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", plain)).split())


def _when(value: str) -> float:
    """Seconds since the epoch of a mail's Date header or an ISO time; 0 where it names none."""
    try:
        return parsedate_to_datetime(value).timestamp()
    except (TypeError, ValueError, IndexError):
        pass
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def is_draft(point: dict) -> bool:
    """A point of a Gmail draft the guard released: an email tool whose name says draft, with the call's input and the
    record of the draft it let through. A version he asked to change was never made, and is no draft in his mail."""
    tool = str(point.get("tool") or "")
    return (point.get("channel") == "email" and "draft" in tool.rsplit("__", 1)[-1].lower()
            and isinstance(point["shown"].get("input"), dict) and isinstance(point.get("draft"), dict))


def thread_of(point: dict) -> str:
    """The thread a draft was made in, as its own call names it; "" for one that names none, which is never guessed."""
    return str(point["shown"]["input"].get("thread_id") or "")


def fetch(thread: str, account: str, call) -> str:
    return call("get_gmail_thread_content", {"thread_id": thread, "user_google_email": account, "body_format": "text"})


def in_sent(message: dict, thread: str, account: str, call) -> bool:
    """Whether his sent mail holds a message of the thread: Gmail's own search for its Message-ID among his sent mail
    lists it in that thread. A message with no Message-ID a search can name is none it can prove sent."""
    ident = message["message_id"].strip().strip("<>")
    if not MESSAGE_ID.fullmatch(ident):
        return False
    listing = call("search_gmail_messages", {"query": f"in:sent rfc822msgid:{ident}", "user_google_email": account})
    return thread in LISTED_THREAD.findall(str(listing or ""))


def pairs(drafts: list, thread: dict, principal: set, sent) -> list:
    """For the drafts released into one thread, each (its point with what he sent, "") or (the point as it was, why). A
    message of his is one from one of his addresses (and the account the drafts were made in), dated at or after the
    first draft was made, that `sent(message)` finds in his sent mail. Each such message pairs with at most one draft,
    the last released before it, and a draft only with exactly one."""
    mine = {a.lower() for a in principal} | {str(d["shown"]["input"].get("user_google_email") or "").strip().lower() for d in drafts} - {""}
    times = [_when(d["draft"]["at"]) for d in drafts]
    order = sorted(range(len(drafts)), key=lambda i: (times[i], i))
    his = [m for m in thread["messages"] if parseaddr(m["from"])[1].lower() in mine and drafts and _when(m["date"]) >= min(times)]
    went = [m for m in his if sent(m)]
    owner = {id(m): [i for i in order if times[i] <= _when(m["date"])][-1] for m in went}  # the last draft released before it
    found = []
    for i, point in enumerate(drafts):
        own = [m for m in went if owner[id(m)] == i]
        if len(own) == 1:
            found.append((_paired(point, own[0], thread), ""))
            continue
        after = [m for m in his if _when(m["date"]) >= times[i]]
        found.append((point, "more than one message of his after the draft" if own else "no message of his after the draft"
                      if not after else "no message of his after the draft is in his sent mail" if not set(map(id, after)) & owner.keys()
                      else "his message after it pairs with a later draft"))
    return found


def pair(point: dict, thread: dict, principal: set, sent) -> tuple:
    """`pairs` for one draft: (its point with what he sent, "") or (the point as it was, why)."""
    return pairs([point], thread, principal, sent)[0]


def _paired(point: dict, message: dict, thread: dict) -> dict:
    """A draft's point with the message he sent from it; every other message of the thread a pointer in its context."""
    given = point["shown"]["input"]
    draft = given.get("body") or point["shown"]["text"]
    words = own_words(message["body"])
    others = [{"thread": thread["thread"], "message": m["index"], "message_id": m["message_id"]} for m in thread["messages"] if m is not message]
    sent = {"text": words, "input": None, "how": "by-hand", "ledger": None,
            "at": datetime.fromtimestamp(_when(message["date"]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "pointer": {"thread": thread["thread"], "message": message["index"], "message_id": message["message_id"]}}
    return {**point, "sent": sent, "lane": "principal", "context": [*point.get("context", []), *others],
            "response": "approved-unchanged" if _text(words) == _text(draft) else "edited-himself"}


def complete(points: list, call, principal: set) -> tuple:
    """(the points, each released Gmail draft paired with what he sent where that is proven, counts: threads read and
    not read, drafts paired, and why each other draft was not, a sent-mail search that failed among them). Each thread
    is read once, for every draft released into it from one account."""
    out, counts, threads = list(points), {}, {}

    def count(key: str, n: int = 1) -> None:
        counts[key] = counts.get(key, 0) + n
    for i, point in enumerate(points):
        if is_draft(point) and thread_of(point):
            threads.setdefault((point["shown"]["input"].get("user_google_email"), thread_of(point)), []).append(i)
        elif is_draft(point):
            count("drafts with no thread of their own")
    for (account, thread), members in threads.items():
        try:
            text = fetch(thread, account, call)
        except Exception:  # noqa: BLE001  the connector's own failure, whatever it is: these drafts stay as they were
            count("threads not read")
            continue
        count("threads read")
        try:
            found = pairs([points[i] for i in members], parse(text), principal, lambda message: in_sent(message, thread, account, call))
        except Exception:  # noqa: BLE001  the connector's own failure, whatever it is: these drafts stay as they were
            count("sent mail not read", len(members))
            continue
        for i, (point, why) in zip(members, found):
            out[i] = point
            count(why or "paired")
    return out, counts


def connector(url: str = URL):
    """A call of the workspace-mcp connector at `url`, through the meeting-transcripts skill's MCP client."""
    spec = importlib.util.spec_from_file_location("voice_mcp_client", CLIENT)
    if spec is None or not CLIENT.is_file():
        raise OSError(f"the workspace-mcp client is not at {CLIENT}")
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    return lambda tool, arguments: client.call_tool(tool, arguments, url, "voice_harvest.py")
