"""Agent session transcripts, kept in one plain form for every harness (R1.3, R1.4, R9.2).

Claude Code, Codex and Muse each keep a session's record in their own folder and format. Claude Code deletes its
copies after `cleanupPeriodDays` (30 by default), Codex is moving its rollouts into a database, and Muse keeps an event
log, so the only full record of what was asked, decided and done can disappear or change shape. `export` copies each
session, incrementally, into <home>/sessions/<workspace>/<YYYY-MM>/<harness>-<session>/ as one JSON record per event:
the principal's prompts, replies, reasoning, tool calls and results, compactions, the models that answered. Secrets are
masked with the commit check's credential patterns, images are kept once as files named by their hash, and text a
harness repeats every turn is kept once. A native file is read only past the offset already exported. Only the
principal's own words are `user` records: a prompt one agent writes to another, or a command line hands a run
(`codex exec`, `claude -p`), is a `brief`, and an approval reviewer's
copy of the conversation is counted, not kept (R10.1). `sync` copies each workspace's conversation and tool calls into
that workspace's own sessions repo (R10.2, R10.3). Nothing here runs in a hook (R8.3): resume, handoff, checkpoints
and the rituals call it.
"""

from __future__ import annotations

import base64
import collections
import contextlib
import errno
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from synthesis import paths

SEGMENT_BYTES = 8_000_000  # a closed segment never changes, so a repository holding them stores each once
# Records keep the whole conversation (prompts, replies, reasoning, compactions); a tool's input or output, or injected
# text, longer than BLOB_CHARS keeps its first HEAD_CHARS in the record and the whole text once per workspace in
# blobs/<sha256>.txt. Measured over 14 days of this Mac's sessions (2026-10-30): injected text 38% and tool output 38%
# of the export, the conversation 5%, much of it repeated across sessions.
BLOB_CHARS, HEAD_CHARS = 2000, 1000
BLOB_KINDS = ("tool_result", "tool_call", "system", "brief")
# What leaves the Mac (R10.3, ruled 2026-10-30): the conversation and each tool call. Tool output, injected text, long
# text and images stay in the local archive.
SYNC_KINDS = ("session", "meta", "user", "brief", "assistant", "reasoning", "compaction", "tool_call")
CLAUDE_WORKSPACE_KINDS = ("user", "brief", "system", "compaction", "tool_result")
GLOB = set("*?[")
INJECTED = ("<system-reminder>", "<command-", "<local-command-", "<task-notification>", "<ci-monitor-event>",
            "<environment_context>", "<user_instructions>", "# AGENTS.md instructions", "<permissions instructions>",
            # measured 2026-10-30 among records filed as prompts: automations, harness context and UI events
            "<heartbeat>", "<recommended_plugins>", "<external_codex_apps", "<in-app-browser-context", "<hook_prompt",
            "<user_action>", "<scheduled-task", "<skill>", "<create-pr-command>", "[Request interrupted by user",
            "<bash-")  # what the harness keeps of a command run in its bash mode, and of its output
AGENT_WRITTEN = ("<cross-session-message", "<agent-message")  # another session's or an agent's message arrives as a prompt
# What the principal typed arrives in more shapes than a plain user row (measured 2026-11-13 on thirty days of Claude
# Code transcripts, each row given to this reader: 2,749 plain prompts were filed as the principal's, and 578 other things typed were
# not). A slash command that reaches the agent opens with its message, then its name and arguments; a command to
# the harness (`/model`) opens with its name and is no prompt. A system reminder can stand before the typed words in one block.
SLASH = re.compile(r"\s*<command-message>.*?</command-message>\s*<command-name>\s*(/[^\s<]+)\s*</command-name>(?:\s*<command-args>(.*?)</command-args>)?", re.S)
REMINDED = re.compile(r"((?:\s*<system-reminder>.*?</system-reminder>)+)\s*(.*)", re.S)
OWN_TAGS = ("<pasted_content", "<command-message>", "<system-reminder>")  # what a typed prompt can open with
MIME = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp", "application/pdf": "pdf"}
# Claude Code rows that only repeat or instrument what other rows hold: request copies, file backups, sync markers.
CLAUDE_SKIP = {"api-request", "api-request-blob", "api-request-shape", "file-history-snapshot", "file-history-delta",
               "bridge-session", "atis-latch", "last-prompt", "artifact-comment-monitor", "artifact-autoreact-ledger"}
ACTIVE_PROJECT = re.compile(r"Active project: ([A-Za-z0-9][A-Za-z0-9._-]*)")
# Where the session-start hook's own text arrives: Claude Code's hook attachments, or a message that starts with the
# hook's first line (Codex's developer message). Any other text that merely quotes the line names no project.
HOOK_SOURCES = ("hook_additional_context", "hook_success")


def root() -> Path:
    return paths.sessions()


_SECRETS: list = []


def mask(text: str) -> str:
    """Whatever the commit check refuses as a credential, replaced by its kind and a hash prefix, so two copies of
    one secret can still be matched without either being readable: the check's own patterns, the principal's tier-0
    list loaded as the check loads it, private keys (whole, or a header with its body, as in JSON text) and bearer
    tokens. Masking with exactly what the check stops keeps a sessions repo's commits clean (2026-10-30: a quoted
    `sk-ant-api` pattern, matched only by the tier-0 list, stopped the first sync)."""
    from synthesis import commit_check
    if not _SECRETS:
        try:
            policy = commit_check.load_policy(paths.config()) or {}  # None where the config names no policy
        except (commit_check.Refused, OSError, ValueError) as exc:  # named and not read: what it would hide cannot be masked
            raise ValueError(f"the commit policy the config names cannot be read ({exc}), so what its tier-0 list hides cannot be "
                             "masked and nothing is written") from None
        _SECRETS.append(("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----[\s\S]{40,}?"
                                                   r"-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----")))
        _SECRETS.append(("private key", re.compile(r"(?<=PRIVATE KEY-----)(?:\\[nr]|\s)+[A-Za-z0-9+/]{40,}={0,2}")))
        _SECRETS.extend(commit_check.key_patterns(policy))
        _SECRETS.append(("bearer token", re.compile(r"(?i)(?<=bearer )[A-Za-z0-9._~+/-]{20,}=*")))

    def redacted(name: str, found: str) -> str:
        return f"[redacted {name} {hashlib.sha256(found.encode('utf-8')).hexdigest()[:12]}]"

    def encoded(run) -> str:  # one that holds a credential goes whole: the check reads what it decodes to
        held = commit_check.decoded(run.group(0).encode()).decode("utf-8", "replace")
        return run.group(0) if held == run.group(0) or mask(held) == held else redacted("encoded credential", run.group(0))
    for name, rx in _SECRETS:
        text = rx.sub(lambda m: redacted(name, m.group(0)), text)
    return re.sub(commit_check.ENCODED.pattern.decode(), encoded, text)


def _clean(value):
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    return value


def _injected(text: str) -> bool:
    return text.lstrip().startswith(INJECTED)


def _prompt(s: "_Session", at, body: dict, sidechain: bool = False):
    """A prompt as the record it really is: the principal's words, an agent's brief, or a reviewer's copy."""
    if s.meta.get("role") == "reviewer":  # Codex's approval reviewer is handed the whole conversation to judge
        s.skipped["reviewer's copy of the conversation"] += 1
        return None
    began = s.trigger in ("exec", "guardian_review") if s.trigger else s.meta.get("unattended")  # the turn's own word, else the session's
    agent = sidechain or s.meta.get("role") == "subagent" or began or body.get("text", "").lstrip().startswith(AGENT_WRITTEN)
    return {"at": at, "kind": "brief" if agent else "user", **body}


def _workspaces() -> list:
    """Every workspace folder (config `workspace_roots`, default ~/workspaces/*)."""
    found = []
    for pattern in paths.config().get("workspace_roots") or ["~/workspaces/*"]:
        base = Path(os.path.expanduser(pattern))
        found += [f for f in (base.parent.glob(base.name) if GLOB & set(base.name) else [base]) if f.is_dir()]
    return found


def workspace_of(cwd: str) -> str:
    """The name of the workspace folder that holds cwd, or "other"."""
    here = os.path.realpath(os.path.expanduser(cwd or "~"))
    return next((f.name for f in _workspaces() if paths.inside(here, os.path.realpath(f))), "other")


def workspace_named(encoded: str) -> str:
    """The workspace of a Claude Code project folder, whose name is the start folder with every character other
    than a letter or digit turned into '-'; matched against each workspace, longest first, never decoded."""
    best = ("", "other")
    for f in _workspaces():
        enc = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(f))
        if (encoded == enc or encoded.startswith(enc + "-")) and len(enc) > len(best[0]):
            best = (enc, f.name)
    return best[1]


def _iso(value) -> str:
    """ISO-8601 UTC from an ISO string, or from epoch seconds, milliseconds or microseconds."""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)) and value:
        seconds = value / 1e6 if value > 1e14 else value / 1e3 if value > 1e11 else value
        return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")
    return ""


class _Session:
    """One native transcript's export state: where its records go, what was already read and kept."""

    def __init__(self, harness: str, native: Path, session: str, dry: bool = False):
        self.harness, self.native, self.session, self.dry = harness, native, session, dry  # dry: write nothing
        self.file = root() / ".state" / f"{harness}-{re.sub(r'[^A-Za-z0-9._-]', '_', session)}.json"
        s = paths.read_json(self.file)
        self.offset, self.seq, self.segment = s.get("offset", 0), s.get("seq", 0), s.get("segment", 1)
        self.folder = Path(s["folder"]) if s.get("folder") else None
        self.seen, self.meta = set(s.get("seen", [])), s.get("meta", {})
        self.model, self.turn, self.trigger, self.lines = s.get("model", ""), s.get("turn", []), s.get("trigger"), []
        self.skipped = collections.Counter(self.meta.get("skipped", {}))
        self.cwd, self.roots = str(s.get("cwd") or ""), None  # where the session's calls run; the projects folders, found once
        self.again = None  # reading the session again: what the archive already holds, each record counted (`read_again`)
        self.calls, self.scripts = set(), set()  # this reading's call ids, and those of Codex code-mode scripts (never kept)
        self.absent = s.get("absent", 0)  # numbers below `seq` that another Mac gave to records this archive does not hold (`seed`)

    def seed(self) -> None:
        """Begin from the copy another Mac synced. Where this Mac's archive holds nothing of the session and a
        workspace's sessions repo, cloned here, holds it, the session is filed where that Mac filed it, the copy's
        records under the numbers they were given there, and the transcript is then read from its start as
        `read_again` reads it: what the copy holds is passed over. What it does not hold (what a tool printed, text
        a harness injected, whatever today's reader files besides) takes numbers past every number that Mac had
        given when it synced (its `next`, or its `records` where a copy is older), never one it gave to a record the
        copy does not hold; `meta.json` says from which number on the numbers are this Mac's own (`own_from`). A
        citation of the conversation or of a tool call then names the same record on every Mac, one of a record the
        copy never held names none here and `no_record` says why, and one of a number this Mac gave is said to be
        this Mac's (`given_here`). The copy taken is the one in the workspace and month this Mac places the session
        in, where one is; otherwise the first other. A dry session (`peek`) reads the copy and writes nothing
        (2026-11-13: a Mac with no archive numbered each session anew from the harness's transcript, and every
        citation written elsewhere named another record there; then, two reviews: numbering went on from the
        copy's last number, which that Mac had given to records the copy does not hold, and a stale copy in
        another workspace's repo was taken by name)."""
        if any(self.folder.glob("transcript-*.jsonl")):
            return
        placed = (self.folder.parent.parent.name, self.folder.parent.name)  # the workspace and month this Mac files it in
        copies = sorted(((workspace, found.parent) for workspace, repo in repos().items()
                         for found in repo.glob(f"*/{self.folder.name}/meta.json")),
                        key=lambda pair: (pair[0] != placed[0], pair[1].parent.name != placed[1], pair[0], pair[1].parent.name))
        for workspace, copy in copies:
            held = records(str(copy))
            numbers = [rec["seq"] for rec in held if isinstance(rec.get("seq"), int) and not isinstance(rec.get("seq"), bool)]
            if not numbers:
                continue
            theirs = paths.read_json(copy / "meta.json")
            given = [n for n in (theirs.get("next"), theirs.get("records")) if isinstance(n, int) and not isinstance(n, bool)]
            start = max([max(numbers) + 1, *given[:1]])  # past every number that Mac had given when it synced
            self.folder = root() / workspace / copy.parent.name / copy.name
            segments = sorted(copy.glob("transcript-*.jsonl"))
            if not self.dry:
                self.folder.mkdir(parents=True, exist_ok=True)
                for segment in segments:
                    (self.folder / segment.name).write_bytes(segment.read_bytes())
            self.seq, self.segment, self.absent = start, max(1, len(segments)), start - len(set(numbers))
            projects = theirs.get("projects")
            self.meta["projects"] = [name for name in projects if isinstance(name, str)] if isinstance(projects, list) else []
            self.meta["numbers_from"] = {"workspace": workspace, "records": len(set(numbers)), "last": max(numbers), "own_from": start,
                                         "copies": len(copies)}
            self.read_again(held)
            return

    def read_again(self, held: list | None = None) -> None:
        """Begin at the transcript's start as a first reading would, keeping the numbers already given: a record the
        archive holds is passed over by `emit`, and one it does not hold takes a number past the archive's own last
        (or past the state's count, where that is further). No line the archive holds is changed, so a number names
        its record for good (2026-11-13: a rebuild numbered each session anew, and of 373 record numbers that project
        records cite, 157 would have named another record). A held record is matched as today's reader would write
        it (`_as_today`), so a secret pattern added since does not make it new; and the next number is read from the
        archive, so a write cut short after its lines and before its state neither numbers two records alike nor
        drops one (the first review of 5.17.0). `held`: the records to match, where they are not this archive's
        (a copy another Mac synced, read by `seed`)."""
        if held is None:
            self.seq = max(self.seq, self.held() + 1)  # a torn last line is taken off first
            held = records(str(self.folder))
        self.again = collections.Counter()
        self.workspace_sources, self.workspace_events = {}, set()
        for rec in reversed(held):
            key = _same(_as_today(rec, self.folder))
            self.again[key] += 1
            if self.harness == "claude-code":
                if isinstance(rec.get("workspace"), dict) and isinstance(rec.get("workspace_event_id"), str):
                    self.workspace_events.add(rec["workspace_event_id"])
                elif rec.get("kind") in CLAUDE_WORKSPACE_KINDS and "workspace" not in rec:
                    # Decreasing counts during replay select the original occurrence, even for identical records.
                    self.workspace_sources[key, self.again[key]] = rec.get("seq")
        if self.harness == "claude-code":
            self.meta.pop("last_claude_workspace", None)  # the first row on a rebuild has no preceding observation
        self.offset, self.seen, self.turn, self.trigger, self.model, self.cwd = 0, set(), [], None, "", ""
        self.skipped = collections.Counter()

    def wrote(self, rec: dict) -> None:
        """A session belongs to each project whose folder a tool call of it writes into (2026-11-13: of 147 sessions
        that had, 134 named no project: the session-start hook's line and the board's live project were the only
        sources). The files a call writes are read with the guard's readers: a file tool's targets, and what a shell
        line writes, which Claude Code keeps as an object and Codex as text or as JSON text with its working
        directory. A project is a folder that holds its CONTEXT.md. Reading a project's files tags nothing. A shell
        line the reader cannot read adds nothing and is counted, as is a call that raises. A Codex code-mode script (its
        `exec` tool's custom call) is JavaScript, never read as a shell line: what its patches and commands wrote is read
        from their own events (`nested`)."""
        from synthesis import guards
        tool, given, ident = str(rec.get("tool") or ""), rec.get("input"), str(rec.get("id") or "")
        if ident:
            self.calls.add(ident)
            if ident in self.scripts:
                return
        try:
            if isinstance(given, str) and given.lstrip().startswith("{"):  # Codex's own tools keep a call's arguments as JSON text
                try:
                    given = json.loads(given)
                except ValueError:
                    pass
            cwd, unread = (str(given.get("workdir") or "") if isinstance(given, dict) else "") or self.cwd or os.sep, []
            if tool in guards.FILE_TOOLS:  # Codex's patch tool keeps its patch as text
                targets = guards._file_targets(tool, given if isinstance(given, dict) else {"input": given} if isinstance(given, str) else {})
            elif guards.shell_tool(tool):
                line = given if isinstance(given, str) else guards.shell_command(given) if isinstance(given, dict) else ""
                targets = guards._shell_writes(line, cwd, unread) if line else []
            else:
                return
            self.skipped["a tool call whose written files could not be read"] += bool(unread)
            self._tag(targets, cwd)
        except Exception:  # noqa: BLE001  the export goes on: a line no reader was written for is no reason to lose a session
            self.skipped["a tool call whose written files could not be read"] += 1

    def nested(self, item) -> None:
        """What a call a code-mode script made wrote, from Codex's `item_completed` event of it: a patch's paths and where it
        moves a file, or what its command line writes in its own folder. A direct call's event, which carries the call's
        id, was read with its call."""
        from synthesis import guards
        if not isinstance(item, dict) or item.get("type") not in ("FileChange", "CommandExecution") or str(item.get("id") or "") in self.calls:
            return
        try:
            cwd, unread, changes = str(item.get("cwd") or "") or self.cwd or os.sep, [], item.get("changes")
            if item["type"] == "FileChange":
                targets = list(changes) + [c["move_path"] for c in changes.values() if isinstance(c, dict) and isinstance(
                    c.get("move_path"), str)] if isinstance(changes, dict) else []
            else:
                line = guards.shell_command({"command": item["command"]}) if item.get("command") else ""
                targets = guards._shell_writes(line, cwd, unread) if line else []
            self.skipped["a tool call whose written files could not be read"] += bool(unread)
            self._tag(targets, cwd)
        except Exception:  # noqa: BLE001  as for a call: an event no reader was written for is no reason to lose a session
            self.skipped["a tool call whose written files could not be read"] += 1

    def _tag(self, targets: list, cwd: str) -> None:
        """The session belongs to each project a target lies in: a folder under a knowledge root's projects that holds its CONTEXT.md."""
        from synthesis import project
        if self.roots is None:
            self.roots = [os.path.realpath(root / "projects") for root in project.roots()]
        for target in targets:
            real = os.path.realpath(os.path.join(cwd, os.path.expanduser(str(target))))
            for root in self.roots:
                name, _, rest = real[len(root) + 1:].partition(os.sep) if real.startswith(root + os.sep) else ("", "", "")
                if (rest and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) and os.path.isfile(os.path.join(root, name, "CONTEXT.md"))
                        and name not in self.meta.setdefault("projects", [])):  # a project is a folder that holds its CONTEXT.md
                    self.meta["projects"].append(name)

    def once(self, rec: dict):
        """A record whose content was already kept for this session is counted, not kept again."""
        key = hashlib.sha256(json.dumps([rec.get("kind"), rec.get("source"), rec.get("text"), rec.get("data")],
                                        sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]
        if key in self.seen:
            self.skipped["duplicate"] += 1
            return None
        self.seen.add(key)
        return rec

    def mirrored(self, text: str, source: str) -> bool:
        """Whether a prompt is the harness's other copy of a turn already kept: Codex writes a turn as a response item
        and again as a UI event, side by side. The same words from the same source are a turn of their own, and so
        are the same words once a turn began, a session line was written or the agent did anything: each clears
        what is remembered here (2026-11-12: a second `Yes.` was removed as a copy of the first, and then one kept
        only as a UI event as a copy of an earlier turn's response item, so nothing listed it among what was typed)."""
        key = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]
        if self.turn[:1] == [key] and self.turn[1] != source and self.turn[2]:
            self.turn[2] -= 1
            return True
        self.turn = [key, source, self.turn[2] + 1 if self.turn[:2] == [key, source] else 1]
        return False

    def content(self, value) -> dict:
        """A tool result's or message's text and media: text blocks joined, base64 media written once as files."""
        blocks = [{"type": "text", "text": value}] if isinstance(value, str) else value if isinstance(value, list) else []
        texts, media = [], []
        for b in blocks:
            if not isinstance(b, dict):
                continue
            src = b.get("source") if isinstance(b.get("source"), dict) else {}
            url = b.get("image_url") if isinstance(b.get("image_url"), str) else ""
            if b.get("type") in ("image", "document") and src.get("type") == "base64":
                media.append(self.media(src.get("data", ""), src.get("media_type", "")))
            elif url.startswith("data:") and ";base64," in url:  # Codex carries screenshots as data URLs
                mime, data = url[5:].split(";base64,", 1)
                media.append(self.media(data, mime))
            elif "text" in b:
                texts.append(str(b.get("text") or ""))
        out = {"text": "\n".join(texts)}
        return {**out, "media": media} if media else out

    def media(self, data: str, mime: str) -> dict:
        try:
            raw = base64.b64decode(data, validate=False)
        except (ValueError, TypeError):
            return {"type": mime, "error": "undecodable"}
        digest = hashlib.sha256(raw).hexdigest()
        name = f"media/{digest}.{MIME.get(mime, 'bin')}"
        target = self.folder / name
        if not self.dry and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(f".{target.name}.{os.getpid()}")
            tmp.write_bytes(raw)
            os.replace(tmp, target)
        return {"file": name, "type": mime, "bytes": len(raw)}

    def blob(self, body: str) -> str:
        """The whole text, once per workspace, named by its hash; the record keeps the name."""
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        target = self.folder.parent.parent / "blobs" / digest[:2] / f"{digest}.txt"
        if not self.dry and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(f".{target.name}.{os.getpid()}")
            tmp.write_text(body, encoding="utf-8")
            os.replace(tmp, target)
        return digest

    def emit(self, rec: dict | None) -> None:
        if rec is None:
            return
        text = str(rec.get("text") or "")
        if rec.get("kind") in ("assistant", "reasoning", "tool_call", "tool_result", "compaction"):
            self.turn = []  # the agent answered or acted: the same words after this are another prompt, never a copy
        if rec.get("kind") == "system" and (rec.get("source") in HOOK_SOURCES or text.lstrip().startswith("Local time:")):
            for found in ACTIVE_PROJECT.findall(text):  # the session-start hook names the project the session works on
                if found not in self.meta.setdefault("projects", []):
                    self.meta["projects"].append(found)
        if rec.get("kind") == "tool_call":
            self.wrote(rec)
        if rec.get("at"):
            self.meta.setdefault("started", rec["at"])
            self.meta["last"] = rec["at"]
        rec = _clean({k: v for k, v in rec.items() if v not in (None, "", [], {})})
        if rec.get("kind") in BLOB_KINDS:
            rec = _blobbed(rec, self.blob)
        line = json.dumps({"seq": self.seq, **rec}, ensure_ascii=False, default=str)
        if self.again is not None:
            key = _same(json.loads(line))  # as the archive would hold it
            remaining = self.again[key]
            event = rec.get("workspace_event_id")
            if remaining > 0:  # held already, under the number it was given
                self.again[key] -= 1
                if not isinstance(event, str) or not event or event in self.workspace_events:
                    return
                original = self.workspace_sources.get((key, remaining))
                if type(original) is not int or not 0 <= original < self.seq or not isinstance(rec.get("workspace"), dict):
                    return
                # Attach a new observation to the old citation without repeating its text or replacing its bytes.
                line = json.dumps({"seq": self.seq, "kind": "meta", "source": "claude_workspace",
                                   "source_kind": rec["kind"], "source_seq": original, "at": rec.get("at"),
                                   "workspace_event_id": event, "workspace": rec["workspace"]}, ensure_ascii=False)
            if isinstance(event, str):
                self.workspace_events.add(event)
        self.lines.append(line + "\n")
        self.seq += 1

    def held(self) -> int:
        """The number of the last record the archive holds for this session, -1 for none; the session goes on in the
        segment that record is in. A copy cut after it appended and before its state was saved left records the
        state does not count (2026-11-12, a review: the next run appended them again under the same numbers): where
        this is more than the state counts, the export reads the session again (`read_again`), which passes over
        what is held by what it is (the first review of 5.17.0: counted off instead, records were dropped). Cut
        inside a line, it left part of a record: that part is taken off, so the next record does not join it. A
        whole line no reader can parse, or whose number is no whole number, stays, and the count goes on from before
        it."""
        for file in sorted(self.folder.glob("transcript-*.jsonl"), reverse=True):
            with file.open("rb" if self.dry else "rb+") as f:
                size, step = f.seek(0, os.SEEK_END), 1 << 16
                while size:
                    start = max(0, size - step)
                    f.seek(start)
                    tail = f.read()
                    whole = tail[:tail.rfind(b"\n") + 1]
                    if len(whole) < len(tail):
                        size -= len(tail) - len(whole)
                        size = size if self.dry else f.truncate(size)
                    lines = whole.split(b"\n")
                    for line in reversed(lines if not start else lines[1:]):  # read from mid-file, the first is part of a line
                        try:
                            number = json.loads(line)["seq"]
                        except (ValueError, KeyError, TypeError):
                            continue
                        if not isinstance(number, int) or isinstance(number, bool):  # a number written as words is none (a review: "40" was read as 40)
                            continue
                        self.segment = max(self.segment, int(file.stem.rsplit("-", 1)[1]))
                        return number
                    if not start:
                        break
                    step *= 8
        return -1

    def flush(self, offset: int) -> int:
        """Append the kept records, rotating segments, then record how far the native file was read and the next
        number to give (`next` in `meta.json`, which a Mac that begins the session from a synced copy numbers past).
        What the archive already holds was passed over as it was read (`read_again`, which `export_file` turns to
        wherever the archive is ahead of the state), so nothing is dropped here by count (the first review of
        5.17.0: a count taken after a reading again dropped records the archive did not hold)."""
        written = 0
        while self.lines:
            target = self.folder / f"transcript-{self.segment:04d}.jsonl"
            size, batch = target.stat().st_size if target.exists() else 0, []
            while self.lines and (not size or size + len(self.lines[0]) <= SEGMENT_BYTES):
                size += len(self.lines[0])
                batch.append(self.lines.pop(0))
            if batch:
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("a", encoding="utf-8") as out:
                    out.writelines(batch)
                written += len(batch)
            if self.lines:
                self.segment += 1
        self.offset = offset
        self.meta.update({"harness": self.harness, "session": self.session, "native": str(self.native),
                          "records": self.seq - self.absent, "next": self.seq, "skipped": dict(self.skipped), "updated": _iso(time.time()),
                          "segments": self.segment})
        if self.folder:
            paths.write_json(self.folder / "meta.json", self.meta)
        paths.write_json(self.file, {"offset": self.offset, "seq": self.seq, "segment": self.segment,
                                     "folder": str(self.folder or ""), "seen": sorted(self.seen), "meta": self.meta,
                                     "model": self.model, "turn": self.turn, "trigger": self.trigger, "cwd": self.cwd,
                                     "absent": self.absent})
        return written


def _same(rec: dict) -> str:
    """What a record is, apart from its number and whatever else a reader may come to note beside it: its kind, its
    time, its words or its call, and where it comes from (the first review of 5.17.0: two notes of one time, a title
    and a setting, were one record, and a rebuild filed the title twice and the setting never). What a note carries
    is left out, as a reader may come to keep more of it. Filed under another kind, the same words are another
    record."""
    return hashlib.sha256(json.dumps([rec.get(key) for key in ("kind", "at", "text", "text_blob", "tool", "input", "input_blob", "source")],
                                     sort_keys=True, default=str).encode("utf-8")).hexdigest()[:24]


def _blobbed(rec: dict, keep) -> dict:
    """A record as the archive holds it: a text or a call longer than BLOB_CHARS kept whole by `keep`, which names it,
    and its first HEAD_CHARS in the record."""
    for field in ("text", "input"):
        value = rec.get(field)
        body = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False) if value is not None else ""
        if len(body) > BLOB_CHARS:
            rec[field], rec[f"{field}_blob"], rec[f"{field}_chars"] = body[:HEAD_CHARS], keep(body), len(body)
    return rec


def _as_today(rec: dict, folder) -> dict:
    """A held record as today's reader would write it: masked by today's patterns, and a long text read back whole from
    its blob, masked and kept again as `emit` keeps it (named by its hash, and written nowhere). A record whose whole
    text is not here (a copy synced from another Mac keeps no blob) is matched as it is held."""
    rec = _clean(dict(rec))
    for field in ("text", "input"):
        digest = rec.get(f"{field}_blob")
        blob = Path(folder).parent.parent / "blobs" / str(digest)[:2] / f"{digest}.txt" if digest and folder else None
        try:
            body = mask(blob.read_text(encoding="utf-8")) if blob else None
        except (OSError, UnicodeError):
            body = None
        if body is not None:
            rec.pop(f"{field}_blob", None)
            rec.pop(f"{field}_chars", None)
            rec[field] = body
    return _blobbed(rec, lambda body: hashlib.sha256(body.encode("utf-8")).hexdigest()) if rec.get("kind") in BLOB_KINDS else rec


# --- the harnesses --------------------------------------------------------------------------------------------


def _machine(part: dict) -> bool:
    """A row or an attachment the principal cannot have typed, by the approval reader's own test (`approvals._prompt`):
    a flag that says the harness wrote it, the tool call it came from, or an origin that is not a person. A meta
    row, a sub-agent's and a compaction's summary have records of their own and are told apart before this."""
    from synthesis import approvals
    origin = part.get("origin")
    flags = [k for k in approvals.NOT_TYPED if k not in ("isMeta", "isSidechain", "isCompactSummary")] + ["sourceToolUseID"]
    return any(part.get(k) for k in flags) or (isinstance(origin, dict) and origin.get("kind") != "human")


def _reminded(text: str) -> tuple:
    """(the reminders a block opens with, what follows them). A reminder that shows a file can hold the tag's own
    closing text: where a closing tag follows with no opening one before it, the reminder ends there."""
    found = REMINDED.match(text)
    lead, rest = (found.group(1), found.group(2)) if found else ("", text)
    while lead:
        close, opened = rest.find("</system-reminder>"), rest.find("<system-reminder>")
        if close < 0 or 0 <= opened < close:
            break
        lead, rest = lead + rest[:close + 18], rest[close + 18:]
    return lead, rest


def _typed(s: "_Session", at, block: dict, agent: bool, machine: bool = False):
    """The records of one block that neither a compaction nor a meta row holds: the principal's prompt; or the
    command as typed, with any words beside it, for a slash command that reaches the agent; or a system reminder
    and then what was typed after it, as two records; or a system record, where the whole block is the harness's
    or the row is one the principal cannot have typed."""
    text = block.get("text") or ""
    if machine and not text.lstrip().startswith(AGENT_WRITTEN):
        yield s.once({"at": at, "kind": "system", **s.content([block])})
        return
    lead, rest = _reminded(text) if block.get("type", "text") == "text" else ("", text)
    command = SLASH.match(rest)
    if lead and (command or rest.strip() and not _injected(rest)):
        yield s.once({"at": at, "kind": "system", "text": lead.strip()})
    elif lead or not command and _injected(text):
        yield s.once({"at": at, "kind": "system", **s.content([block])})
        return
    if command:  # the same command typed again is another prompt: a prompt is never dropped as a copy
        args, after = command.group(2), rest[command.end():].strip()
        said = " ".join(filter(None, [command.group(1), (args or "").strip()]))
        yield _prompt(s, at, {"text": said + (("\n" if args is not None else " ") + after if after else "")}, agent)
    else:
        yield _prompt(s, at, {"text": rest.strip()} if lead else s.content([block]), agent)


def _queued(a: dict, row: dict) -> list:
    """The blocks of a queued command that is a prompt typed while a turn ran: its mode is `prompt`, neither it nor
    its row is meta or one the principal cannot have typed, and its origin is `human`, or is not given and the
    text does not open with a tag of the harness's (a CI event has no origin; a paste and a slash command are the
    principal's, and another agent's message goes on to be a brief). Nothing for a task's notification, every other
    queued command and a prompt with nothing in it."""
    prompt = a.get("prompt")
    if (a.get("type") != "queued_command" or a.get("commandMode") != "prompt" or a.get("isMeta") or row.get("isMeta")
            or _machine(a) or _machine(row)):
        return []
    blocks = [{"type": "text", "text": prompt}] if isinstance(prompt, str) else prompt if isinstance(prompt, list) else []
    blocks = [b for b in blocks if isinstance(b, dict) and (str(b.get("text") or "").strip() or b.get("type") in ("image", "document"))]
    opens = [str(b.get("text") or "").lstrip() for b in blocks]
    if a.get("origin") is None and any(t.startswith("<") and not t.startswith((*OWN_TAGS, *AGENT_WRITTEN)) for t in opens):
        return []
    return blocks


def _claude(row: dict, s: _Session):
    cwd = row.get("cwd")
    observe = (row.get("type") == "user" and not row.get("isSidechain") and "subagents" not in s.native.parts
               and row.get("sessionId") == s.native.stem  # the desktop archive prefixes the id, its native rows do not
               and isinstance(cwd, str) and bool(cwd))
    for rec in _claude_records(row, s):
        if observe and rec:
            observe = False
            previous = s.meta.get("last_claude_workspace", {})
            workspace = {"cwd": cwd}
            mode = row.get("permissionMode")
            if isinstance(mode, str) and mode:
                workspace["permissionMode"] = mode
            # Sparse rows report no new mode. Annotating a normal record preserves every existing citation number.
            if previous.get("cwd") != cwd or ("permissionMode" in workspace and previous != workspace):
                s.meta["last_claude_workspace"] = rec["workspace"] = workspace
                rec["workspace_event_id"] = row.get("uuid")
        yield rec


def _claude_records(row: dict, s: _Session):
    t, at = row.get("type"), row.get("timestamp")
    s.cwd = row.get("cwd") if isinstance(row.get("cwd"), str) and row.get("cwd") else s.cwd
    if t in ("user", "assistant"):
        msg = row.get("message") if isinstance(row.get("message"), dict) else {}
        content = msg.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content if isinstance(content, list) else []
        if t == "assistant":
            s.model = msg.get("model") or s.model
            for b in blocks:
                kind = b.get("type")
                if kind == "text":
                    yield {"at": at, "kind": "assistant", "text": b.get("text"), "model": s.model}
                elif kind == "thinking":
                    yield {"at": at, "kind": "reasoning", "text": b.get("thinking")}
                elif kind == "redacted_thinking":
                    yield {"at": at, "kind": "reasoning", "redacted": True}
                elif kind == "tool_use":
                    yield {"at": at, "kind": "tool_call", "id": b.get("id"), "tool": b.get("name"), "input": b.get("input")}
            return
        for b in blocks:
            kind = b.get("type")
            if kind == "tool_result":
                yield {"at": at, "kind": "tool_result", "id": b.get("tool_use_id"), "error": bool(b.get("is_error")),
                       **s.content(b.get("content"))}
            elif kind in ("text", "image", "document"):
                if row.get("isCompactSummary") or row.get("isMeta"):
                    who = "compaction" if row.get("isCompactSummary") else "system"
                    rec = {"at": at, "kind": who, **s.content([b])}
                    yield s.once(rec) if who == "system" else rec
                else:  # a sub-agent's prompts (isSidechain) are written by the agent that started it
                    yield from _typed(s, at, b, bool(row.get("isSidechain")) or row.get("entrypoint") == "sdk-cli",  # `claude -p`
                                      _machine(row) or any(isinstance(o, dict) and o.get("type") == "tool_result" for o in blocks))
    elif t == "system":
        sub = row.get("subtype")
        if sub == "compact_boundary":
            yield {"at": at, "kind": "compaction", "data": row.get("compactMetadata")}
        else:
            yield s.once({"at": at, "kind": "system", "source": sub,
                          "text": row.get("content") or json.dumps(row.get("hookInfos") or row.get("error") or "")})
    elif t == "attachment":
        a = row.get("attachment") if isinstance(row.get("attachment"), dict) else {}
        typed = _queued(a, row)
        when = a.get("timestamp") if isinstance(a.get("timestamp"), str) and a.get("timestamp") else at  # when it was typed
        for block in typed:  # a prompt typed while a turn ran is here and in no user row (measured: 0 of 513 in both)
            yield from _typed(s, when, block, bool(row.get("isSidechain")) or row.get("entrypoint") == "sdk-cli")
        if typed:
            return
        body = a.get("content") or a.get("text") or a.get("prompt") or {k: v for k, v in a.items() if k != "type"}
        yield s.once({"at": at, "kind": "system", "source": a.get("type"),
                      "text": body if isinstance(body, str) else json.dumps(body, default=str)})
    elif t in CLAUDE_SKIP:
        s.skipped[t] += 1
    else:  # titles, agent names, PR and artifact links, modes, cost totals, queued prompts
        yield s.once({"at": at, "kind": "meta", "source": t,
                      "data": {k: v for k, v in row.items() if k not in ("type", "sessionId", "timestamp")}})


def _codex_workspace(p: dict) -> dict:
    """Use the same projection for an archived transition and a fresh native observation."""
    workspace = {k: p[k] for k in ("cwd", "workspace_roots") if k in p}
    policies = {k: p[k] for k in ("permission_profile", "sandbox_policy", "approval_policy") if k in p}
    if policies:
        workspace["policy_sha256"] = hashlib.sha256(json.dumps(policies, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    profile = p.get("permission_profile")
    fs = profile.get("file_system") if isinstance(profile, dict) else None
    if isinstance(fs, dict) and isinstance(fs.get("entries"), list):
        workspace["write_entries"] = [e["path"] for e in fs["entries"] if isinstance(e, dict) and e.get("access") == "write" and "path" in e]
    return workspace


def _codex(row: dict, s: _Session):
    t, at, p = row.get("type"), row.get("timestamp"), row.get("payload") if isinstance(row.get("payload"), dict) else {}
    kind = p.get("type")
    if t in ("session_meta", "turn_context") and isinstance(p.get("cwd"), str) and p["cwd"]:
        s.cwd = p["cwd"]
    if t == "session_meta":
        sub = p.get("source", {}).get("subagent") if isinstance(p.get("source"), dict) else None
        if isinstance(sub, dict):  # a child thread: Codex's approval reviewer ("guardian") or a spawned agent
            s.meta["role"] = "reviewer" if sub.get("other") == "guardian" else "subagent"
            s.meta["parent"] = p.get("parent_thread_id") or (sub.get("thread_spawn") or {}).get("parent_thread_id")
        if p.get("source") == "exec":  # `codex exec`: its prompt comes from a command line, a script's or another agent's
            s.meta["unattended"] = True
        elif isinstance(p.get("source"), str):  # continued from another source (`cli`): what is typed from here is the person's
            s.meta.pop("unattended", None)
        s.trigger, s.turn = "", []  # a new run of the session: the turn before it is over, with its word for how it began and its copies
        yield {"at": at, "kind": "session", "data": {k: p[k] for k in ("id", "cwd", "originator", "cli_version", "source",
                                                                       "parent_thread_id", "model_provider", "git") if k in p}}
        if p.get("instructions"):
            yield s.once({"at": at, "kind": "system", "source": "instructions", "text": p["instructions"]})
    elif t == "turn_context":
        s.model = p.get("model") or s.model
        if isinstance(p.get("cwd"), str) and p["cwd"]:
            # Preserve a return to an earlier workspace too. The usual once() records each distinct value only once.
            workspace = _codex_workspace(p)
            if s.meta.get("last_codex_workspace") != workspace:
                s.meta["last_codex_workspace"] = workspace
                yield {"at": at, "kind": "meta", "source": "workspace", "turn_id": p.get("turn_id"), "data": workspace}
        yield s.once({"at": at, "kind": "meta", "source": "turn_context", "data": {
            k: p[k] for k in ("model", "effort", "approval_policy", "sandbox_policy", "cwd", "summary") if k in p}})
    elif t == "response_item" and kind == "message":
        body = s.content(p.get("content"))
        text = body["text"]
        if p.get("role") == "assistant":
            yield {"at": at, "kind": "assistant", **body, "model": s.model}
        elif p.get("role") == "user" and not _injected(text):
            yield None if s.mirrored(text, "item") else _prompt(s, at, body)
        else:
            yield s.once({"at": at, "kind": "system", "source": p.get("role"), **body})
    elif t == "response_item" and kind == "reasoning":
        summary = "\n".join(str(x.get("text") or "") for x in p.get("summary") or [] if isinstance(x, dict))
        s.skipped["encrypted reasoning"] += bool(p.get("encrypted_content"))
        yield {"at": at, "kind": "reasoning", "text": summary} if summary else None
    elif t == "response_item" and kind and kind.endswith("_output"):
        out = p.get("output")
        out = out.get("content") if isinstance(out, dict) and "content" in out else out
        yield {"at": at, "kind": "tool_result", "id": p.get("call_id"),
               **(s.content(out) if isinstance(out, (str, list)) else {"text": json.dumps(out, default=str)})}
    elif t == "response_item" and kind and kind.endswith("_call"):
        if kind == "custom_tool_call" and p.get("name") == "exec":  # a code-mode script: JavaScript, never a shell line
            s.scripts.add(str(p.get("call_id") or p.get("id") or ""))
        yield {"at": at, "kind": "tool_call", "id": p.get("call_id") or p.get("id"), "tool": p.get("name") or kind,
               "input": p.get("arguments") or p.get("input") or p.get("action")}
    elif t == "event_msg" and kind == "user_message":
        text = str(p.get("message") or "")
        yield None if not text or _injected(text) or s.mirrored(text, "event") else _prompt(s, at, {"text": text})
    elif t == "event_msg" and kind == "task_started":  # a turn begins, and may say how: `composer` for what a person typed, `exec` for a command line
        said = p.get("turn_attribution")  # a turn that says nothing is read by the session line, never by the turn before
        s.trigger, s.turn = str(said.get("turn_trigger") or "") if isinstance(said, dict) else "", []  # and no prompt before it is its copy
        s.skipped["event_msg:task_started"] += 1
    elif t == "event_msg" and kind == "item_completed":  # what a call a code-mode script made wrote; the archive keeps no copy
        s.nested(p.get("item"))
        s.skipped["event_msg:item_completed"] += 1
    elif t == "compacted":
        s.skipped["compaction history items"] += len(p.get("replacement_history") or [])
        yield {"at": at, "kind": "compaction", "text": p.get("message")}
    else:  # UI events that repeat the items above, token counters, world-state snapshots
        s.skipped[f"{t}:{kind}" if kind else str(t)] += 1


def _muse(row: dict, s: _Session):
    for frame in [row] + [c for c in row.get("children") or [] if isinstance(c, dict)]:
        at, kind = _iso(frame.get("recorded_at")), frame.get("payload_type")
        pl = frame.get("payload") if isinstance(frame.get("payload"), dict) else {}
        ev = pl.get("event") if isinstance(pl.get("event"), dict) else {}
        what = ev.get("kind")
        if kind == "runtime.session.metadata":
            yield {"at": at, "kind": "session", "data": pl.get("record")}
        elif kind == "runtime.user_intent.accepted":  # every prompt (113 in one session); only 13 were also displayed
            text = "\n".join(str(c.get("text") or "") for m in pl.get("model_messages") or [] if isinstance(m, dict)
                             for c in m.get("content") or [] if isinstance(c, dict) and c.get("kind") == "text")
            yield _prompt(s, at, {"text": text}) if text and not _injected(text) else None
        elif kind == "runtime.session" and what == "assistant_message_committed":
            yield {"at": at, "kind": "assistant", "text": ev.get("text"), "model": s.model}
        elif kind == "runtime.session" and what == "reasoning_committed":
            s.skipped["encrypted reasoning"] += bool(ev.get("encrypted_content"))
            yield {"at": at, "kind": "reasoning", "text": ev.get("text")} if ev.get("text") else None
        elif kind == "runtime.session" and what == "assistant_tool_calls_committed":
            for call in ev.get("tool_calls") or []:
                yield {"at": at, "kind": "tool_call", "id": call.get("call_id"), "tool": call.get("name"), "input": call.get("args")}
        elif kind == "runtime.session" and what == "tool_result_batch_committed":
            for result in ev.get("results") or []:
                yield {"at": at, "kind": "tool_result", "id": result.get("tool_call_id"), "text": result.get("text")}
        elif kind == "runtime.session" and what == "model_completed":
            s.model = ev.get("model") or s.model
        elif kind == "runtime.session" and what == "context_compaction_installed":
            yield {"at": at, "kind": "compaction", "text": (ev.get("replacement") or {}).get("text")}
        else:
            s.skipped[f"{kind}:{what}" if what else str(kind)] += 1


ADAPTERS = {"claude-code": _claude, "codex": _codex, "muse": _muse}


def _identity(harness: str, native: Path) -> str:
    """A session's name: Codex's thread, Muse's session folder, Claude Code's file (a sub-agent's under its parent
    session's). A session of the desktop app's agent mode is named with its own `local_<session>` folder before
    that, so it is never taken for a CLI session that has the same file name (the review of 5.18.0)."""
    if harness == "codex":
        return native.stem[-36:]
    if harness == "muse":  # a sub-agent's record sits in a folder of its own under its session's subagent/
        return f"{native.parents[2].name}-agent-{native.parent.name}" if native.parent.parent.name == "subagent" else native.parent.name
    parts = native.parts  # a subagent's record sits under its parent session's subagents/ folder
    own = f"{parts[parts.index('subagents') - 1]}-{native.stem}" if "subagents" in parts else native.stem
    local = next((part for part in parts if part.startswith("local_")), "") if "local-agent-mode-sessions" in parts else ""
    return f"{local}-{own}" if local else own


def _place(harness: str, native: Path, session: str) -> tuple:
    """The session's folder and working folder, from where and when it began: the first rows that name a folder and
    a time. A sub-agent belongs to the workspace its parent ran in, wherever it then worked."""
    cwd, when, parent = "", "", ""
    with native.open("rb") as f:
        for raw in f.readlines(2_000_000)[:400]:
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            frames = [row] + [c for c in row.get("children") or [] if isinstance(c, dict)] if isinstance(row, dict) else []
            for fr in frames:
                pl = fr.get("payload") if isinstance(fr.get("payload"), dict) else {}
                rec = pl.get("record") if isinstance(pl.get("record"), dict) else {}
                cwd = cwd or fr.get("cwd") or pl.get("cwd") or rec.get("cwd") or rec.get("workspace_root") or ""
                when = when or _iso(fr.get("timestamp") or fr.get("recorded_at") or pl.get("timestamp"))
                parent = parent or pl.get("parent_thread_id") or ""
            if cwd and when:
                break
    month, workspace = (when or _iso(native.stat().st_mtime))[:7], workspace_of(cwd) if cwd else "other"
    if harness == "claude-code" and "projects" in native.parts:  # filed under the folder the session started in
        named = workspace_named(native.parts[native.parts.index("projects") + 1])
        workspace = named if named != "other" and ("subagents" in native.parts or workspace == "other") else workspace
    elif harness == "muse" and native.parent.parent.name == "subagent":  # its own record seldom names one: its parent's does
        try:
            named = _place(harness, native.parents[2] / "session.jsonl", session)[0].parts[-3]
        except OSError:  # the parent's record is gone or closed: the sub-agent's own decides
            named = "other"
        workspace = named if named != "other" else workspace
    elif harness == "codex" and workspace == "other" and parent:
        folder = paths.read_json(root() / ".state" / f"codex-{parent}.json").get("folder")
        workspace = Path(folder).parts[-3] if folder else workspace
    return root() / workspace / month / f"{harness}-{session}", cwd


def export_file(harness: str, native: Path, project: str = "", again: bool = False) -> int:
    """Copy what the native transcript gained since the last export; returns how many records were kept. With
    `again`, a session the archive holds is read from its start under today's reader, and only what the archive
    does not hold is kept, after the numbers it has given. It reads the session again on its own wherever the
    archive holds more than the state counts, and where the harness rewrote its transcript smaller."""
    s, end = _gained(harness, Path(native), project, again)
    return 0 if end is None else s.flush(end)


def _gained(harness: str, native: Path, project: str = "", again: bool = False, dry: bool = False) -> tuple:
    """(the session with what its native transcript gained since the last export read into it, how far that was read),
    and None for how far where it gained nothing. A `dry` reading writes nothing."""
    s = _Session(harness, native, _identity(harness, native), dry)
    if again and s.folder:
        s.read_again()
    size = native.stat().st_size
    if size < s.offset and s.folder:  # the harness rewrote the file: read it again, passing over what is held (a review: all of it was filed twice)
        s.read_again()
        s.skipped["rewritten"] += 1
    elif size < s.offset:
        s.offset = 0
    if size == s.offset and not project:
        return s, None
    if not s.folder:
        s.folder, s.meta["cwd"] = _place(harness, native, s.session)
        if harness == "claude-code" and "subagents" in native.parts:  # its prompts are the parent agent's briefs
            s.meta.update(role="subagent", parent=s.session[:-len(native.stem) - 1])  # the parent's own name
        elif harness == "muse" and native.parent.parent.name == "subagent":  # Muse's names no parent: the folder it is in does
            s.meta.update(role="subagent", parent=native.parents[2].name)
        s.seed()  # the numbers another Mac gave it, where a cloned sessions repo holds the session
    if s.again is None and s.held() + 1 > s.seq:  # the archive is ahead of the state: a write cut short after its lines, or a state lost
        s.read_again()
    if project and project not in s.meta.setdefault("projects", []):
        s.meta["projects"].append(project)
    adapter, end = ADAPTERS[harness], s.offset
    with native.open("rb") as f:
        f.seek(s.offset)
        for raw in f:
            if not raw.endswith(b"\n"):
                break  # a line still being written: the next export reads it whole
            end += len(raw)
            try:
                row = json.loads(raw)
            except ValueError:
                s.skipped["unreadable line"] += 1
                continue
            for rec in adapter(row, s) if isinstance(row, dict) else ():
                s.emit(rec)
    s.meta["models"] = sorted(set(s.meta.get("models", [])) | ({s.model} if s.model else set()))
    return s, end


def _uncopied(name: str, native, exc: Exception, at: str) -> dict:
    """What is kept of a transcript that could not be copied: where it is, when that was tried and why it failed."""
    return {"native": str(native), "at": at, "reason": f"{name}: not exported ("
            + (str(exc) if isinstance(exc, OSError) else f"{type(exc).__name__}: {exc}") + ")"}


def natives(days: float = 0, unread: list | None = None) -> list:
    """(harness, path) for every native transcript, or those changed in the last `days` days. What the search cannot
    read is not passed over (2026-11-12: with a harness's transcript folder closed to it, a run found nothing to
    copy and stamped complete): a folder it cannot list goes into `unread` as (harness, folder, why), and a
    transcript it can name and not look at is returned, so that its copy fails by name. The desktop app's agent-mode
    sessions are read as Claude Code's, from their own folders, and a folder on the way to them that cannot be
    listed is in `unread` too; so are those of each other Claude account's folder the config names (C2), and a config
    whose Claude homes cannot be read is in `unread` as the config file."""
    since, found, absent = time.time() - days * 86400 if days else 0, [], (FileNotFoundError, NotADirectoryError)
    for harness, base in [(h, b) for h, b in paths.transcript_roots().items() if h != "dsh"]:  # dsh's: approvals' alone (C9)
        pattern = {"claude-code": "*/**/*.jsonl", "codex": "**/rollout-*.jsonl", "muse": "*/*/*/*"}[harness]
        extra = {"codex": [base.parent / "archived_sessions"]}.get(harness, [])
        if harness == "claude-code":  # the desktop app's agent-mode sessions, and any folder on the way that cannot be listed
            closed = [] if unread is not None else None
            extra = paths.desktop_agent_roots(closed)
            try:  # every Claude home's but the one this process's harness names, which is `base`
                extra += [home / "projects" for home in paths.claude_dirs(paths.config(), strict=True) if home / "projects" != base]
            except (OSError, ValueError) as exc:
                closed = (closed or []) + [(str(paths.config_file()), f"the Claude homes it names cannot be read ({exc})")]
            if unread is not None:
                unread.extend((harness, folder, why) for folder, why in closed)
        for b in [base, *extra]:  # Codex moves archived ones; the desktop app's agent-mode sessions keep their own folders
            def shut(exc, harness=harness):  # a folder that is not there holds no transcript
                unread.extend([] if isinstance(exc, absent) else [(harness, str(exc.filename), exc.strerror or str(exc))])
            for top, dirs, _ in os.walk(b, onerror=shut) if unread is not None else ():
                if harness == "muse" and top.count(os.sep) - str(b).count(os.sep) >= 3:
                    dirs.clear()  # a Muse session's own folder is looked into, never listed
            try:
                named = [p / "session.jsonl" if harness == "muse" else p for p in b.glob(pattern)]
                agents = list(b.glob("*/*/*/*/subagent")) if harness == "muse" else []  # its sub-agents, a folder each
            except OSError:  # the folder above cannot be searched, and the walk has said so
                named, agents = [], []
            for folder in agents:  # listed as the walk lists a folder: one closed to it is named, never passed over
                try:
                    named += [p / "session.jsonl" for p in folder.iterdir()]
                except OSError as exc:
                    if unread is not None:
                        shut(exc)
            for p in named:
                try:  # journal.jsonl is a Claude Code workflow's run journal, not a conversation
                    seen = p.stat()  # is_file answers False where it cannot look (Python 3.14): the error is what names it
                    kept = p.name != "journal.jsonl" and stat.S_ISREG(seen.st_mode) and seen.st_mtime >= since
                except OSError as exc:  # named and closed to a look: its copy says why; one removed meanwhile is no transcript
                    kept = not isinstance(exc, absent)
                found += [(harness, p)] if kept else []
    return found


@contextlib.contextmanager
def _writer(wait: bool):
    """One writer of the archive and the sessions repos at a time on a Mac: two sessions resuming or handing off
    together would otherwise append the same records twice or collide in a repo's index. Yields None while held,
    else why not."""
    try:  # beside the archive, so a rebuild's move never takes it along
        held = (paths.home() / "sessions.lock").open("a")
    except OSError as exc:  # Codex's sandbox may write only the board: the archive is read as it is, plus peek()
        yield f"not exported: {exc}"
        return
    with held:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            yield "not exported: another export is running, so the archive is read as it is"
            return
        yield None


def export(days: float = 0, only: str = "", wait: bool = True, rebuild: bool = False, scheduled: bool = False) -> list:
    """Export every native transcript changed in the last `days` days (all when 0); `only` names one session.
    Without `wait` a busy archive is read as it is. `scheduled` marks the run as the schedule's own. `rebuild`
    reads every transcript again from its start under today's reader and keeps what the archive does not hold,
    after the numbers it has given: no line it holds is changed, and a session whose transcript is gone stays as
    it is (until 5.17.0 a rebuild moved the archive aside and numbered every session anew)."""
    with _writer(wait) as busy:
        if busy:
            return [busy]
        return _export(0 if rebuild else days, only, scheduled, again=rebuild)


def _export(days: float, only: str, scheduled: bool = False, again: bool = False) -> list:
    """Every run, a sync's too, leaves a stamp, the doctor's heartbeat for the scheduled export: a run that found
    nothing new still ran, and a transcript a run could not copy is named there, with why and when, until a run
    copies it (2026-11-12: every copy was refused and the doctor answered ok), as is a folder the search could not
    list, until a run of everything lists it. A transcript that a run of everything no longer finds can never be
    copied: the stamp says since when, and only the principal clears it (`lost`; the same day: a harness removed a
    transcript whose copy had failed, and the next run stamped complete). A run the schedule itself made
    (`scheduled`) is marked as that, and the mark stays through other runs: the doctor knows the schedule by it."""
    from synthesis import board
    stamp = root() / ".state" / "export.json"
    last, now = paths.read_json(stamp), datetime.now().astimezone().isoformat(timespec="seconds")
    ran = now if scheduled else last.get("scheduled")
    report, failed, tried, waiting, unread = [], [], set(), dict(last.get("uncopied") or {}), []
    for harness, native in natives(days, unread):
        session = _identity(harness, native)
        if only and only not in (session, native.stem, str(native)):
            continue
        tried.add(f"{harness} {session}")
        live = board.load(native.stem) if harness == "claude-code" else board.load(session)
        try:
            kept = export_file(harness, native, getattr(live, "project", "") or "", again)
        except Exception as exc:  # unreadable, or a row of a shape the adapter does not expect: named, and the run goes on
            waiting[f"{harness} {session}"] = _uncopied(f"{harness} {session}", native, exc, now)
            failed.append(waiting[f"{harness} {session}"]["reason"])
            report.append(failed[-1])
            continue
        waiting.pop(f"{harness} {session}", None)  # copied, whichever run this is
        if kept:
            report.append(f"{harness} {session}: {kept} record(s)")
    shut = {f"{harness} {folder}": why for harness, folder, why in unread}  # what the search could not list may hold any transcript
    if not (days or only):  # a run of everything: a folder it listed, or that is no longer there, is not waiting
        waiting = {name: entry for name, entry in waiting.items() if not entry.get("folder") or name in shut}
    for name, why in shut.items():
        failed.append(f"{name}: not exported (cannot be listed: {why})")
        waiting[name] = {"native": name.partition(" ")[2], "at": now, "reason": failed[-1], "folder": True}
        report.append(failed[-1])
    blind = {name.partition(" ")[0] for name in shut}  # a harness with a folder not listed was not looked through: none of its own is gone
    for name, entry in waiting.items() if not (days or only) else ():  # a run of everything looked wherever a harness keeps one
        if name not in tried and name.partition(" ")[0] not in blind and not os.path.exists(entry["native"]):
            entry.setdefault("gone", now)
            report.append(f"{name}: not copied before its transcript was removed (its copy last failed {entry['at'][:16]}); "
                          f"what it held is not in the archive, and `synthesis sessions export --lost {name.partition(' ')[2]}` clears it "
                          "once the principal accepts that")
    if waiting:
        last.update(failed=len(waiting), reason=(failed or [entry["reason"] for entry in waiting.values()])[0], uncopied=waiting)
    else:
        last = {"complete": now}
    try:
        paths.write_json(stamp, {**last, "exported": now, **({"scheduled": ran} if ran else {})})
    except OSError as exc:  # an archive that cannot be written is read as it is, as a busy one is
        return [f"not exported: {exc}"] + report
    return report


def lost(session: str) -> str:
    """Clear a transcript the stamp names as never copied, once it is gone, and keep what was lost in
    `.state/lost.jsonl`. One still where a run looks, or perhaps in a folder a run cannot list, is not lost. Only
    the principal can accept a loss: this clears on their code for that transcript and otherwise asks for it, whoever
    calls and from any terminal (5.22.1: a terminal on the input and no harness in the environment are an agent's to fake)."""
    from synthesis import approvals
    with _writer(True) as busy:
        stamp = root() / ".state" / "export.json"
        last = paths.read_json(stamp)
        waiting = dict(last.get("uncopied") or {})
        names = [name for name, entry in waiting.items() if not entry.get("folder") and session in (name, name.partition(" ")[2])]
        if busy or len(names) != 1:
            raise ValueError(busy or f"{session!r} names {len(names)} of the transcripts the export could not copy: "
                             + (", ".join(sorted(waiting)) or "none is recorded"))
        entry, (harness, _, sid), unread = waiting.pop(names[0]), names[0].partition(" "), []
        there = [str(p) for h, p in natives(0, unread) if h == harness and _identity(h, p) == sid] + (
            [entry["native"]] if os.path.exists(entry["native"]) else [])
        if there:
            raise ValueError(f"{names[0]} is not lost: its transcript is at {there[0]}, and `synthesis sessions export "
                             f"--session {sid}` copies it or says why it cannot")
        shut = [folder for h, folder, _ in unread if h == harness]  # where it may still be was not looked through
        if shut:
            raise ValueError(f"{names[0]} is not known to be lost: {shut[0]} cannot be listed, and its transcript may be there")
        said = f"{names[0]}, whose copy last failed {entry['at'][:16]} ({entry['reason']})"
        why = []  # read, never spent: a shell writes nothing sealed, and the same loss is the same whenever it is accepted
        if not approvals.granted("sessions-lost", names[0], {"session_id": paths.session_id()}, why):
            code = approvals.request("sessions-lost", names[0], f"accept the transcript of {names[0]} as lost")
            if why:
                raise approvals.Unverified(approvals.unbacked(why[0], code))
            raise PermissionError(f"{said} was never copied, and its transcript is gone. Only the principal can accept that "
                                  f"what it held is lost. Show them this and ask them to type {approvals.how(code)}. Then run "
                                  "the identical command again.")
        with (stamp.parent / "lost.jsonl").open("a", encoding="utf-8") as kept:
            kept.write(json.dumps({"transcript": names[0], **entry, "cleared": datetime.now().astimezone().isoformat(timespec="seconds")}) + "\n")
        rest = {"failed": len(waiting), "reason": next(iter(waiting.values()))["reason"], "uncopied": waiting} if waiting else {}
        paths.write_json(stamp, {**{k: v for k, v in last.items() if k in ("exported", "complete", "scheduled")}, **rest})
        return f"cleared: {said}. What it held is not in the archive; {stamp.parent / 'lost.jsonl'} keeps the loss on record"


def behind(workspace: str, day: str, waiting: dict) -> list:
    """The transcripts not copied (`waiting`) that may hold what was typed in a workspace on a day, each as it was named
    (2026-11-12: one whose copy had failed lay outside the days the listing exports, so the listing of that day held
    none of its prompts and the day closed clean). One filed under another workspace holds nothing of this one's;
    one last written before the day began holds nothing typed on it; a sub-agent's or a reviewer's holds an agent's
    briefs, never the principal's words; one that is gone may have held anything written until a run found it gone;
    a folder that could not be listed may hold a transcript of any workspace, written on any day."""
    start, found = datetime.fromisoformat(day).timestamp(), []
    for name, entry in waiting.items():
        kept = _Session(name.partition(" ")[0], Path(entry["native"]), name.partition(" ")[2])
        try:
            written = os.path.getmtime(entry["native"])
        except OSError:
            written = datetime.fromisoformat(entry["gone"]).timestamp() if entry.get("gone") else time.time()
        briefed = "-agent-" in kept.session or kept.meta.get("role") in ("subagent", "reviewer")
        if entry.get("folder") or written >= start and not briefed and (not kept.folder or kept.folder.parts[-3] == workspace):
            found.append(f"{entry['reason']} (last tried {entry['at'][:16]})")
    return found


# --- reading what was kept ------------------------------------------------------------------------------------


def catalog(workspace: str = "", project: str = "", local_only: bool = False) -> list:
    """Every session's meta, newest first: this Mac's archive, then sessions other Macs synced into the workspace
    sessions repos that this Mac has cloned."""
    pattern = f"{workspace or '*'}/*/*/meta.json"
    found = [dict(paths.read_json(m), folder=str(m.parent)) for m in root().glob(pattern)]
    if not local_only:
        have = {(m.get("harness"), m.get("session")) for m in found}
        for ws, repo in repos().items():
            for m in repo.glob("*/*/meta.json") if not workspace or ws == workspace else ():
                meta = dict(paths.read_json(m), folder=str(m.parent), synced=ws)
                found += [meta] if (meta.get("harness"), meta.get("session")) not in have else []
    found = [m for m in found if not project or project in m.get("projects", [])]
    return sorted(found, key=lambda m: m.get("last", ""), reverse=True)


def _archived_records(folder: str, kinds: tuple = ()):
    """Stream archive rows in filing order without opening a blob or reading a native transcript."""
    for segment in sorted(Path(folder).glob("transcript-*.jsonl")):
        with segment.open(encoding="utf-8") as source:  # U+2028 inside JSON is not a line ending
            for line in source:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict) and (not kinds or rec.get("kind") in kinds):
                    yield rec


def records(folder: str, kinds: tuple = (), whole: bool = False) -> list:
    """A session's records in order; `whole` puts each blob's full text back in place of its first characters."""
    return [_whole(rec, Path(folder)) if whole else rec for rec in _archived_records(folder, kinds)]


def _write_target(entry):
    """Project a Codex write target onto its path fields; a new target shape has no inferred path."""
    if isinstance(entry, str):
        return entry
    if not isinstance(entry, dict):
        return None
    kind = entry.get("type")
    if kind == "path" and isinstance(entry.get("path"), str):
        return {"type": kind, "path": entry["path"]}
    if kind == "special":
        value = entry.get("value")
        if isinstance(value, str):
            return {"type": kind, "value": value}
        if isinstance(value, dict) and isinstance(value.get("kind"), str):
            return {"type": kind, "value": {k: value[k] for k in ("kind", "subpath") if isinstance(value.get(k), str)}}
    return None


_UUID_PART = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_RESUMED_CODEX = re.compile(rf"rollout-[0-9T-]+-({_UUID_PART})_({_UUID_PART})\.jsonl")


def _resumed_thread(meta: dict) -> str:
    """An index hint for a continued Codex rollout. The archived headers establish ownership."""
    archive = meta.get("session")
    if meta.get("harness") != "codex" or not isinstance(archive, str) or not re.fullmatch(_UUID_PART, archive):
        return ""
    if meta.get("native"):
        match = _RESUMED_CODEX.fullmatch(Path(str(meta["native"])).name)
        return match[1] if match and match[2] == archive and match[1] != archive else ""
    thread = meta.get("codex_thread")  # a synced copy omits the local native path
    return thread if isinstance(thread, str) and thread != archive and re.fullmatch(_UUID_PART, thread) else ""


def workspace_archives(prefix: str) -> list:
    """Resolve a logical chat while keeping each physical rollout's own archive and record numbers."""
    available, continued, direct = [], {}, {}
    for meta in catalog():
        physical = meta.get("session", "")
        thread = _resumed_thread(meta)
        if thread and (thread.startswith(prefix) or physical.startswith(prefix)):
            headers = [r.get("data") for r in _archived_records(meta["folder"], ("session",))]
            if headers and meta.get("role") not in ("subagent", "reviewer") and all(
                    isinstance(h, dict) and h.get("id") == thread and not h.get("parent_thread_id")
                    and not (isinstance(h.get("source"), dict) and h["source"].get("subagent")) for h in headers):
                if thread.startswith(prefix):
                    continued.setdefault(thread, []).append(meta)
                    continue
                direct[physical] = thread
        available.append(meta)
    roots = {m.get("session") for m in available if m.get("harness") == "codex"}
    available.extend({"harness": "codex", "session": thread} for thread in continued if thread not in roots)
    matches = []
    for meta in find(prefix, available):
        key = meta["session"]
        parts = [meta] if meta.get("folder") else []
        if meta["harness"] == "codex":
            parts.extend(continued.get(key, []))
        matches.append((direct.get(key, key) if meta["harness"] == "codex" else key, parts))
    return matches


def workspace_history(meta: dict, thread: str = "") -> list:
    """Only the named session's recorded workspace facts and their citations, in event time."""
    harness, session = meta["harness"], meta["session"]
    if harness not in ("codex", "claude-code"):
        raise ValueError(f"Workspace history is not supported for {harness}.")
    rows = []
    thread = thread or session
    for rec in _archived_records(meta["folder"]):
        data = rec.get("data")
        if harness == "codex" and rec.get("kind") == "session" and isinstance(data, dict) and data.get("id") == thread:
            source, id_key, ident = "session_start", "", None
        elif harness == "codex" and rec.get("kind") == "meta" and rec.get("source") == "workspace":
            source, id_key, ident = "turn_context", "turn_id", rec.get("turn_id")
        elif harness == "codex" and rec.get("kind") == "meta" and rec.get("source") == "turn_context":
            source, id_key, ident = "legacy_turn_context", "", None
        elif harness == "claude-code":
            if rec.get("kind") == "meta" and rec.get("source") == "claude_workspace":
                original = rec.get("source_seq")
                if (rec.get("source_kind") not in CLAUDE_WORKSPACE_KINDS or type(original) is not int
                        or type(rec.get("seq")) is not int or not 0 <= original < rec["seq"]):
                    continue
                rec = {**rec, "seq": original}
            elif rec.get("kind") not in CLAUDE_WORKSPACE_KINDS:
                continue
            data = rec.get("workspace")
            source, id_key, ident = "user_row", "event_id", rec.get("workspace_event_id")
        else:
            continue
        if (not isinstance(data, dict) or not isinstance(data.get("cwd"), str) or not data["cwd"]
                or type(rec.get("seq")) is not int or rec["seq"] < 0):
            continue
        workspace = {"cwd": data["cwd"]}
        if source == "turn_context":
            roots, entries, digest = data.get("workspace_roots"), data.get("write_entries"), data.get("policy_sha256")
            if isinstance(roots, list) and all(isinstance(path, str) for path in roots):
                workspace["workspace_roots"] = roots
            if isinstance(entries, list):
                targets = [target for entry in entries if (target := _write_target(entry)) is not None]
                workspace["write_entries"] = targets
                if len(targets) != len(entries):
                    workspace["unrecognized_write_entries"] = len(entries) - len(targets)
            if isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest):
                workspace["policy_sha256"] = digest
        elif source == "user_row" and isinstance(data.get("permissionMode"), str):
            workspace["permissionMode"] = data["permissionMode"]
        row = {"harness": harness, "session": session, "seq": rec["seq"], "source": source, "workspace": workspace}
        if thread != session:
            row["thread"] = thread
        if isinstance(ident, str) and ident:
            row[id_key] = ident
        if _when(rec.get("at")):
            row["at"] = rec["at"]
        rows.append(row)
    detailed = {(r.get("at"), r["workspace"]["cwd"]) for r in rows if r["source"] == "turn_context"}
    history, previous_turn = [], ""
    for row in in_time(rows):
        cwd = row["workspace"]["cwd"]
        if row["source"] == "legacy_turn_context" and (cwd == previous_turn or (row.get("at"), cwd) in detailed):
            continue
        history.append(row)
        if row["source"] != "session_start":
            previous_turn = cwd
    return history


def _workspace_index(rows: list, value) -> int:
    segment, separator, number = str(value).rpartition("#")
    seq = int(number) if re.fullmatch(r"[0-9]{1,9}", number) else None
    matches = [i for i, row in enumerate(rows) if seq == row["seq"] and (not separator or segment == row["session"])]
    if len(matches) != 1:
        raise ValueError("Select distinct workspace observations. Each record number must occur once. "
                         "Use ARCHIVE#NUMBER when multiple archives contain that number.")
    return matches[0]


def workspace_comparison(rows: list, before, after, *, show_directories: bool = False) -> dict:
    """Compare only what the two native observations recorded, in their event order."""
    indices = [_workspace_index(rows, value) for value in (before, after)]
    citations = [str(value) if "#" in str(value) else int(value) for value in (before, after)]
    if indices[0] >= indices[1]:
        raise ValueError("Select two distinct workspace observations in event order.")
    first, last = (rows[i] for i in indices)
    if first["session"] != last["session"]:
        earlier, later = _when(first.get("at")), _when(last.get("at"))
        if (earlier is None or later is None or earlier.tzinfo is None or later.tzinfo is None or earlier >= later):
            raise ValueError("Two archives need distinct recorded times to order their workspace observations.")
    return _workspace_delta(first, last, citations, show_directories)


def _workspace_delta(first, last, citations, show_directories=False):
    left, right = first["workspace"], last["workspace"]
    fields = (["cwd", "workspace_roots", "write_entries", "policy_sha256"] if first["harness"] == "codex"
              else ["cwd", "permissionMode"])
    missing, changed = [], []
    for field in fields:
        if (any(field not in work or work[field] == "" for work in (left, right))
                or field == "write_entries" and any(work.get("unrecognized_write_entries") for work in (left, right))):
            missing.append(field)
        elif left[field] != right[field]:
            changed.append(field)
    result = "different" if changed else "incomplete" if missing else "match"
    comparison = {"session": first.get("thread", first["session"]), "harness": first["harness"],
                  "before": citations[0], "after": citations[1],
                  "compared": fields, "missing": missing, "changed": changed, "result": result}
    if show_directories:
        comparison["directories"] = {"before": left["cwd"], "after": right["cwd"]}
    return comparison


def _codex_recovery_turns(thread, archive):
    """Read this chat's local turn metadata, including repeated workspaces and unexported continuations."""
    store = paths.transcript_roots()["codex"].resolve(strict=True)
    pattern = re.compile(rf"rollout-[0-9T-]+-{thread}(?:_{_UUID_PART})?\.jsonl")

    def sources():
        files = {}
        for path in store.rglob(f"rollout-*-{thread}*.jsonl"):
            if not pattern.fullmatch(path.name) or path.resolve(strict=True) != path or not path.is_file():
                raise ValueError("Unrecognized local Codex rollout.")
            info = path.stat()
            files[path] = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        return files

    files, turns = sources(), []
    if (not isinstance(archive.get("native"), str) or Path(archive["native"]).resolve(strict=True) not in files
            or _identity("codex", Path(archive["native"])) != archive["session"]):
        raise ValueError("The selected archive needs its original local Codex rollout.")
    for native in files:
        owned = False
        with native.open("rb") as stream:
            for line in stream:
                if not line.endswith(b"\n"):
                    raise ValueError("A native rollout is still being written.")
                row = json.loads(line)
                if not isinstance(row, dict) or not isinstance(row.get("type"), str):
                    raise ValueError("Invalid native record.")
                p = row.get("payload")
                if row["type"] == "session_meta":
                    owned = (isinstance(p, dict) and p.get("id") == thread and p.get("session_id", thread) == thread
                             and not p.get("parent_thread_id") and not (isinstance(p.get("source"), dict)
                                                                      and "subagent" in p["source"]))
                if not owned:
                    raise ValueError("Cannot establish the owning Codex thread.")
                if row["type"] != "turn_context":
                    continue
                when = _when(row.get("timestamp"))
                if not isinstance(p, dict) or not when or not when.tzinfo or not isinstance(p.get("cwd"), str) or not p["cwd"]:
                    raise ValueError("Cannot order the native workspace observations.")
                workspace = _codex_workspace(p)
                if (not isinstance(p.get("approval_policy"), (str, dict)) or not p["approval_policy"]
                        or not isinstance(p.get("sandbox_policy"), dict) or not p["sandbox_policy"]):
                    workspace.pop("policy_sha256", None)
                roots = workspace.get("workspace_roots")
                if not isinstance(roots, list) or not all(isinstance(r, str) and os.path.isabs(r) for r in roots):
                    workspace.pop("workspace_roots", None)
                turns.append({"harness": "codex", "thread": thread, "session": _identity("codex", native),
                              "turn_id": p.get("turn_id"), "at": when, "workspace": workspace})
        if not owned:
            raise ValueError("Missing local Codex session header.")
    if sources() != files:
        raise ValueError("The native conversation changed during the read.")
    return sorted(turns, key=lambda t: t["at"])


def workspace_recovery(thread, archives, rows, *, before=None, receipt=None):
    """Prepare one private request or check its next native turn. Neither operation contacts a client."""
    if not re.fullmatch(_UUID_PART, thread) or (receipt is None) == (before is None):
        raise ValueError("Select one recovery operation with the complete Codex thread ID.")
    if receipt is not None:
        saved = json.loads(Path(receipt).read_text(encoding="utf-8"))
        before = saved.get("before") if isinstance(saved, dict) else None
    selected = rows[_workspace_index(rows, before)]
    owners = [a for a in archives if a["session"] == selected["session"] and a["harness"] == "codex"]
    if (len(owners) != 1 or selected.get("thread", selected["session"]) != thread
            or selected["source"] not in ("turn_context", "legacy_turn_context")
            or owners[0].get("role") in ("reviewer", "subagent") or owners[0].get("parent")):
        raise ValueError("Select a turn of the owning Codex chat before its workspace changed.")
    turns = _codex_recovery_turns(thread, owners[0])
    target = selected["workspace"]["cwd"]
    matches = [i for i, t in enumerate(turns) if t["session"] == selected["session"] and t["at"] == _when(selected.get("at"))
               and t["turn_id"] == selected.get("turn_id", t["turn_id"])
               and all(t["workspace"].get(k) == v for k, v in selected["workspace"].items())]
    prior = len(turns) - (2 if receipt is not None else 1)
    if len(matches) != 1 or matches[0] >= prior or turns[prior]["workspace"]["cwd"] == target:
        raise ValueError("The original turn and a later displaced workspace must both be present.")
    # Legacy archives keep the first observation of a directory. Use the actual last turn before it changed.
    end = matches[0]
    while end < prior and turns[end + 1]["workspace"]["cwd"] == target:
        end += 1
    original, current = turns[end], turns[prior]
    if selected["source"] == "turn_context" and original["workspace"] != turns[matches[0]]["workspace"]:
        raise ValueError("Select the last permission change before the move.")
    for turn in (original, current, turns[-1]):
        key = turn["turn_id"]
        if (not isinstance(key, str) or not key or sum(t["turn_id"] == key for t in turns) != 1
                or sum(t["at"] == turn["at"] for t in turns) != 1):
            raise ValueError("Recovery requires distinct, ordered native turn IDs.")
    if not Path(target).is_dir() or str(Path(target).resolve(strict=True)) != target or target == "/":
        raise ValueError("The exact original workspace must still exist.")

    def evidence(turn):
        work = turn["workspace"]
        if not work.get("policy_sha256") or not work.get("write_entries") or any(
                _write_target(entry) is None for entry in work["write_entries"]):
            raise ValueError("Native permission evidence is incomplete.")
        return {"turn_id": turn["turn_id"], "policy_sha256": work["policy_sha256"],
                "workspace_sha256": hashlib.sha256(json.dumps(work, sort_keys=True).encode()).hexdigest()}

    plan = {"result": "prepared", "before": f"{selected['session']}#{selected['seq']}",
            "original": evidence(original), "current": dict(evidence(current), cwd=current["workspace"]["cwd"]),
            "request": {"method": "thread/resume", "params": {"threadId": thread, "cwd": target}}}
    if receipt is None:
        return plan
    if plan != saved:
        raise ValueError("The saved request must match the chat and immediately precede one fresh turn.")
    return _workspace_delta(original, turns[-1], [original["turn_id"], turns[-1]["turn_id"]])


def resume_codex_workspace(thread: str, plan: dict, request) -> dict:
    """For the exclusive, initialized owner of an idle app-server thread. Never start a process or a turn."""
    if not re.fullmatch(_UUID_PART, thread) or not isinstance(plan, dict) or not isinstance(plan.get("before"), str):
        raise ValueError("The owner must select the exact chat and a prepared request.")
    found = workspace_archives(thread)
    if len(found) != 1 or found[0][0] != thread:
        raise ValueError("Cannot establish the owning thread.")
    archives = found[0][1]
    rows = in_time([row for archive in archives for row in workspace_history(archive, thread)])
    fresh = workspace_recovery(thread, archives, rows, before=plan["before"])
    if plan != fresh:
        raise ValueError("The prepared request changed or is stale.")
    reply = request("thread/read", {"threadId": thread, "includeTurns": True})
    live = reply.get("thread") if isinstance(reply, dict) else None
    turns = live.get("turns") if isinstance(live, dict) else None
    if (not isinstance(turns, list) or not turns or not isinstance(turns[-1], dict)
            or live.get("id") != thread or live.get("cwd") != fresh["current"]["cwd"]
            or live.get("status") != {"type": "idle"} or turns[-1].get("status") != "completed"
            or turns[-1].get("id") != fresh["current"]["turn_id"]):
        raise ValueError("The owner must confirm the same idle chat and last completed turn.")
    cwd = fresh["request"]["params"]["cwd"]
    reply = request("thread/resume", fresh["request"]["params"])
    live = reply.get("thread") if isinstance(reply, dict) else None
    if not isinstance(live, dict) or live.get("id") != thread or live.get("cwd") != cwd or reply.get("cwd") != cwd:
        raise ValueError("Unconfirmed resume. Inspect the owning client before another attempt.")
    return {"result": "awaiting_native_turn", "session": thread}


# `<session> #<seq>`, or a range of them, as a record cites what the principal typed. A dash joins on the line of
# the first number, and the range ends in a number of its own (2026-11-12: `c1 #2`, then the list item
# `- 2026-10-30 ...` under it, read as #2 to #2026), which carries its `#` unless the dash is tight (2026-11-13:
# `#12 — 2027 planning starts in January` read as #12 to #2027). A record's number has at most nine digits.
CITED = re.compile(r"(?<![\w.-])([A-Za-z0-9][\w.-]*)\s+#(\d{1,9})(?!\d)"
                   r"(?:(?:(?:-|–|—)#?|(?:[^\S\n]*(?:-|–|—)|\s*(?:to|through))\s*#)(\d{1,9})(?![-./:]?\d))?")
# A string as JSON writes one, and YAML between double quotes. One left open runs to the end of its line, so a torn
# line is read once (2026-11-13: tried again from each escaped quote after it, a quarter of a megabyte took minutes).
STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"?')
RECORDS = (".md", ".markdown", ".txt", ".json", ".jsonl", ".yaml", ".yml")  # the files a folder of records is read from


def typed(workspace: str, day: str) -> tuple:
    """(what the principal typed in a workspace on one day, why it cannot all be listed): the archive is brought up to
    date first, or nothing is listed. Where this process may not write the archive, which a harness's sandbox keeps
    sealed, what each harness recorded since the last export is read with it and nothing is written, before the archive,
    so an export that ends meanwhile hides none of it (2026-12-24: Codex's sandbox had refused this listing about 100
    times in two weeks, and a day whose prompts cannot be listed cannot be closed)."""
    days = max(2.0, (time.time() - datetime.fromisoformat(day).timestamp()) / 86400 + 1)  # whatever was written since that day began
    with _writer(True) as sealed:
        late = [] if sealed else [line for line in _export(days, "") if line.startswith("not exported")]
    waiting = dict(paths.read_json(root() / ".state" / "export.json").get("uncopied") or {})
    gained = peek(days, waiting) if sealed else []
    late = late or behind(workspace, day, waiting)
    return ([] if late else prompts(workspace, day, gained)), late


def prompts(workspace: str, day: str, gained=()) -> list:
    """What the principal typed in a workspace on one day (the local date), oldest first, from this Mac's archive:
    each with what names it (harness, session, seq). A brief one agent wrote for another, injected
    text and a tool's result are not prompts. Export first: this reads only what the archive holds, and what `peek`
    read past it (`gained`), a record in both once, by the number both give it."""
    found = {}
    for meta, read in [(meta, None) for meta in catalog(workspace, local_only=True)] + [
            (meta, read) for meta, read in gained if Path(meta["folder"]).parts[-3] == workspace]:
        if str(meta.get("last", "9"))[:10] < _shift(day, -1) or str(meta.get("started", ""))[:10] > _shift(day, 1):
            continue  # a session over before that day or begun after it (a day's slack: the archive keeps UTC)
        for rec in records(meta["folder"], ("user",)) if read is None else [rec for rec in read if rec.get("kind") == "user"]:
            try:
                at = _when(rec.get("at")).astimezone()
            except (AttributeError, ValueError, OverflowError, OSError):  # no time it can read: on no day
                continue
            if at.date().isoformat() == day:
                p = {"harness": meta.get("harness"), "session": meta.get("session"), "seq": int(rec.get("seq", -1)),
                     "at": at.isoformat(timespec="minutes"), "text": str(rec.get("text", ""))}
                found[p["harness"], p["session"], p["seq"]] = at, p
    return [p for _, p in sorted(found.values(), key=lambda f: (f[0], str(f[1]["session"]), f[1]["seq"]))]  # in the order typed; each keeps its minute


def _shift(day: str, days: int) -> str:
    return datetime.fromordinal(datetime.fromisoformat(day).toordinal() + days).date().isoformat()


def uncited(found: list, roots: list) -> list:
    """The prompts that no record cites. A citation is the session's id, or eight or more of its first characters
    that no other session listed shares, then `#<seq>` or a range (`#12-40`, `#12 to #40`), in a file under the
    roots that changed on or after the day of the oldest prompt (2026-11-11: what the principal asked reached a
    project record only if an agent remembered, and nothing checked). It counts where it stands. The listing, its
    answer and the day-end's refusal name a prompt as `<session> --seq <n>`, and the listing and `show` print no
    `#<n>` a session's id could stand before, so a copy of what they print cites nothing (2026-11-13: through four
    reviews, rules that knew the listing's own output by its shape met shapes they did not know, and a list of what
    was open closed the day).
    A root that is no folder or lies in a sessions repo, and a folder or a record under one that may not be read,
    raises its OSError: read as empty, it left every prompt open with no word of why. Passed over: a folder gone
    since the walk listed it, a link that leads nowhere or round, a file that is no regular file, a folder reached
    by a link, and a sessions repo, which holds the conversations and so every citation written or tried in one."""
    ids = {str(p["session"]) for p in found}
    since = min((datetime.fromisoformat(p["at"]).replace(hour=0, minute=0).timestamp() for p in found), default=float("inf"))
    tops, spans = [os.path.expanduser(root) for root in roots], collections.defaultdict(list)
    talk = [os.path.realpath(p) for p in (*repos().values(), paths.home() / "sessions")]

    def stop(error: OSError):
        if not isinstance(error, FileNotFoundError) or error.filename in tops:
            raise error
    for root in tops:
        if any(os.path.realpath(root) == held or os.path.realpath(root).startswith(held + os.sep) for held in talk):
            raise NotADirectoryError(errno.ENOTDIR, "it holds session transcripts", root)
        for top, dirs, files in os.walk(root, onerror=stop):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules" and os.path.realpath(os.path.join(top, d)) not in talk]
            for name in files if found else ():  # with nothing typed there is nothing to cite: the folders are looked at, no record is read
                path = os.path.join(top, name)
                try:
                    seen = os.stat(path)
                    text = Path(path).read_text(encoding="utf-8", errors="replace") if name.lower().endswith(RECORDS) and stat.S_ISREG(
                        seen.st_mode) and seen.st_mtime >= since else ""
                except OSError as error:
                    if error.errno in (errno.ENOENT, errno.ELOOP):  # gone since the walk listed it, or a link that leads nowhere or round
                        continue
                    raise
                for cited, first, last in CITED.findall(_text(text)):
                    one = named(cited, ids)
                    if len(one) == 1:  # a few characters that two sessions share name neither; a lower number ends no range
                        spans[one[0]].append((int(first), max(int(first), int(last or first))))
    return [p for p in found if not any(first <= p["seq"] <= last for first, last in spans[str(p["session"])])]


def worded(text: str, width: int = 0) -> str:
    """A prompt's first words for a line of the listing, with every number set apart from its `#`, also from one an
    escape writes: no reading of a saved listing then makes a citation of what the principal typed (2026-11-13:
    today's prompt named yesterday's, and today's listing, saved, closed it)."""
    return re.sub(r"(?i)(#|\\u0023)(?=\d)", r"\1 ", " ".join(text.split())[:width or None])


def named(cited: str, ids) -> list:
    """The sessions among `ids` that a citation's id names: the one it is, else each it begins by eight characters or more."""
    return [s for s in ids if s == cited] or [s for s in ids if len(cited) >= 8 and s.startswith(cited)]


def _text(text: str) -> str:
    """A record's text with each string that carries an escape read as the text it holds, still between its quotes:
    an encoder writes a dash that is not ASCII as an escape, and `#3\\u20134` was read as #3 alone (2026-11-12)."""
    def held(m) -> str:
        try:
            return '"' + json.loads(m.group(0)) + '"' if "\\" in m.group(0) else m.group(0)
        except ValueError:
            return m.group(0)
    return STRING.sub(held, text)


def short(session: str, known: list | None = None) -> str:
    """As much of a session's id as names it alone among the archive's main sessions: eight characters, or more
    where two begin alike (2026-11-12: a citation of eight shared characters cleared both and opened neither). A
    sub-agent's id begins with its parent's, so only the whole of it names it. `known` is the catalog, for a
    caller that names several sessions."""
    mains = [str(m.get("session")) for m in (catalog() if known is None else known)
             if m.get("role") not in ("subagent", "reviewer") and "-agent-" not in str(m.get("session"))]
    size = min(8, len(session)) if session in mains else len(session)
    while size < len(session) and any(o != session and o.startswith(session[:size]) for o in mains):
        size += 1
    return session[:size]


def find(prefix: str, entries=None) -> list:
    """The sessions a citation's id names: the exact id, else the one main session it starts (a sub-agent's id
    starts with its parent's, so `d20ab7c4` would otherwise match every agent that session started), else every
    session it starts."""
    found = [m for m in (catalog() if entries is None else entries) if prefix and str(m.get("session", "")).startswith(prefix)]
    exact = [m for m in found if m.get("session") == prefix]
    main = [m for m in found if m.get("role") not in ("subagent", "reviewer") and "-agent-" not in str(m.get("session"))]
    return exact or (main if len(main) == 1 else found)


def around(folder: str, seq: int, span: int = 3) -> list:
    """The record a citation names (`<harness> <session> #<seq>`, R10.5), whole, with `span` records either side of
    it in time: a record that a later reading filed has a number after every other, and what stands around it is
    what was said around it. A record with no time of its own stands with the one before it."""
    rows = in_time(records(folder))
    at = next((place for place, rec in enumerate(rows) if rec.get("seq") == seq), None)
    return [] if at is None else [_whole(rec, Path(folder)) if rec.get("seq") == seq else rec for rec in rows[max(0, at - span):at + span + 1]]


def in_time(rows: list) -> list:
    """Records in the order they were said: by their times, then by their numbers. A record a later reading filed
    stands last in the session's files, with a number after every other, and is not the last thing said; one with no
    time of its own, or one that cannot be read as a time, stands with the record before it. A time is compared as
    the moment it names: one harness writes `10:00:00.000Z` and another `10:00:00Z`, which as words are not in order."""
    keyed, last = [], float("-inf")
    for rec in rows:
        when = _when(rec.get("at"))
        try:
            last = when.timestamp() if when else last
        except (OverflowError, OSError, ValueError):
            pass
        keyed.append((last, rec.get("seq") if isinstance(rec.get("seq"), int) else -1, rec))
    return [rec for _, _, rec in sorted(keyed, key=lambda row: row[:2])]


def _when(value):
    """The moment a record's time names, as a datetime, whatever its harness wrote: with or without a fraction of a
    second of any length, `Z` or an offset; None where it names none. Python before 3.11 reads a fraction only of
    three or six digits, so the fraction is written as six before it is read."""
    text = re.sub(r"\.(\d+)", lambda m: "." + (m[1] + "000000")[:6], str(value or "").strip().replace("Z", "+00:00"), count=1)
    try:
        return datetime.fromisoformat(text) if text else None
    except ValueError:
        return None


def no_record(meta: dict, seq: int) -> str:
    """What to say of a number that names no record of a session, with why where the session's numbers were given on
    another Mac: the copy a Mac syncs holds the conversation and the tool calls, and not what a tool printed."""
    said = f"no record #{seq} in {meta.get('harness')} {meta.get('session')}"
    given = meta.get("numbers_from") if isinstance(meta.get("numbers_from"), dict) else None
    if meta.get("synced") or (given and seq < given.get("own_from", given.get("last", -1) + 1)):
        said += (f": this Mac holds the session as another Mac synced it into {meta.get('synced') or given.get('workspace')}'s sessions repo, "
                 "which keeps the conversation and the tool calls and not what a tool printed or a harness injected. A number given "
                 "there to such a record names none here; the Mac that gave it holds the record")
    return said


def given_here(meta: dict, seq: int) -> str:
    """What to say of a number this Mac gave to a session it began from another Mac's copy: a citation written there
    with that number may name another record, since that Mac numbers what its copy does not hold for itself."""
    given = meta.get("numbers_from") if isinstance(meta.get("numbers_from"), dict) else None
    if not given or not isinstance(given.get("own_from"), int) or seq < given["own_from"]:
        return ""
    return (f"#{seq} was given on this Mac, which began {meta.get('harness')} {meta.get('session')} from the copy in "
            f"{given.get('workspace')}'s sessions repo and numbers from #{given['own_from']} on for itself: a citation of that number written on "
            "another Mac may name another record there")


def _whole(rec: dict, folder: Path) -> dict:
    for field in ("text", "input"):
        digest = rec.get(f"{field}_blob")
        blob = folder.parent.parent / "blobs" / str(digest)[:2] / f"{digest}.txt"
        if digest and blob.is_file():
            rec[field] = blob.read_text(encoding="utf-8")
    return rec


def peek(days: float = 2, waiting: dict | None = None) -> list:
    """What each harness recorded after the last export, read without writing anything, as (meta, records) pairs:
    a session that cannot export (a sandbox keeps the archive sealed) still sees the latest turns. `waiting`, for a
    caller that must miss nothing: the transcripts no run has copied, as the stamp keeps them. One read here leaves it,
    and one that cannot be read, or a folder that cannot be listed, joins it."""
    found, unread, now = [], None if waiting is None else [], datetime.now().astimezone().isoformat(timespec="seconds")
    waiting = {} if waiting is None else waiting
    for harness, native in natives(days, unread):
        name = f"{harness} {_identity(harness, native)}"
        try:
            s, end = _gained(harness, native, dry=True)
        except Exception as exc:  # the harness moved or removed the file meanwhile, or it holds a row the adapter cannot read
            waiting[name] = _uncopied(name, native, exc, now)
            continue
        waiting.pop(name, None)
        if end is not None:
            found.append(({**s.meta, "harness": harness, "session": s.session, "folder": str(s.folder)},
                          [json.loads(line) for line in s.lines]))
    for harness, folder, why in unread or ():
        waiting[f"{harness} {folder}"] = {**_uncopied(f"{harness} {folder}", folder, OSError(f"cannot be listed: {why}"), now), "folder": True}
    return found


def recent(project: str = "", workspace: str = "", turns: int = 12, live: bool = False) -> list:
    """The last `turns` prompts and replies in a project (any harness, any session), oldest first, each with its
    session: what a session picking the work up in another harness needs before the full record. `live` adds what
    the harnesses recorded since the last export (peek)."""
    found = []
    for meta in catalog(workspace, project):
        for rec in reversed(in_time(records(meta["folder"], ("user", "assistant")))):  # the newest said, not the last filed
            found.append({**rec, "harness": meta.get("harness"), "session": meta.get("session")})
            if len(found) >= turns:
                break
        if len(found) >= turns:
            break
    for meta, recs in peek(2) if live else ():
        if (not project or project in meta.get("projects", [])) and (not workspace or Path(meta["folder"]).parts[-3] == workspace):
            found += [{**r, "harness": meta["harness"], "session": meta["session"]} for r in recs
                      if r.get("kind") in ("user", "assistant")]
    return sorted(found, key=lambda r: (_moment(r.get("at")), str(r.get("session")), r.get("seq") if isinstance(r.get("seq"), int) else -1))[-turns:]


def _moment(value) -> float:
    """The moment a time names, as seconds, for putting records of several sessions in the order said; none before all."""
    when = _when(value)
    try:
        return when.timestamp() if when else float("-inf")
    except (OverflowError, OSError, ValueError):
        return float("-inf")


def search(pattern: str, workspace: str = "", project: str = "", kinds: tuple = ()) -> list:
    rx = re.compile(pattern, re.I)
    return [{**rec, "session": meta.get("session"), "harness": meta.get("harness")}
            for meta in catalog(workspace, project) for rec in records(meta["folder"], kinds)
            if rx.search(json.dumps({k: rec.get(k) for k in ("text", "input", "tool")}, ensure_ascii=False))]


def render(rec: dict, width: int = 0) -> str:
    """One record as a readable line or block."""
    body = rec.get("text") or ""
    if rec.get("kind") == "tool_call":
        body = f"{rec.get('tool')} {json.dumps(rec.get('input'), ensure_ascii=False) if not isinstance(rec.get('input'), str) else rec.get('input')}"
    elif not body and rec.get("data"):
        body = json.dumps(rec.get("data"), ensure_ascii=False, default=str)
    body = body if not width or len(body) <= width else body[:width] + f" ... [{len(body) - width} more characters]"
    who = rec.get("kind", "?") + (f" ({rec['model']})" if rec.get("model") else "")
    return f"#{rec.get('seq', '?')} {rec.get('at', '')[:19]} {who}: {body}"


# --- the web searches a session made (BACKLOG B5) -------------------------------------------------------------
# A session's web searches come out of one budget, whichever of its agents makes them (2026-09-23: six research agents
# each took it for its own and used it up). Each harness's adapter reads a search as a call of the harness's own tool:
# Claude Code's `WebSearch`, Muse's `web_search` (in its client mode, where Muse runs it), Codex's hosted tool as a
# `web_search_call` response item. Codex has since recorded each use of that tool only as an item event, of which the
# adapter keeps no record: an item of type `WebSearch` or of kind `web.search` (on this Mac on 2026-11-18, 241 and 5,067
# of them in 2,788 rollouts, against 3 response items; an item and a response item of one use share its id). A page
# Codex's tool opened or searched in is a use of it, and counts.
SEARCH_TOOLS = {"claude-code": "WebSearch", "codex": "web_search_call", "muse": "web_search"}
SEARCH_ITEM = re.compile(r"web[._]?search", re.I)  # a Codex item's type or kind
SEARCH_MARKS = (b"WebSearch", b"web_search", b"web.search")  # a row that names none holds no search, and is not parsed
CLIENT_ONLY = ", and only in the client mode does Muse record each search as a call of its own"


def _below(harness: str, folder: Path, wanted, shut: list) -> list:
    """The files under a folder whose names `wanted` takes; a folder in it that cannot be listed goes into `shut` as
    (harness, folder, why), and one that is not there holds none."""
    def closed(exc):
        if not isinstance(exc, (FileNotFoundError, NotADirectoryError)):
            shut.append((harness, str(exc.filename), exc.strerror or str(exc)))
    return sorted(Path(top, name) for top, _, names in os.walk(folder, onerror=closed) for name in names if wanted(name))


def _threads(rollout: Path, every: list, shut: list) -> list:
    """The rollouts of a Codex thread's sub-agents, and of theirs: each names its parent thread on its first line, and
    none is named for a moment before the thread that started it (2,106 of them on this Mac, 2026-11-18)."""
    kids = collections.defaultdict(list)
    for harness, native in every:
        if harness != "codex" or native == rollout or native.name[8:27] < rollout.name[8:27]:
            continue
        try:
            with native.open("rb") as handle:
                payload = json.loads(handle.readline()).get("payload")
        except OSError as exc:  # it may be one of them
            shut.append(("codex", str(native), exc.strerror or str(exc)))
            continue
        except (ValueError, AttributeError):  # a first line still being written names no parent yet
            continue
        if isinstance(payload, dict) and payload.get("parent_thread_id"):
            kids[str(payload["parent_thread_id"])].append(native)
    found, todo = [], [_identity("codex", rollout)]
    while todo:
        for native in kids.pop(todo.pop(), []):
            found.append(native)
            todo.append(_identity("codex", native))
    return found


def searches(session: str) -> dict:
    """The web searches a session has made, its sub-agents' included: {"harness", "count", "agents"} where its records
    tell, else {"harness", "count": None, "why"}, never a count of 0 for records that cannot tell. Its own record is
    where the prompt hook recorded it, else wherever a harness keeps it; its sub-agents' are Claude Code's under <its
    record without .jsonl>/subagents (a workflow's one folder deeper), Muse's under <its folder>/subagent, and Codex's
    in rollouts of their own that name it, or one of its sub-agents, as their parent thread. Each record is read
    through its harness's adapter, a row that names no search passed over unparsed, and each call counted once by its
    id (a row written twice, a forked agent's copy of its parent's calls)."""
    from synthesis import approvals
    recorded, unlisted = approvals.transcript({"session_id": session}), []
    if recorded and paths.harness({"transcript_path": recorded}) == "dsh":
        return {"harness": "dsh", "count": None, "why": "dsh's log is read for approvals alone, never for its searches"}
    every = [] if recorded else natives(0, unlisted)
    name = os.path.basename(recorded)
    own = [("codex" if name.startswith("rollout-") else "muse" if name == "session.jsonl" else "claude-code", Path(recorded))] if recorded else [
        (h, n) for h, n in every if _identity(h, n) == session or h == "claude-code" and n.stem == session and "subagents" not in n.parts]
    if not own:
        return {"harness": "", "count": None, "why": "this Mac holds no record of it" + "".join(
            f", and {folder} cannot be listed ({why})" for _, folder, why in unlisted[:1])}
    harness, agents = own[0][0], []
    every = natives(0, unlisted) if harness == "codex" and recorded else every  # a sub-agent's rollout may be in any of its folders
    shut = [entry for entry in unlisted if harness == "codex" and entry[0] == "codex"]
    for h, native in own:
        agents += (_below(h, native.with_suffix("") / "subagents", lambda n: n.endswith(".jsonl"), shut) if h == "claude-code" else
                   _below(h, native.parent / "subagent", lambda n: n == "session.jsonl", shut) if h == "muse" else _threads(native, every, shut))
    if shut:
        where, why = shut[0][1:]
        return {"harness": harness, "count": None,
                "why": f"{where} cannot be {'listed' if os.path.isdir(where) else 'read'} ({why}), and a record of it may be there"}
    ids, modes, told = set(), {}, harness != "codex"
    for h, native in own + [(harness, agent) for agent in agents]:
        reading = _Session(h, native, _identity(h, native), dry=True)
        reading.folder = reading.folder or root()  # where an image a row holds would be filed: dry, nothing is written
        try:
            with native.open("rb") as handle:
                for number, raw in enumerate(handle):
                    told = told or b'"item_completed"' in raw  # Codex records each completed item, a use of its search tool among them
                    if not any(mark in raw for mark in SEARCH_MARKS):
                        continue
                    try:
                        row = json.loads(raw)
                    except ValueError:  # a line still being written
                        continue
                    payload = row.get("payload") if isinstance(row, dict) and isinstance(row.get("payload"), dict) else {}
                    item = payload.get("item") if payload.get("type") == "item_completed" and isinstance(payload.get("item"), dict) else {}
                    if h == "codex" and SEARCH_ITEM.search(f"{item.get('type')} {item.get('kind')}"):
                        ids.add(str(item.get("id") or f"{native}#{number}"))
                    try:
                        found = list(ADAPTERS[h](row, reading)) if isinstance(row, dict) else []
                    except Exception as exc:  # noqa: BLE001  a row of a shape no adapter was written for may hold a search
                        return {"harness": harness, "count": None, "why": f"line {number + 1} of {native} cannot be read "
                                f"({type(exc).__name__}: {exc})"}
                    for place, rec in enumerate(r for r in found if r):
                        if rec.get("kind") == "tool_call" and rec.get("tool") == SEARCH_TOOLS[h]:
                            ids.add(str(rec.get("id") or f"{native}#{number}.{place}"))
                        elif rec.get("kind") == "session" and isinstance(rec.get("data"), dict) and "web_search_mode" in rec["data"]:
                            modes.setdefault(str(rec["data"]["web_search_mode"]), native)  # Muse's: each mode, with the first record that names it
        except OSError as exc:
            return {"harness": harness, "count": None, "why": f"{native} cannot be read ({exc.strerror or exc})"}
    other = sorted(mode for mode in modes if mode != "client")
    if harness == "muse" and (other or not set(modes.values()) & {n for _, n in own}):
        return {"harness": harness, "count": None,
                "why": (f"its records name the web search mode {other[0]!r}" if other else "its record names no web search mode") + CLIENT_ONLY}
    if not (told or ids):
        return {"harness": harness, "count": None,
                "why": "none of its records holds an item event, where Codex records each use of its search tool"}
    return {"harness": harness, "count": len(ids), "agents": len(agents)}


# --- copying each workspace's conversation off the Mac (R10.2 to R10.4) ---------------------------------------


def repos() -> dict:
    """Workspace -> its sessions repo checkout (config `sessions_repos`). A session with no workspace is never
    synced (R10.4)."""
    found = paths.config().get("sessions_repos")
    return {ws: Path(os.path.expanduser(p)) for ws, p in (found.items() if isinstance(found, dict) else ()) if ws != "other" and isinstance(p, str)}


def _git(repo: Path, *args: str, stdin_text: str | None = None, index: Path | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_INDEX_FILE": str(index)} if index is not None else None
    return subprocess.run(["git", "-C", str(repo), *args], input=stdin_text, env=env, capture_output=True, text=True, errors="replace", timeout=900)


UNATTENDED = ("-c", "gc.auto=0", "-c", "maintenance.auto=false", "-c", "credential.interactive=false")  # git where nobody watches: no upkeep after, no question


def unattended(repo: str = os.sep) -> dict:
    """The environment of a git that asks nothing: no terminal prompt, no credential window, ssh in batch mode unless the
    person set an ssh command of their own."""
    own = "GIT_SSH_COMMAND" in os.environ or subprocess.run(["git", "-C", repo, "config", "--get", "core.sshCommand"],
                                                            capture_output=True, timeout=30).stdout.strip()
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "SSH_ASKPASS_REQUIRE": "never",
            **({} if own else {"GIT_SSH_COMMAND": "ssh -o BatchMode=yes"})}


def git_said(done) -> str:
    """Why a git failed, in its own words and one line; "" where it did not."""
    said = [line.strip() for line in done.stderr.decode("utf-8", "replace").splitlines() if line.strip()]
    return _brief("" if done.returncode == 0 else next((line for line in said if line.startswith(("fatal:", "error:"))),
                                                       said[-1] if said else f"exit {done.returncode}"))


def _brief(why: str) -> str:
    why = re.sub(r"//[^/@\s]+@", "//", why)  # a remote's address can carry a credential
    return why if len(why) <= 200 else why[:97] + " … " + why[-100:]


def _fetch_one(repo: str) -> str:
    """`git fetch` in one checkout: "" or why it failed. It writes no FETCH_HEAD (a person's `git pull` reads theirs)."""
    try:
        return git_said(subprocess.run(["git", "-C", repo, *UNATTENDED, "fetch", "--quiet", "--no-write-fetch-head"], capture_output=True,
                                       timeout=120, stdin=subprocess.DEVNULL, env=unattended(repo)))
    except (OSError, subprocess.SubprocessError) as exc:
        return _brief(str(exc))


def fetch() -> list:
    """The hourly job also fetches (plan item 13.5, part 3; 5.19.0): each knowledge root and each sessions repo, so
    `git status` in a checkout says how far it is behind its remote without an agent fetching first. It fetches
    only, never merging or pulling, and keeps when each was last fetched, and why one could not be, in
    `.state/fetch.json` for the doctor. Config `scheduled_fetch: false` turns it off, for a remote that asks for a
    passphrase or an approval. Returns the lines the job's log shows."""
    from concurrent.futures import ThreadPoolExecutor
    from synthesis import project
    if paths.config().get("scheduled_fetch", True) is False:
        return ["scheduled fetch: off (scheduled_fetch is false)"]
    targets = sorted({str(r) for r in [*project.roots(), *repos().values()] if (Path(r) / ".git").exists()})
    stamp, now = root() / ".state" / "fetch.json", datetime.now().astimezone().isoformat(timespec="seconds")
    last = paths.read_json(stamp).get("repos") or {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = dict(zip(targets, pool.map(_fetch_one, targets)))
    kept = {}
    for repo, why in results.items():
        entry = {k: v for k, v in (last.get(repo) or {}).items() if k == "fetched"}
        kept[repo] = {**entry, "tried": now, **({"failed": why} if why else {"fetched": now})}
    paths.write_json(stamp, {"at": now, "repos": kept})
    if not targets:
        return ["scheduled fetch: nothing to fetch (no knowledge root or sessions repo is a git checkout)"]
    return [f"scheduled fetch: {sum(not why for why in results.values())} of {len(targets)} repositories fetched"] + [
        f"{repo}: not fetched ({why})" for repo, why in results.items() if why]


def sync(workspace: str = "", push: bool = True) -> list:
    """Export what is new, then copy each workspace's conversation and tool calls into its sessions repo, one
    commit per month touched, and push. A line starting FAILED means that workspace's copy is not on its upstream."""
    targets = {ws: repo for ws, repo in repos().items() if not workspace or ws == workspace}
    if not targets:
        return []
    with _writer(True) as busy:
        if busy:
            return [f"FAILED sessions sync: {busy}"]
        _export(2, "")
        return [line for ws, repo in sorted(targets.items()) for line in _sync_workspace(ws, repo, push)]


def held(ws: str) -> bool:
    """Whether this Mac holds anything of the workspace that a sync carries: a session in its archive, or a ritual record
    in its log. One config serves every Mac and may name workspaces a Mac does not hold (BACKLOG D5); a log that cannot be
    read counts as holding one, so a sync that cannot tell still fails."""
    try:
        return os.path.lexists(root() / ws) or bool(_own_records(ws))
    except (OSError, ValueError):
        return True


def _archive_segment(name: str) -> bool:
    return re.fullmatch(r"transcript-(?:[0-9]{4}|[1-9][0-9]{4,})\.jsonl", name) is not None and name != "transcript-0000.jsonl"


def _archive_edits(repo: Path, single: bool = False) -> dict:
    """Git's index and working status for generated archive files, grouped by session directory."""
    scope = ("meta.json", ":(glob)transcript-*.jsonl") if single else (":(glob)**/meta.json", ":(glob)**/transcript-*.jsonl")
    listed = _git(repo, "status", "--porcelain=v1", "--no-renames", "--untracked-files=all", "-z", "--", *scope)
    if listed.returncode:
        raise ValueError(f"could not inspect the archive checkout: {listed.stderr.strip()[-300:]}")
    result = {}
    for entry in listed.stdout.split("\0"):
        directory, _, name = entry[3:].rpartition("/")
        if name == "meta.json" or _archive_segment(name):
            result.setdefault(directory, {})[name] = entry[:2]
    return result


def _archive_command(repo: Path, *args: str, **kwargs) -> str:
    ran = _git(repo, *args, **kwargs)
    if ran.returncode:
        raise ValueError((ran.stdout + ran.stderr).strip()[-600:] or f"git {args[0]} exited {ran.returncode}")
    return ran.stdout


def _archive_blob(body: bytes, algorithm: str) -> str:
    digest = hashlib.new(algorithm, f"blob {len(body)}\0".encode())
    digest.update(body)
    return digest.hexdigest()


def _finish_archive_commit(repo: Path, marker: Path, carried: Path | None = None) -> None:
    """After interruption only the exact prepared tree and parent can advance the checkout's index or reach a push."""
    if not marker.exists():
        return
    saved = json.loads(marker.read_text(encoding="utf-8"))
    head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD").stdout.strip()
    if saved["repo"] != str(repo.resolve()):
        raise ValueError("the pending archive commit belongs to another checkout")
    if head != saved["parent"]:
        actual = _archive_command(repo, "show", "-s", "--format=%T%x00%P", "HEAD").rstrip("\n")
        if actual != saved["tree"] + "\0" + saved["parent"]:
            raise ValueError("the archive commit differs from its prepared tree or parent; inspect the checkout before publishing")
        if carried is None:
            _archive_command(repo, "read-tree", "-i", "-m", saved["base_tree"], saved["tree"])
        else:
            index = repo / _archive_command(repo, "rev-parse", "--git-path", "index").strip()
            os.replace(carried, index)
    marker.unlink()


def _commit_archive_files(repo: Path, month: str, wanted: dict, message: str, marker: Path) -> bool:
    """Use Git's commit hooks on an index containing the generated bytes. A later working edit stays in the checkout."""
    index = repo / _archive_command(repo, "rev-parse", "--git-path", "index").strip()
    lock = index.with_name(index.name + ".lock")
    with tempfile.TemporaryDirectory(prefix="synthesis-sync-", dir=index.parent) as folder:
        staged, carried = Path(folder, "index"), Path(folder, "carried")
        with lock.open("xb"):  # serialize ordinary Git index/branch writes for the snapshot and the verified commit
            pass
        try:
            parent = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD").stdout.strip()
            _archive_command(repo, "read-tree", parent or "--empty", index=staged)
            base = _archive_command(repo, "write-tree", index=staged).strip()
            staged_names = _archive_command(repo, "diff", "--cached", "--name-only", "--no-renames", "-z", base, "--", month)
            if wanted.keys() & set(staged_names.split("\0")):
                raise ValueError("an archive file was staged during sync; left it in place")
            _archive_command(repo, "--literal-pathspecs", "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul",
                             stdin_text="".join(name + "\0" for name in wanted), index=staged)
            entries = {}
            for row in _archive_command(repo, "ls-files", "--stage", "-z", "--", month, index=staged).split("\0"):
                if row:
                    info, name = row.split("\t", 1)
                    mode, blob, stage = info.split()
                    entries[name] = blob if mode == "100644" and stage == "0" else "unexpected Git entry"
            if any(entries.get(name) != blob for name, blob in wanted.items()):
                raise ValueError("an archive file changed after rendering; its working bytes were left in place")
            tree = _archive_command(repo, "write-tree", index=staged).strip()
            if tree == base:
                return False
            if index.exists():
                shutil.copy2(index, carried)
            else:
                _archive_command(repo, "read-tree", "--empty", index=carried)
            _archive_command(repo, "read-tree", "-i", "-m", base, tree, index=carried)  # only the index, never the working files
            paths.write_json(marker, {"repo": str(repo.resolve()), "parent": parent, "base_tree": base, "tree": tree})
            try:
                _archive_command(repo, "commit", "-q", "-m", message, index=staged)
            finally:
                _finish_archive_commit(repo, marker, carried)
            return True
        finally:
            lock.unlink(missing_ok=True)


def _sync_workspace(ws: str, repo: Path, push: bool) -> list:
    if not (repo / ".git").exists():
        return [f"FAILED {ws}: {repo} is not a git checkout; clone the workspace's sessions repo there" if held(ws) else
                f"{ws}: {repo} is not cloned on this Mac, which holds none of its sessions or ritual records; nothing to carry"]
    state_file = root() / ".state" / f"sync-{ws}.json"
    state = paths.read_json(state_file)
    marker = state_file.with_suffix(".commit.json")
    try:
        _finish_archive_commit(repo, marker)
    except (ValueError, OSError, KeyError) as exc:
        return [f"FAILED {ws}: {exc}"]
    done, months, lines = dict(state.get("sessions", {})), collections.defaultdict(dict), []
    unchanged_claude = set()
    refused, behind = [], _pulled(ws, repo) if push else ""
    if behind:  # nothing is written over a copy older than the upstream's
        return [behind]
    pending = []
    for meta in catalog(ws, local_only=True):
        rel = Path(meta["folder"]).relative_to(root() / ws).as_posix()
        if done.get(rel) != meta.get("records"):
            pending.append((rel, meta))
        elif meta.get("harness") == "claude-code":
            unchanged_claude.add(rel + "/meta.json")
    journals = []
    try:
        before = _archive_edits(repo) if pending else {}
        algorithm = _archive_command(repo, "rev-parse", "--show-object-format").strip() if pending else ""
        for rel, meta in pending:
            receipt = root() / ".state" / "sync-pending" / ws / (rel + ".json")
            prepared = {}
            try:
                _write_synced(Path(meta["folder"]), repo / rel, meta, before.get(rel), prepared, receipt, algorithm)
            except (Diverged, ValueError) as exc:
                refused.append(f"FAILED {ws}: {rel}: {exc}")
                continue
            months[rel.split("/")[0]].update({rel + "/" + name: blob for name, blob in prepared.items()})
            journals.append(receipt)
            done[rel] = meta.get("records")
    except (OSError, ValueError) as exc:
        return refused + [f"FAILED {ws}: {exc}"]
    lines.extend(refused)
    for month, files in sorted(months.items()):
        if not files:
            continue
        count = len({name.rsplit("/", 1)[0] for name in files})
        try:
            if _commit_archive_files(repo, month, files, f"Sessions: {month} ({count} changed)", marker):
                lines.append(f"{ws}: {month}: {count} session(s) committed")
        except (OSError, ValueError) as exc:
            return lines + [f"FAILED {ws}: commit for {month} refused: {exc}"]
    lines.extend(_sync_claude_cursors(ws, repo, unchanged_claude, marker))
    if marker.exists():
        return lines  # the commit or its index reconciliation could not be verified; nothing can be pushed
    lines += [line for line in [_ritual_history(ws, repo)] if line]  # whatever it says, the transcripts are pushed
    if push:
        if _git(repo, "rev-parse", "--abbrev-ref", "@{u}").returncode:
            pushed = _git(repo, "push", "-q", "-u", "origin", "HEAD")
        else:
            behind = _pulled(ws, repo)  # what another Mac pushed meanwhile
            if behind:
                return lines + [behind]
            pushed = _git(repo, "push", "-q")
        if pushed.returncode:
            return lines + [f"FAILED {ws}: push: {pushed.stderr.strip()[-300:]}"]
    paths.write_json(state_file, {"sessions": done, "synced": _iso(time.time()), "pushed": push})
    for receipt in journals:
        receipt.unlink(missing_ok=True)
    return lines + [f"{ws}: {repo.name} up to date" + ("" if push else " (not pushed)")]


def _sync_claude_cursors(ws: str, repo: Path, unchanged: set, marker: Path) -> list:
    """Clean current copies from before the local-cursor fix without rereading their transcripts or staging other work."""
    if not unchanged:
        return []
    matches = _git(repo, "grep", "-l", "-z", "-F", '"last_claude_workspace"', "HEAD", "--", ":(glob)????-??/claude-code-*/meta.json")
    if matches.returncode not in (0, 1):
        return [f"FAILED {ws}: could not inspect the published session metadata: {matches.stderr.strip()[-300:]}"]
    lines = []
    for rel in sorted(unchanged.intersection(name.removeprefix("HEAD:") for name in matches.stdout.split("\0"))):
        path = repo / rel
        try:
            saved = json.loads(_git(repo, "show", "HEAD:" + rel).stdout)
            if not isinstance(saved, dict) or "last_claude_workspace" not in saved:
                continue
            del saved["last_claude_workspace"]
            expected = json.dumps(saved, indent=1, sort_keys=True).encode("utf-8")
            status = _git(repo, "status", "--porcelain", "--", rel)
            if status.returncode or path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o111:
                raise ValueError("could not verify a regular metadata file")
            if status.stdout:
                # Retry our own exact bytes after an interrupted cleanup. A staged or independently edited file stays put.
                if status.stdout[:2] != " M" or path.read_bytes() != expected or _git(repo, "diff", "--summary", "HEAD", "--", rel).stdout:
                    raise ValueError("metadata has a local change; left it in place")
            else:
                paths.write_json(path, saved)
            algorithm = _archive_command(repo, "rev-parse", "--show-object-format").strip()
            _commit_archive_files(repo, rel.split("/")[0], {rel: _archive_blob(expected, algorithm)}, "Sessions: update metadata", marker)
            lines.append(f"{ws}: {rel}: removed the local export cursor")
        except (OSError, ValueError) as exc:
            lines.append(f"FAILED {ws}: {rel}: {exc}")
            if marker.exists():
                break
    return lines


def _ritual_history(ws: str, repo: Path) -> str:
    """Plan item 13.5, part 5 (5.20.0): this Mac's ritual records of the workspace, in its sessions repo as
    `rituals/<host>.jsonl`, written whole from this Mac's log (so no line is ever cut, and a host writes only its own
    file), committed alone and pushed with the sync; another Mac reads it once its own sync has pulled. "" when there
    is nothing new. What could not be carried is said and undone in the working tree; it never holds back the
    transcripts' push or the sync (5.20.0's second review, N2, N10, N11), and only records of the shape every view
    reads are copied (N9)."""
    from synthesis import rituals
    rel = f"rituals/{rituals.host()}.jsonl"
    try:
        mine = _own_records(ws)
        data = b"".join(line + b"\n" for line in mine)
        if not mine or ((repo / rel).is_file() and (repo / rel).read_bytes() == data):
            return ""
        (repo / "rituals").mkdir(exist_ok=True)
        (repo / f"{rel}.tmp").write_bytes(data)
        os.replace(repo / f"{rel}.tmp", repo / rel)
    except OSError as exc:
        return f"{ws}: ritual history not carried ({exc}); the transcripts are synced"
    made = _git(repo, "add", "--", rel)
    made = made if made.returncode else _git(repo, "commit", "-q", "-m", "Rituals: history", "--", rel)
    if not made.returncode:
        return f"{ws}: ritual history: {len(mine)} record(s) of this Mac committed"
    _git(repo, "reset", "-q", "--", rel)
    if _git(repo, "checkout", "-q", "HEAD", "--", rel).returncode:
        (repo / rel).unlink(missing_ok=True)
    return (f"{ws}: ritual history not carried, its commit refused ({(made.stdout + made.stderr).strip()[-300:]}); "
            "the transcripts are synced")


def _own_records(ws: str) -> list:
    """This Mac's ritual records of the workspace, each line as its log holds it, of the shape every view reads."""
    from synthesis import rituals
    log, mine = rituals.state_dir() / "history.jsonl", []
    for line in (raw.strip() for raw in (log.read_bytes().splitlines() if log.is_file() else [])):
        try:
            record = json.loads(line.decode("utf-8")) if line else None
        except ValueError:
            continue
        if rituals.is_record(record) and record.get("workspace") == ws:
            mine.append(line)
    return mine


def _pulled(ws: str, repo: Path) -> str:
    """Bring a sessions repo up to its upstream; '' when it is, or has none, else the line that says why not. A sync
    pulls before it writes, so a copy another Mac pushed is the one each session's copy is compared with
    (`_write_synced`), and again before it pushes. A working tree that holds what a refused commit left is not
    pulled into until it is committed. A rebase that fails is undone, so the repo is back on its branch (the first
    review of 5.17.0: one left mid-rebase failed every sync of its workspace after it)."""
    if _git(repo, "rev-parse", "--abbrev-ref", "@{u}").returncode or _git(repo, "status", "--porcelain").stdout.strip():
        return ""
    pulled = _git(repo, "pull", "-q", "--rebase")
    if not pulled.returncode:
        return ""
    stuck = (repo / ".git" / "rebase-merge").exists() or (repo / ".git" / "rebase-apply").exists()
    undone = _git(repo, "rebase", "--abort") if stuck else None
    return (f"FAILED {ws}: pull --rebase: {pulled.stderr.strip()[-300:]}"
            + ("" if undone is None or not undone.returncode else f"; and the rebase could not be undone: {undone.stderr.strip()[-200:]}"))


class Diverged(Exception):
    """A synced copy that holds records this Mac's archive does not: it is not written over."""


def _write_synced(src: Path, dst: Path, meta: dict, working: dict | None = None, prepared: dict | None = None,
                  receipt: Path | None = None, algorithm: str = "sha1") -> int:
    """Write a session's synced copy from the archive, whole and in order, so the same records always give the same
    files: closed segments never change, and since no line of the archive is ever changed, what this Mac wrote
    before is the start of what it writes now. A copy that is not (another Mac numbered the session too: it
    exported before its sessions repo was cloned, or both went on with it) is not written over, and `Diverged` says
    so: its numbers are the ones citations written there use (the first review of 5.17.0). Returns 1 if anything
    changed."""
    segments, size = [[]], 0
    for rec in records(str(src), SYNC_KINDS):
        if rec.get("source") == "claude_workspace" and (rec.get("source_kind") not in CLAUDE_WORKSPACE_KINDS
                                                       or rec.get("source_kind") not in SYNC_KINDS):
            continue  # the supplement travels only if its original record does
        line = json.dumps(_clean(rec), ensure_ascii=False) + "\n"
        if segments[-1] and size + len(line.encode("utf-8")) > SEGMENT_BYTES:
            segments.append([])
            size = 0
        segments[-1].append(line)
        size += len(line.encode("utf-8"))
    bodies = {f"transcript-{n:04d}.jsonl": "".join(lines) for n, lines in enumerate(segments, 1)}
    del segments
    existing = {old.name: old for old in dst.glob("transcript-*.jsonl") if _archive_segment(old.name)}
    kept = {k: v for k, v in meta.items() if k not in ("folder", "native", "updated", "last_claude_workspace")}
    thread = _resumed_thread(meta)
    if thread:
        kept["codex_thread"] = thread
    metadata = {**kept, "synced_kinds": list(SYNC_KINDS)}
    if prepared is not None and dst.is_dir():
        # A previous session in the same batch can take time to render. Read this folder again before replacing its files.
        working = next(iter(_archive_edits(dst, single=True).values()), {})
    indexed, owned = {}, {}
    previous_attempt = paths.read_json(receipt) if receipt else {}
    previous_blobs = previous_attempt.get("blobs", {}) if previous_attempt.get("folder") == str(dst.resolve()) else {}
    for name, flags in (working or {}).items():
        target = dst / name
        expected = json.dumps(metadata, indent=1, sort_keys=True) if name == "meta.json" else bodies.get(name)
        # The native conversation may grow after a hook refuses. Only this checkout's recorded bytes can be retried.
        if flags[0] in " ?" and not target.is_symlink():
            if flags != "??" and name != "meta.json":
                old = _git(dst, "show", ":./" + name)  # compare the archive with what another Mac actually published
                if old.returncode:
                    raise Diverged(f"could not read the indexed copy of {name}")
                indexed[name] = old.stdout
            if expected is None and not target.exists():
                continue
            if target.is_file() and not target.stat().st_mode & 0o111:
                content = target.read_bytes()
                actual = _archive_blob(content, algorithm)
                if ((expected is not None and content == expected.encode("utf-8")) or actual in previous_blobs.get(name, ())):
                    owned[name] = actual
                    continue
        raise Diverged(f"{name} has a local change; left it in place")
    if any(old.is_symlink() for old in existing.values()) or (dst / "meta.json").is_symlink():
        raise Diverged("an archive file is a symbolic link; left it in place")
    ordered = sorted(existing.keys() | indexed.keys(), key=lambda name: (len(name), name))
    held = "".join(indexed[name] if name in indexed else existing[name].read_text(encoding="utf-8") for name in ordered)
    if held and not "".join(bodies.values()).startswith(held):
        raise Diverged("the synced copy holds records this Mac's archive does not (another Mac numbered this session too), so it is "
                       "not written over; its numbers are the ones citations written there use. Clone the sessions repo before a "
                       "Mac's first export, and see the reference's paragraph on another Mac")
    changes = {name: body for name, body in bodies.items()
               if name not in existing or existing[name].read_bytes() != body.encode("utf-8")}
    changes.update({name: None for name in existing if name not in bodies})
    changes.update({name: None for name in indexed if name not in bodies and name not in existing})
    previous = paths.read_json(dst / "meta.json")
    metadata_text = json.dumps(metadata, indent=1, sort_keys=True)
    if (changes or "last_claude_workspace" in previous or not (dst / "meta.json").exists()
            or thread and previous.get("codex_thread") != thread or "meta.json" in owned):
        changes["meta.json"] = metadata_text
    if prepared is not None:
        retrying = {name: metadata_text if name == "meta.json" else bodies.get(name) for name in owned}
        for name, text in {**retrying, **changes}.items():
            prepared[name] = _archive_blob(text.encode("utf-8"), algorithm) if text is not None else None
        if prepared:
            # Written before touching the checkout. Each entry identifies this output and any verified prior write
            # still present. A crash between two file replacements leaves both generations recognizable.
            blobs = {name: [blob] + ([owned[name]] if name in owned and owned[name] != blob else []) for name, blob in prepared.items()}
            paths.write_json(receipt, {"folder": str(dst.resolve()), "blobs": blobs})
    dst.mkdir(parents=True, exist_ok=True)
    if changes:
        with tempfile.TemporaryDirectory(prefix=".synthesis-sync-", dir=dst) as staging:
            for name, text in changes.items():
                target = dst / name
                if text is None:
                    target.unlink(missing_ok=True)
                else:
                    complete = Path(staging, name)
                    complete.write_text(text, encoding="utf-8")
                    os.replace(complete, target)
    return int(bool(changes))
