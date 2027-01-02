# Watchers, harness by harness

What can wake a session differs by harness, and a watcher that cannot wake the seat is no watcher. Each line below
says how it was learned and when. Where a capability was not shown, the table says "not shown" with the probe, never
"missing": probe again before relying on either answer.

## What wakes a session

| Harness | What wakes an idle session | How it was learned |
|---|---|---|
| Claude Code | A background shell task that exits wakes the session once. | Used through a day of reviews, test runs and replays, 2026-11-11. |
| Claude Code | An event stream the harness holds (its monitor tool) for a bounded time, re-armed after that. | The tool's own description, 2026-11-11. |
| Claude Code | A scheduled prompt (a timer or a cron job of the harness). Each firing is a model turn. | Read in a session's transcript: the turn is recorded as scheduled, not typed. |
| Claude Code desktop | A turn delivered by another session of the same app. | The tool's own description, 2026-11-11. |
| Claude Code | A hook that runs in the background (`asyncRewake`) and exits with code 2, which wakes an idle session at once. Where chats are messaged across Macs, synthesis leaves one beside a chat when its app opens it and at each turn's end, for `synthesis msg --wake`, `synthesis wake` and what another Mac sends. Claude Code stops after eight such wakes in a row with nothing typed. | Claude Code's hooks reference and its changelog for 2.1.333, read 2026-12-27. |
| Codex | `codex queue --thread <id> --message <text>` stores a message for an existing session. An ended non-interactive session did not take it, and resuming one from the queue needs a local daemon. A live desktop thread: not shown. | Run against a throwaway session, codex-cli 0.167.0-alpha.4.1, 2026-11-11. |
| Codex | Its own finished background command: not shown. | Not probed. |
| Muse | `muse session-message` sends to a live session; `muse sessions` lists them. With no live session there was nothing to send to. | `muse sessions` printed an empty list, 2026-11-11. |
| DeepSeek Harness, OpenCode, Google Antigravity | Nothing. A message waits on the board for the chat's next prompt. | No command of theirs wakes a chat from outside it (`synthesis/wait.py`), 2027-01. |

A turn that arrives by any of these routes is recorded as what it is. None counts as the principal's typed prompt,
so none can grant an approval: the approval check reads only prompts the person typed.

In Claude Code the turn-end check reads the first two rows from the session's own transcript: a background agent,
shell task, workflow or monitor the session started, with no task notification for it yet, is a wait the harness
holds, and a reply that announces a wait beside it passes without a `synthesis wait`. Only the harness's own entries
count: its tool-result entry starts the work, and its notification naming that call ends it. A copy of either in
other text does neither. The check reads the transcript's last 32 megabytes, so work started before that is not
seen and a wait beside it is sent back once. In thirty days of recorded
turn ends, five of every six replies that announced a wait were of this kind (the agent-guardrails reference has the
count). A timer and a turn from another session are not read: record those with `synthesis wait note`.

## Which watcher

| Awaited | Claude Code | Codex | Muse |
|---|---|---|---|
| One event: a message, a file, a check | `synthesis wait …` as a background shell task. It costs nothing while it polls and wakes the session when it exits. | `synthesis wait …` in the foreground, up to the tool's time limit, and say that the seat is held for that long; for longer, a wait the person or a peer ends with `synthesis msg --wake`. | The same as Codex until a wake of its own is shown. |
| Several events, their number unknown | The harness's event stream over `synthesis wait run`, bounded and re-armed, with `synthesis wait note` so the board shows it. | Not shown. | Not shown. |
| A clock time | The harness's timer, with `synthesis wait note`. Each firing is a model turn: say so, and prefer one long timer to many short ones. | Not shown. | Its scheduling tools; not probed. |
| Waking an idle peer | The app's own session-to-session message. Where chats are messaged across Macs, `synthesis msg --wake` too; elsewhere it has no command for it and says so. | `synthesis msg --wake`, which runs `codex queue`; the command is found on PATH or inside Codex's app. | `synthesis msg --wake`, which runs `muse session-message`. |

## What a watcher costs

- A shell command that polls (`synthesis wait message`, `file`, `run`) uses no model turn until it ends. Its cost is
  the process, and the one turn that reads what it found.
- A timer that prompts the model costs a full turn each time it fires, with the session's whole context. Sixty
  one-minute checks cost sixty turns; one `synthesis wait run --every 60s --for 1h` costs one.
- An event stream costs a turn for each event it delivers. Filter at the source so it delivers the event awaited
  and nothing else.
- `--wake` spends a turn of another session. Use it for something that needs action now.

## One wake at a time

A harness runs what `--wake` queues only when the turn running in that session ends, and cannot take it back. On
2026-12-21 three durable messages sent with `--wake` during one long Codex turn queued three prompts; each message
was read within minutes, and at the turn's end the three ran one after another, each a model turn that read an empty
inbox. So since then:

- **A session holds one wake.** The first `--wake` queues it and records it on the board; a message sent while it is
  pending queues none, and `msg` says `a wake queued for it at HH:MM is still pending, and delivers this too`. The
  prompt hook shows every unread message when the wake is delivered, so the one wake covers them all.
- **A wake whose mail is read runs no turn.** When the wake's own prompt arrives, the prompt hook first takes its
  record down, then reads the inbox. With nothing unread it blocks the prompt (`decision: block`), which Claude Code
  and Codex document as keeping the prompt from running: one short line says why. What Muse does with a blocked
  prompt is not shown, so the same answer tells the model to reply in one short line and run nothing. With mail
  unread, the hook shows the mail and says that there is nothing more to read.
- **No message is lost.** A message that arrives after the hook's read stays unread and is woken for anew, since the
  record was taken down before the read; one that arrives during an inbox read in a long turn stays unread for the
  pending wake to show.
- **A lost wake is queued again.** A wake counts as lost once a turn that ended after it has been idle for 60 seconds
  with no turn begun, or after eight hours: the next `--wake` queues a new one. A turn the stop hook sends back is
  still running, so its end is recorded only when it does end.
- **A wake the harness could not queue** (the command failed) is not recorded, so the next message tries again. `msg`
  says why it failed.
- **A wake asked for inside a sandbox is started by a hook.** A sandboxed shell cannot write in the recipient's harness
  folder, and that folder stays closed to it, since it holds the records the guard reads approvals in. So `--wake`
  leaves the wake on the board there, and `msg` says `a hook wakes it from outside this sandbox, at the latest when this
  turn ends`. The next hook of any session on the machine that no sandbox holds starts it, with the same fixed text, the
  harness's command from where it installs itself, and none of the programs a session's PATH names; eight wakes at a time.
  If the wake fails, the session that left it gets a board message that says why; of two that left one for the same
  session at once, the one whose wake was tried.

`synthesis wake <session>` wakes a session for mail that was sent without `--wake`. It says so when the session has no
unread message, and then runs nothing.

Where a shell watcher fits, use it without asking. Where only a model-driven watcher fits and the wait is long or
its worth unclear, ask the principal once, with the recommendation first and the cost in turns.

## What `wait run` does with the command's processes

Each try of `synthesis wait run` runs in a process group of its own, with no controlling terminal and no standard
input: a command that would ask for a password there fails instead of asking.

- A try that exits 0 in time ends the wait. What it started is left running.
- When a try fails, or is still running at the bound, its whole group is stopped, the command and every process
  it started there: each is asked to end (SIGTERM), and what is still there two seconds later is killed. So a
  wait may return up to two seconds after its bound, and a helper that later tries need is started before the
  wait, not inside the check.
- A process that moved itself to another process group or session, as a daemon does, has left the try and is not
  stopped.
- A wait that is told to end (SIGTERM, a closed terminal, Ctrl-C) stops the try it is running first. One that is
  killed outright (SIGKILL) cannot: its try runs on until the command ends.
- A command that cannot be started is no failed try. The wait prints
  `` `<command>` could not be started: its program '<first word>' <why> `` on stderr and exits 2 at once, on the
  first try or on a later one whose program has gone: `was not found` for a name that is not on PATH or a path
  that does not exist, `is not executable` for a file without its execute bit or a directory, given by its path
  or found by its name in a folder of PATH, and `cannot be run`
  with the system's own words for anything else (`Exec format error` for a file that is no program). The two
  plain reasons are given only where they are true of what is there. A script whose interpreter is missing is
  refused with `cannot be run (No such file or directory)`, since the script itself was found. A name that is
  nowhere, where a folder of PATH cannot be searched, is refused with `cannot be run (Permission denied)`, the
  system's answer, since no file by that name was seen. The program is the first word after `--`, shown as it
  was given: a command quoted whole as one string is one word, and is refused as a program of that name that
  was not found. A command that starts and exits with any code but 0 has failed a try and is tried again: a
  shell that could not find its own command (127) started and failed.

### The two limits of a try

Both were probed on macOS on 2026-11-12: the first with a wait started under a terminal of its own, the second by
killing a wait, and then a wait's whole process group, with `kill -9`. The empty standard input is the wait's own
setting since then, held by its test.

1. **A try has no controlling terminal and no standard input.** It runs in a session of its own, so a command
   that needs the terminal fails: as a try, opening `/dev/tty` gave `Device not configured`, where the same
   command run directly opened it. A command that asks there for a password or a passphrase gets that error
   instead of an answer. Its standard input is `/dev/null`, whatever the wait was started with, so a command that
   reads its answer there reads the end of its input at once. A try that fails for either counts as failed like
   any other, and the wait goes on to its bound with nothing shown, because what a try prints is discarded and
   only its exit code is read. Give the command what it needs without a prompt before arming the wait, and run it
   once by hand to see that it asks nothing.
2. **A wait that is killed outright leaves its try running.** SIGKILL gives the wait no chance to stop the try,
   and the try is in a process group of its own, so a signal sent to the wait's group does not reach it either:
   both times the try ran on, with no bound any more. Check two things afterwards. `synthesis wait list` no
   longer shows the wait, since a record whose process is gone is removed the next time the waits are read:
   nothing is armed, so arm the wait again if the event is still awaited. And find the try with
   `ps -eo pid,pgid,etime,command`: it leads its own process group, so its pid is the group's id, and
   `kill -TERM -- -<pid>` ends it with everything it started there.

## After a message to a person

A message to a person starts a wait whether or not the reply says so: the answer comes to a seat that nothing will
wake. On 2026-11-12 the one reply that blocked a fix had no watch on it, and the next look was hours away. No hook
can know that a message asks for something today. The seat that sent it does, so the rule is that it says:

- **arm a watch for the answer,** sized to how soon it matters: `synthesis wait message`, `file` or `run` as a
  background task, a timer or a monitor of the harness, or `synthesis wait note` for one the harness holds; or
- **say that none is awaited:** `synthesis wait none "<why>"`, after the message has gone. It arms nothing, prints
  `noted: no answer is awaited (<why>)`, and appends one line to `<board>/waits/none.jsonl` with the session, the
  time and the reason, so the statement is on the record. The reason is a sentence: with none, or with more than
  300 characters, it is refused (exit 2). Where the line cannot be written it says so and exits 1.

Where the config has `reply_watch`, the turn-end check holds a turn to this: a turn in which a message went to a
person ends with one of the two, after the last such message, or the reply is sent back once. The check reads the
line the command wrote, not the words of a shell command, so a statement made before the message went does not
cover it. What it reads is in
the guardrails' [reply check](../../synthesis-agent-guardrails/references/reply-and-provenance.md#a-message-to-a-person).
A draft is not such a message (the principal sends it, and nobody knows when), and neither is a calendar event, a
ticket, a comment, a reaction, a share, a document, a file for the principal or a note to another session.

## When a wake did not arrive

A session bound to no project receives no mail addressed to a project. `wait message` says so when it starts, and `synthesis resume <project>` binds the session. (Moved here word for word from SKILL.md in 1.2.0.)

1. `synthesis wait list`: is the wait still on the board? A wait whose process died or whose bound passed is gone,
   and so is a note its seat took down with `synthesis wait clear`.
2. `synthesis inbox --peek`: did the mail arrive unseen? A session bound to no project receives nothing addressed
   to a project; `synthesis who` shows the binding, and `synthesis resume <project>` restores it. A seat that holds
   a live wait is listed there for the wait's whole bound, marked `waiting until HH:MM`. Once it has been quiet
   for eight hours its row also says `STALE`: its claims go stale as any seat's do, while mail still reaches it.
3. Was the message sent to this session? The sender's `synthesis msg` ended with what would deliver it.
4. Did the watcher end at its bound (exit 3)? Then nothing arrived in time, and the next step is a decision, not a
   longer silence. What came after the bound is still there to find: mail stays unread until `synthesis inbox`
   reads it, and a file that turned up late is in place, so a new `wait file` waits for its next change.
