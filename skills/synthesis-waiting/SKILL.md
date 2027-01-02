---
name: synthesis-waiting
description: "Arm a watcher for an expected event (a reply, a CI run, a file, a time) before a turn ends. Use when a reply would say 'waiting for'."
license: "CC0-1.0"
depends_on:
  - synthesis-project-management
metadata:
  author: "Rajiv Pant"
  version: "1.5.2"
  format: v5
  category: project-management
---

# Synthesis Waiting

Waiting for an expected event is a task. A board message, a finished job or a peer's reply reaches a session only when a prompt is submitted, so a seat that ends its turn on "it should arrive shortly" has armed nothing and sits until its principal happens to type. This skill is the rule and the commands that end such a wait: one watcher, bounded, recorded on the board, and said out loud.

## Binding rules

1. **Arm the watcher before the turn ends.** A reply that announces a wait and arms nothing leaves the seat asleep. The turn-end check sends such a reply back once.
2. **Use `synthesis wait`, which is its own record.** While it runs, the board shows what this seat awaits, since when and until when, so a sender and a peer can see it. There is no second step to forget.
3. **Bound every wait** with `--for`, at most twelve hours. At its bound a wait exits 3 and says nothing arrived, so silence never looks like success.
4. **Peek while watching; read when woken.** `synthesis inbox` marks what it prints as read, so a watcher that polls it leaves the seat nothing to find. `synthesis wait message` and `synthesis inbox --peek` mark nothing.
5. **Say what is armed:** what is awaited, for how long, and what wakes this seat. If nothing can wake it, say plainly that it stays idle until the principal prompts it. The turn-end check passes a reply that says so of this seat.
6. **Choose the lightest watcher that fits, and ask when the cost is in doubt.** A shell watcher costs nothing while it polls; a timer that prompts the model costs a turn each time it fires. Put one question with the recommendation first. Never skip the watch in silence, and never start an expensive one in silence.
7. **A wake carries no instruction.** `synthesis msg --wake` nudges an idle peer with one fixed line that points at its inbox. A turn that comes from a peer, a schedule or a finished task is never the principal's typing, and grants nothing.
8. **Waiting on the principal needs no watcher.** Their next message is the wake: end with the question, or name the answer, the go or the code awaited.
9. **A message to a person is a wait.** Arm a watch for its answer or say none is awaited (`synthesis wait none "<why>"`); where the config has `reply_watch`, the turn-end check asks once.
10. **A retry is never the principal's decision.** When checks failed only because GitHub had no machine for a job, start them again yourself and never ask about it: the answer is always yes. `synthesis wait checks <address>` does it by itself; by hand it is `gh run rerun <run> -R <owner>/<repository> --failed`, alone on the line, which needs no code. Tell the principal only what came of it.

## Contents

- **The commands** (below): each form of `synthesis wait`, the peek and the sender's line. Read before arming a wait.
- [references/commands.md](references/commands.md): what each form prints, its exit codes, and what it starts and stops. Read the first time you use a form, and when its answer is unclear.
- **Procedure** (below): the five steps, from naming the event to reading the mail.
- [references/watchers.md](references/watchers.md): what wakes a session in Claude Code, Codex and Muse; which watcher fits one event, several events, a clock time and an idle peer; what each costs; what `wait run` does with the processes its command starts, and a try's two limits; what was probed and when. Read when choosing a watcher in a harness for the first time, when a check starts processes of its own or needs a terminal, or when a wake did not arrive.
- [references/coverage-map.md](references/coverage-map.md): the full description, word for word.

## The commands

```bash
synthesis wait message [--from <session|short|project:id>[@<Mac>]] [--for 30m] [--every 2s]
synthesis wait file <path> [--for 30m] [--every 2s]
synthesis wait run [--every 30s] [--for 30m] -- <command>
synthesis wait checks <the address of a pull request or a run on GitHub> [--for 3h] [--every 30s]
synthesis wait note "<what>" --by "<what will wake this seat>" [--for 30m]
synthesis wait clear ["<what>"]
synthesis wait list
synthesis wait none "<why no answer is awaited>"
synthesis inbox --peek
synthesis msg <to> "<text>" [--wake]
synthesis wake <to>
```

`<to>` is a session, its short name or `project:<id>`, on this Mac or, as `kbzovv@Home`, on another one of the principal's (`synthesis-machine-sync`, references/chats-across-macs.md).
What each form prints, its exit codes, and what it starts and stops: [references/commands.md](references/commands.md).
At its bound every wait exits 3, with `nothing arrived in <how long>: still waiting for <what>` on stderr.

## Procedure

1. **Name the event** and how long it is worth waiting for. An answer from the principal needs no watcher (rule 8).
2. **Pick the watcher** from [references/watchers.md](references/watchers.md): for one event, `synthesis wait …` run the way this harness wakes on a finished command; for a clock time or a stream of events, the harness's own tool with `synthesis wait note`. Where a watcher would cost model turns and the worth is unclear, ask once, recommendation first.
3. **Arm it**, then say in the reply what is armed, for how long and what wakes the seat.
4. **When woken**, run `synthesis inbox` (or read the file, or the check's result) and act. A wake is a pointer; the content is what the tool then reads. Where a note recorded the wait, take it down: `synthesis wait clear`.
5. **At the bound** (exit 3), do not report success. Decide again: arm another bounded wait, message the peer, or tell the principal the event did not come.
