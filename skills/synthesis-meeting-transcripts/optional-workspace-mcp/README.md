# Optional — workspace-mcp integration bundle

The scripts in this directory are **optional helpers** for users who run [taylorwilsdon/google_workspace_mcp](https://github.com/taylorwilsdon/google_workspace_mcp) locally to access multiple Google accounts simultaneously (Anthropic's hosted Gmail + Drive connectors currently support only one Google account at a time).

If you use Anthropic's hosted Gmail + Drive connectors and a single Google account is sufficient, you **do not need these scripts**. The parent `synthesis-meeting-transcripts` skill works directly with the hosted connectors.

## What's here

| File | Purpose |
|------|---------|
| `start.sh` | Launches the workspace-mcp server in the background (macOS/Linux), with the synthesis outbox among the folders it may read local files from |
| `stop.sh` | Stops the running workspace-mcp server |
| `fetch-meeting.py` | Cross-platform script that fetches a meeting transcript deterministically — bypasses the LLM. Use from a shell, cron, or a skill that wants speed over flexibility |
| `install-autostart.sh` | Installs a launchd user LaunchAgent (macOS) or systemd user unit (Linux) so workspace-mcp auto-starts on login, with the synthesis home it is installed with, running the runtime's sealed copy of `start.sh` |
| `doctor.sh` | Health check for the auto-start service — verifies the unit exists, points at a start script that still exists (the runtime's copy, when it is installed), is loaded, and is actually serving, and reports the outbox the unit gives the server |
| `uninstall-autostart.sh` | Removes the auto-start configuration |
| `mcp_client.py` | Small JSON-RPC client used by `fetch-meeting.py` to call MCP tools over HTTP |

## Fetching one meeting, and checking a window

`fetch-meeting.py` uses only the Python standard library, so any `python3` runs it
(Apple's `/usr/bin/python3` included). From a project with
`.agents/meeting-transcripts.yaml`:

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/fetch-meeting.py" standup --date 2026-04-21
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/fetch-meeting.py" --window 2026-10-01 2026-10-05
```

The first finds the one doc matching the meeting's pattern on that date, lists its
tabs, picks the transcript by tab ID (or by a title exactly one tab carries), saves
notes and verbatim transcript with the `**Source ID:**` and `**Transcript tab ID:**`
headers, and runs `verify_transcripts.py` on the saved file; it prints the path and
the verdict. A tool error, an unreadable or incomplete tab list, or two matching docs
saves nothing and exits 1. A complete tab list with no transcript tab saves the notes
with the no-source marker.

A named fetch also looks up the document ID in the archive. When that document has been joined with another
recording or filed under a different name, the command lists the canonical files. An unchanged source snapshot
and passing file checks return `already-filed`. A missing snapshot, changed provider content or incomplete
file returns `reconcile-source` and exit 1. Both outcomes preserve the canonical files, including with
`--force`. Retained backups are excluded from the lookup.

The second lists every doc the declared patterns find in the window, saved or
unsaved, and `advance_through`: the moment the meetings watermark may move to. It is
the earliest of three moments, and `advance_reason` names the one that applied:

- the end of the window. Drive reads the window's dates as UTC days, so the end of
  2026-10-05 is 23:59:59 UTC;
- two hours (`MARGIN_HOURS`) before the run, given as `checked_at`. The script reads
  Drive and never a calendar, and a meeting still under way, or one whose notes have
  not reached Drive, may have no doc to list yet. On 2026-10-08 a run at 11:23
  suggested the end of the day while two meetings that began at 11:00 were still
  running; the margin keeps the watermark behind any meeting that started in the two
  hours before the check;
- one second before each unsaved doc was created. A notes doc is created when
  note-taking starts, so this is the earliest moment Drive shows for that meeting,
  not the doc's last edit.

The value is written in the run's local time with its offset, because
`sync_watermark.py` reads a time without an offset as local time, and Python 3.9
cannot read a trailing `Z`.

The inventory finds a local meeting when the record names its Google source in the
first 4,000 characters of the header. The reader recognizes `google-drive:<id>`,
a Google Docs link, or a source line that labels a backticked ID as a Gemini
document or Google Drive ID. A combined record can name several Google documents
and a Plaud recording in either order. Each Google document counts separately.
Links in the transcript and identifiers belonging to other recorders do not count.

For each declared document with a reviewed filing or ordinary export, the sweep reads
the current document once, including its notes and transcript tabs. It compares the
source and saved files without changing them. A changed document appears in
`unsaved` even if its ID stayed the same. If a source read fails, `source_check`
is `unknown` and `advance_through` is empty. An older header match alone is
`local-only`. Its ID appears in `review_required` and the command exits 1.
Keep the watermark where it is until the [filing review](../references/protocol-steps.md#when-recordings-overlap)
and another sweep succeed. The sweep reads no contents from undeclared documents.

Drive's listing cannot prove itself complete. A full page, a `nextPageToken` line or
Drive's `incompleteSearch` warning on a declared pattern's search names that pattern
in `bounded_patterns` and leaves `advance_through` empty. The listing is what Drive
returned, not proof that nothing else exists.

Only the declared `meeting_patterns` are searched, and every run says so: `searched`
holds each pattern's query and `scope` names them. A recurring meeting that no
pattern matches is not in `documents`, and `advance_through` says nothing about it.
When patterns are declared, the script also runs the config's generic pattern for
"Notes by Gemini" over the same window and lists any notes doc that no declared
pattern found under `undeclared`, saved or not. An undeclared doc does not hold the
watermark; declare its meeting in `meeting_patterns` to cover it. A full page on that
search appears as `(undeclared)` in `bounded_patterns` and does not hold the
watermark either. With no patterns declared, the generic pattern is the only search,
named `(generic)`.

The command exits 0 when every declared document is verified, `review_required`
is empty and `advance_through` is set. An exit of 1 means the sweep is incomplete.

## When the MCP tools go missing

An auto-start service that dies stays dead quietly. Run the doctor first:

```bash
bash "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/doctor.sh"          # full report
bash "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/doctor.sh" --quiet  # exit code + service/recorder summary, for hooks and rituals
```

Exit codes follow the synthesis guard contract: `0` healthy, `1` defects found,
`2` a check could not run (health unknown, not confirmed).

**Which `start.sh` the unit runs.** `install-autostart.sh` records an absolute path to
`start.sh` at install time, and the unit runs the runtime's copy of `start.sh`,
`$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/start.sh`
(under `$SYNTHESIS_HOME` when it is set), whenever that copy is installed, whichever copy
of the installer runs. The guard's sandbox seals it, so no sandboxed shell can change what
launchd or systemd runs with full access, and each release keeps it at that path. Run from
a checkout under `~/workspaces`, the installer used to name that checkout's copy, a file
every sandboxed shell may write. With no runtime copy installed it names its own copy, and
refuses when a sandboxed shell may write that copy, as synthesis's own seal read judges it
(the one `synthesis doctor --seal` makes; a copy it cannot judge counts as writable). The
refusal prints the line that works: setup's `python3 <checkout>/skills/synthesis-onboarding/scripts/setup.py plugin`,
which installs the runtime, then the runtime's copy of the installer; or run the installer
from a copy outside the write area. The doctor fails a unit that runs any other copy while
the runtime's is installed, a release's own folder among them (the next release removes
it), and names that installer. With no runtime copy installed, it fails a unit on a copy a
sandboxed shell may write, judged as the installer judges one, and where that judgment
cannot be had it says the check is unknown.

**The most common failure is a stale unit path.** Move or remove the copy the unit
names, and the unit still points at the old location: the supervisor exits `78`
(`EX_CONFIG`), `KeepAlive` retries on a 30-second throttle forever, the log fills with
identical failures, and the only visible symptom is that your MCP tools are absent. The
doctor names the missing path and the current one.

The fix is always to **re-run the installer**, never to hand-edit the unit: it names the
runtime's copy, or its own where none is installed, so the path it writes is correct by
construction:

```bash
bash "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/install-autostart.sh"
```

Consider wiring `bash "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/doctor.sh" --quiet` into a daily ritual or login check. A guard with
no heartbeat is indistinguishable from a guard that is working.

## Local files the server reads: the outbox

workspace-mcp reads a local file (a mail attachment given as a path, a Drive upload
from a path) only from its own attachment folder (`WORKSPACE_ATTACHMENT_DIR`, by
default `~/.workspace-mcp/attachments`) and from the folders `ALLOWED_FILE_DIRS` names.
It checks when the tool runs, so a send that attached a file from anywhere else was
refused after it had been approved.

`start.sh` therefore makes the synthesis outbox, `~/.synthesis/v5/outbox`
(`$SYNTHESIS_HOME/outbox` when `SYNTHESIS_HOME` is set), and exports
`ALLOWED_FILE_DIRS` with that folder added to whatever the variable already holds
(folders separated by `:`). Agents stage outgoing attachments there, and the synthesis
send guard refuses a mail call or a Drive upload that names any other local file before
an approval is asked for. If the folder cannot be made, `start.sh` says so on stderr and
still starts the server.

A server that is already running keeps the folders it was started with, so restart it
after updating these scripts:

```bash
bash "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/stop.sh" && bash "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/start.sh"                                       # started by hand
launchctl kickstart -k gui/$UID/com.synthesis.workspace-mcp   # macOS, under launchd
systemctl --user restart workspace-mcp.service                # Linux, under systemd
```

`synthesis doctor` reports the result on its `outbox` line: the folder is there to
write, and the running server was started with it among `ALLOWED_FILE_DIRS`. A server
started without it fails that line.

The launchd and systemd units pass only the variables `install-autostart.sh` writes.
`SYNTHESIS_HOME` is among them when it is set at install, so a supervised server reads
the outbox of the synthesis home it was installed with; installed with none, it reads
the default. `ALLOWED_FILE_DIRS` is not: a supervised server reads the outbox and its
own attachment folder. The send guard counts those two folders and no other, whatever a
server started by hand was given, so that what passes the guard is read by every server
this script starts. `synthesis doctor` fails its `outbox` line for a server started with
`WORKSPACE_MCP_DISABLE_LOCAL_FILES=true`, which reads no local file at all.

`bash "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/doctor.sh"` reports the outbox the unit gives the server: the folder is there to
write, and it is the outbox of the shell the doctor runs in. When the unit carries
another synthesis home than that shell's, no restart helps, since a supervisor keeps the
unit it has loaded: run `bash "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/install-autostart.sh"` from that shell. It writes that shell's
home into the unit and replaces the one that is loaded: a loaded launch agent is booted
out before the new one is loaded, and a running systemd unit is restarted. Answered "n",
it leaves the installed unit as it was.

`start.sh` runs one release of the server, `workspace-mcp@2.1.0`. The send guard refuses,
before a send is approved, what the server would refuse after, and to do that it copies
that release's rules for a local file (which keys of an attachment it reads, which folders,
which names it never reads). Started with no version, the server moved to the newest
release at every restart while the guard's copy stayed. To run another release, set
`WORKSPACE_MCP_VERSION` where the server is started, after checking those rules in it. The
server's own dependencies are resolved afresh at each start, as before.

## Prerequisites

- `python3` (3.9 or later); no third-party packages.
- The meeting-transcripts YAML has the account and archive settings
  (references/setup.md).
- The local workspace-mcp server is running and signed in to that account. The
  service doctor reports supervisor and HTTP liveness with its 0/1/2 exit codes;
  its `ACCOUNT: not checked` line is deliberate: a read as the declared account
  (for example `python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/mcp_client.py" list_calendars '{"user_google_email": "<account>"}'`)
  shows which account answers.

The service is installed under the launchd label `com.synthesis.workspace-mcp`
(systemd: `workspace-mcp.service`). An install from an earlier release may carry a
personal label; run `uninstall-autostart.sh` from that release, or `launchctl bootout`
the old label and remove its plist, then run `bash "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/install-autostart.sh"`.

## Why separate from the skill core

The parent skill deliberately stays tool-agnostic so it works for the majority of users on Anthropic's hosted connectors. These scripts are for the minority who need multi-account parallelism. Keeping them in a subdirectory documents that separation and keeps the skill's core free of self-hosted-specific assumptions.
