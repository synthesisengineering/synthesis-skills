# SPDX-License-Identifier: Apache-2.0
"""For each Gmail thread that holds an agent's draft, the message the principal sent from it, paired with the draft
he was shown.

An agent's Gmail draft is a version shown to the principal with a code; he then sends it himself, edited or not, so
what went out is in his mail, not on this Mac. This reads that thread through the workspace-mcp connector, the one
the harnesses use, and only threads holding a draft an agent made: the draft's own thread, or the thread of his sent
mail under the draft's subject from the draft's day. Workspace-mcp 2.1.0 writes a thread as `Thread ID`, `Subject`
and `Messages` lines, then `=== Message N ===` blocks of headers, a blank line and the body (format "text"). The first
message from one of the principal's addresses dated at or after the draft is what he sent: its words up to the
quoted history are kept, and every other message is kept as a pointer (the thread, its place, its Message-ID),
never its words. Nothing here writes, and a thread that cannot be read leaves the draft's point as it was.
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
THREAD_LINE = re.compile(r"^\s*Thread ID: (\S+)\s*$", re.M)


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
    """His words in a message he sent: up to the quoted history (a `On ... wrote:` line, an Outlook original-message
    block or a quoted line), which holds others' words."""
    lines = (body or "").split("\n")
    for i, line in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if (line.lstrip().startswith(">") or re.match(r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$", line, re.I)
                or re.match(r"^\s*On\s.+wrote:\s*$", line) or (re.match(r"^\s*On\s", line) and re.search(r"wrote:\s*$", nxt))
                or (re.match(r"^\s*From:\s", line) and any(re.match(r"^\s*Sent:\s", later) for later in lines[i + 1:i + 4]))):
            return "\n".join(lines[:i]).strip()
    return (body or "").strip()


def _text(markup: str) -> str:
    """A body's words, for comparing a draft with what was sent: tags out, entities read, spaces made one."""
    plain = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|h\d)>", "\n", markup or "")
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", plain)).split())


def _when(value: str) -> float:
    try:
        return parsedate_to_datetime(value).timestamp()
    except (TypeError, ValueError, IndexError):
        return 0.0


def _shown_at(point: dict) -> float:
    try:
        return datetime.fromisoformat(str(point["shown"]["at"]).replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError):
        return 0.0


def is_draft(point: dict) -> bool:
    """A point of a Gmail draft an agent made: an email tool whose name says draft, with the call's input."""
    tool = str(point.get("tool") or "")
    return point.get("channel") == "email" and "draft" in tool.rsplit("__", 1)[-1].lower() and isinstance(point["shown"].get("input"), dict)


def thread_of(point: dict, call) -> str:
    """The thread a draft is in: the one its call names, else the first thread of the principal's sent mail under the
    draft's subject from the draft's day; "" for none."""
    given = point["shown"]["input"]
    if given.get("thread_id"):
        return str(given["thread_id"])
    subject = str(given.get("subject") or "").replace('"', " ").strip()
    if not subject:
        return ""
    day = str(point["shown"]["at"])[:10].replace("-", "/")
    found = THREAD_LINE.search(call("search_gmail_messages", {"query": f'in:sent subject:"{subject}" after:{day}',
                                                              "user_google_email": given.get("user_google_email")}) or "")
    return found.group(1) if found else ""


def fetch(thread: str, account: str, call) -> str:
    return call("get_gmail_thread_content", {"thread_id": thread, "user_google_email": account, "body_format": "text"})


def pair(point: dict, thread: dict, principal: set) -> dict:
    """The draft's point with what he sent: the first message from one of his addresses dated at or after the draft.
    Every other message of the thread becomes a pointer in its context. With no such message it is returned as it was."""
    since, mine = _shown_at(point), {a.lower() for a in principal}
    for message in thread["messages"]:
        if parseaddr(message["from"])[1].lower() in mine and _when(message["date"]) >= since:
            his, draft = own_words(message["body"]), point["shown"]["input"].get("body") or point["shown"]["text"]
            others = [{"thread": thread["thread"], "message": m["index"], "message_id": m["message_id"]}
                      for m in thread["messages"] if m is not message]
            sent = {"text": his, "input": None, "how": "by-hand", "ledger": None,
                    "at": datetime.fromtimestamp(_when(message["date"]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "pointer": {"thread": thread["thread"], "message": message["index"], "message_id": message["message_id"]}}
            return {**point, "sent": sent, "lane": "principal", "context": [*point.get("context", []), *others],
                    "response": "approved-unchanged" if _text(his) == _text(draft) else "edited-himself"}
    return point


def complete(points: list, call, principal: set) -> tuple:
    """(the points with each Gmail draft paired with what he sent, counts of the threads read, not read and paired)."""
    out, counts = [], {}

    def count(key: str) -> None:
        counts[key] = counts.get(key, 0) + 1
    for point in points:
        if not is_draft(point):
            out.append(point)
            continue
        try:
            thread = thread_of(point, call)
            text = fetch(thread, point["shown"]["input"].get("user_google_email"), call) if thread else ""
        except Exception:  # noqa: BLE001  the connector's own failure, whatever it is: this draft stays as it was
            count("threads not read")
            out.append(point)
            continue
        if not thread:
            count("no thread found")
            out.append(point)
            continue
        count("threads read")
        paired = pair(point, parse(text), principal)
        if paired is not point:
            count("paired")
        out.append(paired)
    return out, counts


def connector(url: str = URL):
    """A call of the workspace-mcp connector at `url`, through the meeting-transcripts skill's MCP client."""
    spec = importlib.util.spec_from_file_location("voice_mcp_client", CLIENT)
    if spec is None or not CLIENT.is_file():
        raise OSError(f"the workspace-mcp client is not at {CLIENT}")
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    return lambda tool, arguments: client.call_tool(tool, arguments, url, "voice_harvest.py")
