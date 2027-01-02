<img src="assets/synthesis-skills.svg" alt="" width="72" height="72">

# Synthesis Skills

Synthesis Skills is one plugin for six agentic AI harnesses: Claude Code, Codex, Muse, DeepSeek Harness, OpenCode and Google Antigravity. It carries 75 skills
for software engineering, writing, project management, correspondence and daily
operations, plus a small runtime: a `synthesis` command and four lifecycle hooks. The
skills follow the [Agent Skills](https://agentskills.io) standard. The runtime keeps
project state in git, keeps parallel sessions from overwriting each other, holds sends
and deploys until a person approves them, and refuses destructive commands. What it can do in each harness differs: see [Supported harnesses](#supported-harnesses).

Version 5 rebuilt the runtime from its requirements and rewrote every skill into one
format. [CHANGELOG.md](CHANGELOG.md) has the full history; this page describes what is
here now.

## Who it is for

- People who work with coding agents for weeks at a time, on software, writing,
  research or operations, and need a project to survive compaction, a restart, a
  switch between harnesses, or a move to another Mac.
- People who run several agent sessions at once and need them to see each other's
  work and stay out of each other's files.
- Anyone who wants outgoing messages and production deploys to wait for their
  approval, enforced by a hook rather than by the agent's memory.
- Teams and organizations that want the same methods and rules in every member's
  agents, from a shared configuration repository.

The methodology skills (writing, review, planning, reasoning) are plain instructions
and work in any client that reads Agent Skills. The skills that coordinate sessions or guard actions need the runtime and its hooks, which run in the six [supported harnesses](#supported-harnesses).

The whole set is the way to install synthesis. Someone who wants one discipline can
pick collections of the skills instead, and add others later; every collection comes with
the core and the guard: see [Pick your collections](#pick-your-collections).

## Supported harnesses

Synthesis works in six agentic AI harnesses. What it can do differs, because each gives a plugin different things to work with. The project brief is the local time, the project's instructions and its current state; a new chat gets it at your first prompt after you choose a project.

| | Claude Code | Codex | Muse | DeepSeek Harness | OpenCode | Google Antigravity |
|---|---|---|---|---|---|---|
| The skills | Yes | Yes | Yes | Yes | Yes | Yes |
| The project brief at the start of a chat | Yes | Yes | Yes (1) | Yes (2) | Yes | Yes (3) |
| The guard holds sends and deploys, and stops destructive commands | Yes | Yes | Yes (4) | Yes (5) | Yes (6) | Yes (3, 4) |
| You can approve a held action in the same chat | Yes | Yes | No (7) | Yes (5) | No (7) | No (7) |
| Each reply is checked at the end of a turn | Yes | Yes | Yes | Yes | Yes | Yes |
| Messages between chats | Yes, and an idle chat can be woken (8) | Yes, and an idle chat can be woken | Yes, shown at the next prompt (8) | It receives them, shown at the next prompt (2) | Yes, shown at the next prompt | Yes, shown at the next prompt (3) |
| Conversations are copied to your other Macs | Yes (9) | Yes (9) | Yes (9) | No | No | No |
| The harness has a sandbox of its own | Yes | Yes | Yes, but not shown to protect approvals | Yes | No | Yes |

1. Muse: whether the brief comes back after a long chat is compacted has not been tested. `synthesis brief` prints it at any time.
2. DeepSeek Harness: choose the chat's project from a Terminal window, since the app's sandbox keeps the chat's own shell from recording it. The brief and messages from other chats come after that.
3. Antigravity: a first message sent right after it starts can run before the hooks load, so that turn has no brief and no guard. This is an open bug in Antigravity (2860). An agent whose file sets `inheritCustomizations: false` runs with no hook, and so with no guard. Synthesis holds a helper of that kind when your agent starts one; if you start such an agent yourself, it runs unguarded. Its sandbox also hides `~/.synthesis` from the agent's shell, so skills that run the `synthesis` command need a rule that you add, such as `command(synthesis)`.
4. Muse and Antigravity: a call goes through if the hook runs out of the time the harness gives it.
5. DeepSeek Harness: the guard and approvals are claimed for its desktop app on macOS, on the release they were tested with (0.3.0-rc.4), with its default sandbox setting.
6. OpenCode: the guard judges what the agent does. What you type after `!` or in a terminal is not checked. OpenCode also loads a plugin that a repository brings without asking you, and that plugin runs with your full rights.
7. Muse, OpenCode and Antigravity: no approval code counts, because synthesis cannot be sure there that you gave the approval and not the agent or another program. The action stays held. Make it in Claude Code, Codex or DeepSeek Harness, or do it yourself.
8. Claude Code: an idle chat can be woken once you have turned on messages between your Macs. Muse: synthesis can run Muse's own command to wake a chat, which has not been tried on a live one.
9. The copies go to a private repository that you choose for each workspace, with secrets masked.

## What you get

### The skills

Every skill states its purpose in one paragraph, then its binding rules, then a contents
list that says what each linked file holds and when to read it, then its procedure. Each
`SKILL.md` stays under 8,000 bytes so that every harness reads all of it; longer
material lives in reference files. The [skill list](#skill-list) is below.

### Four hooks

All four run `~/.synthesis/v5/bin/synthesis-hook <event>`. That path and its text never
change between releases, so a harness deleting an old plugin folder never breaks a running
session. Claude Code runs an enabled plugin's hooks with no separate approval, and Muse has
kept its approval across every release so far. Codex ties its approval of a plugin's own hooks
to the plugin's files, so the plugin ships none to Codex: setup declares the four in Codex's own
`~/.codex/hooks.json`, which Codex trusts by their declaration alone, and you approve them once
in Codex's Settings > Hooks. Codex asks again only when a release changes one or an upgrade
changes how Codex hashes one (Codex 0.173.0 began to hash the guard's `onFailure`). `synthesis
doctor` reports an approval that has gone stale, and the release script names it as waiting on
you. In DeepSeek Harness an adapter inside the app runs the hooks, and setup installs it only when you ask. In OpenCode a plugin runs them. In Antigravity they are one entry in its own `~/.gemini/config/hooks.json`. None of these three asks you to approve the hooks.

| Event | What it does |
|---|---|
| SessionStart | States the local time; injects the active project's `PRIME-DIRECTIVE.md` and the current-state block of its `CONTEXT.md`, this session's autopilot run if it has one, one line of ritual state, and a count of unread board messages. Once a day it starts the check for a newer release in the background, never in the hook. Claude Code, Codex, DeepSeek Harness, OpenCode and Antigravity get it again after the conversation is compacted, so the brief comes back on its own. In a home no runtime has been in, the plugin's session start installs one from the plugin folder; a plugin newer than the installed runtime it names once, with the command that installs it, since a session start never replaces a runtime. |
| UserPromptSubmit | Reads your prompt for `approve <code>` (several codes may follow the word on its line) and grants each pending request it names, when the line is a plain approval: a question, a condition, a change or a quotation in its paragraph grants nothing. In Codex it counts only in a turn you began, not one a queued message, `codex exec` or an automation began. A code counts in Claude Code, Codex and DeepSeek Harness; in Muse, OpenCode and Antigravity none does. Delivers up to five unread board messages, and runs no turn for a board wake whose mail was read after it was queued. While GitHub has a release newer than the runtime, the first prompt you type each day has that chat offer you the update, except in DeepSeek Harness and Antigravity, whose sandboxes refuse an install's writes. |
| PreToolUse | Checks shell commands and message, calendar, mail and sharing tool calls before they run (see below). If its config can't be read or a guard fails, the call is blocked, never waved through. One gap is left: in Claude Code before 2.1.295, in Codex before 0.173.0, in Muse and in Antigravity, a call goes through when the hook runs out of the time the harness gives it. |
| Stop | Sends the agent's final reply back once if it uses deferring language, quotes someone with words that appear nowhere in the session, or (when `reply_file_links` is set) names a file without a clickable absolute-path link. For an autopilot run, it asks the session to continue to the plan's next open item. An update offer the reply did not make goes to the next prompt you type. It fails open, since a turn-end check that fails closed would loop forever. |

What PreToolUse holds is what is yours to decide. What it can't read never asks you: it runs, or, where it comes near
the approvals, the board, the chats' own records or synthesis's own code, it goes back to the agent with how to write it.
It holds:

- **Sends and drafts** (Slack, Gmail, Mail and similar tools, plus any you add with
  `send_tools`). The text must first pass your `forbidden_phrases` and the format rules,
  such as HTML email with whole paragraphs, and call anyone your `preferred_names` lists
  by the name they go by when the call identifies them. Then the agent shows you the exact text and
  recipient, and you type `approve <code>` in your own message. The approval covers that
  exact call once, and the call must start within 15 minutes of your typing. A request waits a day for
  your answer; one tied to the moment (a browser or computer-use step, a message with a time in its words,
  a same-day meeting, a rapid redeploy, a temporary address) waits 15 minutes from when you are told. When an attached
  file changes, or the commit or remote branch of a push or deploy does, the request and any unused approval of it
  end the next time the agent makes the call, and the new request says what changed. To approve several calls at once, type the
  word once and the codes after it on the same line: `approve <code> <code>`. Only the UserPromptSubmit hook can grant
  it, because it reads the prompt you typed, which the agent cannot write. Approving works in Claude Code, Codex and DeepSeek Harness. In Muse, OpenCode and Antigravity no code counts: the call stays held, and you make it in one of those three or do it yourself.
- **Deploys** (`wrangler deploy`, `vercel --prod`, `netlify deploy --prod`,
  `firebase deploy`, `npm publish`, `twine upload`, `gh release create`, a push to the
  branch that a repository listed in `push_deploys` deploys from, a push or merge to one listed in
  `deploy_remotes`, a Bitbucket pipeline that reaches production, any of these inside a shell script the command runs, and your own
  `deploy_patterns`) need approval of the exact command, from Bash or the Claude desktop
  app's terminal tab alike. A deploy that would put a page live before its stated date, or
  change the date of a published page, is refused even with approval. A second deploy of
  the same site within 45 minutes needs its own approval.
- **Destructive commands.** A recursive `rm` of `/`, your home folder, `~/workspaces`,
  any folder directly inside it, a root you list in `protected_roots`, or any git
  repository is refused, and so is a force push to `main` or `master`. Deleting or moving away one of
  your own folders whole, such as Documents, waits for your code, as does a program run straight from
  the internet (`curl … | sh`).
- **The guard's own settings.** An agent's write to `~/.synthesis/v5/config.json`, by a
  file tool or a shell command, waits for your code for that exact write, since those
  settings decide what every approval means; one to the commit check's hooks in
  `~/.synthesis/v5/git-hooks`, a folder only the installer writes, is refused. Reading them
  needs none.
- **What runs before or instead of the agent's commands.** An agent's write to a shell's
  startup files (`~/.zshenv`, `~/.zshrc`, `~/.bash_profile` and the rest), Claude Code's
  shell snapshots, or `claude`, `codex`, `muse`, `dsh`, `opencode`, `agy` and `gh` wherever each resolves (and the
  folders their installers keep them in) waits for your code the same way, as does an
  installer told to change one of those programs. Reading and sourcing them, and installing other tools, need none. Running them needs none either, except for a command that changes a harness's settings, plugins or sign-in, or starts a session outside the guard, and for `dsh`, where only its version and help run freely.
- **Account routing.** Calendar, mail and sharing calls are checked against the account
  you configure for the workspace a session runs in, since an invitation sent from the
  wrong account cannot be unsent. Nothing is routed until you set `account_routing`.
- **Browser profiles.** With Claude in Chrome, one extension serves every session and acts in
  whichever browser was selected last. Map each workspace to its browser in `browser_routing`,
  and a session's browser calls, or a sub-agent's, wait until it has selected that browser itself
  and the selection succeeded, again after any other session or agent selects. Nothing is
  checked until you set it.
  A profile paired with another Claude account is driven by a seat in a Claude Code folder of its
  own, signed in to that account: name the folder in the workspace's `claude_home`, and only that
  folder's sessions drive it, other sessions told to hand the task over.

The configuration lives in `~/.synthesis/v5/config.json`. A missing file means the
defaults above. The keys are documented in the
[guardrails configuration](skills/synthesis-agent-guardrails/references/config.md) and
the [message guard configuration](skills/synthesis-message-guard/references/config.md).

An optional global git hook adds a commit check in every repository. It blocks
credentials, private keys and credential files everywhere; unapproved disclosures in
repositories outsiders read, under a commit policy you configure; and commits that touch
another live session's claim. A legitimate line that a disclosure pattern flags passes
once you approve that exact line with the code the check prints; agents never reword it
to get past the check. It then runs the repository's own hooks. Setup asks before turning it on
(`--git-hooks`); see [synthesis-git-hooks](skills/synthesis-git-hooks/SKILL.md).

### The `synthesis` command

| Command | What it does |
|---|---|
| `synthesis use <project>` | Set this session's active project. |
| `synthesis brief [project]` | Print the project's directive and current state, and any problems with its records. |
| `synthesis resume <project>` | Pick up a project: directive, state, next actions, plan and warnings (a newer copy elsewhere, upstream changes, other sessions working there), then the project's latest prompts and replies from Claude Code, Codex and Muse. If the project differs from the session's own, it asks first; `--switch` switches after you agree. |
| `synthesis sessions export\|sync\|list\|show\|recent\|search\|prompts` | Keep the session transcripts of Claude Code, Codex and Muse in one form under `~/.synthesis/v5/sessions/<workspace>/`, secrets masked; copy each workspace's conversation and tool calls to its own sessions repo (`sync`, run by handoff and day-end); read them: a session in full, a cited record (`show <session> --seq <n>`), a project's latest conversation, or a search. `prompts --workspace <W> --records <folder>` lists what the person typed on a day that no record cites. `export --lost <session>` clears, on the person's approval, a transcript that was never copied and is gone. |
| `synthesis who` | List live sessions and their claims (`--all` includes stale ones). A session that holds a live `synthesis wait` is listed for the wait's whole bound, marked `waiting until HH:MM`. |
| `synthesis claim <paths>` | Claim absolute paths or patterns before writing; a claim covers everything beneath what it names, unless that is an existing file. A refused claim names the holder. `--take` takes over a claim that has been quiet for 8 hours and tells its holder. |
| `synthesis release [paths]` | Release some or all of this session's claims, committing the completed work under them (every hook running); `--hand-to <session\|project:id>` hands work in progress over uncommitted instead. |
| `synthesis msg <address> "<text>"` | Message a session by id, short name or `project:<id>`. An ambiguous address is refused, never guessed. `--durable` reaches every session that works on the project. `<address>@<Mac>` reaches a session on another of your Macs, once `setup.py macs` has turned that on ([chats on your other Macs](skills/synthesis-machine-sync/references/chats-across-macs.md)). |
| `synthesis carry` | Look once at what carries messages between your Macs. Its schedule does this every minute. |
| `synthesis inbox` | Show and mark unread messages. `--peek` lists them and marks none. |
| `synthesis wake <address>` | Nudge an idle session that has an unread message, through its own harness, where a command can. It sends no words of yours, only one fixed line that points at the inbox. `synthesis msg … --wake` does the same with a new message. |
| `synthesis wait message\|file\|run\|note\|clear\|list` | Wait, inside a bound, for a peer's message, a file or a command that must succeed, holding a record on the board while it waits; `note` records a wait the harness itself holds, `clear` withdraws this session's notes, `list` shows every session's. Exit 0 on the event, 3 at the bound, 2 for a bound or a command it cannot use. |
| `synthesis journal [path]` | List the snapshots kept of uncommitted changes; `--show <sha> <path>` prints a file from one. |
| `synthesis index set <project> <field> <value>` | Set one field of one project in the shared project index, committed alone; this session's next records publish carries the commit. |
| `synthesis sends open\|close\|status\|log` | Open, close or show a send window (a number of planned sends on named channels, for at most 12 hours, on the principal's approval), or list a day's sends. |
| `synthesis worktree create\|retire\|land` | Create a worktree under a claim, remove a merged clean one, or land the main checkout on the remote's default branch where no one's uncommitted work lies, naming what waits and telling its owner. |
| `synthesis handoff -m "<message>"` | Commit only the changes inside this session's claims, running every hook, and publish only this session's own commits, from a clean worktree of the upstream when the checkout holds other sessions' work or the upstream moved on. Ends `READY`, or `NOT READY` with what blocks it. |
| `synthesis approvals` | List sends and deploys waiting for your approval. |
| `synthesis approvals waiting` | List what you have been asked in every Claude Code and Codex chat and have not answered: the chat, the kind of action and the time left, never a code. Once an ask has waited two minutes, the chat you are typing in says so in one line. |
| `synthesis approvals stats` | Count what became of the requests of the last 30 days (`--days` for another span), how many asks ran out of time, how long answers and approved actions took, and how many approvals were never used. |
| `synthesis audio status\|on\|off\|busy` | Whether a spoken alert may play now, and why: quiet in weekday working hours, heard in the evening and weekend windows only while a fresh free/busy read shows no meeting under way, quiet when the calendar cannot be read (the windows are `audio` in the chief-of-staff preferences). `on --until <time>` plays early for at most a day, `off` sets the mute flag, `busy --read <file>` keeps the busy times of a free/busy answer or a calendar read, never a title. Banners and on-screen reports are unaffected. |
| `synthesis doctor` | Check the runtime, each harness's installed plugin, hook wiring and trust, and Codex's settings. `--latest` also asks whether a newer release exists. |
| `synthesis install`, `synthesis uninstall` | Install the runtime from a plugin folder, or remove what install wrote while keeping config and the board. |
| `synthesis version` | Print the runtime version. |
| `synthesis update` | Ask GitHub for the latest release and print the installed version, the latest release and the one line that installs it. In a terminal it then offers to run that line; it installs nothing by itself. `"update_check": false` in the config turns off the daily check and its offer, not this command. |

## Install

The installer targets macOS. It needs `git`, `python3` 3.9 or newer (the `/usr/bin/python3`
that ships with macOS is enough) and at least one of Claude Code, Codex, Muse, OpenCode (2.7.0 or newer) and Antigravity (app 2.41.1 or newer). DeepSeek Harness has [a step of its own](#one-harness-at-a-time). On a Mac without
Apple's Command Line Tools, which provide `git` and `python3`, the installer opens Apple's
installer for them and carries on when it finishes. The Claude desktop app counts as a
harness: setup finds the Claude Code it keeps, so a separate command-line install is not
needed. With none of those five on the Mac, setup stops before changing anything and says what to install.

Run onboarding from your usual macOS account. Its plugin, runtime and settings belong to
that account. A dedicated account, firewall configuration and runner services apply only
to maintainers who choose to [run repository CI on their own Mac](AGENTS.md#ci-on-a-self-hosted-mac).

### A whole Mac

```bash
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh
```

`onboard.sh` clones the `stable` branch into `~/.synthesis/v5/source` on first install.
On an update, it fetches the selected release and checks out that commit with a detached
HEAD. Rerun onboarding to update. If you use that checkout for development, set
`SYNTHESIS_SOURCE` to a separate empty folder and use that folder for subsequent updates.
The onboarding skill's [setup.py](skills/synthesis-onboarding/scripts/setup.py) installs the plugin in every harness it finds except DeepSeek Harness, using the harness's own commands where it has them (OpenCode gets two linked plugins, and Antigravity an entry in its list of plugins and one in its hooks file); sets the Codex settings it
needs; installs the runtime and links `~/.local/bin/synthesis` if that name is free;
asks whether to turn on the commit check; on a fresh install asks two questions for a
first config; and asks once whether to add a short compaction brief (what a summary keeps
when a session compacts) to each synthesis workspace's instructions. Every step is safe to
rerun.

Variants:

```bash
# Bring an existing workspace's repositories onto a new Mac
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- workspace

# Join an organization that publishes a synthesis configuration repository
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- --org-repo URL
```

To follow the development branch or pin a release, set `SYNTHESIS_REF` for `sh`, as in
`curl -fsSL .../onboard.sh | SYNTHESIS_REF=v5.0.0 sh`. The
[onboarding skill](skills/synthesis-onboarding/SKILL.md) and its
[harness reference](skills/synthesis-onboarding/references/harness-install.md) cover
every option, including `--dry-run`, `--no-input` and the day-end launcher.

### One harness at a time

Setup's `plugin` step installs into only the harnesses you name, with no questions and
no workspace step:

```bash
git clone --branch stable https://github.com/synthesisengineering/synthesis-skills.git ~/.synthesis/v5/source
python3 ~/.synthesis/v5/source/skills/synthesis-onboarding/scripts/setup.py plugin --clients codex
```

`--clients` takes `claude`, `codex`, `muse`, `opencode`, `antigravity` or a comma-separated list. The step installs the plugin in each, installs the runtime, links the `synthesis`
command, and for Codex declares the four hooks in `~/.codex/hooks.json`, the only copy of
them Codex runs, sets `[features] hooks = true`, raises
`project_doc_max_bytes` to at least 98,304 and lets the sandbox write the synthesis board
and outbox (`~/.synthesis/v5/board` and `~/.synthesis/v5/outbox`) and the other places where
a session keeps its own records (through a permissions profile) in `~/.codex/config.toml`,
after a backup.

DeepSeek Harness has its own step. Ask a chat in Claude Code or Codex to run it, since it waits for an approval that you type in that chat, and nothing changes before then:

```bash
python3 ~/.synthesis/v5/source/skills/synthesis-onboarding/scripts/setup.py dsh
```

These are the native commands it runs, if you would rather type them yourself:

```bash
# Claude Code
claude plugin marketplace add synthesisengineering/synthesis-skills@stable
claude plugin install synthesis-skills@synthesis-engineering

# Codex: no hook runs until setup declares the four in ~/.codex/hooks.json
codex plugin marketplace add synthesisengineering/synthesis-skills --ref stable
codex plugin add synthesis-skills@synthesis-engineering
```

Muse, DeepSeek Harness, OpenCode and Antigravity install from files that setup writes, so they have no standalone command.
The native commands give you the skills, and in Claude Code the hooks too, but not the Codex settings or the
`~/.local/bin/synthesis` link. In Claude Code the SessionStart hook installs the runtime
from the plugin folder the first time it runs; the command is then at
`~/.synthesis/v5/bin/synthesis`.

### After installing

1. Restart each harness. A restart reloads hooks and skills; you can resume the
   conversation you were in.
2. Approve the hooks where the harness asks: in Codex's Settings > Hooks (`/hooks` in its
   terminal), trust the four synthesis hooks setup declared in `~/.codex/hooks.json`; in Muse
   run `muse plugins approve synthesis-skills`. Setup never approves them for you. The other four ask for no approval of the hooks.
3. Run `synthesis doctor`. It prints one line per check and names any hook still
   waiting for approval.

Without any config, sends, drafts and deploys wait for your approval, the deploy date
rules and destructive-command rules apply, and account routing and browser profiles are off.

### Update and uninstall

To update, run the installer again with the `plugin` step:

```bash
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin
```

**Upgrading from 5.40.0 or earlier, with Codex:** run the plugin step for Codex once.
Codex now runs the guard only from its own `~/.codex/hooks.json`, which setup writes, and
loads none of the plugin's hooks; Codex reinstalls the plugin at its start, so a Codex
install made before this change, whose guard was the plugin's copies, runs no synthesis
guard until this step declares the four:

```bash
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin --clients codex
```

A collections install adds `--collections` with the collections it holds, `core` among them
(for example `--collections core,writing`). Then approve the four once in Codex's Settings >
Hooks. Until the step runs, `synthesis doctor` fails its `codex hook trust` line: this
release's names this command, and 5.40.0's, installed until the step replaces it, asks for
approvals of the plugin's copies, which Codex no longer lists; the step answers both. If the
step stops to ask for your code to move the runtime, it has declared the four in Codex already,
from the plugin Codex holds, and they run the runtime installed now; it changes nothing else
until you type the code and run it again. Where
an earlier setup had declared the four in `~/.codex/hooks.json`, by the option it then
offered, Codex keeps running them, approval and all.

An install that follows `main` or a pinned release keeps it. Sessions already open pick up an upgrade on their own: the hooks run
the new release at once, and at its next prompt each session gets one note naming the release it
moved to and what changed, with the step to refresh any skill text it loaded earlier. To uninstall, run
`python3 ~/.synthesis/v5/source/skills/synthesis-onboarding/scripts/setup.py uninstall --dry-run`
to see what would go, then again without `--dry-run`. It removes the plugin from each
harness, restores your previous `core.hooksPath`, removes the unedited files the install
wrote, and keeps your config and the board. While DeepSeek Harness holds synthesis's adapter, uninstall stops; remove the adapter first with `setup.py dsh --remove`.

`install.sh` remains only so older links keep working; it runs `onboard.sh`.

### Pick your collections

Someone who wants one discipline can install collections of the skills in place of the whole set,
and add others later. A collection is a plugin that holds one discipline's skills. Every collection
installs with the core, and the core carries the guard: the four hooks that hold sends, drafts and
deploys for your approval and refuse destructive commands, and the runtime they run, with the
`synthesis` command, the board and the rituals' records. Picking collections leaves out skills,
never the guard.

Setup installs them in every harness it finds except DeepSeek Harness, which takes the whole set:

```bash
# A whole Mac with the writing skills alone: the writing collection, the core and the guard
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin --collections writing

# Later: add engineering and keep writing
python3 ~/.synthesis/v5/source/skills/synthesis-onboarding/scripts/setup.py plugin --collections engineering
```

`--collections` takes the names in the table, comma-separated; a name that is none of them is
refused, with every name listed, before anything changes. Setup builds the five collections from
its own checkout into `~/.synthesis/v5/install/collections`, a folder no agent's file tool may
write, checks them, installs the runtime, then the core and the collections you named, the core
first, so a harness whose core does not install gets no collection, and one whose core you turned
off gets none beside it until you turn it back on. It records your choice, so the update command,
`onboard.sh` with `plugin`, keeps and updates the collections you chose; with none chosen it
installs the whole set, as before.
`--dry-run` lists everything it would build, run and write. Approve the core's hooks where the
harness asks: in Codex's Settings > Hooks, the four setup declared in `~/.codex/hooks.json`, and in
Muse with `muse plugins approve synthesis-skills-core`.

One harness runs one guard. A harness that holds the whole set has every collection already, so
`--collections` adds nothing there; setup never installs the whole set beside the core, and
`synthesis doctor` fails a harness that holds both, or a collection without the core. Each skill
names its collection in its frontmatter (`metadata.category`); each release builds the same five
folders from its own files and publishes them as the `collections` branch of this repository.

| Collection | Plugin | Its skills, each named without `synthesis-` |
|---|---|---|
| Core, which every other collection builds on, with the guard | `synthesis-skills-core` | action-sheet, agent-guardrails, anti-shortcuts, checkpoint, context-lifecycle, decision-packet, grounding-discipline, implementation-integrity, kb-edit, model-tiers, okf, onboarding, project-management, skill-router, skills-manager, thinking-framework, tree-of-thought |
| Project management | `synthesis-skills-project-management` | adversarial-review, agent-conformance, autopilot, kb-distribution, knowledge-capture, project-resume, waiting |
| Engineering | `synthesis-skills-engineering` | bitbucket, code-audit, code-integration, code-planning, codebase-review, git-hooks, llm-setup, local-model-runtime, pr-review, preflight, preplan, review-triage, technical-advisor |
| Writing | `synthesis-skills-writing` | article-refresh, article-writing, clean-text, content-distribution, content-framing, content-quality, creative-writer, disclosure-policy, executive-communication, fact-checking, link-research, model-writing-patterns, promotion-gate, reader-briefing, response-merger, text-provenance, voice-profiler, writing-craft, writing-pitfalls |
| Chief of staff | `synthesis-skills-chief-of-staff` | absence-coordination, agent-correspondence, catchup-ledger, chief-of-staff, concise-messaging, daily-rituals, fleet-secrets, inbox-cleanup, local-messaging, mac-sync, machine-sync, meeting-prep, meeting-transcripts, message-exports, message-guard, quick-answers, repo-guard, slack-sync, voice-learning |

To install the engineering collection, use the example for your harness. Claude Code installs
the core as a dependency. Codex setup installs both plugins and declares the four guard hooks.
Muse needs a separate install and approval for the core.

```bash
# Claude Code
claude plugin marketplace add synthesisengineering/synthesis-skills@collections
claude plugin install synthesis-skills-engineering@synthesis-collections
```

```bash
# Codex
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin --clients codex --collections core,engineering
```

```bash
# Muse
muse plugins marketplace add synthesis-collections https://github.com/synthesisengineering/synthesis-skills.git#collections
muse plugins install synthesis-skills-core@synthesis-collections
muse plugins install synthesis-skills-engineering@synthesis-collections
muse plugins approve synthesis-skills-core
```

Then restart the harness. On the first session start, Claude Code and Muse install the runtime
from the core if needed. The Codex command installs the runtime and sets up its collections
marketplace. If Codex asks you to trust the hooks, review them in Settings > Hooks.
To update after a release, use the example for the same harness.

```bash
# Claude Code: the core too, since updating a collection leaves its dependency as it was
claude plugin marketplace update synthesis-collections
claude plugin update synthesis-skills-core@synthesis-collections
claude plugin update synthesis-skills-engineering@synthesis-collections
```

```bash
# Codex
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin --clients codex --collections core,engineering
```

```bash
# Muse: a plugin installed from a marketplace is removed and installed again
muse plugins marketplace update synthesis-collections
muse plugins remove synthesis-skills-core
muse plugins install synthesis-skills-core@synthesis-collections
muse plugins remove synthesis-skills-engineering
muse plugins install synthesis-skills-engineering@synthesis-collections
```

Setup and the release script update the runtime. To switch a Mac from collections to the
whole set, first preview the [uninstall](#update-and-uninstall) and check which harnesses
it will change. Run the uninstall to remove the collections, their core and the saved choice.
Then follow [A whole Mac](#a-whole-mac) to install the whole set. Your Synthesis configuration
and coordination board survive the switch.

## Skill list

Each line comes from the skill's own description. Every skill name starts with
`synthesis-` to avoid collisions with other plugins.

In Claude Code a skill loads when a request matches its description. In Codex, the
eleven foundational skills (agent-conformance, anti-shortcuts, autopilot, checkpoint,
code-planning, context-lifecycle, grounding-discipline, implementation-integrity,
project-management, skill-router and thinking-framework) load the same way; the rest
are reached through `synthesis-skill-router` or by name as `$synthesis-<name>`, which
keeps Codex's skill catalog within its budget. In OpenCode and Antigravity the model sees every skill's description and loads the one a request needs.

### Projects and sessions

| Skill | What it does |
|---|---|
| [synthesis-project-management](skills/synthesis-project-management/SKILL.md) | Run projects as markdown records in git and keep parallel sessions from colliding: setup, index, lessons, claims, one context owner, messages, worktrees, handoff. |
| [synthesis-project-resume](skills/synthesis-project-resume/SKILL.md) | Start or resume a project in any harness on any Mac with verified context, respecting live claims and surfacing other Macs' changes. |
| [synthesis-context-lifecycle](skills/synthesis-context-lifecycle/SKILL.md) | Keep a project's working memory small, current and durable: CONTEXT, REFERENCE and session logs, archiving, deletion units and the records doctor. |
| [synthesis-checkpoint](skills/synthesis-checkpoint/SKILL.md) | Re-sync a session with ground truth: verified clock, project records, git, dated session entries and board claims. |
| [synthesis-waiting](skills/synthesis-waiting/SKILL.md) | Arm a bounded watcher before a turn ends on an expected event: a peer's message, a CI run, a file, a clock time. |
| [synthesis-autopilot](skills/synthesis-autopilot/SKILL.md) | Run an explicitly delegated whole task to the end from a plan file in the project, unattended when needed. |

### Engineering and review

| Skill | What it does |
|---|---|
| [synthesis-code-planning](skills/synthesis-code-planning/SKILL.md) | Plan and implement code: apply constraints, compare the viable approaches that remain, resolve delegated technical choices, implement with evidence. |
| [synthesis-preplan](skills/synthesis-preplan/SKILL.md) | Lock the architecture decisions for a ticket and hand a reviewable decision set to planning. |
| [synthesis-implementation-integrity](skills/synthesis-implementation-integrity/SKILL.md) | Verify an implementation is complete before calling it done: data chains, placeholders, test honesty, environment parity. |
| [synthesis-preflight](skills/synthesis-preflight/SKILL.md) | Pre-merge gate that grades branch, clean tree, tests and types, code audit, temporary workarounds and commit history into a go/no-go verdict. |
| [synthesis-code-audit](skills/synthesis-code-audit/SKILL.md) | Score a code diff on ten dimensions with PASS, WARNING, FAIL or UNKNOWN and an overall verdict. |
| [synthesis-pr-review](skills/synthesis-pr-review/SKILL.md) | Delta review of a pull request: regression risk, root cause, scope, and handoff to integration. |
| [synthesis-review-triage](skills/synthesis-review-triage/SKILL.md) | Prioritize a PR review queue by review gap, CI, age, size and labels, and gate re-reviews. |
| [synthesis-codebase-review](skills/synthesis-codebase-review/SKILL.md) | Codebase audit methodology with tiers from Essential to Mission-Critical. |
| [synthesis-code-integration](skills/synthesis-code-integration/SKILL.md) | The adopt-and-adapt pattern for integrating contributions: lead synthesist, quality gates, cherry-pick safety. |
| [synthesis-adversarial-review](skills/synthesis-adversarial-review/SKILL.md) | Bounded adversarial review by differently shaped agents, with a findings table and sufficiency rulings. |
| [synthesis-bitbucket](skills/synthesis-bitbucket/SKILL.md) | Work with Bitbucket Cloud through the open-source `bkt` CLI, with explicit repository binding and write-safety rules. |

### Writing and publishing

| Skill | What it does |
|---|---|
| [synthesis-reader-briefing](skills/synthesis-reader-briefing/SKILL.md) | Brief the reader before drafting a public article from internal material; catches insider context collapse. |
| [synthesis-article-writing](skills/synthesis-article-writing/SKILL.md) | Write and review articles: research, drafting, critical review, and review of the title, description and slug as a package. |
| [synthesis-article-refresh](skills/synthesis-article-refresh/SKILL.md) | Refresh an older published article while keeping the author's voice and its temporal integrity. |
| [synthesis-content-framing](skills/synthesis-content-framing/SKILL.md) | Frame Synthesis Engineering and Synthesis Coding articles: topic, sophistication, engagement and confidentiality gates. |
| [synthesis-content-quality](skills/synthesis-content-quality/SKILL.md) | Evaluate what five writing qualities mean for the reader, quote the words behind each judgment and keep factual checks separate. |
| [synthesis-model-writing-patterns](skills/synthesis-model-writing-patterns/SKILL.md) | Study dated patterns in model writing on request, with comparison groups, counterexamples and limits. |
| [synthesis-writing-pitfalls](skills/synthesis-writing-pitfalls/SKILL.md) | Find where a writing habit, such as a long preamble or an unexplained reference, gets in the reader’s way. |
| [synthesis-writing-craft](skills/synthesis-writing-craft/SKILL.md) | Positive principles from the writing-craft tradition for agents drafting or editing on a writer's behalf. |
| [synthesis-fact-checking](skills/synthesis-fact-checking/SKILL.md) | Fact-check claims, quotes, studies, URLs and laundered citations before publication. |
| [synthesis-link-research](skills/synthesis-link-research/SKILL.md) | Find authoritative links for people and organizations, and recover dead URLs in archives. |
| [synthesis-content-distribution](skills/synthesis-content-distribution/SKILL.md) | Share content on social platforms: a brief, posts per platform, social-register checks, follow-up. |
| [synthesis-voice-profiler](skills/synthesis-voice-profiler/SKILL.md) | Build a voice profile from writing samples, as a section for `CLAUDE.md` or `AGENTS.md`. |
| [synthesis-clean-text](skills/synthesis-clean-text/SKILL.md) | Enforce clean-text and no-hidden-marker requirements and state what can and cannot be verified about statistical text marks. |
| [synthesis-text-provenance](skills/synthesis-text-provenance/SKILL.md) | Plan, record and audit text provenance for hosted and open-weight models; not for defeating provider marks or evading detectors. |

### Correspondence

| Skill | What it does |
|---|---|
| [synthesis-agent-correspondence](skills/synthesis-agent-correspondence/SKILL.md) | Compose and send honest agent correspondence: whose words and whose hands, personas, disclosure signatures, send gates. |
| [synthesis-concise-messaging](skills/synthesis-concise-messaging/SKILL.md) | Condense a message to five sentences or fewer. |
| [synthesis-executive-communication](skills/synthesis-executive-communication/SKILL.md) | Translate technical work for non-technical executives and boards. |
| [synthesis-slack-sync](skills/synthesis-slack-sync/SKILL.md) | Sync Slack channels, DMs and threads to local transcripts and update the daily plan. |
| [synthesis-inbox-cleanup](skills/synthesis-inbox-cleanup/SKILL.md) | Manifest-driven cleanup for iCloud and IMAP, Microsoft 365 and outlook.com, and Gmail, with prompt-injection defenses. |
| [synthesis-local-messaging](skills/synthesis-local-messaging/SKILL.md) | Read an authorized window of local iMessage or WhatsApp data into pointer-only notes, and send one approved iMessage. |
| [synthesis-message-exports](skills/synthesis-message-exports/SKILL.md) | Import a message export the principal authorized (Facebook Messenger's downloads) into private transcripts, one per conversation, text fenced as untrusted data. |

### Daily operations

| Skill | What it does |
|---|---|
| [synthesis-daily-rituals](skills/synthesis-daily-rituals/SKILL.md) | Day-start, day-end, mid-day sync and the weekly review across every declared channel, mailbox and repository. |
| [synthesis-catchup-ledger](skills/synthesis-catchup-ledger/SKILL.md) | Reconcile missed and pending commitments after a break into a dated catch-up ledger. |
| [synthesis-chief-of-staff](skills/synthesis-chief-of-staff/SKILL.md) | Chief of staff and executive assistant duties: meeting triage, scheduling, look-ahead reviews, holds, travel, follow-ups. |
| [synthesis-meeting-prep](skills/synthesis-meeting-prep/SKILL.md) | Prepare for a meeting with a scannable pack and a capture half, then debrief the transcript. |
| [synthesis-meeting-transcripts](skills/synthesis-meeting-transcripts/SKILL.md) | Fetch meeting notes and full transcripts into markdown, and verify a record is primary before it supports attribution. |
| [synthesis-absence-coordination](skills/synthesis-absence-coordination/SKILL.md) | Coordinate an absence: notification order, coverage, out-of-office, return sweep. |
| [synthesis-decision-packet](skills/synthesis-decision-packet/SKILL.md) | Collect five or more parallel decisions in one sitting through a self-contained HTML packet. |
| [synthesis-action-sheet](skills/synthesis-action-sheet/SKILL.md) | One page of what is left for you after agents act: sends awaiting your code, messages to send with Copy and open-in-app links, marks, and a paste-back. |
| [synthesis-quick-answers](skills/synthesis-quick-answers/SKILL.md) | A read-mostly companion session for quick lookups, each answer naming its source and confidence tier. |

### Reasoning and agent discipline

| Skill | What it does |
|---|---|
| [synthesis-thinking-framework](skills/synthesis-thinking-framework/SKILL.md) | Five-mode thinking (first principles, systems, complexity, analogical, design) with a pre-response protocol. |
| [synthesis-anti-shortcuts](skills/synthesis-anti-shortcuts/SKILL.md) | Catch language that hides deferral, dismissal or false consultation; sub-agent dispatch and acceptance hygiene. |
| [synthesis-grounding-discipline](skills/synthesis-grounding-discipline/SKILL.md) | Keep output tied to evidence: record only what a source surfaced, prove absence, validate paths before writes or deletes. |
| [synthesis-tree-of-thought](skills/synthesis-tree-of-thought/SKILL.md) | Multi-expert collaborative reasoning. |

### Guards

| Skill | What it does |
|---|---|
| [synthesis-agent-guardrails](skills/synthesis-agent-guardrails/SKILL.md) | Configure the guards beyond sends: account routing, browser profiles, deploys and their date rules, destructive commands, the reply check, the provenance scan. |
| [synthesis-message-guard](skills/synthesis-message-guard/SKILL.md) | The send guard: no send or draft goes out until you approve that exact call and its text passes the scan and format rules. |
| [synthesis-voice-learning](skills/synthesis-voice-learning/SKILL.md) | Learn from your answers to agent drafts: each version you were shown and what you did with it, kept in the deletion unit of its conversation, as the evaluation set for a critic that suggests your edits. |
| [synthesis-git-hooks](skills/synthesis-git-hooks/SKILL.md) | The commit check: credentials everywhere, unapproved disclosures where outsiders read. |
| [synthesis-disclosure-policy](skills/synthesis-disclosure-policy/SKILL.md) | Decide whether a real organization or person may be named outward-facing, with a precedent ledger and five tests. |
| [synthesis-promotion-gate](skills/synthesis-promotion-gate/SKILL.md) | Scan a built site for configured internal markers before an approved deploy, and refuse on any hit. |
| [synthesis-repo-guard](skills/synthesis-repo-guard/SKILL.md) | Find work stranded on this Mac (uncommitted, unpushed, unpulled, detached) in a read-only scan. |

### Knowledge bases

| Skill | What it does |
|---|---|
| [synthesis-knowledge-capture](skills/synthesis-knowledge-capture/SKILL.md) | Capture durable session facts in an OKF knowledge base with deduplication, confidentiality routing and provenance. |
| [synthesis-kb-edit](skills/synthesis-kb-edit/SKILL.md) | Edit, validate and ship knowledge-base changes through the repository's `.agents/knowledge-base.yaml` workflow. |
| [synthesis-okf](skills/synthesis-okf/SKILL.md) | Validate, convert and author content for Google's Open Knowledge Format (OKF v0.1). |
| [synthesis-kb-distribution](skills/synthesis-kb-distribution/SKILL.md) | Publish an OKF knowledge base to Claude and ChatGPT as an organization plugin, and serve it to people outside those workspaces through a read-only connector. |

### Install, release and machines

| Skill | What it does |
|---|---|
| [synthesis-onboarding](skills/synthesis-onboarding/SKILL.md) | Install synthesis on a Mac, bring a workspace onto a new Mac, enroll in an organization, update or uninstall. |
| [synthesis-agent-conformance](skills/synthesis-agent-conformance/SKILL.md) | Audit synthesis in Claude Code, Codex, Muse, DeepSeek Harness, OpenCode and Google Antigravity: installed parity, hooks, instruction adapters, handoff. |
| [synthesis-skills-manager](skills/synthesis-skills-manager/SKILL.md) | Release this plugin and keep installs true to source. |
| [synthesis-skill-router](skills/synthesis-skill-router/SKILL.md) | Route a request to the right synthesis skill while keeping specialist metadata out of Codex's prompt. |
| [synthesis-machine-sync](skills/synthesis-machine-sync/SKILL.md) | Move work and messages between Macs, and set up or retire a Mac. |
| [synthesis-mac-sync](skills/synthesis-mac-sync/SKILL.md) | Keep several Macs in step: config through iCloud, repositories through git. |
| [synthesis-fleet-secrets](skills/synthesis-fleet-secrets/SKILL.md) | Provision machine secrets from a vault onto a Mac by hand, with nothing in git. |

### Models and assistant setup

| Skill | What it does |
|---|---|
| [synthesis-model-tiers](skills/synthesis-model-tiers/SKILL.md) | Three role labels (judgment, routine, bulk) resolved to current model IDs per provider, so nothing hardcodes a model name. |
| [synthesis-local-model-runtime](skills/synthesis-local-model-runtime/SKILL.md) | Profile a computer, recommend open-weight models that fit it, install them and verify inference. |
| [synthesis-llm-setup](skills/synthesis-llm-setup/SKILL.md) | Set up Claude Projects, ChatGPT GPTs and Gemini Gems with custom instructions and knowledge. |
| [synthesis-technical-advisor](skills/synthesis-technical-advisor/SKILL.md) | Configure an LLM as a senior technical advisor. |
| [synthesis-creative-writer](skills/synthesis-creative-writer/SKILL.md) | Configure an LLM as a creative writing coach and editor. |
| [synthesis-response-merger](skills/synthesis-response-merger/SKILL.md) | Combine several LLM responses into one document. |

## How a skill is built

```text
skills/<name>/
├── SKILL.md              # frontmatter, purpose, binding rules, contents, procedure
├── agents/openai.yaml    # Codex display text and implicit-invocation policy
├── references/           # material needed for one step or one situation
│   ├── coverage-map.md   # where every rule of the previous version lives now
│   └── preserved.md      # retired text, verbatim, with the reason, when any was retired
├── scripts/              # executable parts, when the skill has any
└── tests/                # tests for those scripts
```

- **Binding rules** come first: numbered, one or two lines each, with the reason. They
  are the rules that must hold every time, and they sit where a harness that truncates
  or re-attaches a skill after compaction still delivers them.
- **Contents** lists every section and every linked file with a line saying when to read
  it. No reference file is linked from nowhere.
- **References** each fit in one read (at most 1,500 lines), and a long one opens with
  its own contents list.
- **Coverage maps** record, rule by rule, where the previous version's text went. Nothing
  was dropped silently when the skills were rewritten: whatever was not kept is in a
  `preserved` file with the reason.

The rules and the reasons for them are in [docs/skill-format.md](docs/skill-format.md);
`tests/test_skill_format.py` enforces the checkable parts.

## Durable project memory

Projects live as plain markdown in a git repository, so any session in any harness, on
this Mac or another, continues from files rather than from a chat transcript:

```text
ai-knowledge-<workspace>/
├── projects/
│   ├── index.yaml              # every project and its status
│   └── <project-id>/
│       ├── PRIME-DIRECTIVE.md  # optional; injected at session start and after compaction
│       ├── CONTEXT.md          # working state, with a current-state block
│       ├── REFERENCE.md        # stable facts
│       ├── sessions/YYYY-MM.md # session history
│       └── resources/artifacts/
└── lessons/
```

`synthesis` finds these repositories through `knowledge_roots` in the config, or else
every `~/workspaces/*/ai-knowledge-*`. One session owns a project's `CONTEXT.md` at a
time; other sessions working on the same project write contribution files for the owner
to reconcile. Switching harnesses on the same Mac needs no commit. Moving to another Mac
is `synthesis handoff` here, then `synthesis resume <project>` there. When several agents
contribute, the session log records one attribution line per agent, because different
tools often commit under the same human identity.

The conventions are in [synthesis-project-management](skills/synthesis-project-management/SKILL.md)
and [synthesis-context-lifecycle](skills/synthesis-context-lifecycle/SKILL.md).
[docs/spec/versioning.md](docs/spec/versioning.md) states what readers of these records
can rely on across versions.

## Verification

CI runs one command, and you can run the same one locally:

```bash
python3 -m pytest -q tests/ skills/
```

It covers the core, every skill's tests, the skill format, budgets and hook latency, and
a source lint (manifests agree, licenses present, every skill in one collection, no
personal paths). Code must run on
Python 3.9. On a machine with the plugin installed, `synthesis doctor` checks the
installed side. [AGENTS.md](AGENTS.md) describes both, and the release process.

## Licensing

Each skill declares its license as an SPDX identifier in the `license` field of its
`SKILL.md`, and that identifier selects the terms that apply to the skill's folder:

- **[CC0 1.0](LICENSE-CC0)** (public domain dedication, no attribution required): 47
  skills, mostly methodology and writing.
- **[Apache 2.0](LICENSE-APACHE)**: 28 skills, mostly those built around executable
  code.

The core outside `skills/` (the `synthesis/` runtime, `hooks/`, `install.sh`, `onboard.sh`
and the tests) is Apache 2.0. The plugin manifests declare the package as `Apache-2.0 AND CC0-1.0`,
and so do each collection's; every collection carries both license files.

## Related

- Many of these skills are practical artifacts of
  [Synthesis Engineering](https://synthesiswork.org/engineering/), including
  [Synthesis Coding](https://synthesiswork.org/engineering/coding/),
  [Synthesis Writing](https://synthesiswork.org/writing/) and
  [Synthesis Project Management](https://synthesiswork.org/blog/2025/12/14/ai-native-project-management/).
- [The article that introduced these skills](https://synthesiswork.org/blog/2026/03/18/synthesis-skills-install-methodology-into-your-ai-workflow/)
  (March 2026; its install steps predate version 5).
- [Slopcheck](https://tools.synthesiswriting.org/slopcheck/): the content-quality and
  fact-checking methods as a web page.
  [tools/slop-detection/manifest.md](tools/slop-detection/manifest.md) lets a chatbot
  use the same pinned rubric for a review without installing software.
- [Why Synthesis Engineering exists](docs/why-synthesis-engineering.md) and the
  [runtime contract](docs/runtime-integration.md) for adding another harness.

## Contributing and support

See [CONTRIBUTING.md](CONTRIBUTING.md), [GOVERNANCE.md](GOVERNANCE.md) and
[SUPPORT.md](SUPPORT.md).

## Author

Created and maintained by [Rajiv Pant](https://rajiv.com).
