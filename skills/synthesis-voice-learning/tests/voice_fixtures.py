# SPDX-License-Identifier: Apache-2.0
"""Invented records for the voice-learning tests, each in the format its writer uses: Claude Code's and Codex's own
session records, exported into the archive by the runtime's own exporter; the v5 send records as the guard writes
them; daily plans and Slack transcripts as the Slack sync writes them; and a drafts folder kept in git. Every person,
address, channel and word here is made up."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the plugin root, which holds synthesis/
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
for folder in (ROOT, SCRIPTS):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from synthesis import approvals, guards, paths, sends, sessions  # noqa: E402

CLIENT_ACCOUNT = "principal@client.example"
PERSONAL_ACCOUNT = "principal@personal.example"
SLACK_DOMAIN = "client-example.slack.com"
PRINCIPAL = "Pat Principal"
COLLEAGUE = "Dana Colleague"
SLACK_SEND, SLACK_READ = "mcp__slack__slack_send_message", "mcp__slack__slack_read_thread"
GMAIL_SEND, GMAIL_DRAFT = "mcp__workspace-mcp__send_gmail_message", "mcp__workspace-mcp__draft_gmail_message"
CODEX_GMAIL = "mcp__workspace_mcp__send_gmail_message"  # the name Codex's hook gives the same tool

# Words a third party wrote: no decision point may hold them, only a pointer to where they are.
DANA_ASKS = "Can we still make Tuesday? The vendor says the feed is late."
DANA_QUOTED = "Tuesday works for the vendor only if the feed lands Monday."


def load(name: str):
    """A script of this skill as a module, loaded from its file."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def hold(code: str) -> str:
    """The send guard's hold, as guards._judged_send words it; a test holds this to the guard's own text."""
    return ("Sending needs the principal's approval of this exact message. Show them the exact text and recipient with this "
            f"code, in one message, and ask them to type {approvals.how(code)}: it is their only approval, so ask them for no "
            "other go-ahead (2026-11-17). Then make this identical call again.")


def epoch(at: str) -> float:
    return datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()


def slack(text: str, channel: str = "C0LAUNCH01", thread: str = "") -> dict:
    return {"channel_id": channel, "message": text, **({"thread_ts": thread} if thread else {})}


def email(body: str, to: str = "jordan@client.example", subject: str = "Thursday launch", account: str = CLIENT_ACCOUNT,
          thread: str = "") -> dict:
    return {"user_google_email": account, "to": to, "subject": subject, "body": body, "body_format": "html",
            **({"thread_id": thread} if thread else {})}


class World:
    """Three workspaces: `personal` and `client`, each with its knowledge root, and `team`, which has none."""

    def __init__(self, tmp: Path):
        self.tmp, self.spaces = tmp, tmp / "workspaces"
        self.personal = self.spaces / "personal" / "ai-knowledge-personal"
        self.client = self.spaces / "client" / "ai-knowledge-client-private"
        for folder in (self.personal, self.client, *(self.spaces / s / "work" for s in ("personal", "client", "team"))):
            folder.mkdir(parents=True, exist_ok=True)
        self.config = {
            "workspace_roots": [str(self.spaces / "*")],
            "knowledge_roots": [str(self.personal), str(self.client)],
            "account_routing": {"workspaces": {str(self.spaces / "client"): {"account": CLIENT_ACCOUNT, "label": "Client"}}},
            "slack_workspaces": {"mode": "unified", "workspaces": {"client": {"domain": SLACK_DOMAIN}, "personal": {"domain": None}}},
        }
        paths.home().mkdir(parents=True, exist_ok=True)
        paths.config_file().write_text(json.dumps(self.config), encoding="utf-8")

    def work(self, space: str) -> str:
        return os.path.realpath(self.spaces / space / "work")

    def file(self, root: Path, rel: str, text: str) -> Path:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def export(self) -> list:
        report = sessions.export()
        assert not [line for line in report if "not exported" in line], report
        return report


class Claude:
    """A Claude Code session's record, row by row, as Claude Code writes it."""

    def __init__(self, world: World, space: str, sid: str = ""):
        self.sid, self.cwd, self.rows = sid or str(uuid.uuid4()), world.work(space), []
        folder = re.sub(r"[^A-Za-z0-9]", "-", self.cwd)
        self.path = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / folder / f"{self.sid}.jsonl"

    def _row(self, kind: str, at: str, message: dict) -> None:
        self.rows.append({"type": kind, "timestamp": at, "sessionId": self.sid, "cwd": self.cwd, "uuid": str(uuid.uuid4()),
                          "message": message})

    def prompt(self, text: str, at: str) -> "Claude":
        self._row("user", at, {"role": "user", "content": text})
        return self

    def call(self, ident: str, tool: str, given: dict, at: str) -> "Claude":
        self._row("assistant", at, {"role": "assistant", "model": "claude-opus-5-5",
                                    "content": [{"type": "tool_use", "id": ident, "name": tool, "input": given}]})
        return self

    def result(self, ident: str, text: str, at: str, error: bool = False) -> "Claude":
        self._row("user", at, {"role": "user", "content": [{"type": "tool_result", "tool_use_id": ident, "is_error": error,
                                                             "content": text}]})
        return self

    def held(self, ident: str, tool: str, given: dict, at: str, code: str) -> "Claude":
        """A call the guard held: Claude Code records the hook's refusal as the call's error result."""
        return self.call(ident, tool, given, at).result(ident, f"PreToolUse:{tool} hook error: {hold(code)}", at, error=True)

    def went(self, ident: str, tool: str, given: dict, at: str, said: str = "ok") -> "Claude":
        return self.call(ident, tool, given, at).result(ident, said, at)

    def write(self) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("".join(json.dumps(r) + "\n" for r in self.rows), encoding="utf-8")
        return self.path


class Codex:
    """A Codex session's rollout, as Codex writes it: a call a code-mode script makes is only an `item_completed` event,
    and a call its hook refused leaves no event, only the script's own output."""

    def __init__(self, world: World, space: str, thread: str = ""):
        self.thread, self.cwd = thread or str(uuid.uuid4()), world.work(space)
        self.path = (Path(os.environ["CODEX_HOME"]) / "sessions" / "2026" / "11" / "16" /
                     f"rollout-2026-11-16T09-00-00-{self.thread}.jsonl")
        self.rows = [self._row("session_meta", "2026-11-16T09:00:00Z", {"id": self.thread, "cwd": self.cwd,
                                                                         "cli_version": "0.173.0", "source": "cli"}),
                     self._row("turn_context", "2026-11-16T09:00:01Z", {"model": "gpt-6", "cwd": self.cwd})]

    @staticmethod
    def _row(kind: str, at: str, payload: dict) -> dict:
        return {"timestamp": at, "type": kind, "payload": payload}

    def prompt(self, text: str, at: str) -> "Codex":
        self.rows += [self._row("response_item", at, {"type": "message", "role": "user",
                                                      "content": [{"type": "input_text", "text": text}]}),
                      self._row("event_msg", at, {"type": "user_message", "message": text})]
        return self

    def item(self, server: str, tool: str, given: dict, at: str, said: str = "ok") -> dict:
        return self._row("event_msg", at, {"type": "item_completed", "thread_id": self.thread, "turn_id": "turn-1", "item": {
            "type": "McpToolCall", "id": f"mcp_{uuid.uuid4().hex[:8]}", "server": server, "tool": tool, "arguments": given,
            "result": {"content": [{"type": "text", "text": said}], "isError": False}, "status": "completed"}})

    def script(self, ident: str, js: str, output: str, at: str, ran: tuple = ()) -> "Codex":
        """A code-mode script: its call, an event for each call it made that ran, then its output."""
        self.rows.append(self._row("response_item", at, {"type": "custom_tool_call", "id": f"ctc_{ident}", "status": "completed",
                                                         "call_id": ident, "name": "exec", "input": js}))
        self.rows += [self.item(*call, at=at) for call in ran]
        self.rows.append(self._row("response_item", at, {"type": "custom_tool_call_output", "id": f"out_{ident}", "call_id": ident,
                                                         "output": [{"type": "input_text", "text": output}]}))
        return self

    def write(self) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("".join(json.dumps(r) + "\n" for r in self.rows), encoding="utf-8")
        return self.path


def summary(tool: str, given: dict) -> str:
    return f"{tool}: " + " ".join(t for _, t in guards._strings(given))[:160]


def ledger(at: str, tool: str, given: dict, how: str, session: str) -> dict:
    """One line of the sends ledger, as sends.log writes it."""
    row = {"id": uuid.uuid4().hex, "at": epoch(at), "channel": sends.channel(tool, given), "tool": tool,
           "summary": summary(tool, given)[:200], "how": how, "session": session}
    target = paths.approvals() / "sends" / f"{at[:10]}.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row) + "\n")
    return row


def granted(code: str, tool: str, given: dict, at: str, record: Path) -> None:
    """One line of granted.jsonl, as approvals._ledger writes it when the hook spends a typed code."""
    subject = {"tool": tool, "input": given}
    row = {"code": code, "kind": "send", "digest": approvals.digest("send", subject), "summary": summary(tool, given)[:160],
           "typed": epoch(at), "record": str(record), "line": "0" * 64, "at": epoch(at) + 5}
    target = paths.approvals() / "granted.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row) + "\n")


def batch(entries: list, code: str, session: str, asked: str, granted_at: str, spent: dict) -> str:
    """A batch the principal opened, as sends.open_batch keeps it, with each entry spent as batch_spend marks it."""
    body = {"batch": "afternoon notes", "project": "launch", "entries": entries}
    digest = sends.batch_digest(body)
    marks = {str(i): {"at": epoch(at), "session": session, "mark": uuid.uuid4().hex[:16]} for i, at in spent.items()}
    data = {**body, "digest": digest, "granted": epoch(granted_at), "until": epoch(granted_at) + 12 * 3600, "spent": marks,
            "session": session, "code": code, "asked": epoch(asked)}
    folder = paths.approvals() / "sends" / "batches"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{digest}.json").write_text(json.dumps(data), encoding="utf-8")
    with (paths.approvals() / "sends" / "batch-spends.jsonl").open("a", encoding="utf-8") as out:
        for i, mark in marks.items():
            out.write(json.dumps({"digest": digest, "entry": int(i), **mark}) + "\n")
    return digest


def git(root: Path, *args: str, at: str = "2026-11-17T10:00:00Z") -> str:
    env = {**os.environ, "GIT_AUTHOR_DATE": at, "GIT_COMMITTER_DATE": at, "GIT_AUTHOR_NAME": "Test",
           "GIT_AUTHOR_EMAIL": "test@example.com", "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, env=env, check=True)
    return done.stdout.strip()


def plan_with_drafts(world: World) -> Path:
    """A daily plan in the personal root: a reply to a client thread the principal edited before sending it, and a
    note to a friend that never went."""
    return world.file(world.personal, "daily-plans/2026-11-16.md", f"""# Daily plan: Monday, November 16, 2026

## Drafts

### ~~Draft 1: Reply to Dana on the launch date~~

**Send to:** #launch · reply to @Dana at [Mon Nov 16 9:02 AM EST](https://{SLACK_DOMAIN}/archives/C0LAUNCH01/p1763301720000100)

```
Thanks Dana. We'll move the launch to Thursday so the data has the full week.
```

**Sent:** Mon Nov 16 9:30 AM EST — by Pat in #launch · (TS=1763303400.000200) https://{SLACK_DOMAIN}/archives/C0LAUNCH01/p1763303400000200

<details><summary>Grounding (1 fact verified)</summary>

- Dana's question in #launch, read at 9:10.

</details>

### Draft 2: Note to Sam about dinner

**Send to:** @sam · DM

```
Sam, are we still on for dinner Friday? I can book the place on the corner.
```
""")


def synced_channels(world: World, root: Path, *channels: str) -> Path:
    """A synced Slack transcript in `root` that holds each channel: the sync's link to a message in it, and no message
    of anyone's."""
    lines = ["# Slack channels \u2014 Monday, November 16, 2026", ""]
    lines += [f"- #{c.lower()}: https://{SLACK_DOMAIN}/archives/{c}/p1763300000000100" for c in channels]
    return world.file(root, f"transcripts/slack/2026-11-16/{'-'.join(channels).lower()}.md", "\n".join(lines) + "\n")


def launch_transcript(world: World) -> Path:
    """The client's synced Slack transcript of that thread: Dana's question and the principal's reply as he sent it."""
    return world.file(world.client, "transcripts/slack/2026-11-16/launch.md", f"""# Slack #launch — Monday, November 16, 2026
# Workspace: client-example

Last synced: ~10:00 EST

---

### {COLLEAGUE} — [9:02 AM EST](https://{SLACK_DOMAIN}/archives/C0LAUNCH01/p1763301720000100)
**Message ID:** C0LAUNCH01:1763301720.000100
{DANA_ASKS}
**Thread (1 replies):**
- {PRINCIPAL} [9:30](https://{SLACK_DOMAIN}/archives/C0LAUNCH01/p1763303400000200?thread_ts=1763301720.000100&cid=C0LAUNCH01): "Thanks Dana. We're moving the launch to Thursday so the data has the full week."
  **Message ID:** C0LAUNCH01:1763303400.000200

---
""")
