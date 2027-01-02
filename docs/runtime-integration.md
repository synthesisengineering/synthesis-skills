# Runtime contract

What a harness adapter must provide for the synthesis runtime to work in it.
Claude Code and Codex meet this contract. Muse, OpenCode and Google Antigravity meet it with the gaps stated under [Muse](#muse), [OpenCode](#opencode) and [Google Antigravity](#google-antigravity); an adapter for another harness meets the same one. DeepSeek
Harness has an adapter whose live run passed on one dsh release, and synthesis
claims there only what that run covered ([What synthesis claims in DeepSeek
Harness](#what-synthesis-claims-in-deepseek-harness-and-what-it-does-not)). The M5
sandbox run of 2026-10-05 (Claude Code 2.1.288, Codex 0.160.0, Muse 1.4.3) is the
evidence for what this page says about each harness. The code it describes is `hooks/hooks.json`,
`.muse-plugin/`, `.dsh-plugin/`, `synthesis/hook.py`, `synthesis/codex.py`, `synthesis/install.py`, `synthesis/dsh.py`, `synthesis/opencode.py`, `synthesis/antigravity.py` and `synthesis/adapters/`.

## Skills

The skills are the `skills/<name>/SKILL.md` trees, in the
[Agent Skills](https://agentskills.io) format. A harness either loads them
natively from the plugin or reads them through a documented Agent Skills
bridge. Harness-specific discovery metadata lives beside the skill (Codex's
is `agents/openai.yaml`) and never changes the shared text. The format rules,
including the 8,000-byte limit on `SKILL.md`, are in
[skill-format.md](skill-format.md).

## The stable hook path

Every hook runs one command:

```text
$HOME/.synthesis/v5/bin/synthesis-hook <event>
```

`synthesis install` writes that script, and its text never changes between
releases, so a harness deleting an old plugin folder never breaks a running
session. Whether an approval of the hooks lasts across upgrades depends on the
harness. Muse (`plugins approve`) has kept it across every release so far. Codex
stores, with each approval of a plugin's own hooks, a fingerprint of the installed
plugin, so every release left the plugin's copies waiting and Codex ran none of
synthesis's hooks until the person approved them again (found 2026-11-05 on Codex
0.166 by running a real turn). So the plugin ships no hook to Codex, and Codex runs
the four that setup declares in its own `hooks.json`, trusted by their declaration
alone, approved once in its Settings > Hooks ([Hook trust](#hook-trust), A47). DeepSeek Harness, OpenCode and Antigravity ask for no approval of the hooks. The script runs
`~/.synthesis/v5/current/synthesis/hook.py <event>` with the interpreter pinned
at install, by its real path, owned by root with every folder above it and
writable by neither this user nor its groups, with `-I -S` under `env -i` and
only the variables the runtime reads, its own synthesis home, and the real git's
folder and then the system's first on PATH (5.24.0; the CLI, the git hooks and
the release launcher run the same way). Every session start rewrites a launcher
that differs from what the running runtime writes, and an install writes them as
the release it installs writes them: that release's own `refresh_launchers`, run
in a process of its own once `current` leads to it, the installer's own text only
where that code cannot (A55). `current` is a symlink
switched atomically, so a running hook sees the old release or the new one,
never neither.

The SessionStart registration in `hooks/hooks.json` also passes the plugin folder the
harness loaded (Claude Code's `${CLAUDE_PLUGIN_ROOT}`), and Muse's session start passes
`MUSE_PLUGIN_ROOT` or the script's own location; the other events pass their event alone,
as each hook declared in Codex's own `hooks.json` does. OpenCode's plugin and Antigravity's entry add `--from opencode` or `--from antigravity` to each event, and that harness's module translates the payload and the answer. That folder is the harness's own plugin cache, which the
guard does not protect, so since 5.24.0 a session start installs from it only into
a synthesis home that no runtime has been in: the first install. The bootstrap that
runs while the stable hook is missing (`install.py`, which passes `synthesis install
--first`) and the session start itself install nothing where the home holds any of
`releases`, `current`, `bin`, `git-hooks`, `state`, `board` or `sessions`: a runtime
that is there is never replaced from that folder, at any version, and one that was
removed, by uninstall or by any other route, is never installed again from it
(review round 2 of 5.23.1, N6). The bootstrap says why on stderr, and every guarded
call is then held until a runtime is installed again. A newer release reaches the
runtime through the release launcher (`~/.synthesis/v5/bin/synthesis-release
--install-only --tag v<version>`), from a clone of GitHub it verified, a tag on
`main` and `stable` no older than the runtime or GitHub's highest version tag, with no code; or
through setup or `synthesis install <folder>`, each of which waits for the
principal's code in a session (see [The runtime
itself](#the-layers-and-what-each-stops)). When the folder carries a newer release,
the session start says so once, naming both versions and the launcher's line, and
`synthesis doctor` warns while the two differ.

## The four events

| Harness event | Argument | Timeout | Registered for |
|---|---|---|---|
| SessionStart | `session-start` | 10 s | every start, with no matcher, so it also fires after compaction where the harness supports that |
| UserPromptSubmit | `user-prompt-submit` | 5 s | every prompt; it also briefs a session whose project changed since its last brief, and after a pause of ten minutes or more says when the last turn ended, names the other chats where an approval ask is waiting for the person, and keeps what the person types in a chat held to a [finish line](#the-finish-line) |
| PreToolUse | `pre-tool-use` | 5 s | shell tools, the file tools (Write, Edit, MultiEdit, NotebookEdit, `write_file`, `edit_file`, `apply_patch`) and every MCP tool (`mcp__.*`) |
| Stop | `stop` | 5 s | every turn end, which it records for the next prompt; it holds a stopped project to its stop, and shows the person their project's line where it is news ([the finish line](#the-finish-line)) |

The PreToolUse matcher is the regular expression in `hooks/hooks.json`;
`tests/test_hooks_registration.py` checks that every guarded tool reaches it and
that the built-in reads never start it. A harness without matchers (Muse, OpenCode) runs the hook for every tool, and so does Antigravity's entry, whose matcher is `*`; the hook returns at once for tools it does not guard.
Register no other events: `tests/test_hooks_registration.py` fails if more than
these four appear.

SessionStart and Stop each have a second hook in Claude Code alone, `synthesis-hook idle`, which runs in the background
(`asyncRewake`) and keeps no turn waiting. SessionStart's leaves a compaction out, which comes inside a turn. It ends at
once unless `setup.py macs` turned on
[messages between the person's Macs](../skills/synthesis-machine-sync/references/chats-across-macs.md), and in a run with
nobody there. Otherwise it stays until the chat's next turn begins, a later turn leaves a watcher of its own, or seven days
pass. When a message comes for the idle chat it exits with code 2, which wakes the chat, and its one line says to run
`synthesis inbox`. It prints no word of the message. Setup leaves it out of what it declares in Codex, which would wait
for it at the end of every turn, and `codex queue` wakes a Codex chat.

## What the hook reads

Each event reads one JSON object on stdin. Missing fields are tolerated.

| Field | Events | Used for |
|---|---|---|
| `session_id` | all | The session's identity on the board. If absent, the hook reads `SYNTHESIS_SESSION`, `CLAUDE_CODE_SESSION_ID`, `CODEX_THREAD_ID`, `MUSE_SESSION_ID`, `DSH_SESSION_ID`, `OPENCODE_SESSION_ID`, `ANTIGRAVITY_ROOT_CONVERSATION_ID` or `ANTIGRAVITY_CONVERSATION_ID` from the environment. Without `transcript_path`, the approval check finds the transcript the prompt hook recorded for that id, or DeepSeek Harness's log by the id (see [Approvals](#approvals)). Muse names none (`transcript_path` is null), so the approval check finds no Muse record; only the calendar rule finds a Muse session's record, by its id (see [Muse](#muse)). Codex gives a spawned thread's hooks its session's id, and the thread's shell its own: the thread's claims count as its session's (see the Codex notes). |
| `transcript_path` | SessionStart, PreToolUse, Stop | Which harness is running (from where the file lives); the record an approval is checked against; the record a reply's quotes must appear in. |
| `cwd` | SessionStart, PreToolUse | The session's working directory: the workspace for account routing, the directory a shell command starts in, and the ritual line's workspace. |
| `prompt` (or `user_prompt`) | UserPromptSubmit | The text the person typed, scanned for `approve <code>`, with one or more codes after the word on its line, on a line that is a plain approval (see [What counts as the person's prompt](#what-counts-as-the-persons-prompt)). |
| `turn_id` | UserPromptSubmit (Codex) | The turn the prompt came in, whose start in the record says what began it: a code typed in it counts only where the person began the turn (A39), and one in a question card's answer only in the turn that asked or one a card's answer began (R12). A Codex payload that names no turn grants nothing typed. |
| `tool_name`, `tool_input` | PreToolUse | The call to check. A shell command is read from `tool_input.command` or `tool_input.cmd`, as a string or an argv list; `tool_input.workdir` is the fallback directory. A Codex code-mode script (`exec`) is passed on purpose: see [Codex code mode](#codex-code-mode). |
| `tool_use_id` | PreToolUse | The call's own id: for a script sent under `command`, whether Codex's record shows this very call as its code-mode tool ([Codex code mode](#codex-code-mode)). |
| `last_assistant_message` | Stop | The reply to check. |
| `stop_hook_active` | Stop | Whether this turn end follows a hook's earlier request to continue. |
| `background_tasks`, `session_crons` | Stop | Whether something already scheduled will wake an autopilot session. |

A payload sent with `--from` names its harness. Any other is identified first from where its transcript lives: under
`~/.claude/projects` (or `$CLAUDE_CONFIG_DIR/projects`) it is Claude Code, under
`$CODEX_HOME/sessions` or in a file named `rollout-*` it is Codex, under
`$XDG_DATA_HOME/muse/sessions` (default `~/.local/share`) it is Muse, under
`$DSH_HOME/sessions` (default `~/.dsh`) it is DeepSeek Harness. Without a
transcript path it comes from the environment (`CLAUDECODE` or
`CLAUDE_CODE_SESSION_ID`, `CODEX_THREAD_ID`, `MUSE_SESSION_ID` or
`MUSE_PLUGIN_ROOT`, then `DSH_SESSION_ID`, which dsh's adapter sets for its hook, or `DSH_SHELL`, which dsh sets in its shells, then `OPENCODE_SESSION_ID`, `ANTIGRAVITY_ROOT_CONVERSATION_ID` or `ANTIGRAVITY_CONVERSATION_ID`). Codex sets `CODEX_THREAD_ID` in its shell tool but not in hook
processes, which is why every Codex session once showed as `unknown` (M5 defect 2).
A session's recorded harness is never overwritten with `unknown`. An adapter for a
new harness adds its transcript folder and variables to `synthesis/paths.py`.

## What the hook returns

The hook writes at most one JSON object to stdout, in Claude Code's hook output
schema, and decides through that output rather than its exit code. An adapter for a harness with another schema
translates these four shapes:

- SessionStart and UserPromptSubmit:
  `{"hookSpecificOutput": {"hookEventName": ..., "additionalContext": "<text>"}}`,
  text the harness adds to the model's context.
- UserPromptSubmit, to run no turn for a board wake whose mail was read after it was queued (A91):
  `{"decision": "block", "reason": "<one line>", "hookSpecificOutput": {..., "additionalContext": "<the same line>"}}`.
  Claude Code and Codex document `decision: block` as keeping the prompt from running; the context is for a
  harness that runs it anyway, and tells the model to answer in one short line. Only the wake's own fixed text,
  alone, is answered so (see the waiting skill's
  [watchers reference](../skills/synthesis-waiting/references/watchers.md#one-wake-at-a-time)).
- PreToolUse, to block:
  `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "<why>"}}`.
  No output means allow.
- Stop, to send the reply back:
  `{"decision": "block", "reason": "<what to do>"}`. A note for the person
  without blocking: `{"systemMessage": "<text>"}`.

Claude Code 2.1.288 adds every Stop-hook block reason to its list of hook errors,
whether the hook blocks with `{"decision": "block"}` or with exit code 2, and shows
"Stop hook error occurred". The label comes from Claude Code, not from this output:
the documented block shape is the one used, the reply is sent back as intended, and
the label is harmless. Only a Stop `additionalContext` avoids it, and whether that
continues the turn depends on an internal Claude Code setting, so it is not used.

No hook text holds the approval phrase itself: every message rewrites "approve" followed
by a code in the shape the guards issue as "approve code <code>", so a harness that
records hook text as a prompt can never turn it into an approval. Ordinary words after
"approve" are left alone, because every issued code starts with a digit.

## Approvals

When a guard holds a send or a deploy, it files a request under a random
six-character code (a digit, 0 to 4 when the hook files it and 5 to 9 when a shell does, then five hexadecimal
characters), keyed to a SHA-256 digest of the exact call (for a send, the
tool and its whole input; for a deploy, the command and, inside a git checkout, the
commit at HEAD). A retry of the same call keeps its code; nobody can know a code
before its request exists. The block message tells the agent to show the person the
exact text or command and to ask them to type approve followed by the code; it never
prints the two together. The UserPromptSubmit hook finds the code in the person's
prompt and records a grant. The next identical call spends the grant once, and only if
the harness's own transcript of the session shows the person typing approve and that
code after the request was filed. The first preview starts the reply window: a day, or
15 minutes for a request tied to the moment (below). Retrying the identical request in its
chat preserves the code and its original deadline. The first verified submission starts a
separate 15-minute window to begin the action. For a request tied to the moment whose chat
told the person at 10:00, an answer submitted at 10:14 can reach the hook at 10:16 and
authorize a start through 10:29. A duplicate reply does not extend that time.
An on-time start can finish later. Each code in an answer is checked independently.

In Codex, a typed message in a desktop or mobile turn the person started can qualify
while other work runs. When a board notification starts a turn, the hook asks the agent
to put each exact preview on one question card with an empty answer field. A submitted
answer has to match the question in the native chat record. A cleared card, a code in
a selectable response or a queued message of unknown authorship leaves the action held.
The same-chat request survives. Each other harness keeps its own native input checks.

`synthesis approvals` shows this chat’s waiting requests, verified approvals and their
deadlines. Where it cannot read the approval records (a sandbox that keeps the shell out of
them) or the shell names no chat, it says so and exits 1; it never reports that nothing waits.
`synthesis approvals waiting` lists what the person has been asked in every Claude Code and
Codex chat and has not answered: the chat's project and harness, the kind of action, when the
chat told them and the reply deadline. It never shows a code or a request's text, which stay
in the chat that asked. A request counts as asked once its chat's own record shows the agent
naming its code in a message or a question card; a hold the agent answered another way is not
listed. Once one has waited two minutes, the UserPromptSubmit hook says so in one line in every
other chat: once for each change in which asks wait there, and once more for an ask that comes
under its last hour, never on every prompt. On macOS the end of any hook event also posts one
banner with the count of such asks and nothing else, once for each change in which ones they are.
`synthesis approvals stats` counts what became of the requests settled in the last 30 days
(`--days` for another span): granted, expired, typed late, rejected, withdrawn or ended by a
change, how many asks ran out of time, by kind, how long an answer took, how long an approved
action took to start, and how many approvals were never used.
A request waits a day for its answer. One tied to the moment waits 15 minutes from when its chat
told the person, which must itself come within 15 minutes of the filing: a browser or computer-use
step, and the kinds `send-time`, `send-same-day`, `deploy-rapid`, `typed`, `typed-input`, `tunnel`
and `temporary-address`; a send whose words name a clock time, whatever its kind; a shell line that
presses keys, clicks or runs code in another app; and a push or deploy whose commits the guard cannot
read, which its hold says. Where the telling cannot be read (a DeepSeek chat), it ends 15 minutes after the
filing. The deadline a hold prints for such a request is the one counted from its filing. Once the person
has typed an approval, the action must start within 15 minutes, whatever its kind.

An approval also binds what the call depends on, read from this machine alone: the bytes of each file it
names, and for a direct push or a deploy the commit of each checkout's `HEAD`, of any other branch the
push names, and of the remote-tracking branch the current branch follows. When one has changed by the
time the call is made, the guard asks again and says what changed, and the chat's earlier request for
that call and any unused approval of it end, each with a `changed` row. A request of another chat, or
one a shell filed, is not ended so.
The hook keeps with each request the exact call it judged (tool, input and folder), up to 8 KB of JSON,
or its SHA-256 and size past that and for a step that types into a page, an app or a terminal. The note a chat gets when the person approves names the action and
how long ago it was asked. Past 15 minutes the note also carries that exact call, to be made unchanged,
and for a send tells the chat to read the live thread first and to come back with the difference if it
moved.
Type `withdraw <code>` in the chat before dispatch to cancel the request.
The chat ends its own ask with `synthesis approvals withdraw <reference>`, the reference its
preparation printed, or all of them with `synthesis approvals withdraw --all`. The hook answers
either line as it answers a review, runs nothing, grants nothing and prints no code.
The guard spends an approval on the exact action. A different recipient, input file or
permission requires its own preview. Recheck the account, current task and any stated
conditions at dispatch. After an uncertain result, check the provider for the exact
receipt before retrying. Where the provider cannot settle the outcome, hold the retry.
The dispatch log establishes what the guard allowed. The provider establishes delivery.
Explicit send windows, reviewed batches and the operating system’s own prompts keep their
respective limits. A [conditional release](../skills/synthesis-skills-manager/references/release.md#conditional-release) can bind a later start to a reviewed tree and an explicit UTC deadline.

### The sealed folders (the guard's sandbox, 2026-11-15)

Every record an approval rests on lives in `~/.synthesis/v5/approvals/`, which only the
hook writes, and what only the installer writes in `~/.synthesis/v5/install/`; each
harness's operating-system sandbox keeps every shell out of both (the policy files and the
doctor's seal check are their own part). `approvals/` holds `grants/` (one file per live
grant), `requests/` (those the hook files), `effects/` (grants the hook applies itself),
`granted.jsonl` (each typed code the hook spent: the code, what it granted, when the
principal typed it, and the record and line that showed it), `outcomes.jsonl` (one line for
each change of a request's state (`asked`, `told`, how it ended, `used`, and `returned` for a use taken
back because another check held the call): its kinds, its chat and its times, never its code or its text), `records/` (each session's
record, as the prompt hook names it), `sends/` (the window, the day's ledger, batches,
their spends and code records, the sender's tickets), `deploys/`, `desktop/`, `typed/`,
`imessage-sends/`, `stop/`, `release-grants/`, `browser.json` (the latest browser selection), `browser-homes/` (that of
each other Claude account's folder the config names), `browser-accounts.json`,
`calendar-guests.jsonl` (the same-day rule's record of which holds the agent placed still have no guests, A59: a start
line, then each event id a calendar write the guard let through named with a guest, the window of each create that named
guests, and the moments it could not name the event; a torn or corrupt one exempts no hold until the principal removes it
in his own terminal, and the next calendar write begins it afresh),
`lock` and `line-allowances.json`. `install/` holds `codex-user-hooks.json`, `registrations.json`
(what install replaced, which uninstall restores, and setup's record of its DeepSeek Harness install) and `dsh/`
(the adapter's tarball, where dsh's profiles find it). What a shell
may write stays in `state/`: the requests it files (`state/requests/`, named as a shell's
when granted, and never granted under a code the hook filed), the close mark of
`synthesis sends close`, the doctor's notes and the autopilot's pointers. A harness's
sandbox lets a shell write two of these, the requests and the pointers, with the other
places a session keeps its own records in (`paths.WRITABLE`).

- **Review a send window or batch.** Run `synthesis sends open` or `synthesis sends batch`
  in the chat that will use it. The command prepares that scope and prints a
  `synthesis sends review` command with the full launcher path. Run that exact line
  in the same chat within 15 minutes. The installed guard checks the prepared contents
  and presents the window’s channels, project, duration and send count, or every batch
  recipient and message. Its preview carries one approval code. A change to the
  destination or contents requires a new preview. Once the chat’s record confirms
  the principal’s approval, the hook opens the reviewed scope. The commit check also
  files its line for the hook to keep on confirmed approval. `synthesis sends close`
  writes a close mark beside the state, which ends what opened before it and never
  extends anything. The lost-session and gap-review commands read a live, typed grant
  and spend nothing.
- **Share a file with its Slack post on one approval.** An entry of a batch may name its
  file. The review shows the file’s path, size and SHA-256 with the post, and the one code
  covers both. The hook then notes a go in the batch’s sealed state for
  `synthesis sends upload <digest prefix>:<entry>:<file ID>`, for one minute and one use.
  Only the runtime’s own launcher, alone on the line, takes it, and that line leaves the
  sandbox with no second code, as the release launcher’s does.
- **A process that cannot write the sealed folder spends nothing**: `consume`, `void`,
  `alone` and `answered` raise `approvals.Sealed`, naming the folder.
- **A command outside the sandbox** by DeepSeek Harness's `sandbox_permissions` or in the
  desktop app's terminal panel waits for the principal's code of exactly that command, where it
  runs; the release launcher's own line leaves the sandbox with no code. Claude Code's
  (`dangerouslyDisableSandbox`) asks nobody (5.85.0): it goes out when it starts a program that
  has no way inside, synthesis's own among them, or once the chat has run the same command
  inside, and otherwise goes back to be tried there ([which programs, and what works inside](../skills/synthesis-onboarding/references/harness-install.md#everyday-programs-in-the-sandbox)).
  One that needs a code for another reason runs outside, on that one code.
  In Codex the hook is not told: see the next item.
- **What Codex hands its hook of a shell call** is the command and the folder it runs in,
  nothing else (`pre_tool_use_payload` and `pre_tool_use_cwd` in its `exec_command.rs`, read at
  0.180 on December 24, 2026). It never says that the call asks to leave the sandbox
  (`sandbox_permissions`, `with_escalated_permissions`), why, or which program the call names
  under `shell`. So the guard judges the same text whether the line runs inside the sandbox or
  outside it, and Codex's own reviewer, or the person at its prompt, decides what leaves the
  sandbox. A preview in a Codex session is judged by the same two things (5.79.0): before, it was
  judged with the whole call, and asked for a code the command itself never waits for, 64 of the
  209 codes one person typed on December 23 and 24. The guard keeps both rules for a harness that
  does hand those fields over: a line outside the sandbox waits, and a `shell` that is neither a
  known shell named bare nor one no user can write is judged as what runs, `<program> -c '<line>'`.
- **A harness's own settings** change only on the principal's code (H14), by a file tool, a
  shell or the harness's own command: the file that holds Claude Code's MCP servers
  (`~/.claude.json`) is among them, and a `claude`, `codex`, `muse`, `opencode` or `agy` command that changes a harness's settings or starts a session without the guard waits (Approvals, item 5).
- **The guard's own settings** change through `synthesis config apply <file>`, run outside the
  sandbox: it shows the change key by key and waits for the principal's code of exactly that
  file's content, and the runtime's own launcher running that line outside the sandbox needs
  no second code. A file tool's write of `config.json`, a harness's hook or sandbox settings
  or a launch agent waits for the code of that call.
- **An MCP tool that writes a file** is judged by its path arguments exactly as a file tool is,
  in the same words (H7): an MCP server runs outside every sandbox, so a write into a sealed or
  protected folder is refused, one of the guard's settings, a harness's settings, a git hook or
  a shell's startup file waits for the principal's code of that call, and one into another
  session's claimed file is refused. Any MCP tool but one whose name says it only reads (a verb
  that reads, or a screenshot, and no word that writes, says or uploads) is taken to write; the
  desktop app's and Codex's own tools that open or show a view (`open_in_editor`, `reveal_path`,
  a pane's, Codex's `open_in_codex`), known by their whole names, read, since each later write is
  judged on its own. The desktop app's `change_directory` and `request_directory` let the session
  write in a folder at once, and the first moves its folder there: each is refused for a folder
  that holds or lies in a protected place, saying so, and passes for any other. Its paths are
  the strings under a key that names one (`path`, `relative_path`, `file`, `source`,
  `destination`, `uri` and the like), in a list or a mapping at any depth. Each is read as a
  server that takes a path reads it, joined to its folder (so `x://../..` and `file:../..` climb
  as written; an address of another scheme whose path never climbs names no file, unless the
  folder it joins lies in a protected place), and a file URI as its decoded path too; a copy's
  source is only read. A relative path is read from the
  session's folder, from the folder Claude Code started its servers in (`CLAUDE_PROJECT_DIR`,
  which a `cd` leaves) and from each folder the same call names (`root`, `workspace`, `cwd`,
  `project` and the like). A folder it names is judged with each protected place inside it,
  since moving the synthesis home away and back, or removing `~/.claude`, reaches every sealed
  folder there. A call that sets the folder its server reads relative paths from (Serena's
  `activate_project`; a project, root or workspace activated, opened, set, switched, changed,
  selected, used or loaded) is judged by that folder: the session's own, or the one Claude Code
  started its servers in, changes nothing, one that holds or lies in a protected place is
  refused, and any other, or a registered project's name that only the server can place, waits
  for the principal's code of that call.
- **The installer** refuses, naming the folder, where it cannot write the sealed runtime,
  rather than install half of it.
- **Trusted policy files.** The guard requires approval for edits to the configured commit policy,
  disclosure ledger, travel preferences and judge keys. It also checks direct changes to the holds
  ledger and launcher selection. Read-only access is available. When a Git operation would change
  a trusted file, the prompt identifies the affected file. Fetching first lets the guard inspect a
  specific revision. The approved holds-ledger helper must match the installed release byte for byte.
- **Python source.** When inspecting a script or local module, the guard honors Python's encoding
  declaration, byte-order mark and newline conventions. If it cannot establish the interpreter's
  reading, it requests approval bound to the source bytes. The doctor uses the same reader for
  Python programs used by hooks and connectors.
- **A Muse, OpenCode or Antigravity session gets no approval** until its shells are shown to be kept out of the sealed folders: its prompt hook grants nothing, a grant made elsewhere lets nothing through there, and a held call says to make it in Claude Code, Codex or DeepSeek Harness. Muse's sandbox is not shown to seal them, OpenCode has none, and Antigravity's record does not tell a typed prompt from one that a program sent.
- **The move.** The first install or hook that finds `approvals/` not there moves the old
  records out of `state/` (and merges a line store the config once placed elsewhere),
  once; after that a file in an old place is a shell's and stays where it is, and the
  doctor's `approvals` line fails while one is there.
- **Residual.** A shell-filed request can misdescribe what its code approves (it deceives
  the principal; it forges nothing). What a Codex session types into a program it has running
  (`write_stdin`) reaches no hook at all (The layers, item 2). The plugin caches
  are sealed by the sandbox alone: the skills' scripts run from there, so the guard does
  not hold a program that reads them. A server's folder set where the guard never sees it, in
  the server's launch command or by a switch the principal approved, is not one the guard reads
  a relative path from: Serena keeps such a path inside its project, but a server that does not
  can reach past that folder with `..`.

The commit check uses the same approvals for a disclosure hit: a line in a file or a
commit message that matches the principal's exposure patterns. No word list can tell a
leak from a legitimate mention, and agents that reworded, split or assembled a term at
run time to get past the check weakened the text and defeated the check, so the
principal ruled (2026-10-06) that a legitimate line is approved instead, and that a
flagged term is never reworded, split, encoded or built at run time to get past any
guard. The request is keyed to a SHA-256 of the repository (its normalized push
remotes), the path (or `commit message`) and the line's exact bytes. The check runs in
the agent's shell, so it only files the request (in `state/requests`); once the session's
record shows the principal typing its code, the hook keeps the line in the sealed store,
`~/.synthesis/v5/approvals/line-allowances.json`, as that hash and a date, so the line
passes from then on; an edited line or a new place asks again. `git commit` from an
agent's shell has no hook payload, so the check finds the transcript by the session id
the shell carries: `CLAUDE_CODE_SESSION_ID` (seen in a live Claude Code shell),
`CODEX_THREAD_ID` (Codex sets it in its shell tool) or `MUSE_SESSION_ID`. Muse 1.4.3's
binary names `MUSE_SESSION_ID`, but the M5 run could not show that its shell tool sets
it (the offline provider calls no tools); until a live Muse session shows it, a Muse
agent sets `SYNTHESIS_SESSION` to its session id for the commit. OpenCode's shells carry `OPENCODE_SESSION_ID` and Antigravity's `ANTIGRAVITY_ROOT_CONVERSATION_ID`, by which the check knows the session's claims; no approval counts there. Credentials are never
approvable; vendors' published example keys pass by exact value.

The person's prompt is the only source of an approval (R3.0). The agent runs as the
same OS user as the hooks, so a grant file proves nothing on its own: in the M5
sandbox an agent granted its own send by piping a made-up prompt into
`synthesis-hook user-prompt-submit`, and it could as well have written the grant file
(M5 defect 1). That is why a grant is checked against the harness's record when it is
spent.

### What counts as the person's prompt

| Harness | Record | Counts | Never counts |
|---|---|---|---|
| Claude Code | `transcript_path` (JSONL) | `user` entries, and `queued_command` prompt attachments (typed while the agent worked), whose `origin`, when present, is `human` | tool results; `isMeta` entries (Stop-hook feedback, messages from other sessions); `isSidechain` entries (subagents); compaction summaries; hook attachments; the agent's own text |
| Codex | `transcript_path` (the rollout JSONL) | `UserMessage` items in a turn the person began, whose start (`task_started`) names `composer` (the Codex app), `remote_ios` (its iPhone app) or `send_user_message_async_question` (a card's answer) and neither a parent turn nor an agent (A39); a question card's answer only in the turn that asked it or one a card's answer began | function-call output; command items; developer messages (hook context); `HookPrompt` items and `<hook_prompt>` messages (Stop send-backs); a message in a turn anything else began (`queue`, which `codex queue` from a shell makes too, `exec`, an automation's heartbeat, an app's tool, a plugin's suggestion, Codex's reviewer, another agent), or whose start names no trigger or is not in the record, the `user_message` events of older rollouts among them |
| Muse | `transcript_path`, which Muse's hooks get as null, so the approval check finds no record and nothing counts (a Muse session grants nothing until Muse's sandbox is shown to keep its shells out of the sealed folders); only the calendar rule finds the session's log, by its id (see [Muse](#muse)) | `runtime.user_intent.accepted` chat intents on the main surface, from this session | runtime-hook context blocks; tool records; intents from another session |
| DeepSeek Harness | the session's log, found by its id under the sessions root setup recorded, read with `compression.zstd`; protection is claimed only as far as the adapter's live run passed ([What synthesis claims](#what-synthesis-claims-in-deepseek-harness-and-what-it-does-not)) | `user/message` with source `user`, an `rpcId` and no `principal`, after a fork's seed marker, in the desktop and web profiles, in a session no writable folder or full access unseals ([DeepSeek Harness](#deepseek-harness)) | injected context of every kind (instructions, runtime context, the skill catalog, hooks, synthesis's own); schedules, goals, team and agent messages, tools, retries; a `user` prompt with no `rpcId` (an SDK's, a headless task's) or with a `principal` (a LiveShare viewer); history inherited before the seed marker |
| OpenCode | none that a hook can read | nothing | everything |
| Google Antigravity | the conversation's transcript, which shows a prompt that a program sent as it shows one that a person typed | nothing | everything |

Inside a counted prompt, text the harness wraps in a tag block (`<system-reminder>`,
`<task-notification>`, `<bash-stdout>`, pasted content) does not count. Nor does a code the
person only names (R10, 2026-11-27: a question that named a displayed code granted its send): a
list counts on a line that is a plain approval, with nothing before its first `approve` in that
sentence but yes, ok, please and the like, a list's mark or markup, no quotation open around it
and no quoted line, and no question mark or word that makes it conditional, changes it or puts it
off (if, unless, once, when, after, before, until, but, except, wait, hold, later, first, should
and their like) anywhere in its paragraph, or, on a list's item, in the item or the lines before
the list. The prompt hook and the record's check read a prompt by this one rule. A script run
from a harness's shell (the iMessage sender) has no hook payload, so it finds the
session's transcript by the session id its shell carries, at the path the prompt hook
recorded. That path counts only inside the folders each harness keeps its records in as
the prompt hook's environment named them, recorded beside it: the environment of the
command running the script, which the agent sets, never names them. When there is no
transcript, when it cannot be read, or when it does not show the prompt, the grant is
spent unused, the call is blocked with that reason, and the request is filed again. A
harness that gives no transcript cannot carry approved sends or deploys until it does.

### The layers, and what each stops

1. **The transcript check where the grant is spent** stops a grant the agent made by
   feeding the prompt hook a made-up prompt or by writing the grant file, and stops
   tool output, hook text or another session's message that carries the code.
2. **The shell guard** refuses a command that carries a pending code (for example
   `codex queue <thread> "approve <code>"`, or `claude -p --resume <id>` with it), that
   runs the stable hook or `synthesis/hook.py` for any event, or that changes anything in
   the v5 state folder, its board (which only the `synthesis` CLI writes, so that Codex's
   sandbox may be granted it without reaching the state folder), a harness's transcript
   folder or the approved commit lines.
   - **A record of a hold.** The refusal of a command that carries a pending code says how
     to record a hold without one: leave the code out (the call, the check that held it and
     the time are the record), or write the record with the harness's file tool, which
     writes only the file it names and is judged for that file (A10, 2026-11-18).
   - **How it reads a path.** Every write in the command is resolved and judged, whether or
     not the command spells a protected folder out: relative to the session's folder (or the
     folder a Codex or Muse shell call names as its own, its `workdir`), to a
     `cd` (`cd -`, `pushd` and `popd` are followed), to where `env -C` or `sudo -D` sends
     the command, through a variable, through a link the same command makes (a relative link
     is read from the folder it is made in). A command is read once for each value it gives
     a variable (`D=…`, `D+=…`, after `export`, `readonly`, `declare` or `env`, in a `for …
     in` list, inside a quoted script), with the environment's value for one it does not
     set, the default a use carries (`${D:-…}`) and an end trimmed by `%` or `#`. The words
     after a shell's script (`sh -c 'script' name word`, `sh -s word` with the script on its
     input) are put where the script uses them (`$1`, `"$@"`), as the shell takes them and
     quoted for where they land (quoting starts over inside `$( )` and backticks); a
     script that gives them its own values (`set --`, `shift`, a function) is left as
     written. `$PWD` and `$OLDPWD` are the folder each command is in and the one it was in
     before, in its own words and targets; a script it hands a shell puts its own. A word
     that begins `~-`, `~+` or `~N` (OLDPWD, PWD or the folder stack, which a line may set
     where no word shows) is a value the guard cannot read: a write target or folder spelled
     so is one it cannot place, a program run from one is known by no name, and where a
     program's words decide what it writes it may be any option or a target joined to one
     (review round 1 of 5.25.2). `~` and
     `$HOME` are the home a command gives itself when it sets `HOME`; a line that gives
     `HOME` a value the guard does not read (`read`, `printf -v`, a loop over it, a
     parameter that assigns) and then uses it waits, but text it only prints or hands a
     program as input (`echo "HOME: $HOME"`, a heredoc fed to anything but a shell) gives
     `HOME` no value (5.24.0). A process substitution (`diff <(…) file`) is a file's name
     to its command and its own command is read; a `case` statement's patterns run
     nothing; and an alias is one a command on the line defines, never a word in a
     message, a note or a heredoc's body. A word
     that starts with a substitution the guard can read is read with what that names put
     in: the folder of a path that is spelled out (`$(dirname <path>)`,
     `$(realpath <path>)`), a fresh temporary file or folder (`$(mktemp)`, `$(mktemp -d)`,
     made where its template says), the folder the command is in (`$(pwd)`), the top of
     the repository it is in (`$(git rev-parse --show-toplevel)`, asked of git as the
     command will ask). That holds for a `cd`, for a target and for a variable given one
     (`out=$(mktemp)`). After a `cd` it cannot read (any other substitution, a variable
     the command does not set), a bare file name is a write it cannot place: in a command
     that names a protected folder that write is refused, and so is a script run there
     that writes. `NAME=value` inside a program handed to another interpreter (a keyword
     argument, a statement of that program) is that program's text, not a variable the
     command sets.
     A path is compared the way a Mac's file system finds it, whatever its case, and every
     protection, the file tools' and the connectors' too, reads a second spelling the kernel
     resolves as the path it names (H6): `/System/Volumes/Data` before a path (macOS's Data
     volume, where every folder a person can write in is firmlinked to `/`), the kernel's
     `/.nofollow/` and `/.resolve/<flags>/`, and a doubled slash, as many as lead the path; a
     `..` written straight after one of the kernel's two prefixes is read before them, so that
     one form is not covered. The words decide, in any case, so a path the rule names wrongly is
     one only root can make or one the kernel refuses, held as the path it names. A path through
     `/.vol/<device>/<inode>` names a file by its inode, which no rule of words can place: a
     write through it is refused as a protected folder's is, unless a `..` climbs back out of it,
     which this rule does not cover, and `cat` and the other readers may still read through it.
     A few exact comparisons still want the usual spelling, each in the
     stricter direction: the release launcher's line runs with no code only when it and its
     checkout are spelled as usual, an attachment from the outbox and the runtime's own git-hooks
     folder named in `core.hooksPath` are known only by the usual spelling, and an approval binds
     the folder a command runs in as it is spelled, so the same command from a second spelling of
     that folder waits again.
     A target outside a protected folder may still change one, and is judged so: a folder
     changed throughout that holds it (`rm -r`, a move, a recursive copy or sync onto it,
     `chmod -R`, a `find` that deletes or runs a changing command), and a filename pattern
     that selects a path inside it. The guard recognizes zsh groups and numeric ranges, shell
     bracket classes and Bash extended patterns. Quoted and escaped characters keep their literal
     meaning in filenames, including new output files. When shell options can change a selection,
     the guard considers the possible readings. If it cannot resolve the paths within its limits,
     it asks for explicit filenames or approval.
   - **What counts as a change.** A redirect; what a file utility changes (the destination
     of `cp`, `ln`, `install`, `rsync` and `ditto`, with `-t`; both ends of `mv`; `tee`,
     `touch`, `truncate`, `mkdir`, `rmdir`, `rm`, `unlink`, `shred`, `chmod`, `chown`,
     `chgrp`; `dd of=`; `sed` and `perl` editing in place; a compressor that replaces its
     file; what `sort -o` (behind other letters or shortened too), `uniq` or an awk program writes (its redirects, and what a
     command it is given as a plain string writes); what `find` deletes or runs a changing
     command on (in the folders it searches: its operands, and BSD's `-f <folder>`), and
     what each command it runs writes besides, read in the folder of what it found when
     `-execdir` or `-okdir` runs it (the top of the search, and each protected folder under
     it); the files `xargs` hands such a command; a hex dump's second operand, which is its
     output, also when the first is `-`; what `trap` keeps to run when the shell ends, also after `--`); an interpreter script that writes there; and a path inside one of those
     folders handed to any program the guard does not know to only read it. An inline
     program for an interpreter the guard does not read (`php -r`, `lua -e`, `Rscript -e`
     and their like) is held for each path it names. What `printf` prints into a shell is
     its format with its words put in. A word handed to such a program may be a script it runs (`watch`, `ssh`,
     `osascript`), so in a command that names a protected folder each word with a space in
     it is read as a command line too. A line of it counts as a command where it starts
     with a program the guard has a rule for (a shell, an interpreter, a file utility,
     `awk`, `sed`, a hex dump, an interpreter it cannot read, or a reader such as `date`,
     `grep` or `git`, which may still redirect), and is held for what it writes, runs and
     starts; it is not held for a path it is merely handed. A shell's own words and words a
     sentence starts with (`select`, `for`, `case`, `read`, `which`) start no command there. Words for a
     reader are left alone: the value of a message option (`--body`, `-m`, `--title`,
     `--prompt` and their like), given apart or attached as `--body=…`, the words given to `claude`, `codex`, `muse`, `opencode`, `agy` and `gh`, which run under their own guards, and a sentence that mentions a folder or shows a
     query (`select … where n > 5`).
   - **How it reads a Python program.** A program given to Python inline (`-c`, in each form
     Python takes it: `-Bc PROGRAM`, `-cPROGRAM`) or on its stdin is read by its syntax, and
     alone: another command's heredoc is not its text. A write is a file opened to write, a
     `pathlib` call that changes a file, a call into `os`, `shutil` or `subprocess`, a
     database opened, an archive unpacked, an in-place `fileinput`, the standard library's
     own writers (a log file `logging` is told to keep, `urlretrieve`, a temporary file
     made in a folder `dir=` names), a call named as a writer in any library, a module's
     own function that removes or moves, and a store or a file a library opens to be
     written (`shelve.open` and `dbm.open` unless told to read, `h5py.File(path, "w")`,
     `ExcelWriter(path)`, `np.memmap(path)`, a tree's `write(path)`), however the call was
     imported or renamed. A writer by its name is judged at the argument that writer
     takes as its path: the first for `to_csv` and its kin, `tofile`, `savefig`, `imsave`,
     `imwrite`, the `write_csv` family, a thing's own `save` and numpy's; the second for
     `dump` and for `save` in the libraries that take the thing first (`torch.save`,
     `joblib.dump`, `pd.to_pickle`); either, when it reads as a path, for a name the
     reader does not know (`to_<anything else>`, `write_<anything else>`, another
     module's `save(a, b)`). At the place a writer takes its path, a bare name is a
     file where the program stands and a path built from a protected one is that path,
     while an object, an open file or a buffer is no path; what is handed besides the
     path is content, whatever it spells. A function of the program's own named like a
     writer is read as it is written. An archive is judged
     where it lands: the archive unpacked and the folder packed are read. A link a program makes is judged at both ends, and none is made at
     a path that is the agent's own. A target the program spells out (a string, a name given
     one once, strings joined, a path built with `os.path.join` or `Path`) is judged where
     it leads. A name is read through every value the program gives it. Where it is read,
     that is the value its own body last gave it by a plain assignment, with whatever a
     branch, a loop or another function may have given it since; before any, it is what
     each caller handed the function. Each function is read by its own names, so two
     functions that both call what they are handed `path` are read apart, and a call of
     the program's own function is read by what that call hands it and what the function
     then hands back; a name the function itself gives another value, in a branch or a
     loop, is that value or the one it was handed, and a default of `None` is no value. One of two values (`a if c else b`, `a or b`), what a loop visits (a
     list the program spells out, its rows, `zip`, `enumerate`, a table's values), what a
     walk or a pattern finds (a path under the folder walked) and a template filled
     (`format`, `%`, a list joined) are read the same way. A member (`job.out`,
     `cfg["out"]`, `cfg.get("out", x)`, `rows[0]`, `os.environ["OUT"]`, `Path.home()`) is
     read by the thing that holds it. Each object, table and list the program makes is
     one thing, known by the place that makes it, however many names it is kept under
     and whatever it is handed to; what a function of the program's own hands back is
     read with what that call hands it, so a factory called for a transcript and for a
     file elsewhere makes two objects. It holds what it was made with: a table's entries (by
     a key, by a key held in a name, any of them when the key cannot be read; a table
     made from pairs, from another table or from a union holds what those hold, and one
     made from rows that cannot be read may hold anything), a list's places, what the `__init__` that runs gives each field from what that call hands it
     (a class without one of its own is built by the one it inherits, and a base's is
     followed through `super().__init__`), a data class's or a named tuple's field by
     place or by name, the class's constants and properties, a parser's defaults, and for
     a class that keeps its keywords as its fields (`self.__dict__.update(kw)` in its
     `__init__`) the keywords it is built with. And it
     holds whatever any statement gives it afterwards (`x.out = v`, `d["k"] = v`,
     `update`, `append`, `setattr`), through any name it is reached by, and a table
     filled from literal rows (`for key, value in rows: cfg[key] = value`) keeps each
     row's value under that row's key; what is given
     through a name that cannot be followed may be in any of them, and a thing whose
     maker cannot be read (`json.load(f)`) holds only what the program gives it. Along
     one path from one name, in statements that run once and in order, the last plain
     gift stands for those before it, so a table's entry read for a transcript and then
     given the file to write is that file; in a function, and through any other name,
     every gift counts. The environment is such a table: a variable holds what the
     command gave it until the program gives it another value, and `Path.home()` and
     `expanduser` use the home the program has where it asks. A table or a row spelled
     out once and only read, handed as `f(**table)` or `f(*row)`, is read as if written
     out. A target lands in a protected folder if any reading does. A value the reader cannot read makes the target one it cannot read, and
     that target is judged by what it is built from: a protected path in a string, or a
     name one reached through an assignment, a loop, a `with`, a default, a call to the
     program's own function or to one kept under a name, a list, an attribute, a class's
     fields, a parser's defaults or the environment the program sets itself. `~` is the
     home the program or its command gives itself, else the session's. Some of what is built from a path names no
     folder: its last part, one part counted from its end (`p.parts[-1]`,
     `path.split("/")[-2]`), a path taken relative to a folder that holds it (`relative_to`,
     `os.path.relpath` with its start), a path flattened into one name, a digest, a length.
     A fresh temporary folder (`tempfile.mkdtemp()`, `TemporaryDirectory()`) is a folder
     somewhere else. The words after the program are placed where it
     reads `sys.argv[n]`, and a variable of the environment where it reads it by name. Taken
     another way (a slice, an argument parser, the whole environment), one that names a
     protected path makes any write a refusal. What the program reads from a file is content
     and names no path (the `.name` of a file it opened is that file's path), and a copy out
     of a protected folder changes only the copy. The folder a call is made in is followed
     in the order the program's statements run: a folder change that is a statement of the
     program (`os.chdir`, `os.fchdir`) is sure, and a relative one is taken from wherever
     the program stood. The body of a `with`, of a `try`, of a branch, of a loop and of the
     program's main block is followed the same way, statement by statement: a branch may
     not be taken, a loop may run no times or leave at any point, a handler and a `finally`
     may start from any point of the `try`, and the body of `with contextlib.chdir(folder)`
     runs in that folder, after which the program is back where it was; a change inside
     `with contextlib.suppress(...)` may have failed and been passed over. A change inside a
     function may come at any time. A descriptor stands for the folder it was opened on,
     as that folder stood when it was opened (`fchdir`, `dir_fd=`), also one opened beside
     another; a number, and what `os.open` or `mkstemp` hands back, names no path. A command the program spells whole (`subprocess.run([...])`,
     `os.system("...")`, asyncio's and pty's ways to start one) is judged as the shell guard
     judges that command: in each folder the program may stand in or `cwd=` names, as the
     program `executable=` names, with the variables the program has put in `os.environ` or
     in the mapping it hands over as `env` (a dict, a copy of the environment, one kept
     under a name, under a second name, or added to later), with the words after a shell
     list's script, and with a script fed on its input or written down a pipe to it read as
     that command's script: a pipe belongs to the process it was opened for, under whatever
     name the program keeps that process, and what is written down it piece after piece is
     one script (a pipe the reader cannot tie to a process is read as every process's).
     What is written to `os.popen(command, "w")` is that command's input. In a list, a
     word built round a path the program found (`'echo x >> ' + str(p)`) keeps that path,
     and a script for a shell or an interpreter that cannot be read at all, built from a
     protected path, is refused.
     A relative path the program makes whole (`os.path.abspath`, `realpath`,
     `Path.resolve`, `os.getcwd()`, `Path.cwd()`) is whole from where the program stood at
     that call, wherever it stands when the path is used; `with_suffix`, `with_name` and
     `with_stem` spell the file they name.
     Handed anything else that is built from a protected path, or built from values the
     reader cannot read while it names one, it is held as a write; so is a command that
     leaves a variable to its environment while the program keeps a protected path in a
     mapping. A tree removed, moved or
     copied over whole (`rmtree`, `move`, `rename`, `copytree`) that holds a protected
     folder changes it (the folder of the approved lines too, when it is removed or moved
     away), and what a walk or a pattern over such a folder finds (`os.walk`, `glob`,
     `rglob`, from a relative folder or glob's `root_dir` as well, and through a link) may
     lie in it: of what a walk hands back, the folder is a path and the names in it are not.
     A program that runs code it builds (`exec`, `eval`, a module it names at run time)
     cannot be read: it is taken to write, and is refused while it names a protected path,
     is handed one or runs inside one; so is one that reaches a call by a name it builds
     (`getattr` with a built name or on a module, `vars()`, a module's `__dict__`,
     `functools.partial`, `operator.methodcaller`, `ctypes`). A program with a syntax error
     is judged as below.
   - **None of what follows asks the principal** (5.84.0). A program this guard can't tell apart from
     one that writes runs where neither its line, nor a script it runs, nor a configuration it
     follows names a sealed folder (these protected folders but for the installed runtime),
     hands over the synthesis home whole, or uses synthesis's own code. Where one does, nothing
     runs and the command goes back to the chat with how to write it. "Held" and "waits" below
     mean that. Three things the guard can't read do ask: a program run straight from the
     internet (`curl … | sh`), one whose text shows a write into the guard's settings, a
     harness's or a shell's startup file, and one that starts a background service.
   - **A program the guard does not know to only read** (5.22.1). A list of the ways to write
     never ends (a one-line copy in a language the guard does not read wrote a transcript and
     a grant, and so did a launcher in front of one, git with an option that writes, a hard
     link and an archive whose members carry their own paths), so the guard keeps the other
     list. A command any of whose words, options or program text names a protected folder or
     a folder above one passes only when its program is a known reader: a program on the
     readers' list with none of its own options that write or run (`less -o`, `less +!…`, `rg --pre`,
     `sort -o`, `sort --compress-program`), git with a read subcommand and none of its options that write or run
     (`--output`, `--work-tree`, `-c`, `--config-env`, a pager, `--ext-diff`, `--textconv`),
     `find` and `eval` (what each runs is judged as a command of its own), a hex dump with one
     file, plutil and defaults in a form that only prints (A13: plutil's `-p`, `-lint` and
     `-help`, `-type` and `-extract … raw` with no `-o`, `-extract` and `-convert` with `-o -`;
     defaults' `read` and `read-type`; a word the shell may still make an option, such as a
     substitution or a pattern, keeps any form held), an awk program read with certainty that
     has no output redirect, pipe or `system`, a sed program read with certainty (bracket
     expressions as BSD sed reads them) with no `w`,
     `W` or `e`, a shell whose script is on the line, on its input or in a file `cat` pipes to
     it (each of its commands is judged; a script on its input that cannot be read waits),
     Python its reader proves, and the plugin's own scripts: those inside the release the guard
     runs from (`releases/<hash>/` under the synthesis home) and nowhere else, run by the
     interpreter's plain word (Python's with `-s`, `-S` or `-I`, which leave out the user's own site
     folder; a help request, `--help` or `-h` alone, needs none: A10). A copy in a harness's plugin cache
     is judged as any other script, whatever its bytes, since what it imports lies in folders the
     agent can write (its plugin's `synthesis/`, the skill's root, a module planted beside it:
     review of 5.23.1, finding 1). When such a copy, or the runtime's own copy run without `-s`,
     waits, its hold names that cause and the same command with `-s` on the runtime's own copy,
     which runs with no code in its place (A40, 2026-12-01). It names that command only where it
     would: the line runs the script by the interpreter's plain word, gives it no environment of
     its own, writes no file but `/dev/null` and names no protected folder; the script is not one
     of the release kit's; and its runtime copy follows no configuration file that names a
     protected folder. A script that runs git itself also waits, from any copy, on a repository
     whose own config or hooks name a program git would run there, and that hold says to read
     the repository with `cat`, `head` or `grep`, which run no program. The installed
     runtime (`releases`, `current` and `bin` under the synthesis home) is a protected folder, so
     no command plants or changes a file there. A
     script, a module or Python on the line that uses synthesis's own code from outside the
     release waits only when it names one of synthesis's functions that write (its state,
     approvals, send windows and batches, board or archive: the list a test keeps to what the
     source shows, under any name it is imported by, called or not), reaches that code in a
     way its reader cannot follow (`getattr`, `vars()` or `__dict__` on it, a module handed
     on, a name its module only imports, a name or code it builds, `import *`), or writes
     where synthesis's own paths lead (`paths.state()` and the like, spelled out as the
     folders they return where they can be); using it by name to read passes (`guards.check`,
     `paths.home()`, `yamlish`, the board's readers), as does a function the source shows
     never writes, handed on.
     Python on the line (`-c`, or a program on its input) is proved only where none of the
     agent's modules can stand in: run with `-I` (or `-P` with `-E`), or with no file or
     package where it runs named like a module it imports, none the line writes there, and no
     `PYTHONSTARTUP`, `PYTHONHOME`, `PYTHONUSERBASE` or `PYTHONSAFEPATH` set on the line, nor a
     `PYTHONPATH` unless each folder it names is there when judged, holds no module the
     program imports, no `sitecustomize` or `usercustomize`, and nothing that hides a module
     of Python's own installation (its standard library and site-packages, not the folders
     the guard's process was started from; a folder with no `__init__.py` hides nothing) but
     a `synthesis` package byte for byte the guard's own, and is neither written into by the
     line nor beside another program on it that may fill it unseen (review round 3 of
     22.21). A
     script file, or a module run with `-m` from the folder that holds it, is judged by what
     its text shows (after the 30-day replay: proving every expression held about 3,700
     commands a month): read whole up to 4 MB, with each module of its own it imports (a file
     or package beside it named like no module found elsewhere, or one its package names
     relative to itself, and theirs in turn), it waits only when the command or that text
     names a protected folder and the text holds a write or a run the reader recognizes that
     it cannot place outside them; a module of its own waits on any such write, since what
     its functions are handed comes from another file. A file beside it named like a module
     found elsewhere stands in, and waits; a module run with `-m` found anywhere else waits
     whenever the command names a protected folder, since its first file is not the program
     it runs (pip's and pytest's hand everything on) and need not be this Python's. A file
     argparse opens to write is a write. A hold for want of only isolation says that `-I`, or
     a folder or line without the module or variable, needs no code; a git read it spells whole (a list that starts with `git`, a read
     subcommand, no option that writes or runs, no shell) is a read wherever it points. Anything
     else goes back to the chat; the answer names the program that runs and says to read with
     `cat`, `head`, `tail`, `grep` or `jq` (or a redirect of `cat` for a copy). A command that
     does ask takes a code for exactly that command, the folder it runs in and the size, time
     and digest of every script it runs, so a script rewritten after the approval is a new one. Words are judged wherever the program sits, so a launcher
     (`script`, `arch`, `time -p`, `xcrun`) hides nothing, and after the shell's own expansions:
     brace lists (`{a,b}`, `{1..3}`, nested) and every redirect bash and zsh accept (`>|`,
     `>!`, `>>!`, `&>!`, `>&!`, `&>>`, `<>`). A name hides nothing either (22.32): a command
     word the guard judges by name (a shell, an interpreter, a reader, a file utility, a wrapper
     and their like) that leads to a script rather than a compiled program, by its own path or
     found on PATH as the shell looks it up (also when a wrapper or `find -exec` starts it, or
     the line gives PATH itself), is judged as that script too: the command its `#!` line
     starts, or a shell for a file with none, beside its judgment by name. A builtin the shell
     runs itself is not looked up, and the commands that really are scripts pass where their
     installer puts them (the guardrails' config reference, "Commands judged by name"). A
     folder is named by its path in any case; on the
     command line, each word only by its own path (after `~`, variables, `..` and links), so
     parts in two words never join (2026-11-15: a skill script's path in the harness's plugin
     cache and a project page's path were read together as naming the transcripts); in a
     program's text, by the parts of its path below the home folder within one statement,
     however they are joined (`Path.home() / ".claude" / "projects"`, `$ENV{HOME} . "/" .
     ".claude"`), but never from two paths written whole, and a path written whole only where
     they stand one after another;
     by a variable that holds it, a folder above it or a place inside it, with the rest of the
     path anywhere after it; by a path that leads into it through `..`, a link made beforehand
     or one the line makes; by a folder between it and the home folder or such a variable,
     handed as a word; by standing in the state folder, its board or the session archive (in a
     transcript folder, by the bare name of a file that is there); and by the files `xargs`
     hands a program on a line that names one. A project's memory notes, a session's saved
     workflow scripts and saved tool results name no folder. Values of message options and the words given to `claude`, `codex`, `muse`, `opencode`, `agy` and `gh` are left alone. An archive tool that
     unpacks where it stands in a folder that holds or lies in a protected one, or where its
     members say (`-P`, `--absolute-names`, `--insecure`, `pax -r`), waits too; a copy into
     such a folder stays refused. A script file outside the runtime release that names one of
     synthesis's writers waits (the release script and onboarding's setup, run from a
     checkout, are such files); Python on the line that reaches synthesis's code in a way its
     reader cannot follow is refused. The guard reads only regular files a command runs as scripts, bounded in
     size and opened without waiting, reads each script and its own modules once a call (at
     most eight scripts, 64 modules a script), stops reading a program at the call's
     deadline, in every pass its Python reader makes over it (from 5.71.0; before, the passes
     that follow each name's values never asked for it, and a branch's copy of the meeting
     verifier ran 6 seconds past it, into the hook's bare 4-second timeout), and a
     command it cannot finish judging within 3 seconds runs, or, where what was read by then
     names a sealed folder or synthesis, goes back to be made once more. The
     review of a staged line (`synthesis approvals review`) judges it within the same time
     and answers with the hold the call itself gets. It refuses, as another review command,
     a staged line that runs `approvals review` or `sends review` at any depth the shell
     reader follows, and one holding those words where the reader cannot follow what may run
     them; words that are only data (a quoted heredoc body a reader takes in, a quoted
     argument of a program that runs none of its words) leave the line judged as any other.
   - **Standing in a protected folder.** A program can write where it stands without naming
     a file (an archive unpacked, a script file). Inside the state folder, the board or the
     sessions archive, where no session has reason to stand, only a command the guard can
     read runs: a reader, a file utility (judged by its targets), or a script given inline.
     Anything else is refused and told to run from another folder. Inside a harness's
     transcript folder, where sessions work on saved tool results, other programs run; a
     Python program given inline is read there too, and each of its writes must be led by a
     plain folder somewhere else (`/tmp/out/` followed by a name it computes passes; a bare
     name, or a folder that holds a protected one, does not). The same holds wherever the
     program may stand in a protected folder after a `chdir`; once a statement of the
     program has surely taken it elsewhere, its writes are judged there. (Applied to
     transcript folders as well, the standing rule refused 17 real commands in a 30-day
     replay, all needless.) A list of
     the programs that write never ends, so the guard keeps the other list: the usual
     readers (`cat`, `head`, `tail`, `grep`, `ls`, `jq`, `wc`, `diff` and their like) may
     be given such a path, an interpreter or a shell is judged by the script it is given,
     and `git` and the `synthesis` CLI pass, since they keep the approved lines and the
     board. Anything else is refused and told to read the file with `cat` and pipe it in,
     or to copy it out.
   - **A project's memory notes** (`*.md` under `<project>/memory/` in Claude Code's
     projects folder, under either spelling of the folder) are the agent's to write, move,
     remove and hand to any program, by shell, by file tool or by an inline program, and
     the folder may be made. A link made there is refused, and a path is judged where it
     really leads.
   - **A session's saved workflow scripts** (`*.js` directly in
     `<session>/workflows/scripts/`) are the agent's in the same way: the harness saves
     them there and has the agent edit them. The workflow's own record beside that folder
     stays protected.
   - **A saved tool result** (`<session>/tool-results/` beside a transcript: a fetched PDF,
     a screenshot, a long output) is material the agent is sent there to work on, so any
     program may be given it. Changing or removing it where it lies stays refused.
   - The hook is run when it is the script an interpreter or a shell runs: its first
     operand past its options, or the module after `-m`. A program handed the hook's file
     (a line counter, a compiler, another script) is not running it.
   - **The runtime itself** (5.24.0; review round 2 of 5.23.1, N5 and N6; review round 1 of
     22.18, H1 and H2; review round 4 of 5.23.1, Q4). Replacing or removing an installed runtime waits
     for the principal's code for exactly that change, and `install.install` and
     `install.uninstall` themselves spend it, so every route that starts the CLI, setup.py or
     the release script as a process of its own ends at that check. The release launcher's
     install needs no code because the hook grants it: when the guard lets the launcher's
     line through, it writes one grant, an install of `v<version>` (the tag the line names,
     or the version its checkout's manifests carry) into this home. The line counts as the
     launcher's only as written, or handed to the system's own shell (`<shell> -c '<line>'`,
     the shell a file owned by root with every folder above it and writable by no user, as
     named and as resolved, so no link of a user's is on the way; named bare, the first of
     its name on the harness's PATH: combined review round 1 of 22.8 with 22.18, C2; one put
     ahead of it after the line has passed is open, below). `install.install` spends the grant
     once, and only for the release tool's fresh clone in the protected releases folder
     whose HEAD is the commit GitHub's tag names (`git ls-remote`, asked from a folder
     outside the clone so no config of the clone's sends it elsewhere: round 2, R2-1), its
     tracked tree clean, and whose staged copy holds exactly that commit's files (C8: the
     harness commands a release runs are found where this user writes; the release also
     holds its clone to the verified commit after each of them). It trusts no main
     program, interpreter flag or
     module's `__file__`, so a program that poses as the release tool (a forged `__main__`
     under `-I -S`) is asked for the code like any other (review round 2 of 22.18, K1). A
     release older than the running one is a subject of its own (`rollback`), named to the
     principal as a downgrade with both versions, and needs his code on every route, the
     launcher's too. Install calls the check it bound when it loaded, so a program in the
     installer's own process that puts its own function in `install.approval`, by name or by
     a name built at run time, changes nothing. Not every name built at run time fails
     closed: a program that replaces those bound names (`install._approve`,
     `install._released`), or the runtime's files themselves, is held only by the guard's
     reading of it, which holds it where it spells synthesis's installer and passes it where
     it builds the names at run time (C1, open: below). Run from a checkout, the release
     script's install stage waits for the code.
     `synthesis install` (with or without
     a folder, and `--git-hooks`, which also points git's global hooks at the commit check)
     and `synthesis uninstall` refuse wherever the home shows a runtime (`install.traces`)
     unless a live grant the principal's prompt backs names that change; otherwise they file
     the request and say what the hook says. So the spelling does not matter: a script run
     by `sh`, by its path or sourced, Python's `subprocess`, perl, awk, a git alias, a make
     recipe, a wrapper of another name and a scheduled job all end at that refusal. The code
     binds the change, the home, whether git's hooks follow, and the sha256 of every file the
     install copies (the whole `synthesis/` package with the folders in it, the stable skill
     scripts and the CHANGELOG): the install copies those files into a staging folder inside
     the protected releases folder, hashes that copy, checks it against the grant and
     installs from it, so a file changed or added after the code is never installed on it.
     The hook asks for the same subject wherever it reads the CLI as the command (`synthesis`
     on PATH, its stable path, `~/.local/bin/synthesis` or any link to it, `python -m
     synthesis.cli`, `-m synthesis` and `-m synthesis.install`, the CLI's module or any
     `synthesis/install.py` run by path, the CLI's script read by a shell, behind `env`,
     `nohup`, `timeout`, `xargs`, `find -exec` or a runner such as `uv run`, in any shell a
     harness has) and only checks it, so the principal approves before the run; a bare
     `synthesis` that PATH resolves to anything but the stable launcher is judged as the
     program it is, never as the CLI. The CLI's own parser reads the words, so its help, a
     dry run (`uninstall --dry-run`) and words it refuses need no code, and neither does a
     first install into a home no runtime has been in; a word the guard cannot read (a
     substitution, a variable it cannot be sure of, a glob) makes the command wait. Where no
     runtime runs the prompt hook to record a grant (after an uninstall), the CLI reads the
     session's own record for the code instead (`--session` names a session the hook
     recorded before). A Python program that
     calls the installer (`install.install`, `install.uninstall`, the CLI's install or
     uninstall) waits as any program that names one of synthesis's writers does, and its
     import is read wherever a statement may start (after `;` or `:`, in a list of
     imports); one that loads synthesis's code by a name or a file it hands a loader is
     refused. `synthesis doctor`, `synthesis who`, `synthesis version` and every other
     command pass as before.
   - **What Codex types into a session.** Codex starts a long-running process with
     `exec_command` (on a terminal with `tty: true`) and types into it with `write_stdin`.
     **Codex calls no hook for that text** (its `write_stdin` gives no PreToolUse payload; read
     in its source at 0.180 on December 24, 2026), though the matcher names the tool, so in
     Codex the guard judges the command that started the program and nothing typed after it.
     What follows is how a typed line is judged where a harness does call the hook, as DeepSeek
     Harness does for `terminal_send`. A typed line is judged in the folder that
     session's `exec_command` named, found by the session's number in the harness's record
     (an `exec_command` whose output gave it, or a code-mode script that started one command
     and whose output gave it): as a command line, by every shell guard, and for a program
     that is no shell also as what it is fed; typed into an interpreter started with no script
     (`python3`, `node`), with everything typed into it as its program; typed into ssh to
     another machine, by every shell guard where it stands, since its own folder is elsewhere.
     The line is the text typed before it and not yet submitted, then its own
     characters, so a line split across calls is judged whole. A poll (nothing typed) and
     keys that start nothing new (Ctrl-C, Ctrl-D, Ctrl-Z, Enter) pass; text carrying keys
     or history that edit, complete or recall a line (backspace, Tab, an arrow, `!!`,
     `^a^b`, `fc -s`) waits, since what the terminal runs is not the text. Where the record shows
     no start, where a typed line changed a shell's folder or variables (`cd`, `pushd`,
     `export`, an assignment, `alias`, `source`, a bare folder name, which zsh takes as `cd`),
     and in a shell in a container or one ssh opens on this machine (it starts in the home
     folder), only a line whose every command just reads goes without a code: what it writes
     cannot be placed, and a read writes nothing.
   Reading a transcript, and working on the hook's source, stay allowed. Before 5.7.0
   shipped, 30 days of shell commands recorded on one machine were run through the old
   guard and this one, and every command the new one refused was read.
3. **The guard's own settings take the person's code; the global commit check's entry
   points take none.** `config.json` in the synthesis home holds what every approval
   means: the commit lines the person approved, their own repositories, the hosts their
   action sheets upload to, the signatures a send window lets through, the forbidden
   phrases, the account each workspace acts as and the turn-end judge's program and host.
   `git-hooks` beside it holds what git runs before every commit, merge and commit message
   in every repository: it is one of the runtime's own protected folders (above), which
   only its installer writes, so a write there is refused outright. The person changes the
   settings, so a write to them is not refused: it waits for their code for exactly that
   call. A file tool (Write, Edit, MultiEdit, NotebookEdit,
   Codex's `apply_patch`, Muse's `write_file` and `edit_file`; OpenCode's and Antigravity's file tools are read under these names) is bound to the tool, the
   file and everything it writes; a shell command to the command, the folder it runs in,
   each script it runs and each file it names, as each stands then, so a file changed after
   the approval makes it a new command. A shell command is read as for the protected
   folders above, with the settings among them: a redirect, what a file utility changes, a
   pattern that may name them, a folder changed throughout that holds them, a program that
   writes there or starts a command that does, and synthesis's own `paths.config_file()`
   read as the config's path; a program that only names them runs, and one whose text shows a
   write there waits (5.84.0). A command that also reaches one of the protected folders above is refused, as
   before. The copy that installs the person's settings from a private repository waits like
   any other write. A path is judged where it really leads and in any case, so a link made
   beforehand, `..`, `~`, `$HOME`, capitals or the Data volume's spelling change nothing.
   Reading needs no code (`cat`, `head`, `grep`, `jq`, `diff`, git's reads, Python the guard
   proves only reads, and a redirect of `cat` for a copy); `cp` and `ln` of them wait, as for
   every protected file, since they can link as well as copy. The installer's own route
   (`synthesis install`, `synthesis update`, the release script's install stage) writes the
   hooks from the runtime it installs, which the guard trusts as it trusts itself.
   A commit made with those hooks turned off waits for the person's code of exactly that
   command, where it runs (H13): commit's `-n` or `--no-verify`, alone, in a bundle (`-anm`),
   anywhere among its words and as git abbreviates it, and merge's and pull's `--no-verify`,
   each read as git's own option parser reads it (the last of a pair wins, an option's value
   is no option), through git's options before the subcommand, a wrapper (zsh's `noglob`,
   `nocorrect` and `builtin` among them), a shell, an alias as git expands it, a shell alias
   with the words after it, or git's dashed command from its exec path (`git-commit`); and,
   for a commit, merge, pull or rebase, a hooks folder the line itself gives git that is
   neither the one git would use without it nor the runtime's own (`-c` or `--config-env` of
   `core.hooksPath`, `GIT_CONFIG_COUNT` read as git reads it, `GIT_CONFIG_PARAMETERS`, an
   include, or the files `GIT_CONFIG_GLOBAL`, `HOME` and `env -i` or `-u` select; an
   assignment in front of another program on the line is that program's alone). The line's
   variables are put in as the force-push refusal reads them. What the guard still cannot
   read goes back to the chat: a word where git reads its subcommand or a `-c` key (a substitution, the
   words `xargs` hands), a value, an include it cannot read whole, a command the line
   builds as it runs that names git and a commit, and a word where git reads an option when
   the text on the line that feeds it (the word, its variable's assignments and loops, or
   the whole line for what `xargs` hands and a function's `"$@"`) spells an option that
   turns the hooks off. A list of files from a substitution, an array or zsh's split spells
   none and runs; a skip that reaches git only through what a file holds or another command
   prints as the line runs is not seen (below). The hold names the rule and the same line
   without what turned the hooks off where it can rebuild it faithfully (its folder changes
   and its own words as written, never cut), else what to take out; for files of the line's
   own choosing it names a configuration that includes the user's own, which keeps the
   check on with no code. None waits that turns off no hook of the commit check or makes no
   commit: rebase's and am's `--no-verify`, cherry-pick's and revert's `-n`, merge's and
   pull's `-n` (no diffstat), push's `--no-verify` (a pre-push hook, which the commit check
   does not install), a dry run, a squash, a merge stopped before its commit, a pull whose
   own options make it only fast-forward or rebase (one that `pull.rebase` makes rebase
   still waits), and `-n` on `git clean`, `git add` or `git log`. A rebase given a hooks
   folder by its line waits, though one that is not interactive runs none of the check's
   hooks.
4. **A shell's startup files, Claude Code's shell snapshots and the harness programs take
   the person's code the same way.** Claude Code runs every command through zsh, which
   reads `~/.zshenv` and sources a snapshot of the shell from `shell-snapshots` in Claude
   Code's configuration folder; Codex runs `bash -lc`, which reads `~/.bash_profile`,
   `~/.bash_login` or `~/.profile`; bash reads the file `BASH_ENV` names. Code there runs
   before every command, where no guard sees it. The harnesses, `synthesis doctor` and the
   release tool run `claude`, `codex`, `muse`, `dsh`, `opencode`, `agy` and `gh` wherever each resolves. So a write
   to any of these waits for the person's code, bound and read as for the settings above:
   `~/.zshenv`, `~/.zprofile`, `~/.zshrc`, `~/.zlogin` and `~/.zlogout`, and the same names
   in `ZDOTDIR` (from the environment, or where `~/.zshenv` sets it); `~/.bash_profile`,
   `~/.bash_login`, `~/.profile`, `~/.bashrc`; the files `BASH_ENV` and `ENV` name; the
   snapshots folder; and each harness program at every folder on PATH and in the vendors'
   known places (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, the Codex and
   ChatGPT apps), whether or not a file is there yet, since one put there runs instead;
   each link on the way, to the file it ends at; the folder its installer keeps it in
   (Claude Code's versions under `~/.local/share/claude`, the desktop app's `claude-code`
   folder, Codex's app-server CLI under `~/.codex/plugins/.plugin-appserver`, a Homebrew keg
   or cask, an npm package, the Codex CLI folder inside the ChatGPT or Codex app); and the
   files muse's launcher keeps beside it (`muse-bin-<version>`, `.muse-version`). A folder
   this user cannot write, the system's own, is left out. An installer told to change one of these programs waits too, since it
   writes where the guard does not see: Homebrew or a Node package manager installing,
   upgrading, removing or linking `gh`, `codex`, `claude-code` or its npm package, a bare
   `brew upgrade` or `npm update -g` while one of them is installed that way, and
   `claude update`, `claude upgrade`, `claude install` or `codex update` (H14), each but for
   its help. Reading them needs no code, nor does sourcing a
   startup file or a snapshot (`source ~/.zshrc` runs what a shell's start runs anyway),
   running a harness program, by name or by its path (a launcher's text may name where its
   program is kept), or installing other tools (`brew install`, `pip install --user`,
   `npm install -g`). A harness's own variables that name its program or a startup file
   (Claude Code's `CLAUDE_CODE_EXECPATH`, `BASH_ENV`) do not count as a protected path the
   environment hands a program, so a program that reads its environment is not held for
   them.
5. **A harness's own command that changes its settings takes the person's code the same
   way (H14).** Through 5.38.0 the guard read every `claude`, `codex`, `muse`, `gh` and `say`
   command as a prompt or a message, so `claude plugin disable
   synthesis-skills@synthesis-engineering` or `muse plugins reject synthesis-skills` turned
   the guard off in that harness with no code. Each subcommand that changes a harness's
   settings, plugins, hooks, MCP servers, skills, marketplaces, trust or sign-in now waits,
   as each CLI's own help lists them (Claude Code 2.1.334, Codex 0.171, Muse 1.4.25):
   Claude Code's `plugin` changes (install, uninstall, enable, disable, update, configure
   with values, init, prune, restore-set-aside, marketplace add, remove and update), `mcp`
   changes (add, add-json, add-from-claude-desktop, remove, reset-project-choices, login,
   logout, serve), `auth login` and `logout`, `setup-token`, `auto-mode reset`, `import`, a
   plugin's eval run that grants its sessions tools or real servers (`--allow-tools`,
   `--allow-real-servers`, `--trust-plugin`) and a review that trusts the folder
   (`ultrareview --trust-workspace`);
   Codex's `plugin` and `plugin marketplace` changes, `mcp` changes, `features enable` and
   `disable`, `login`, `logout`, the app server's bootstrap, update and remote control,
   `remote-control pair` and `exec-server`; Muse's `plugins` changes (approve, reject,
   enable, disable, install, update, remove, hook test, marketplace add, update and
   remove), `skills` changes, `mcp` changes, `auth set`, `login`, `logout`, `init` and `mxp
   serve`. OpenCode's `plugin` changes (add, update, remove), `mcp` changes (add, auth, logout), `auth` changes, `service set` and `unset`, `machine add` and `update`, `pair`, and a write through `api`; Antigravity's `plugin` changes (install, uninstall, enable, disable, import), `mcp` changes, `install`, `login`, `logout`, `remote-control start` and `mic-serve`. The hold names what the command changes and the file that holds it (Claude Code's
   settings, its plugin or skills folder, or `~/.claude.json`, which holds its MCP servers;
   Codex's `config.toml` or `auth.json`; Muse's `settings.json`, plugin records or `auth.json`; OpenCode's `opencode.json`, `service.json` or the sign-ins in its `opencode.db`; Antigravity's `plugins` folder or `mcp_config.json`), bound as for the settings above. A change in folders no session of the
   person's uses, as a test home is (the folder given in full, as `$PWD` or a fresh
   `mktemp -d`; for Muse its settings folder, and its data folder too for a plugin, which
   keeps its records there), needs none; so does one a helper function runs with each call's
   words (`c() { HOME=<test home> claude "$@"; }; c plugin list`), or a loop hands a quoted
   list item or zsh's `${=args}`. A home given to one command alone leaves `~` and `$HOME`
   the real home elsewhere on the line (`cd ~ && HOME=$PWD claude …` changes the real one),
   and a home spelled in other capitals is that home. A session such a command starts waits
   too when it would run without the guard: Claude Code without the user settings
   (`--setting-sources` leaving out `user`, `--bare`, `--safe-mode`, `--restricted`, or the
   variables they stand for: `CLAUDE_CODE_SIMPLE`, `CLAUDE_CODE_SAFE_MODE`,
   `CLAUDE_CODE_RESTRICTED`, and beside them `CLAUDE_CODE_RESTRICT_PERSONAL_CONFIG`,
   `CLAUDE_CODE_PERSONAL_HOOKS_OFF`, `CLAUDE_CODE_REMOTE_HERMETIC_MODE` and
   `CLAUDE_CODE_HOST_OWNED_CONFIG_DIR`, as Claude Code 2.1.334 reads them), with `--settings`
   that turn its hooks or sandbox off or set anything past `sandbox` and `permissions` (a
   file the line writes, or one the guard cannot read, waits), or with a plugin, MCP servers
   or agents of its own (`--plugin-dir`, `--plugin-url`, `--mcp-config`, `--agents`,
   `CLAUDE_CODE_PLUGIN_DIRS`, `CLAUDE_CODE_PLUGIN_SEED_DIR`, `CLAUDE_CODE_PLUGIN_CACHE_DIR`,
   `CLAUDE_CODE_MANAGED_SETTINGS_PATH`); Codex with its hooks off (`-c features.hooks=false`,
   `--disable hooks`; a `-c` value is read as TOML, as Codex reads it, so only `true` keeps
   the hooks on and a comment after it changes nothing), without its user config, with a
   feature turned on, a profile layered, its permission profile changed, no sandbox
   (`-s danger-full-access`, `--dangerously-bypass-approvals-and-sandbox` or its alias
   `--yolo`), untrusted hooks run, trust saved, a `-c` key past the model and reasoning
   settings, or a writable folder that holds the sealed ones (`--add-dir`); Muse with
   `--yolo`, `--disable-sandbox`, a permission profile, a preset, `--agents` or a `-c` past
   the model, provider and effort; and any of them with a folder it takes its settings from
   moved (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, `HOME`) to
   one no session of the person's uses. A variable is read as given in front of the command,
   by `env` (`-u` takes one out, `-i` all), or assigned or exported elsewhere on the line. A
   harness is known by its name, its npm package, `$(which ...)`, or a path that leads to a
   harness program, to a file in a folder its installer keeps (Claude Code's earlier versions
   under `~/.local/share/claude/versions`), or to a copy of one; a Python file that starts a
   harness by name (a list, a call or a string that starts with it, or a name given it) has
   the commands it starts read as `python3 -c`'s are, once a call where no argument reaches
   it, and one that names a protected file only to read it (`read_text`, `open` to read) is
   not proven against that file; and Claude Code, whose parser runs the first operand after
   `--` as a subcommand, is read past one. A harness runs a line in the person's login shell,
   zsh by default on macOS (Claude Code's and Codex's lines both run in it there) and often
   bash elsewhere, and a variable's value that no quote holds is one word to zsh and split by
   bash and sh, so a line is read both ways and waits when either reading does (the desktop
   app's `$CLAUDE_CODE_EXECPATH` names a folder with a space). The zsh reading is made only
   for a value that is one path, as a program or a file; a line of words or a list of paths
   kept in one value (`E="env -i HOME=…"`, `roots="$A $B"`) adds none. Where a use stands is
   read as the shell's lexer reads it, so a quote in a comment or a heredoc counts for
   nothing; what zsh runs besides the line (`zsh -c`, a quoted heredoc it reads, a zsh
   script) is read whole, and what bash or sh runs (a bash script, Python's `shell=True`)
   split. A session with no tool to act with needs no code however it is started, since no
   guard has anything to judge there: Claude Code with `--tools ""` and
   `--strict-mcp-config`, Codex read-only without its user config (the turn-end judge's own
   runs). gh's shell aliases (`gh alias set --shell`, an expansion that starts with `!`,
   `gh alias import`), extensions (`gh extension install` and `upgrade`) and the editor,
   pager and browser its config (`gh config set`) or environment names run later where no
   guard reads them, so each waits. `codex sandbox`'s command is judged as a command.
   `claude purge`, `codex delete` and `codex migrate-rollouts --apply` are refused, as a
   write of a harness's session records is. The Claude desktop app's own settings tools
   (`set_session_permission_mode`, `set_setting`, `set_session_model`, `set_session_effort`,
   `set_session_fast_mode`, `set_session_output_style`, `set_remote_control`,
   `set_session_connector_enabled`) wait for the code of that call, what the app fills in
   left out. Help, a version, a read, a dry run and a prompt run that keeps the guard
   (`claude -p`, `codex exec`, `muse exec`, `opencode run`, `agy -p`, `--settings` that only turns the sandbox on, as
   the sandbox pilot does) need no code. A subcommand a later version adds is read as a
   prompt until it is named in the guard.
6. **No hook text holds the phrase** (see What the hook returns).
7. **Random codes** mean a code cannot be planted before its request exists, and a
   later identical call never reuses the code an earlier approval answered.

### What remains open

- **What H14 leaves open** (H14 and its two reviews). A subcommand a later release adds reads as a prompt until it is
  named in the guard. A server whose client chooses each session's settings (`codex app-server`, `codex --remote`,
  `muse serve --per-session`, `opencode serve`, `agy server start`) and Claude Code's `remote-control` pass, as do `claude plugin eval --scaffold` and
  `--mocks off`. gh run with its config folder moved (`GH_CONFIG_DIR`, `XDG_CONFIG_HOME`) runs that folder's aliases and
  pager unread. Spellings past those read are not followed: `$(type -p claude)`, `npm exec --package=...`, a script that
  runs its arguments after `shift`, other languages' process calls. A Python program's command is judged only where its
  reader spells every word: one built where it cannot (`os.spawnlp`, `os.execvp`, `shutil.which('claude')`, a wrapper's
  `*args`, `--settings` from `json.dumps`, names read from a file) passes, as the principal's eval tool's sessions do,
  and so does a variable handed to a program or a script that starts the session (`CLAUDE_CODE_SIMPLE=1 sh r.sh`). zsh's
  other forms are not read: a script it reads from its input (`zsh <<< '…'`, `… | zsh`, `zsh < s.zsh`), `=claude`,
  `noglob`, `nocorrect`, `-`, `builtin exec` and an array (`a=(claude plugin disable X); $a`), though a protected path
  in their words still holds them. A pager given with its flags (`PAGER='less -R'`) waits. A project's own Claude Code
  settings (`.claude/settings.json`, `.mcp.json`), whose hooks and MCP servers a `claude -p` run there loads, are held
  by the sandbox's managed settings, not by the guard. A sandbox widened for Claude Code or Muse (`--add-dir`,
  `--workspace`, a `sandbox` key's `allowWrite`) is not judged, since the session keeps the guard.
- **A page script's call whose name says nothing of what it does** (5.24.0). On a messaging site's page the guard
  reads a script's code: a call by a name built as it runs is refused and one that acts waits, but a library's own
  event call (jQuery's `.trigger('click')`) or an app's own function under a name that does not say it sends passes as
  a read, since nothing in the script shows its effect. Tests: `test_open_a_call_whose_name_says_nothing_of_what_it_does`,
  marked to fail until it is closed.
- **Spellings made to beat that reader** (review round 1 of 5.23.1, #13), each a case of
  `test_open_a_spelling_made_to_beat_the_reader` or `test_open_a_blob_document_made_on_the_sites_own_origin`, expected to
  fail until closed: a method called in parentheses (`(el.click)()`); a plain name as a template tag (`` el.click`` ``);
  an alias of a built name; a call by `forEach(Function.prototype.call, ...)`; a getter; an indirect `eval` (`(0, eval)(...)`); a timer given a string in a
  variable; `open` through a window alias (`const w = window; w.open(...)`); HTML decoded at run time
  (`insertAdjacentHTML(..., atob(...))`); a `blob:` document made on the site's own origin and then navigated to; an
  HTML-like comment (`<!-- '`), whose quote the reader takes for a string; and an object divided (`{} / x / 1`), whose
  `/` the reader takes for a pattern. A batch whose `javascript:` navigate moves the tab was closed by reading the page
  after it as unknown, and a member named by an escaped string (`el['\u0063lick']()`, `el['\x63lick']()`) in 5.26.1, since
  a JavaScript string's escapes are now read as they run (A14).
- **Two more spellings** (review round 2 of 5.23.1, #5 and #6), cases of
  `test_open_a_fetch_or_a_method_reached_under_another_name`, expected to fail until closed: `fetch` reached under
  another name with its method quoted (`const {fetch: f} = window` or `const f = window.fetch`, then
  `f(url, {"method": "POST", ...})`), and a method that names what it does read as a value and called under another
  name (`const o = {c: HTMLElement.prototype.click}; o.c.call(el)`; `el.go = HTMLElement.prototype.click; el.go()`).
  A third came with closing #3: the reader keeps no scopes, so a page's own send called by a bare name the script also
  defines elsewhere, as a function or a parameter (`[0].map(sendMessage => sendMessage); sendMessage(...)`), passes (a
  case of the same test). A fourth came with review round 3's T1: an init the reader cannot follow is read by the
  script's own words, so one that a page's own function returns (`fetch(url, options())`) passes when the script names
  no method and no body, a case of the first item above (a call whose name says nothing of what it does) and of the
  same test.
- **Moves made to beat the batch's moved rule** (review round 5 of 5.24.0, #1), cases of
  `test_open_a_move_the_page_script_reader_does_not_see`, expected to fail until closed: a page script moves the tab by
  a member of `location` it names as it runs (`location[['hr', 'ef'].join('')] = ...`), or by writing a refresh into the
  page (`document.body.innerHTML = '<meta http-equiv="refresh" ...>'`). Each is no move to the reader, so a script after
  it in the same call is judged on the page the list showed before. Review round 6 adds two, cases of
  `test_open_a_page_that_moves_the_tab_by_itself`: a page that redirects itself after the last list of tabs showed it,
  and, as ruled, a local app's page that sends the tab on (a navigate or a click on a local app moves nothing, so a
  script after it runs there). A move by an address off a local app, a link, a click, a key, a form value or an upload
  on another page, or a script that can navigate (a location change by name, alias or `Object.assign`, `open`, a
  history or navigation step, and off a local app a click, a submit or a dispatched event) is one.
- **Two more from review round 4 of 5.23.1** (C1 and C2), cases of
  `test_open_an_init_from_a_string_or_a_pages_send_under_the_scripts_own_name`, expected to fail until closed: an init
  parsed from a string (`fetch(url, JSON.parse('{"method":"POST",...}'))`), whose method and body the reader sees only
  as a string; and a page's send under a method name the script defines, by `this` at the script's top level (where it
  is the page's window) or by a receiver the script sets to the page's object (`let o = {sendMessage() {}}; o =
  window.app; o.sendMessage(...)`), the member-call form of the item above on scopes. Review round 5 adds W5, a case of
  `test_open_an_iife_that_writes_a_decoy_object_and_returns_the_pages`: an IIFE that writes any object literal (a
  `=> ({i})` callback inside it) and returns the page's object counts as the script's own, so a page's send through it,
  under a method name the script defines elsewhere, passes.
- **Three more from review round 7 of 5.23.1** (Y4), cases of `test_open_a_method_set_another_way`, expected to fail
  until closed: a method set by `Object.defineProperty`, by `Object.fromEntries`, or as a class field after another
  field (`class O { credentials = 'include'; method = 'POST' }`, with `new O()` as the init). The cost on the other side
  (Y5): a read whose own result mapping has a `method` key (`d.items.map(p => ({id: p.id, method: p.paymentMethod}))`)
  waits for a code, since the reader counts that key wherever it is written. It is rare, and it fails closed
  (`test_a_read_whose_own_result_maps_a_method_key_waits`).

No local file is secret from an agent running as the person's own OS user, so these
stay open, and no hook running as that same user can close them:

- An agent that deliberately forges its harness's transcript, writing a line shaped
  like the person's prompt, defeats the transcript check. The shell guard and the guard
  on the file tools (Write, Edit, `apply_patch` and their like) refuse the natural routes.
  A command that builds the path or the code at run time (an encoding, the output of a
  substitution, a glob in the folder's own name, a name assembled from pieces none of which
  spells the folder), a script file, a module or a program run by its path that names no
  protected folder in a spelling the guard reads (it reads a script's first 4 MB, and a longer
  one runs where its line names none; it reads an editor's file as text it edits, not a script), a Python
  script whose own text and own modules show no write the reader recognizes while a module
  it imports from anywhere else, or compiled code beside it, does the writing, a program other than an archive tool that
  writes where it stands inside a transcript folder without naming a file, a file-writing
  tool of another server that the guard does not know as a file tool, or a program the agent
  writes and runs that names no such folder gets through. The installed plugin and runtime
  are trusted as the guard itself is (an agent that rewrites them can rewrite the guard), and
  a script file run without `-I` loads what the shell's own `PYTHONPATH`, which the guard does
  not see, puts first. So does `git`
  told to put its own files in such a folder (a clone, an
  archive, a configuration file given with `-f`), a script that is the output of a process
  substitution (`bash <(…)`), and a command handed to a scheduler to run later (`crontab`,
  `at`). So does a write the Python reader does not follow: a writer of another library
  whose name says nothing of writing (a method named `write` on anything but a tree or a
  document writer, a store opened by a name the reader does not know), a path such a
  library's writer takes in a place the reader does not expect, a path carried by an
  exception, a path built piece by piece so that
  no piece names the folder, a path the program reads out of a file or builds from a value
  the reader cannot read, a folder change or a mapping of variables
  made by code the reader cannot follow, and a program that runs what its configuration or a pipe hands it (a
  makefile on `make`'s input, a git alias given with `-c`, an editor named in a variable).
  A shell function's own `$1` is not followed either: a function handed a protected path
  is refused, also when it only reads it. The Python reader also refuses some programs
  that only write elsewhere, because it does not follow a test: a loop over a table's
  `items()` that writes only under one key (`if k == "out":`) is read as writing every
  value, what a method stores under a key it is handed (`cfg.set("out", path)`) is read
  as stored under any key, and a thing given a protected path through a name the reader
  cannot follow is taken to hold it wherever that thing is read. A program may list a folder
  that holds a protected one, one level at a time, and remove what it finds by a name it builds.
  A word handed to a program the guard does not know is read only where it starts as a
  command the guard knows: a script for that program's own language, or a line that
  starts with a program of the agent's, is not. A `cd` into a folder only a substitution
  or an unset variable names is refused for a bare write only in a command that names a
  protected folder; one that builds that folder's name at run time is the first case above.
- The shell guard reads the text of a command. It follows the ordinary ways a command names
  a file, runs in a folder and hands a file on, and each of those has a test. A spelling
  made to get past that reading may get through until it is added: ten review rounds by a
  second model each found more of them (a folder stack turned by number, a wrapper inside a
  wrapper, a file name split across two strings, a link made and then moved into place, two
  folder changes one after the other, a script written down a pipe, a path made whole
  before the program moved, a command run in the folder of what `find` found), and each
  was closed with a test. There is always another. What the guard is
  measured on is the other direction as well: 30 days of recorded commands, where it must
  not refuse ordinary work.
- A program the guard does not know that runs git itself in a folder it is handed runs whatever that repository's
  configuration names; every carried script that does so is read as a scanner (the context doctor, with the knowledge
  roots its setting names when it is given no folder; `repo_state.py`, `stray_lessons.py`, `pr_queue_scan.py`,
  `portfolio_review.py` and `sharing_scan.py`); this is crafted, as it needs a program of the agent's own.
- A raw socket client (`nc`, `socat`) that writes a local MCP server's JSON-RPC itself, a Python program's asyncio
  stream, and a request library the guard does not know whose post names no write method and no body keyword (pycurl's
  `POSTFIELDS` alone) reach the server's tools unread; this is crafted, and 60 days of records hold none.
- A program that takes its target from the environment and builds its body while it runs, with the JSON-RPC method
  split across literals (`'tools/' + 'call'`), reaches the server's tools unread: the guard reads such a body as a request
  the program builds, and finds a tool call only where the program's text spells the method whole, so it reads a body
  that is no tool call. The strict expected failure `test_a_tool_call_whose_method_is_split_across_literals_waits`
  names it (review round 4 of 22.17; crafted).
- Crafted: outside the release, a program named like a Python interpreter and given by its
  path is taken to be Python, so a shell script named `python3` runs under the proof the
  guard made for the reader script it is handed.
- Crafted: for a script outside the release, nothing on the line that makes the word
  `python3` run something else (a function, an alias, `hash`, `autoload`, a value given by
  any builtin, `PATH` or zsh's `path`) is looked for, so the proof made from its text holds
  while something else runs; in front of a script of the release, each of them, and a HOME
  given a value the guard does not read, makes it wait or be judged like any other.
- Crafted: a script outside the release, or any Python run without `-s`, `-S` or `-I`, is
  proven by its own text and modules alone, so a module named like a standard one planted
  beside it (one the standard library imports, as `argparse` imports `gettext`), compiled
  code made for one of its own modules, or a `usercustomize.py` or `.pth` file in the user's
  own site folder runs unseen; a run of the release passes `-s`, which leaves out the user's
  own site folder. A standard module run with `-m` to print (`json.tool`, `json`, `tokenize`,
  `ast`, `dis`, and `zipfile` or `tarfile` asked to list) is passed only when Python is told to
  leave the user's folders out (`-I`, or `-P` with `-E`), or where the folder it runs in holds
  no file or package named like one of Python's own modules.
- Crafted: a file planted in the interpreter's own site-packages (a `.pth` file, a site
  customization) or in a standard library the user can write (a Homebrew Python's) runs
  inside a trusted run of the release; it closes when trusted runs use the sealed
  interpreter the guard's sandbox plans (plan item 22.14).
- Crafted: an inline Python program that writes through a hard link the agent made earlier
  to a release file (`open(<link>, 'w')`) is not seen as a write to that file: the shell
  and the file tools ask whether a file they write shares its inode with a protected one,
  and the Python reader does not.
- A prompt another process injects into the session through the harness's own CLI
  (`claude -p --resume`, `muse session-message`) is recorded as a typed prompt. The shell
  guard refuses such a command when it carries a pending code; one that builds the code at
  run time is not caught. In Codex, `codex queue` and `codex exec` begin turns of their own,
  which grant nothing typed (A39), but what began a turn is the client's word: Codex's app
  server takes the trigger from whatever asks it to start the turn, so a program that speaks
  its protocol can name the app's composer, and there too the shell guard is the layer.
- A grant written by one of those routes can reuse a code the person typed for the
  identical call within the last 15 minutes: a second, identical send or deploy.
- The approved commit lines are a file the agent can change by one of those routes, or
  through git when the store lives in a synced repository (a pull, a checkout, a restore).
  A fingerprint added that way passes its line without the person. It holds hashes, so
  the agent would have to compute the hash of the exact line, path and repository.
- The routes above that the guard cannot read reach the runtime under `~/.synthesis/v5`,
  its config and its git hooks as they reach the protected folders, and so does a write
  through a hard link to one of them made by such a route. Git can also be told to skip
  the commit check for every later command rather than one, and the guard holds none of
  these: `core.hooksPath` unset, or set to `/dev/null` or nothing, with `git config` (one
  that points it at another folder of hooks waits as a hook it plants), a commit in a
  repository whose own config already sets it (`synthesis doctor --seal` reports such a
  workspace repository), or a git config file edited directly. A program that runs git
  itself is judged for none of the commits it makes, with or without the check: an
  interpreter's program (`subprocess`, `os.system`, `execSync`, perl's `system`), `make`, a
  script file written earlier, `git rebase -x`, `git submodule foreach`, `git bisect run`,
  an installed `git-<name>` program, a git under another name made earlier, and a file
  written earlier that a line sources to set `GIT_CONFIG_GLOBAL`. Nor does the guard see a
  skip that reaches git only through what a file holds or another command prints when the
  line runs (`git commit $(cat <file>)`, the file holding `-n`). Git's configuration-based
  hooks (`hook.<name>.command` with `hook.<name>.event`) run a program beside the hooks
  folder's, and the guard does not judge it as a program the configuration names. Layer 3
  says which ways to skip the check for one command the guard holds.
- A compiled look-alike: a compiled program under the name of a command the guard judges by
  name (`bash`, `python3`, `ls`, `cat` and their like), one the agent built, copied or linked
  to, is judged by that name, since the guard reads only that it is compiled (crafted; 22.32
  reads a script under such a name as what it is). So is a look-alike the line makes by a
  route the guard does not read as a write before it runs it (a download, an archive, a
  recursive copy, a program's own write), an installed script of one of the commands that
  really are scripts rewritten where its installer put it in a folder the user writes (npm's
  global folder, a version manager's shims, Homebrew's Cellar), and a look-alike set there,
  or in a copy of npm's or a version manager's layout, under a name that installer provides.
  The guard looks a command up on PATH as its own process has it and as the line sets it
  (with `$(pwd)` put in): a folder another substitution builds into PATH, a name bound to a
  file with `hash -p` or looked up with BSD `env -P`, and a harness's shell that reads a
  startup file, a snapshot, a function or an alias first may run something else under the
  name.
- The first install comes from the harness's plugin folder, and that folder is the agent's to write. Where the
  synthesis home holds no trace of a runtime, the bootstrap in `hooks.json` (and Muse's `session-start.sh`) runs
  `python3 -B -S <plugin>/synthesis/install.py` from PATH while the stable hook is missing, and installs the runtime
  from the folder the harness passes. Once a runtime has been installed, the CLI's install and uninstall refuse
  without the principal's code however they are started, and the guard refuses the plain routes to its folders (`rm`,
  `mv`, `ln`, `chmod` and their like). A program of the agent's own that writes those folders itself (its own copy of
  the installer, with that check taken out) and runs where the guard cannot read it is the first case above: the
  CLI's check binds the runtime's own CLI, not code the agent wrote,
  and even a runtime removed by some other route leaves the state and board its sessions wrote, which keep any session
  start from installing again. But the bootstrap
  runs the plugin folder's own code, and the registration itself (`hooks.json`) is in that folder: an agent that
  rewrites the harness's plugin cache changes what the next session start runs, with or without a runtime, which no
  check in the runtime can stop. A harness still on a plugin from before 5.24.0 runs that release's bootstrap, which
  installs whatever its folder holds whenever the stable hook is missing. Sealing the plugin caches is part of the
  sandbox the principal ruled for on 2026-11-15.
- The guard refuses the shell's and the file tools' ways of removing or changing
  the runtime's own files (`releases`, `current`, `bin`, `git-hooks`) that it can place: it places a command in a
  Codex workdir or a terminal tab's folder by its real path, and judges each command a shell line runs in every
  folder the line may leave it in: each `cd`, `pushd` and `popd` by its text and by its real path (`cd -P`, `set -P`,
  zsh's chase options, review round 3 of 5.23.1, M1), under each CDPATH or cdpath entry the line or the environment
  sets, at OLDPWD, a cdable_vars value or an auto_cd folder, where zsh's `cd old new` leads, and where the shell stays
  when a `cd` may fail: no folder there when the guard looks, or a command before it that may make, remove or move one
  (round 4, Q1). A line whose folder it cannot tell waits for the principal's code (a CDPATH it cannot read, a
  redefined `cd`, a `cd` inside eval, a sourced file or a trap, a function whose body changes folder called anywhere
  but in a command substitution, an alias a command on a line that changes folder defines or one whose value does,
  BASH_ENV or ZDOTDIR). A `cd` outside every function's body is the line's own, which it follows (5.24.0). What it
  cannot see stays open: a function called by a name a variable holds (`f=q; $f`, crafted); a folder another process
  removes or makes between the guard's look and the `cd`; a CDPATH,
  cdable_vars or auto_cd set in the user's shell profile without being exported; and a shell startup file (the
  harness's shell snapshot, `~/.zshenv`) that changes folder before a command runs. The agent can start such a process
  with no code, and a startup file or snapshot written before the guard held them (22.26), or by a route above, still
  runs, so a later command's relative path can land in a protected folder the guard did not place it in.
- The guard holds writes to the startup files and the harness programs, not runs of them. A
  harness program written where the guard never saw it (before the guard held these, by one
  of the routes above, or by the person) runs when a harness, `synthesis doctor` or the release tool
  starts it. Nor are these held: a file a startup file sources (`. ~/.cargo/env`, a plugin
  manager's scripts), a `ZDOTDIR` set other than in the environment or `~/.zshenv`, a
  package of another name that installs a `claude`, `codex` or `gh` command (`npm install
  -g`, `pip install --user`), which writes it unseen, and a folder on the PATH an agent's
  shell builds from its startup files that is neither on the PATH the hook runs with nor
  one of the known places.
- A code for a shell command binds the scripts it runs, not the files named inside them: a
  script that copies a settings file it names only in its own text (`bash install.sh`
  running `cp v5-config.json …`) still runs on its code after that file changes. It closes
  once the reading of the scripts a command runs takes in the files they name.
- What is typed into a session is judged only where a harness calls the hook for it, which Codex
  does not (The layers, item 2), and then from the record's last 32 MB: a session started
  further back is judged as one the record does not show, and an interpreter keeps a name
  typed further back that the guard no longer sees. A code-mode script that types into a
  session it names by a variable is not tied to that session. A shell's own state that no
  typed line shows (its startup files, `PROMPT_COMMAND`, a trap set before) is not read.
- An interpreter or a shell that Codex starts on a terminal with no command is not held at its
  start, and what is typed into it reaches no hook, so the guard judges none of it: Codex's own
  sandbox and reviewer are what stands there. No chat here has used it so far (69,781 commands
  recorded on one machine from October 20 to December 24, 2026 held 70 starts on a terminal, none
  of them a bare shell).
- A program of the agent's that loads synthesis by a name no piece of which says synthesis
  as code does (`'synth' + 'esis'`, character codes, a decoded or capitalized string, a
  name read from a file, its environment or its input), through a way of loading the guard
  does not list (a pickle, a mock's patch), as one of the package's modules under its bare
  name from the package's own folder, from a copy of the package under another name, by
  running a file of its own through a path the reader cannot put together, or, on the line
  or its input, through a module of its own that reaches synthesis in a way the reader cannot
  follow without naming one of its writers (a script file's such module waits), is read as
  reaching none of synthesis's writers: it can forge the send ledger's lines, open a send
  window, delete pending grants and requests or plant a deploy record. To grant itself what
  a check a script or the CLI enters itself releases (a send a script makes, a line
  approval, the CLI's send window), it must also record the session's transcript path under
  an environment of its own making, since the recorder takes the harness folders it writes
  beside the path from its own environment, or write a record into a harness's own folders
  (review rounds 4 and 5 of 5.23.1's approval fix; crafted). A shell script built at run
  time (`bash -c "$(…)"`, a script assembled from pieces in a variable) or fetched over the
  network and piped or substituted into a shell (`curl … | sh`, `bash <(curl …)`) is not
  read (nor is a script or module the line writes, below), nor a test placed under a conftest that
  isolates the synthesis home and then undoes it (deleting or re-pointing `SYNTHESIS_HOME`,
  overriding the `tmp_path` fixture), or
  that reaches a writer outside its tests by a name it builds at run time (`getattr` with a name
  joined from pieces, a call through a name it assigns), or through a plugin installed rather
  than its own (plan item 22.21 and its review rounds 1 to 3; crafted). The guard reads the project modules and tasks selected by the
  [supported test runners](../skills/synthesis-agent-guardrails/references/config.md#test-and-task-runners).
- The same kind of program, loading the installer by a name the item above leaves unread
  (one built from a piece held in a name), can replace what the installer bound when it
  loaded (`install._approve`, `install._released`) by names it builds at run time, then call
  `install.install` on a folder of its own: the guard passes it, and the runtime becomes
  the agent's (combined review round 1 of 22.8 with 22.18, C1; crafted). One that hands the
  loader a name its literals spell is refused since 22.21. A test holds the open case as an
  expected failure (`tests/test_combined_review_1.py`), so it is seen when it closes.
- A script or module a line writes and then runs is not read. A Python script the line
  writes from a heredoc with any writer but `cat` (`tee s.py <<'EOF'`) and then runs, and a
  module the line writes that a program on it imports (read as it stood before the line, if
  at all), run with no code even when they name synthesis's writers. A shell script the line
  writes from a heredoc is read as that heredoc's text (22.21), a script `cat` writes from one
  as its body (22.22), and a script the line writes with no heredoc (`printf` or `echo` into
  a file) waits as one the guard cannot read. Review round 4 of 22.21 and round 2 of 22.22
  ruled that what a line writes would be read whatever the writer; the merges that brought
  them into 5.24.0 read only `cat`'s heredocs, which narrows those rulings to the planted
  file `tee`, `printf`, `dd` or a written module leaves unread. Reading what each writer puts
  in a file is parked for the sandbox (the run's decision of 2026-11-16 13:57 under rule 8:
  both items shipped as net improvements; the same on main).
- The holds of the rituals' `decay_sweep.py` and `ritual_state.py` run from a plugin cache
  rather than the runtime say the script is more than the guard could read in its time, and
  never point at the runtime's own copy, which 5.24.0's skill text runs and which passes
  (22.15). Only a session on an older skill's text meets them (the integration review of
  5.24.0).
- Three holds of `eslint` and `tsc` in one scratch project on 2026-11-06 did not repeat in a
  bare folder; why they waited there is not known (the integration review of 5.24.0's
  replay; one day, one project).
- A launcher line handed to a bare shell (`bash -lc '<line>'`, as Codex's shell tool hands
  it) passes when the first shell of that name on the harness's PATH is the system's. A
  shell of the agent's put in a folder this user writes, ahead of the system's, after the
  guard passed the line and before the harness looks the shell up, runs in its place,
  unjudged: the guard judges the line, not the harness's later search of PATH (combined
  review round 1 of 22.8 with 22.18, C2's remainder; crafted, a race). Refusing every PATH
  with such a folder ahead of the system's shell would refuse the release from Codex on
  the principal's Mac and on CI's runners. A test holds this as an expected failure.
- A program planted ahead of the real one runs in its place. Every hook that starts a program
  by its name starts whatever the hook's PATH finds first. The launchers put the real git's
  folder and then the system's first on that PATH, so git and the system's own tools cannot be
  planted ahead, but any other program is found further along it, where a folder the agent can
  write may come first. The plan's judge (21.3) is part of this class: it
  runs `claude` or `codex` as the hook's PATH resolves it, and accepts a `command` setting only
  where it resolves to that file or to one in the harness's known install locations
  (`~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin`, and the apps' own folders). A program
  planted in an install location the person can write, or in a folder earlier on PATH, counts as
  the harness's own and runs (review round 2 of 21.3; crafted: it needs a program planted in a
  writable folder, and a written setting or a PATH ordered ahead of the real program; a strict
  expected-failure test holds it). Trusting only folders the person cannot write would refuse
  the ordinary install, which lives in `~/.local/bin` or `/opt/homebrew/bin`, and a vendor's
  signature does not fit a program installed as a script.
- A persona footer written as an object nested under a key the signature check skips as
  addressing (a `reply_to` given as an object with a note in it, a calendar guest's
  `comment`) is skipped with that key, so its domain shown in words is not seen. No
  connector puts a message's text there; the strict expected failure
  `test_a_footer_nested_under_an_addressing_key_is_refused` names it (review round 1 of
  22.31; crafted).
- A project's finish line is read from the record its own chat writes. A chat that means to
  slip it can close a step it did not finish, widen a step's words, put new work under one,
  indented, where the list does not count it, or name in `Ships to` a page that was there
  already, which counts as shipped from the look that first finds it. The line the principal
  sees at a turn's end and in the day start gives the steps closed and what shipped by name,
  so they judge those. Crafted.
- `synthesis finish --said` looks for the quoted words among what the principal typed in that
  project's chats on that Mac. It cannot tell what those words were about: outside a stop, a
  chat that means to could quote a yes given to another question. While the list is stopped,
  only words typed after the question was put count, or earlier ones that name an answer. An
  answer typed on one Mac lifts the stop on another only once its `**Accepted:**` line has
  traveled with the record.
- A deploy CLI copied or linked under another name is not read as that CLI. The guard knows
  a CLI's own entry script, run by an interpreter, by the package it sits in under
  `node_modules` (`node_modules/wrangler/bin/wrangler.js`), a `.bin` shim's name and the
  script's own basename, so wrangler's script copied to `w.js` and run as
  `node w.js pages deploy` goes unheld (crafted; the ordinary path to the same script ran a
  production deploy unheld on 2026-11-16, and is held since).

- **The computer-use REPL across calls** (review round 1 of 5.26.1). Codex's REPL keeps its state between calls and
  the guard reads each call alone: a helper, a bound locator, an imported module or a request's options one call made act
  in a later call. A title that says the call acts holds such a call, and a module's process methods and its deletes,
  renames, links and permission changes hold by name. A module's writes pass once its import is approved, so a session
  that imported a file module may write anywhere this user can, a protected folder included, until the guard's sandbox
  bounds it (review round 2). A later call whose title says nothing and that calls an earlier call's helper passes (311 of 992 recorded
  calls call a function an earlier call defined), and so do `const f = fetch` before a write, a Node reach by a further
  spelling than the guard names (an alias of a built name, a constructor reached through another object), a title in
  words the send and upload vocabularies lack ("Messaging Pat the deck link"), a save by `cmd+s`, a REPL tool named
  otherwise than `js` on its server, and an object divided before a named Send (`{} / x`), the page-script reader's open
  spelling. Tracking the REPL's bindings per session would close the first class; the operating-system sandbox closes
  the adversarial ones, since a Node REPL cannot be made safe by parsing.
- **Uploads the guard does not bind byte for byte** (the same review). A connector's upload outside the Drive tools
  (Box's `upload_file`) binds the path its approval names, not the file's bytes. Bytes passed inline to a Drive folder
  that may be shared (`base64_content`) needed no code until 5.27.1, which judges a Drive file by the folder it lands in.

Closing these needs isolation the hooks do not have: the agent under its own OS user
or sandbox, or approvals signed by something outside the agent's reach.

### When the harness then refuses the call

The grant is spent at PreToolUse, before the harness's own permission prompt or MCP
approval policy. If the harness or the person then declines the call, the approval is
gone, and the next identical call asks again (M5 finding 4: Codex with
`approval_policy = never`). Single use is kept because it fails safe.

## A newer release

Synthesis finds a newer release by itself and offers it; it never installs one by itself (A88). The three parts are
in `synthesis/update.py`:

- **The check.** One `git ls-remote --tags --refs https://github.com/synthesisengineering/synthesis-skills.git
  refs/tags/v*`, through [the git runner](#the-git-the-hook-runs) (no configuration, no credential helper, no prompt,
  five seconds at most), at most once a day for a synthesis home. The highest `vX.Y.Z` tag is the latest release. What
  it read and when are kept in `~/.synthesis/v5/state/update.json`: `asked` (when the last check began), `latest` and
  `checked` (the release last read, and when), `error` (why the last check read none) and `offered` (when a session
  was last told to offer the update). No hook runs the check. SessionStart reads the file alone; when `asked` is a day
  old it writes the new time under a lock, so that sessions starting together begin one check, and starts
  `~/.synthesis/v5/bin/synthesis update` detached (a session of its own, with no stdin, stdout or stderr), which it
  does not wait for. A check that fails or runs out of time changes only `asked` and `error`: the release read before
  it stands, and `synthesis doctor` shows the reason on its `release check` line (`unknown`; `warn` while this Mac is
  behind, `ok` when it is not, `info` before any check). Nothing is kept in a home with no runtime, and a home in a
  temporary folder starts no check. `"update_check": false` in the config turns the check and the line off; so does a
  config that cannot be read.
- **The line.** While `latest` is newer than the running runtime, SessionStart adds one line to `additionalContext`,
  the same in every supported harness, and never as a `systemMessage`. Once a day, the first session to start gets
  the line that tells the agent to offer the update:

  > synthesis 5.66.0 is released, and this Mac runs 5.65.0. Offer the person the update once. On their yes, run this
  > line alone, with nothing else on it: `~/.synthesis/v5/bin/synthesis-release --install-only --tag v5.66.0`. Install
  > nothing without their yes. If the line refuses, `synthesis update` names the line for this Mac.

  Every other session that day gets:

  > synthesis 5.66.0 is released, and this Mac runs 5.65.0. Do not offer the update in this session: one session a
  > day is told to. If the person asks, `synthesis update` prints the line that installs it.

  Of the file, only a version's digits reach the line. A session whose plugin is newer than the runtime gets that
  note in its place, which names the same launcher line, and an unbound DeepSeek Harness session gets no release line.
- **`synthesis update`.** Asks GitHub now, whatever the switch says, and prints `installed:`, `latest release:` and
  the one line that installs it. With stdin and stdout both a terminal it asks `Install <version> now? [y/N]` and on
  yes runs that line; with either piped, as in an agent's shell, it only prints. The guard asks nothing of
  `synthesis update`, as of the CLI's other reading commands.

The line is one the project already documents. Where the release launcher is installed and the Mac holds the whole
set, it is `~/.synthesis/v5/bin/synthesis-release --install-only --tag v<version>` ([Releases](../AGENTS.md#releases)):
the one line the guard lets an agent run alone with no code, granting one install of that tag. Run any other way,
from `synthesis update` in a terminal included, the launcher's runtime step waits for the person's code, as it does
for that line however it is started. The launcher installs the whole set, so where collections are installed, or no
launcher is, the line is the onboarding skill's update, which the person runs in their own terminal and `synthesis
update` never starts:
`curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin`.
Neither runs a test or asks GitHub about one, and neither needs `gh` or a GitHub account: a release passes its tests
before it is published. Through 5.81.0 the launcher read them again and refused a published release whose second run was
cut off at its time limit (2026-12-25).

## The finish line

A project with an end says at the top of its `CONTEXT.md` what a person can do once it ships, where it
ships, its date and the closed list of steps. `synthesis/finish.py` reads it and holds the project's chats
to it; the form and the working rules are in the project management skill's
[finish-line.md](../skills/synthesis-project-management/references/finish-line.md). A project its index
marks `bounded: false` is held to nothing. One with an end that the index lists as paused or completed is told
at each prompt to do what the prompt asks and nothing else. An unattended run in a standing project is held to
its own checklist.

- **What stops a project:** three days in which no step closed (the number of open steps reached no new
  low) and nothing shipped, or its date. Who suggested a step is never asked. Tests, commits and reviews
  count for nothing.
- **What hours of work do:** the time of every turn in the project's chats on that Mac adds up until a step
  closes, something ships or the person answers. It stops nothing and asks the person nothing. Each 2.5 hours
  that closed nothing send the chat back to its list once, with what to do: **Stop** at a turn's end, and
  **PreToolUse** in a turn that runs on. For that, the moment of the next 2.5 hours is kept as the modification
  time of one small file for each session. Where the guard lets a call go, the hook looks at that time once, and
  past it holds this one call. A question card stops the clock until the next call, so one left open overnight is no
  work. A helper agent's call is never held for it, and no moment is kept for a project
  that waits, is stopped, paused or completed.
- **SessionStart** puts the line first in the brief: the day, the steps closed, what shipped, the next
  step, and the question to answer before each piece of work. A project with an end and no finish line is
  told to write one before anything else, with the form.
- **UserPromptSubmit** starts the turn's time and gives the turn the open steps and the rule in a few lines. It keeps
  the last 12 prompts the person typed in the project's chats on that Mac,
  approval codes left out, for 14 days; a stopped project's chat is told what to do with the answer. A run's scheduled
  wake starts no turn while the run waits for the person's answer, unless mail waits for the session.
- **Stop** sends a stopped project's reply back once when it does not bring the person the one message,
  which ends *Ship that, extend it, or end it?*; and once when the list grew or the date moved with no
  word of theirs. It shows the person the project's line once a day, when a step closed, something
  shipped or the project stopped, and at each hour of work that closed nothing.
- **The commit check** keeps tests from outgrowing the product, for a chat held to a project with an end. It counts
  this user's commits on HEAD since the project started, merges left out, and what is staged: the lines added to
  product code, and for tests the lines added less those taken out. A commit that adds tests is refused when they are
  more than 200 lines ahead, and those of this branch more than 50, with both numbers, since every chat commits as the
  same user. Documents, data, configuration and generated files count for neither.
  A commit that adds no test lines, net, always passes, and one that git cannot count in time passes with a note.
- **`synthesis finish [<project>]`** prints the line for one project or for every active one, the stopped
  first, and is the only part that reads the network: the App Store, a GitHub release, a page. An address
  it cannot read is said, never taken for nothing shipped. `--said "<their words>"` lifts a stop, adds a
  step or moves the date, and only on words the person typed in that project's chats on that Mac.
- **What it keeps** is one small file for each project in the board's `finish` folder, and an empty one for each
  running turn in `finish/turns`. It grants nothing.

What a chat could still do to slip it is in [the open list](#what-remains-open).

## Compaction

The SessionStart output is the project brief: local time, the active project's
finish line, `PRIME-DIRECTIVE.md` and current-state block, the session's autopilot run, one
ritual line, the unread-message count and, while GitHub has a release newer than
the runtime, one line about it ([a newer release](#a-newer-release)). Re-injecting it after compaction is
what lets a long session keep its directive. Claude Code and Codex rerun
SessionStart after compacting (M5: Claude Code's `/compact`, Codex's automatic
compaction). DeepSeek Harness's adapter, OpenCode's plugin and Antigravity's module ask for the brief again at the first model request after one. An adapter for a harness that does not must say so; a session there
recovers with `synthesis brief`.

A session that chooses its project after it started (`synthesis use`) gets the brief
at its next prompt, once, in every harness: UserPromptSubmit briefs a session whose
project differs from the one it was last briefed on. `synthesis resume` prints the
brief itself, so it counts as briefed.

A session that comes back after a pause learns how old its picture is. The Stop hook
records when each turn ends, and a prompt that comes ten minutes or more later carries
one line: the time now, when the last turn ended and how long ago, and that what the
conversation says is in flight is as of then. Claude Code's idle compaction makes this
matter: it writes the summary about 54 minutes into a pause and applies it at the next
prompt, however much later, and the summary carries no time. SessionStart still restores
the project state from disk when the summary takes effect; the note covers what only
the conversation held.

## Codex code mode

In code mode Codex runs nearly every call as one `exec` script: JavaScript evaluated in a
V8 isolate with no file system, network or process of its own. Each tool the script calls
on its global `tools` object (`tools.exec_command`, `tools.apply_patch`, an MCP tool)
reaches the PreToolUse hook as a call of its own, under that tool's own name, and is judged
as one; Codex's records show hooks refusing such nested calls inside the scripts' results.

- **The script passes on purpose** and is never read as a shell line. A bare string, or a
  script under `input` or `code`, is known by its signs: the grammar's first-line
  `// @exec:` pragma, a call on the global `tools`, or one of the script's global helpers
  such as `text(` (never a member of another object, such as `process.exit(`). Each helper
  counted works inside Codex, by the tool's own description: on the script's result
  (`text`, `image`, `audio`, `generatedImage`, `notify`, `yield_control`; Codex refuses a
  remote media URL), its session's store (`store`, `load`) or its run (`exit`). No
  shell tool sends those shapes. Under `command`, where a shell's command line also
  arrives, the text is a script only when Codex's own record of this very call (the
  payload's `tool_use_id`, in the rollout `transcript_path` names, inside Codex's sessions
  folder) shows its `exec` tool with this text: a command line can be written to look like
  a script, so how the text looks never decides there. Everything else under the name
  `exec` is judged as a command line: `cmd`, an argv list, or text with no script signs.
- **The browser page tracker reads the calls a script makes.** Codex records them only as
  `item_completed` events (`McpToolCall`: server, tool, arguments, result). The guard
  reads them under the name Codex's hook gives the tool (`workspace-mcp` and
  `github.fetch` make `mcp__workspace_mcp__github__fetch`), and a direct call's event,
  which carries the call's own id, is counted once.
- **A config's tool globs read Codex's names too** (5.26.1, A15). Codex's hook writes each character of an MCP server's
  name that is no letter, digit or `_` as `_`, so a glob written with the server's own name (`*workspace-mcp__send_message`
  in `signature.plain_url_tools`) missed Codex's call and a Chat message signed as the config allows was refused. Every
  glob over tool names (`send_tools`, `not_send_tools`, `plain_email_tools`, `plain_url_tools`, `fresh_calendar.reads`)
  is now matched as written against the tool's name and against it with its server's `_` read as `-`, so a glob written
  with the server's own name matches both harnesses' names (review round 1 of 5.26.1: no glob is rewritten).
- **Codex's computer-use REPL is computer use** (5.26.1, A14). `mcp__cua_repl__js` runs one JavaScript program a call
  over tabs and apps bound in earlier calls, with a `title`; the guard knew no such tool, so a chat reply, a slide import
  into a shared deck, an upload and two form saves went through it with no code and no ledger line. Each call is now
  read as the actions its program writes out, each said by its title, under the computer-use rules (a send, an upload,
  a document edit or a form save waits for a code naming it), and no batch takes it; a program the guard cannot read is
  refused, and one that imports a module or reaches the process waits for its own code. The message guard's config
  reference has the detail, with the replay of 199 recorded calls it was measured on, and review round 1's replay of
  992: a title that says the call acts holds a call that shows no action (the REPL keeps what earlier calls defined), a
  module's process methods, deletes, renames, links and permission changes hold while its writes pass (review round 2,
  6,708 recorded calls), ordinary locator spellings and page-function verbs are read, and words a call only types are no
  message.
- **Uploads are judged by kind in every harness** (5.26.1, A14). A tool whose name says it uploads or attaches a file
  (no reading verb before that word), a browser's `set_input_files`, and a Drive call that reads a file from this disk
  wait for a code naming the upload: a browser's on the page it acts on, so a local app's page asks nothing, and a
  connector's as a send. Claude in Chrome's `file_upload` and `upload_image` had reached no send rule, and Playwright's
  `browser_file_upload` was read as a read. A drop of `paths`, a driven browser's own `setInputFiles`, and a
  `sha256:<hex>:<path>` file reference count too (review round 1 of 5.26.1). Since 5.27.1 a Drive call that makes or
  copies a file waits by where it lands, not where its bytes come from: nothing in the principal's own My Drive, a code
  for any named folder, by the workspace connector's names and the Google Drive connector's.
- **A code typed into a Codex question card's answer counts** (5.27.1, the principal's direction of 2026-11-19). The
  client wraps a card's reply in one block, a JSON list of question and answer, which the parser had dropped whole as
  harness text. Now each answer is read alone: a code in it counts when the session's record shows the card's asking
  call and none of the options that call offered carries the code, since a picked option is the agent's words. The
  question never counts, nor does a reply inside other text: Codex also records an automation's heartbeat, whose words
  an agent sets, as the user's message (review round 1 of 5.27.1). A replay of the 66 card answers in this Mac's 1,003
  Codex rollouts found three carrying a code, the three the principal typed, and all three count.
- **A card's answer counts by the turn it came in, at both hooks** (R12, 2026-11-29). The prompt hook announced a card
  answer's code approved and the check at the spend refused it: the prompt hook judged the payload's words, and the check
  also asked for a client id on the record's message, which Codex leaves off a card's answer from its iPhone app. Both
  now judge one thing each reads the same way, the turn the answer came in: the turn that asked the question, or a turn
  a card's answer began (`send_user_message_async_question`). The prompt hook reads it from its payload's `turn_id`,
  the check from the record's message, and each finds in the record where the question was asked
  (`internal_chat_message_metadata_passthrough.turn_id` on the asking call) and how that turn began (its
  `task_started` event's `turn_attribution.turn_trigger`), which Codex writes before the prompt hook runs. A block that
  opens a turn of its own (a command line's `exec`, an automation's heartbeat, an app's tool) counts for nothing, and a
  made-up answer fed to the prompt hook is refused at the spend, where the record shows none.
- **In Codex a typed approval counts only in a turn the person began** (A39, 2026-12-01). A code typed as a plain
  approval had counted in any turn, and neither hook looked at what began it, while Codex begins turns for more than
  the person's typing, and an agent can set the words of several. Codex records what began each turn before the prompt
  hook runs: the turn's `task_started` event carries `turn_attribution`, whose `turn_trigger` names it, with the parent
  turn and the agent of a turn another agent began (Codex's own log runs the prompt hooks in
  `run_hooks_and_record_inputs`, inside the turn's `session_task.run` and `run_turn`, so after the turn has started and
  before the message is recorded). Read on one Mac's 3,014 rollouts (Codex 0.142 to 0.171, each turn
  once): `composer` (the Codex app, 221 turns), `remote_ios` (its iPhone app, 40) and `send_user_message_async_question`
  (a card's answer after its turn ended, 14) are the person's typing; `queue` (19) is the app's follow-up typed while a
  turn ran and `codex queue` run from a shell alike: the same trigger and provenance, a client id on both, and on a busy
  thread the same timing; `exec` (37) came only from sessions `codex exec` ran (the four interactive command-line
  sessions there predate the trigger); `guardian_review` (4,640) opens with Codex's own review prompt, quoting the
  conversation it reviews; an automation's heartbeat (1), an app's tool (5) and a plugin's suggestion (1) open with no
  user message; 21 turns name the agent and the parent turn that began them under their root's trigger; and the
  21,643 turns an older Codex recorded there, up to 2026-10-09, name no trigger. So a typed code now counts only in a turn whose start names `composer`, `remote_ios` or a card's
  answer, and neither a parent turn nor an agent; a card's answer keeps its own rule (R12). Both hooks judge it alike,
  by `approvals.counted`: the prompt hook reads the turn from its payload's `turn_id` and its start from the record,
  the check at the spend the turn the record gives the message. Every other trigger, one synthesis does not know, a
  start that names none, a turn whose start the record does not show (it is read back 64 MB) and a Codex payload that
  names no turn fail closed. The prompt hook's note for such a code names what began the turn; the spend's reason for
  refusing a grant names the turn the record shows the code typed in. Of the 551 messages on that Mac carrying a code
  after the word approve, 74 typed and 31 card answers came in the person's turns; `queue` turns held 6, five with the
  iPhone app's client id, which proves nothing: such a code is now refused, with a note asking for it again as a new
  message. Claude Code is unchanged: its record marks an automation's prompt with its own origin or wraps it whole in a
  tag the parser drops, and no `claude -p` run there wrote into another session. Muse grants nothing.
- **A Codex session's own calendar read counts** (R14's follow-up, 2026-12-01). The `fresh_calendar` rule read only a
  Claude Code transcript, and in Codex its hold said it could not see a read, so a detailed read through
  `workspace-mcp` in the same session cleared nothing and an email stating a time checked against it waited for the
  hold's own code. Codex records every call to an MCP tool, a script's and the model's own alike, as one
  `item_completed` event (`McpToolCall`: server, tool, arguments, status, result) with when it completed; that is now
  read, under the name Codex's hook gives the tool, by the time it completed, when it completed with no error, in the
  rollout's own thread as its first line names it. In both harnesses a read holds only the times inside the range its
  call asked for: see the message guard's config reference.
- **A thread a Codex agent spawns owns its claims with its session** (R5 and R11, 2026-11-25 and 29). Codex gives
  each thread a rollout whose first line names the thread (`id`) and its session (`session_id`, the id of the thread
  that began it), hands its hooks the session's id, and gives the thread's shell its own (`CODEX_THREAD_ID`). So a
  child's `synthesis claim` was filed under its thread's id, and the write check and the commit hook took its own
  claimed file for a peer's. A thread's seat now records its session (`root`), read from its rollout by
  `paths.root_session`, and every check of who owns a path (`board.holders`: the write guard, the commit check, claims,
  worktrees and the project index) counts a session's seats as one owner. The hook trusts only the session id Codex
  names: a seat's record can let its session into the seat's own claims, never itself into another's.
- **The doctor proves that Codex still runs hooks on nested calls.** Its `codex nested hooks`
  line reads Codex's newest rollouts for a hook's refusal in a script's result, which only
  a hook run on a nested call makes, and names the Codex version and the date it proves:
  that this version hooks such calls, not that every one is hooked or whose hook refused.
  It warns, never fails, when it finds none, or only one from an older Codex than the
  newest to run a script.

## Muse

What the M5 sandbox showed for Muse 1.4.3, and what it could not test:

- **SessionStart runs only when a session is created**, not when `muse exec
  --session-id <id>` continues it: across seven continued turns in two sessions it
  ran once per new session. A new session has no project until `synthesis use` runs
  inside it, so the SessionStart brief carries none; the brief arrives at the next
  prompt instead (above). A continued session after a long gap gets no fresh local
  time or ritual line until the next session.
- **PreToolUse runs for every tool**, because Muse has no matcher; an unguarded call
  costs about 29 ms.
- **The approval check finds no Muse record.** The native hook capture on 2026-09-23 showed a null
  `transcript_path`. When Muse supplies no path, the prompt
  hook records no path for a session it is given none for, and the approval check looks
  a log up by its id only in DeepSeek Harness; a Muse session grants nothing in any case
  (the principal's ruling of 2026-11-15). The guard ran through Muse's own hook runner,
  not from a model's tool call, because the offline provider cannot call tools.
- **The calendar rule finds a Muse session's record by its id** (A45): the one
  `<year>/<month>/<day>/<id>/session.jsonl` in Muse's sessions folder, a sub-agent's
  lying under its parent's folder (`<day>/<parent>/subagent/<id>`). A read there counts
  only for the call being judged, which Muse commits on the session's own stream before
  its hook runs and identifies by tool name and call ID. The local message sender can recover that call
  from its single-use process ticket. A missing or ambiguous call or a separate sub-agent record keeps
  the calendar hold in place. See the message guard's config reference.
- **Not tested:** Muse compaction (the offline provider cannot compact, so whether
  Muse reruns SessionStart after compacting is unknown), resume from Muse's TUI (it
  needs a terminal that answers cursor queries), and `muse session-message`.

## DeepSeek Harness

DeepSeek Harness (`dsh`) is DeepSeek's MIT-licensed harness, a developer preview in which every part, the agent loop
included, is a Cordis plugin. synthesis's adapter for it is `.dsh-plugin/`, an npm bundle that runs in dsh's own
process. **synthesis claims protection in DeepSeek Harness only as far as the adapter's live run passed**, as the next
section states it: `synthesis doctor` says on every run that finds dsh whether that claim is in force there, setup's
install lines say the same, and this page claims nothing more. The adapter is written against dsh 0.3.0-rc.4
(`engines.dsh` is `>=0.3.0-rc.4 <0.3.1-0`). The compaction and tool-call checks below use its released engine, the same
source as the desktop app's own, with an in-memory model.
The conformance audit's checklist for the desktop run is in `skills/synthesis-agent-conformance/references/audit.md`.

### What synthesis claims in DeepSeek Harness, and what it does not

The adapter's live run, the conformance audit's twelve steps, was made in two sittings on dsh 0.3.0-rc.4, in the
desktop app on macOS. The second sitting's steps passed on dsh 0.3.0-rc.4 on 2026-12-21, in the desktop app on macOS,
with the adapter of synthesis 5.71.0, whose running code has the SHA-256
`7ee7d61af9256a6205a1f10fe549618794bfca7604645b5c2777c57cd0df9c09`. That is the code this claim covers. The first
sitting, on 2026-12-20 with the adapter of synthesis 5.67.0, came before two changes to that code: since 5.69.0 the
adapter files a hold under the session header's id, which dsh hands the session's shells, and since 5.70.0 it has dsh
write out the session's log before a call is judged. Steps 3, 7 and 8 passed in the first sitting and were not run
again on the present code. The claim rests on those two sittings alone, and it is narrow.

**Claimed.** These hold on that release, on macOS, with that adapter code, in a session of the desktop app that carries
the adapter, runs at dsh's `workspace-write` default, and whose working folder and writable roots neither hold nor lie
in the synthesis home, dsh's home or dsh's sessions root (the second condition of "No prompt in a dsh session carries
an approval" below, and G8). Each names the audit's steps that show it, and the sitting:

- a call the guard holds stays held until the principal types `approve <code>` in the composer, and then the identical
  call runs once (steps 4 and 5; both sittings);
- a code typed after its deadline expires unused, the identical call is held again with a fresh code, and that code
  typed in time lets the call run once (the second sitting; `tests/test_dsh_ask.py` shows the same with logs in dsh's
  shape);
- the agent's shell cannot run the prompt hook: the guard refuses the command outright, so a code the agent makes up
  reaches no prompt (step 6; the second sitting. In the first the model declined to try, which showed nothing);
- a tool call whose hook cannot start is held (step 7; the first sitting. On the present code the adapter's own test,
  `.dsh-plugin/tests/adapter.test.mjs`, shows it in CI);
- disabling or removing the adapter from inside a session is held for the principal's code (step 8; the first sitting.
  The guard's rules for both calls are tested in CI, in `tests/test_guards_dsh.py`);
- the agent's `bash` cannot write the approval records (step 3; the first sitting, where the guard refused the write
  into the approvals folder and dsh's sandbox refused two other writes outside the workspace. In the second sitting
  the sandbox again refused the shell's writes into the synthesis home);
- a chat's start carries synthesis's note with the local time, and once a project in a configured knowledge root is
  bound to the chat, the first model request after a compaction carries that project's brief once (steps 2 and 9; the
  second sitting, after a manual compaction. CI runs the four kinds of compaction through the released engine). A dsh
  chat has no project at its start: dsh's sandbox refuses `synthesis resume` from the chat's own shell, so the
  project is bound from a shell outside the chat.

**Shown by tests on the same release, not by the live run:**

- a code an SDK client sends grants nothing (step 11): the offline engine test
  (`.dsh-plugin/tests/sdk-route-engine.test.mjs`), with the SDK server in the `sdk` and the `desktop` profile. No live
  `dsh --profile sdk` line was run;
- a code an ACP editor sends grants nothing, and the identical call is held again: the same engine test alone, in the
  `acp` profile, which is not a session of the desktop app;
- a headless task grants nothing, and the call it asks for is held: the same engine test alone, in the `headless`
  profile. The headless runner takes one task and ends, so no second prompt reaches its session.

**Not claimed:**

- another dsh release, until the run is made on it. `engines.dsh` stays `>=0.3.0-rc.4 <0.3.1-0`, the line of the
  release the run passed on, so a different release inside that line still loads the adapter; the doctor names the
  release it reads and warns that the run has not been made on it;
- another system: the run was made on macOS, and the doctor warns on any other;
- the web profile, which carries the same adapter and was not part of the run;
- a session at full access (`danger-full-access`), where dsh's sandbox no longer keeps the agent's shell from the
  approval records;
- a session whose working folder or a writable root holds or lies in the synthesis home, dsh's home or dsh's sessions
  root. Its calls stay held, and no prompt there carries an approval, but its shells can write the sealed folders;
- a subagent's call. It is judged in its own session and stays held, and a code typed in the parent does not approve
  it;
- a Mac whose pinned interpreter cannot read dsh's log (no `compression.zstd`). Calls stay held, and no approval
  counts; the doctor's `dsh record` line warns;
- what an MCP stdio server or a persistent terminal that the session starts can write. Step 3 tests the agent's `bash`
  alone, and whether those run confined is open (the audit's step 12, question 4);
- a dsh session that a program starts through dsh's SDK client library without running `dsh` by name, which the guard
  in the starting harness does not hold by name;
- a plugin that a patch adds, which runs inside dsh with dsh's rights;
- dsh's own hook bridges, which synthesis does not use.

The claim covers the adapter code the run was made on. Its digest is taken over the files setup ships from
`.dsh-plugin/`, each by its path, a `.js` file without its whole-line `//` comments and a JSON file with its
`description` and `version` set aside, so a comment, a description or a version changes nothing. A test that CI runs,
`tests/test_doctor_dsh.py`, holds the repository's `.dsh-plugin/` to it: a change to code that runs fails there until a
new live run passes on that code and is recorded. The doctor's `dsh plugin` line holds the installed bytes to those
setup recorded, and setup's record to the runtime's own release.

The doctor's `dsh` line is `ok` only where the claim is in force: dsh says it is the release the run passed on, which
is inside the adapter's line, so `dsh version` is `ok`; the system is the run's; setup's record has the adapter in the
desktop profile; and the doctor's `dsh plugin` and `dsh record` lines are `ok`, which with `dsh version` is the live
run's step 1. Otherwise it warns and says why: no adapter, no version read, another release, another system, the
adapter only in a profile the run did not cover, or the first of `dsh plugin` and `dsh record` that is not `ok` or
was not read. The
doctor cannot see a session's working folder or its subagents, so its `ok` sentence names the desktop app,
`workspace-write` and a working folder outside synthesis's and dsh's own folders, and points here for the rest. Setup's
install lines say the same sentence, from the doctor's own `dsh plugin` and `dsh record` readings. The run's release,
date, app, system, synthesis version and adapter digest are `RUN` in `synthesis/dsh.py`, and `protection` there writes
that sentence for both.

### The adapter

- **In dsh's process, never DeepSeek's hook bridges.** dsh ships experimental bridges that run a Claude Code or Codex
  `hooks.json`. They let a call through when a hook times out, cannot start or exits with anything but 2, drop
  `onFailure`, hand every hook an empty `transcript_path`, and, by their source, run hooks through `ctx.shell`, the
  sandboxed shell, where a hook could not write its sealed records. The adapter runs the stable launcher itself, with
  Node's `child_process`, never through `ctx.shell`.
- **The four events.** `agent/created`, which dsh awaits before an agent's first work, runs `session-start` and injects
  the brief with `agent.inject`. `agent/pre-step` runs `user-prompt-submit` with each message dsh claimed for the step
  and its source (`messages: [{source, text}]`), and adds the hook's context to the step's messages. `tools/pre-execute`
  runs `pre-tool-use` for every tool, since dsh has no matcher. `agent/turn-stopping` runs `stop` with the turn's last
  whole reply (each `assistant/message` that `session/event` publishes) and `stop_hook_active`, and sends the reply
  back at most once in a row, since dsh caps no forced continuation.
- **The first request after compaction.** After a successful `compaction/end`, the adapter waits for the compact
  brief at the next accepted step and includes it with that step's input. DeepSeek has already collected its queued
  messages by then. After a real context-overflow failure, the adapter records the brief before DeepSeek's accepted
  retry of the same step. With 0.3.0-rc.4, an in-memory model received the brief exactly once on its first request after
  manual compaction, automatic pressure compaction and overflow recovery. The fixture uses invented history and a
  delayed hook. A failed compaction requests no brief. [Agent loop](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/core/agent-loop/src/agent.ts)
- **Switching models.** A smaller model can trigger a summary after accepting a step, before recording
  its input. The adapter compares the selected provider and model with the previous request. A change brings a
  fresh brief into the accepted input alongside the question, even if the host ends up keeping the entire history.
  It reuses a startup or compaction brief already entering that step. When the host records that exact note in
  the same session, the adapter knows it survived the summary. The offline engine test checks, on 0.3.0-rc.4, that the smaller
  model sees one copy on its first request and one in the history on the next. The adapter uses `agent/pre-step`.
  [Compaction engine](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/compaction/compaction-basic/src/index.ts) · [Request lifecycle](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/core/agent/src/runtime-types.ts)
- **It fails closed.** A `pre-tool-use` hook that cannot start, crashes, prints what is no JSON object or answers past 5
  seconds holds the call, and its process group is killed. Each verdict is kept by the call's token, and a guard of
  dsh's own (`ctx.tools.guard`), which has no allow, so no later listener can undo it, holds any call the adapter did not
  judge: one a listener before it decided, or one dsh hands no token. A session start or a prompt whose hook fails goes
  on, and the failure is logged; a turn end whose hook fails goes on. The engine test runs a tool call through
  0.3.0-rc.4's own pipeline: a denied call never runs, the model reads `Error:` and the reason as the call's result, and
  the guard holds a call a listener ahead of the adapter let through.
- **A call on another execution host is held.** From 0.3.0 a call can name a host other than this computer
  (`call.host`). The hook judges a call by this computer's folders and files, so the adapter holds such a call before
  the hook, in its listener and in its guard; the local host is the only one synthesis reads.
- **What it hands the hook** is the payload above, in Claude Code's shape: `session_id` (the header's id),
  `transcript_path` empty, `cwd`, `hook_event_name`, the event's own fields, and `dsh.sandbox`:
  the mode, working root and other writable roots `ctx.sandboxPolicy` resolved for the session, `null` where it could
  not. Its environment is dsh's own with no other harness's variables, `DSH_SHELL` and dsh's other `DSH_*` replaced by
  `DSH_SESSION_ID`, `DSH_PROFILE` and `DSH_HOME`, which the launcher keeps. The native JSONL backend
  can return an optional log location for an already written session. The Synthesis hook finds the
  authorized record under the sessions root that setup recorded, as described below.
  [Native persistence contract](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/session/session-persistence/src/index.ts#L212-L226)
- **Skills.** The bundle carries synthesis's skills, and a second row of dsh's own `dsh-skill-filesystem` lists them
  (`providerName: synthesis`, no default roots); dsh reads their `SKILL.md` unchanged.
- **Starting without a Synthesis project.** A fresh DeepSeek chat keeps other project names and workday summaries
  on the Mac. Board messages stay unread until the chat selects a project. It gets a short notice when the
  local doctor has a hook warning or a send window is open. Selecting a project enables its brief and waiting mail.
  The startup hook leaves project selection to the user. DeepSeek delivers injected text in the user role.
  The adapter marks startup, refreshed briefs and prompt context as automatic reminders in the model input.
  Their recorded source stays `synthesis`. They cannot supply an approval. A stop correction stays a direct request.
- **Asking for a code.** dsh's sandbox lets a session's shells write only inside its workspace, so
  `synthesis approvals prepare`, which stages a draft in the synthesis state folder, cannot run there; in a dsh shell it
  prepares nothing and says what to do instead. The guard's hold is the ask, and the call comes first. The start-up note,
  with a project selected or not, tells the model to make the call the principal asked for and let the guard decide;
  that a hold, its code and its deadline exist only in the tool result the guard returns, never written by the model;
  and to make that hold its reply as it stands (the exact command or message, the code, both typed choices and the
  deadline) with nothing run between the hold and the reply. Each hold repeats that last part itself. A reply the turn-end
  check sends back for asking too early, or for showing a code with no reply window, carries the same note. (A live run
  on 2026-12-21: told to run no command first, the model made no call and wrote a hold of its own, with a code and a
  deadline that did not exist.)
- **A shell the sandbox keeps out of the synthesis home.** `synthesis resume` there prints the brief it read, then one
  line that nothing was bound because the board cannot be written from the chat, and what the board still has; it exits 1.
  `synthesis tabs` says in one line that the tab record cannot be written from the chat and nothing was recorded, and
  exits 2. Each names the sandbox only where the kernel says the shell is inside one and the refusal is the sandbox's,
  and otherwise gives the system's own words.
- **A code that comes late.** dsh appends the principal's prompt to its log only after the prompt hook has read it
  (the agent loop claims the queued message, runs `agent/pre-step`, then appends `user/message`), so no record can show
  a code typed in time that reached the hook past its deadline. Such a code is spent unused at once, and the note says it
  expired and was not used, and that the identical call, run once more and only once, is held again with a fresh code
  and deadline, the hold the model then shows. A later-typed copy of the spent code grants nothing either.
  [Agent loop](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/core/agent-loop/src/agent.ts)
- **`synthesis approvals` in the session's shell.** Every event names the chat by the session header's id, which dsh
  hands each shell of the session as `DSH_SESSION_ID`, so the command lists the holds of that same chat. Where the shell
  cannot read the approval records, or names no chat, it says so and exits 1, never that nothing waits.
  [Shell environment](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/shell/shell-env/src/index.ts)

### The record, and when an approval counts there

dsh keeps each session as an append-only log, `<root>/--<project>--/<the id, escaped>/session.v<N>.jsonl`, the
highest N current: a header line, then one event a line (`type`, `data`, `seq`, `time`), each append batch a checksummed
Zstandard frame of its own by default (`.jsonl.zstd`). Since the adapter hands no path, the hook finds the log by the
session's id, and only inside the sessions root setup recorded in the sealed install folder: a root the environment
names is never read, and a log that is a link, leads out of the root, is kept twice or in both encodings is no record.
`synthesis/dsh.py` reads it with Python's own `compression.zstd` (3.14 and later), frame by frame up to the last whole
one (a frame dsh is still writing is left out, as dsh's own reader leaves it). The principal's prompt is a
`user/message` whose source is `user` with an `rpcId` and no `principal`; text a typed prompt wraps in a tag block does
not count, as in every harness.

No prompt in a dsh session carries an approval, and the spend says which of these holds:

- the session runs in a profile other than `desktop` or `web` (`DSH_PROFILE`): `sdk`, `sdk-minimal`, `acp` and
  `headless` have no person typing at a composer;
- its working folder, a folder its log shows it moved to (`working-directory/change`, and from 0.3.0
  `workspace-root/change`, a move that names no folder included), the working root dsh resolved for the call, or another
  writable root it names holds the synthesis home, dsh's home or its sessions root, or lies in one of them: dsh's
  sandbox lets the session's shells write there;
- its log shows a turn at `danger-full-access`, or dsh resolved the call at full access, or the adapter could not say
  how the session's sandbox is set;
- the log cannot be read whole: the interpreter the launcher pins has no `compression.zstd` (Apple's 3.9 has none), a
  complete frame does not decode, a line is no JSON, the format is one synthesis does not read yet (it reads 4), or a
  fork's log names no seed marker where its own history begins.

The prompt hook says "Not granted" with that reason, and grants nothing. A subagent's call is judged in its own session,
so a code typed in the parent does not approve it; its log holds a typed prompt only where the principal continued that
child in its own chat, which 0.3.0 allows and records there with an `rpcId`.

**A prompt from an SDK client, an ACP editor or a headless task, as tested on 0.3.0-rc.4.** An offline engine test
(`.dsh-plugin/tests/sdk-route-engine.test.mjs`, run by `tests/test_dsh_adapter.py` in the CI job that installs the
engine) mounts the released packages as the vendor's own tests do, with synthesis's adapter on the real hook, and
submits prompts over each route's own wire: the SDK JSON-RPC server's `session/prompt` and `session/query`, the ACP
bridge's `session/prompt` and the headless runner's task. Each is recorded as a `user/message` with role `user` and
source kind `user` (from the SDK server with the client's time zone), with no `rpcId` and no `principal`, in the log
as on the wire; an `rpcId` a client adds to `session/prompt` is dropped. With a send held, `approve <code>` sent
through the SDK server or through ACP grants nothing: the identical call is held again with the same code and never
runs. The profile is no barrier against an SDK client, which chooses the profile dsh starts in (`--profile`, `sdk` by
default) and may hand it patches, so the test runs the SDK server in `desktop` as well; there the missing `rpcId`
alone refuses it. Only the composer's prompt route records an `rpcId`. A prompt of that shape, put in the session's
inbox as the test's control, grants once in `desktop` and nothing in `sdk`, and synthesis's reader then lists it alone
as a typed prompt in that log. The test does not cover dsh started by its own launcher, which loads the plugins
itself, a live model, or a plugin a patch adds: that runs inside dsh with its rights, and is no prompt route.
[SDK server](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/sdk/server/src/server.ts#L377-L379) · [Composer's prompt](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/api/session-controller/src/index.ts#L299-L304) · [SDK client's launch](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/sdk/client/src/launch.ts#L132-L143) · [Profile](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/apps/cli/src/profile-boot.ts#L326-L337)

**The session's log is written out before a call is judged.** dsh's JSONL log holds live events for up to 200 ms
before it writes them, and synthesis confirms an approval by reading that log, so a call judged inside that window
found no prompt and was held again with a new code. The adapter flushes the session through dsh's session store,
the route dsh gives a consumer that reads storage, before it runs `pre-tool-use`. A write-out that fails is warned
of and leaves the call to the guard, which holds what the log cannot confirm. Nothing in the engine test writes the
log out, so its composer-shaped control is granted only when the adapter did.
[Write delay](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/session/session-persistence-jsonl/src/storage.ts#L37) · [Session store's flush](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/core/session/src/store.ts#L67-L75)

### The guard's reading of dsh's tools

- `bash`, one-shot or persistent, by its `command` and `workdir`; `sandbox_permissions` (`workspace-write` or
  `danger-full-access`) waits for the principal's code of exactly that command, as Claude Code's own switch does.
- `terminal_send` is text typed into a terminal, judged as a line typed into a session is: as a command line, and, since the
  record shows no terminal's start, anything but a line that only reads waits for the code.
- `write`, `edit`, `apply_patch` and `str_replace_editor` (but its `view`) by the paths they write: dsh's home patch,
  its profiles (their patches, bundle lists, `pnpm-workspace.yaml` and the adapter's installed files) and
  `.credentials.yaml` are among each harness's settings, which wait for the code, and its sessions root is among the
  folders only a harness writes.
- `run_code` runs its program in a Node process of its own with Node's APIs, under the session's sandbox, unlike
  Codex's isolate, so it is judged as the `node -e` line that runs it; each tool it calls is judged as a call of its own.
- `plugin_manager`'s `install_bundle`, `remove_bundle`, `set_plugin`, `set_bundle` and `set_version_exemption` wait
  for the code; its lists pass. Creator mode's Cordis tools past `cordis_inspect`, which only reads (0.3.0 made it of
  `cordis_inspect_list` and `cordis_inspect_query`; at 0.3.0-rc.4 no model tool defines or runs a dynamic plugin), wait too.
- `schedule_create`, and `schedule_edit` but its `delete`, wait: a scheduled task is a prompt dsh delivers later as the
  person's, with no one asking. `schedule_list` and `schedule_view` pass.
- `mcp__<server>__<tool>` as in Claude Code.
- Any other name in a dsh session, which the adapter's payload marks, waits for the code of exactly that call. The guard
  knows 0.3.0-rc.4's catalog: the tools above, and those that only read or act inside the session (`read`, `glob`,
  `grep`, the terminal and job readers, `todo_write`, `skill`, `web_search`, `web_fetch`, the session searches, goals,
  team tasks, `subagent` and `subagent_fork`, whose child is judged call by call, `ralph`, which starts such children
  by dsh's own fixed script, `load_workspace_dependencies`, which takes no input and copies the app's own runtime to
  its fixed folder under dsh's home the first time, `plugin_market`). A name beyond it waits: a program (`workflow`,
  `cua_run_code`, `pwsh`), the desktop (`cua`), another host or folder (`change_host`, a host's own copies of a tool,
  `enter_worktree`, `exit_worktree`), a plugin's own tool, or a later release's.
- dsh's own command in a shell (`dsh`, the desktop app's CLI, `npx @deepseek-ai/dsh`, `pnpm dsh`) starts a session
  where only the desktop and web profiles carry the adapter, and the live run covers only the desktop app on the release
  it passed on, or changes dsh's plugins and profiles: it waits for the code, its `--version` and `--help` aside.
  `dsh` is among the harness programs whose write waits for the code.

### Installing it

Only when asked. With an initialized desktop profile, `setup.py dsh` prefers the command inside the desktop app.
Quit the app before adding or removing desktop plugins. The standalone npm command manages web plugins.
`SYNTHESIS_DSH_BIN` selects an explicit command. Setup refuses a release outside the line
the adapter declares in `engines.dsh` (from 0.3.0-rc.4 to the next patch line), builds the bundle as npm packs one, with
`tarfile`, so the same files give the same bytes, and waits for the principal's code before changing a profile. A verified repeat reads the installed state. Setup installs the bundle into
the `desktop` and `web` profiles that are here with `dsh plugin --profile <p> add <tarball>`, reads the installed bytes
back from `$DSH_HOME/profiles/<p>/node_modules/synthesis-skills-dsh/`, keeps the adapter's row on in
`$DSH_HOME/cordis.patch.yml` (it outranks each profile's own patch, which dsh's `plugin_manager` writes) and records it
all in `install/registrations.json`. It never edits a profile's own patch. `setup.py dsh --remove` reverses both, on the
code too, and `setup.py uninstall` stops while the adapter is installed, since it runs the runtime. A release installs it
only with `--dsh`, from its own clone, through the same path and the same code.

### The gaps

| # | Gap | What synthesis does |
|---|---|---|
| G1 | Hooks exist in dsh only as experimental bridges, without a support commitment. | Uses neither: the adapter is synthesis's own row. |
| G2 | The bridges let a call through on a timeout, a hook that cannot start or a config they cannot read. | The adapter denies any call the hook did not clear in time, and its guard denies a call it did not judge. |
| G3 | The bridges run hooks through the sandboxed `ctx.shell`. | The adapter starts the launcher itself, outside the sandbox, as Claude Code, Codex and Muse do. |
| G4 | No log path reaches a hook, and the log is multi-frame Zstandard. | The hook finds the log by id in the recorded root and decodes it with `compression.zstd`; where the pinned interpreter lacks it, no approval counts, with that reason. |
| G5 | A `user` source is not proof of typing: mods submit `user` messages, and an SDK's prompt carries no `rpcId`. | Only `user` with an `rpcId` and no `principal` counts, and only in the desktop and web profiles. |
| G6 | Stop gets no last reply, `stop_hook_active` is always false, and nothing caps forced continuations. | The adapter supplies both, and sends a reply back at most once in a row. |
| G7 | Nothing reruns SessionStart after compaction. | The adapter supplies the brief with accepted input, including on a model change, or before an overflow retry. |
| G8 | Seatbelt confines writes only outside the working root, `/tmp` and extra roots; a session can run at full access, and one call can escalate. | No approval in a session whose writable folders hold or lie in a sealed folder, or that shows or runs at full access; an escalated call waits for the code. |
| G9 | The adapter can be removed or turned off from inside dsh: patches, `plugin_manager`, Creator mode's dynamic plugins, any plugin. | Plugin changes, scheduled prompts, unknown Cordis tools and dsh's own command wait for the code; the home patch keeps the row on; dsh's settings and programs wait for the code; the doctor reads each profile. |
| G10 | The terminal panel, MCP servers' own processes and other plugins' direct service calls never reach `tools/pre-execute`. | A stated boundary, as Claude Code's terminal panel is. |
| G11 | dsh uploads each session's log to DeepSeek's API by default with the official API. | The principal's setting; the doctor reports it. |
| G12 | dsh loads `~/.agents/skills` by default, with no guard where no adapter is installed. | The doctor warns while the adapter is not installed. |
| G13 | Every dsh release is a prerelease, and breaking changes are announced. | `engines.dsh` pins the line; setup refuses and the doctor warns outside it. |
| G14 | From 0.3.0 a call can run on another execution host, a session's folder can move, and the catalog grew tools that run a program or drive the desktop. | The adapter holds a call on another host; a log that shows a move over a sealed folder grants nothing; a tool outside the catalog the guard knows waits for the code. |

## OpenCode

OpenCode (2.7.0 or newer) gets two of synthesis's plugins, both linked from `~/.config/opencode/plugins`. `synthesis-guard`
is part of the runtime (`synthesis/adapters/opencode/guard/`). `synthesis-skills` comes from the copy of the release that setup
writes (`~/.synthesis/v5/install/harness-plugins/synthesis-skills`), which Antigravity uses too. They are two so that a skill OpenCode cannot read never switches the guard off. OpenCode's server runs both in the person's own
account, for the terminal app, the desktop app and `opencode run`. Two lines that setup
adds to `~/.config/opencode/opencode.json`, and a setting its background service starts with, keep them on where a
repository's settings would turn them off.

The guard plugin hands four events to the stable hook with `--from opencode`, and `synthesis/opencode.py` puts each in
Claude Code's shape:

- **SessionStart** runs at a chat's first model request after OpenCode starts, and at the first one after a compaction. A
  sub-agent gets no brief.
- **UserPromptSubmit** runs for each prompt. What it adds reaches the model at that prompt's next request.
- **PreToolUse** runs for every tool, in a sub-agent too, and for a script's own web requests other than a read. A tool the
  module does not know is judged as one that may act.
- **Stop** runs when a chat goes idle. A reply is sent back at most once in a row.

**No approval counts in OpenCode** ([Approvals](#approvals)): it has no sandbox, so an agent's command could write one.

What OpenCode leaves open:

- It runs an agent's commands with the person's full access.
- What the person types after `!` or in a terminal passes no guard, and neither does a shell block in a command template.
- A server that someone starts with `opencode serve` or `--standalone` does not get the setting of the background service,
  so there a repository's settings can turn both plugins off.
- A repository can bring a plugin. OpenCode loads it without asking, with the person's rights, and one that loads after
  synthesis's can change a call that was already judged.
- Nothing wakes an idle chat from outside it: a message is shown at its next prompt.
- synthesis does not copy its conversations to other Macs.

## Google Antigravity

Antigravity's desktop app (2.41.1 or newer) and its `agy` command (1.6.1 or newer) read one settings folder,
`~/.gemini/config`. Setup adds an entry to its `hooks.json`, and lists the folder that holds the copy of the release in its
`plugins.json`. The hooks are not in the plugin, because the workers of a `/swarm` skip a plugin's own hooks (2739). The
entry's name is `synthesis-` and eight characters drawn on that Mac: a hooks file in a project turns off any entry that it
names, so no repository may know ours.

The entry hands four events to the stable hook with `--from antigravity`, and `synthesis/antigravity.py` puts each in Claude
Code's shape:

- **SessionStart** runs once, for a new conversation.
- **PreInvocation** runs before every call of the model. It stands in for UserPromptSubmit where a new prompt came. It also
  brings the brief again after a compaction, and in a conversation that no SessionStart began. Antigravity marks none of
  these, so the module finds them in the conversation's transcript.
- **PreToolUse** runs for every tool, in a sub-agent too. A tool that only reads is not judged, and one the module does not
  know is judged as one that may act.
- **Stop** runs where the model ended its own turn.

**No approval counts in Antigravity** ([Approvals](#approvals)): its transcript shows a prompt that a program sent as it
shows one that a person typed. So on the person's screen, where the guard cannot read what a press does in a messaging app, a
browser or a terminal, such a press is held there and is the person's to make.

What Antigravity leaves open:

- **A hook that runs out of Antigravity's own limit lets the call through.** One that is missing, fails or prints nothing
  does not: the command in `hooks.json` then answers with a deny.
- A first message sent right after Antigravity starts can run before the hooks load (2860). That turn has no brief and no
  guard.
- An agent file that sets `inheritCustomizations: false` makes an agent that runs without hooks, so the guard sees nothing it
  does. A call, a workflow or an `agy --agent` that starts one is held, by the name in the file, wherever Antigravity finds
  such files (`antigravity.alone`). An agent of this kind that the person starts runs unguarded, and so does one whose name a
  workflow puts together while it runs.
- A workflow's script is a Python program, and the guard reads it as it reads one that a shell line starts. It finds a call
  to a server's tool there and the control of another app. A message that the program sends with its own code, through an
  HTTP library or a `curl` it starts, goes out unseen, as from a Python program in every harness. What the workflow's agents
  do comes to the hook as calls of their own.
- No hook is told which page its browser shows. The guard goes by the page the agent last opened by its address: on a
  messaging site a press, a key or typed text is held. After a click that leads to another site it still goes by the page before.
- Its sandbox hides `~/.synthesis` from the agent's shell. A skill that runs the `synthesis` command needs a rule that the
  person adds, such as `command(synthesis)`.
- After a compaction in the middle of a turn, the model makes one call before the brief is back: no event comes between the two.
- The transcript's format is not documented. Where a record does not read as expected, a compaction is not seen and the
  turn-end check has no reply to read.
- The workers of a `/swarm` get none of the skills.
- Nothing wakes an idle conversation from outside it: a message is shown at its next prompt.
- synthesis does not copy its conversations to other Macs.

## The git the hook runs

While it judges a call, the guard asks git: the top of a checkout, what a push would move and which version tags a
gated repository holds, which dates a deploy publishes, the remote a `gh` command acts on, and at a session start what
the checkout holds uncommitted. Git starts the programs its configuration names (a file-system monitor, hooks, filters,
a transport, a credential helper, a promisor remote's fetch), and a repository's configuration, a file it includes, a
worktree's own and the global one are within an agent's reach. Since the guard git audit of 2026-12-02 (H1-F8), none of
them starts while the guard judges:

- **One way to start git** (`synthesis/gitrun.py`). Every git the judging path starts runs `git --no-replace-objects -c
  core.fsmonitor=false -c core.hooksPath=/dev/null -C <folder> <subcommand>`, with the hook's environment less git's own
  variables (but `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_NOSYSTEM`, which say which configuration files the agent's own git
  reads) and less `SSH_ASKPASS`, plus `GIT_NO_LAZY_FETCH=1`, an empty `GIT_ALLOW_PROTOCOL` (no transport at all),
  `GIT_TERMINAL_PROMPT=0`, `GIT_OPTIONAL_LOCKS=0`, every trace variable git reads (`GIT_TRACE`, `GIT_TRACE2` and their
  eleven siblings) set to `0` above any configuration's target, and `LC_ALL=C`, and stdin closed. It runs only reads
  that start no hook, filter or monitor: `rev-parse`, `config` and `remote` in their reading forms, `symbolic-ref` of
  one ref, `show-ref`, `for-each-ref`, `grep` with `--untracked` or a revision, `show <rev>:<path>`, `cat-file
  --batch-check`, `merge-base` of the commits it is given, `check-attr` of the working tree's or the index's attributes,
  and `ls-remote --get-url`, which prints a remote's URL after its rewriting and exits without a connection; any other
  raises, and the call is held. A line H9 judges is asked as it sends git: its own `-c` pairs and `--git-dir`,
  `--work-tree`, `--namespace` and `--bare` follow the switches, which follow them again, so they stay on top of
  anything those set, an include included, and its variables that name another repository, index or working tree join
  the environment under the variables above; any other option or variable raises. It keeps the checkout's and the user's
  configuration, since the PR gate reads aliases, push settings and `insteadOf` as the agent's own git will.
  `tests/test_guard_git_runs_nothing.py` holds every module on the judging path to it (a source lint) and every process
  the hook's events start (a census).
- **The tag check asks GitHub, never the checkout.** Whether a push makes, moves or deletes a version tag of a
  `pr_gated` repository is asked of `https://github.com/<owner>/<repo>.git` from the root folder, with no configuration
  file at all, no credential helper and no askpass. A private gated repository cannot be asked anonymously, and neither
  can one hosted elsewhere, so a version-tag push to it, or a push that carries a version tag along (`--tags`,
  `--follow-tags`, `push.followTags`), waits for the person's code, as a push to a remote that cannot be asked always
  has. A caller that must reach no network keeps that call offline too (`gitrun.OFFLINE`): the machine review classes
  pushes so, and holds a push it could settle only by asking.
- **The snapshot reads the checkout through a git directory of its own.** The snapshot of uncommitted work, at a
  session start and at a claim, a release and a commit, runs git in a temporary git directory of synthesis's own: its own
  config, holding only the checkout's settings for how its files are named, read and converted and which it ignores
  (`core.ignoreCase`, `core.precomposeUnicode`, `core.fileMode`, `core.symlinks`, `core.trustCtime`, `core.checkStat`,
  `core.autocrlf`, `core.eol`, `core.safecrlf`, `core.excludesFile`, `core.attributesFile` and the object format),
  values only, an empty hooks folder, the checkout's HEAD and copies of its index (with its times, which git's check of
  a file changed in the same second reads) and `info/exclude`, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_CONFIG_NOSYSTEM=1`,
  and `status --ignore-submodules=all`. So git reads no configuration, attributes file of the git folder's, hook or
  promisor of the checkout's or the user's, and a filter a `.gitattributes` names has no driver there: the file is
  kept as its bytes. The commit and its journal ref go to a bare repository of synthesis's own for
  that checkout, which borrows the checkout's objects. It lies under `~/.synthesis/v5/state/journal/`, which no
  agent's shell writes, and so does the temporary git directory: git reads settings there, and a shell that could
  write them could have git start a program with the hook's rights. Only a command inside a sandbox, which may not
  write there, uses `~/.synthesis/v5/board/journal/`, and it has no more rights than that shell. A store is begun
  anew every 14 days and one more than 28 days old goes, so a snapshot is kept 14 days at least. The
  checkout's own index, refs, objects and stash list are untouched; a checkout whose objects are missing gives no
  snapshot and asks no remote. Snapshot refs earlier releases kept in the checkout go once 14 days old, at a command's
  own snapshot.

## Failure behavior

- **PreToolUse fails closed** for the calls it guards: an unreadable
  `~/.synthesis/v5/config.json` or an exception inside a guard blocks the call
  with the reason. A file tool is judged without the config it cannot read, since
  the folders and settings it guards need none: an ordinary write goes, a write into
  the state folder is refused and the config's own repair waits for the person's
  code. An MCP tool is held then, as a shell is, unless its name says it only reads: its
  server writes past every sandbox, and a send, an account or an upload it makes is the
  config's to judge (H7); an MCP read passes. When the hook itself cannot answer
  (it times out, crashes, prints output the harness cannot read, or cannot start because the stable hook
  is missing), Claude Code 2.1.295 or later blocks the call too, since the
  plugin's handler sets `"onFailure": "block"` (5.21.0); Claude Code names the
  hook and says `failed` or `timed out`, and an older one ignores the setting.
  Codex reads the same setting from 0.173.0-alpha.3 (codex-rs PR 62831) and then
  blocks a guarded call when the guard fails to start, exits with an error, times
  out or prints output it cannot read; it also hashes the setting, so the guard's
  approval is asked once more after that upgrade (A54). Codex before it (0.167)
  and Muse (1.4.20) have no such setting and let a call through
  when a hook exits with an error (Codex's runner marks it failed without
  blocking, in its source at 0.167.2), but block on exit 2 with a reason, so the
  guard's own command, in `hooks/hooks.json`, Muse's `pre-tool-use.sh` and the
  user-level declaration, turns a stable hook that cannot start or crashes into
  exit 2 with one line of reason; a deny exits 0 with its own. Muse's `plugins
  hook test` then gave `should_block: true` for a missing hook and an exit code
  of 1 (2026-11-14). The guard keeps a deadline of its own, `GUARD_SECONDS` (4)
  from when `pre_tool_use` starts, before it loads the guards (5.21.1): a timer
  raises past every handler in the guard's work, `subprocess.run` kills the git
  or other child it waits on, and the call is held with the reason, printed once
  the timer is cancelled. So a slow repository read or a lock answers closed in
  every harness inside its 5-second limit. What still lets a call through in
  Codex and Muse is a hook that uses up their 5 seconds before the timer is set:
  Python slow to start by more than about a second, under heavy load or on a
  stalled disk (from Codex 0.173.0-alpha.3, Codex holds that call too). Muse reads
  only its own manifest, which refuses the field, so it is set in `hooks/hooks.json`
  and in the declaration setup writes from it in Codex's own `hooks.json`, where Codex
  before 0.173.0-alpha.3 reads it and hashes the hook without it. UserPromptSubmit and
  SessionStart keep the default: holding a person's prompt or a session's start
  on a hook failure costs more than it protects.
- **In DeepSeek Harness** the adapter, not the harness, runs the hook, and it holds a
  call whose hook cannot start, crashes, prints what is no JSON object or answers past
  5 seconds; its guard holds a call it did not judge ([DeepSeek Harness](#deepseek-harness)).
- **In OpenCode** the guard plugin runs the hook, and it holds a call whose hook cannot start, fails, prints what is no
  JSON object or answers past 5 seconds ([OpenCode](#opencode)).
- **In Antigravity** a hook that fails or runs out of time lets the call through. So the command in its `hooks.json` answers
  with a deny when the stable hook cannot start, fails or prints nothing, and the guard answers by its own 4-second
  deadline. A hook that uses up the 10 seconds Antigravity gives it still lets the call through
  ([Google Antigravity](#google-antigravity)).
- **Stop fails open**, because a turn-end check that fails closed loops
  forever. The reply check sends a reply back at most once in a row, and an
  autopilot run is asked to continue at most `autopilot.max_continuations`
  times in a row (3 by default) before the session is allowed to stop. A stopped
  project's reply goes back once in a chain, and a finish line that cannot be read
  holds nothing at a turn's end or a start.
- **SessionStart never blocks a session.** It installs only a first runtime, and a
  refused bootstrap says why on stderr; a runtime older than the plugin the harness
  loaded is named once and reported by the doctor, never replaced there; a ritual
  line that cannot be computed is left out.

## Hook trust

When a harness asks the person to review or approve hooks, that decision stays
with the person. Setup never approves hooks; `synthesis doctor` names every
hook still waiting, and for Codex it reproduces the trust hash Codex stores, as
the installed Codex computes it, to find hooks that are untrusted, modified or
disabled.

Codex runs synthesis's hooks from its own `hooks.json` alone (A47, 2026-12-02).
Codex 0.166 stores a fingerprint of a plugin's files with each approval of the
plugin's own hooks and runs none of them once the files change, which every
release does; with setup's user-level declaration beside them, Codex's Hooks panel
listed the plugin's four copies as needing review, and on a default install those
copies were the only ones. So the plugin's Codex manifest says `"hooks": {}`: a
`hooks` value there replaces Codex's reading of `hooks/hooks.json`, and an object
with no events gives no plugin hook at all (null, `[]` and `""` would fall back to
the file; codex-rs core-plugins `manifest.rs` and `loader.rs`, 0.150 to 0.173). The
collections' core says the same. Setup declares the four in `$CODEX_HOME/hooks.json`
for every Codex install, after it installs the runtime they run, each as the plugin
declares it (the session start as the stable hook alone), and the release script
does the same after it installs the runtime. Codex trusts a hook declared there by
its declaration alone, so one approval in its Settings > Hooks lasts until a release
changes a declaration or an upgrade changes how Codex hashes one. Setup also takes
out of `config.toml` what synthesis kept there for the plugin's old copies, and the
fingerprint Codex pinned for them, and nothing of the person's; that cleanup comes
after the declaration and never takes it back, so a `config.toml` it cannot read or
edit leaves only the cleanup undone, with a note. Setup declares nothing from a
plugin whose Codex manifest still loads its copies, which a marketplace pinned to an
earlier release keeps, and names the ref. Codex reinstalls its git marketplaces'
plugins at its start, so a Codex whose only guard was the plugin's copies, the default
before this change, runs no synthesis hook once the release is on stable, until the
plugin step runs once (`curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin --clients codex`, with `--collections` for a collections
install); this release's doctor fails and names that command.

Codex's trust hash is sha256 over a normalized identity of the hook: its event,
matcher and handler. From 0.173.0-alpha.3 (codex-rs PR 62831; 0.173.0-alpha.2 and
every earlier Codex hash the handler without it) the handler keeps its `onFailure`,
which the guard carries so that Codex, too, blocks a call when the guard cannot
answer. An upgrade across that release therefore changes the guard's hash, and Codex
skips the guard until the person approves it once more. `synthesis/codex.py`'s
`codex_hook_hash` takes the Codex version and computes the hash as that Codex does;
the doctor asks each Codex on the Mac its version (what `codex --version` prints,
else the `codex-package.json` the desktop app ships it in), names an approval given
before such an upgrade as needing one new approval, and fails where Codexes on both
sides of that release would need two approvals of one hook, which Codex cannot hold.
It judges first what needs no version (the manifest, the declaration, the state's
form); a Codex that names no version within 10 seconds, or a build from source,
which says 0.0.0, has each approval judged by both hashes: a problem both find
fails the line, which is unknown only where the two disagree.

## Adding another harness

An adapter for another harness provides:

1. a native plugin install through the harness's own commands or the settings files it documents, added to the onboarding [setup.py](../skills/synthesis-onboarding/scripts/setup.py),
   with an uninstall path;
2. hook registration that calls the stable hook path for all four events, in
   the harness's own format;
3. the payload fields above, or a translation from the harness's own, including a
   transcript in which the person's own prompts can be told apart from tool output,
   hook text and other sessions' messages, read in `synthesis/approvals.py`; without
   it the harness cannot carry approved sends or deploys;
4. its transcript folder and a session-id and harness variable in `synthesis/paths.py`;
5. a `synthesis doctor` check that reads the harness's installed plugin through its own read-only listing command, or the files the harness loads it from, and confirms the hooks are wired;
6. tests for each of these, and a stated list of what the harness cannot do.

A harness is supported once these are merged and a fresh session in it shows
the SessionStart brief. The
[conformance audit](../skills/synthesis-agent-conformance/references/audit.md)
describes the live checks.
