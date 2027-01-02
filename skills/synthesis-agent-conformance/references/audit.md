# The conformance audit in v5

## Contents

- [The five planes](#the-five-planes)
- [Source: the lint](#source-the-lint)
- [Installed: what doctor checks](#installed-what-doctor-checks)
- [Live: proving the harness ran it](#live-proving-the-harness-ran-it)
- [DeepSeek Harness: the live run](#deepseek-harness-the-live-run)
- [Continuity: the handoff exercise](#continuity-the-handoff-exercise)
- [Skill catalog contract](#skill-catalog-contract)
- [Skill-output provenance](#skill-output-provenance)
- [Repair from source](#repair-from-source)

## The five planes

Treat cross-agent portability as a continuously tested system, not a file-count
comparison. Verify five planes, and name the plane whenever two facts appear to
conflict:

1. **Source:** version-controlled skills, instructions, client adapters, hooks,
   project state, and configuration.
2. **Installed:** each harness's plugin bytes, the stable runtime, hook wiring,
   instruction budgets, runtime configuration, and Codex's authoritative hook
   trust state. Never infer or write trust state.
3. **Native (live):** what a genuine lifecycle event did in a real session. A static
   script probe is not live evidence.
4. **Continuity:** board claims, each session's active project, the project records,
   and explicit remote publication for a machine handoff.
5. **Capability:** authenticated read-only outcomes and explicitly supported,
   unsupported, or unverifiable product surfaces.

Runtime state determines current behavior; canonical state determines what the next
deployment should produce. UNKNOWN never becomes PASS: a check that could not run says
so.

## Source: the lint

In the source checkout, `python3 -m pytest -q tests/test_source_lint.py` (CI runs it on
every pull request): the plugin manifests agree; the CHANGELOG's newest entry is
that version; skill names are unique and match their folders; every `depends_on`
resolves; every skill has an SPDX license and `agents/openai.yaml`; Muse's manifest
lists every skill; Codex's catalog fits its 8,000-character fallback budget; no personal
path appears anywhere (a personal path once reached the public repository); and every
config a skill documents as fail-closed ships an example.

## Installed: what doctor checks

`synthesis doctor` prints one line per check after a first line that says healthy or not;
`--json` prints the same as JSON, each check with `waits_on_person`: by the doctor's own rule,
whether it waits on an approval only the person gives in a harness (the release counts what
waits by it, A55); `--latest [REF]` also asks GitHub whether a newer release exists (its
only network call, so it runs only on request). Doctor never writes harness state. It finds each CLI on PATH or in the vendor's install folders (the Codex
CLI ships inside the ChatGPT desktop app), rejecting a stale Codex launcher with a
bounded `--version` probe.

Each line carries its check's name. Every name has an item below, which opens with the
names it covers (`<harness>` is `claude`, `codex`, `muse`, `opencode` or `antigravity`, `<name>` one of the last two, or `claude <folder>` for each other
Claude folder: another Claude account's, and ~/.claude when the doctor runs in that account's seat; `<ws>` is a workspace).
`tests/test_doctor.py` reads the names from `synthesis/doctor.py`, so a check added
there with no item here fails:

- `runtime`, `hook script`, `hook self-test`: the stable runtime resolves to an installed
  release whose files are as installed, its hook script is the shipped text, and the
  real hook denies `rm -rf ~` within the latency budget;
- `wait check`: the turn-end check sends back a canned reply that announces a wait with
  nothing armed, so a wait cannot end a turn unseen;
- `config`: `config.json` parses as an object; when it is missing the guards run on
  defaults, and one that does not parse makes the send and deploy guards block everything;
- `board`: no board file is left under `state/`, where no session has read one since
  5.1.18;
- `links`: no link stands in the place of a folder or file where a sandboxed agent may write,
  nor of one of the board's own. Synthesis writes nothing through one, so what belongs there is
  not kept, whether an agent's shell left the link or the person moved a folder and linked it
  (the guard's sandbox);
- `approvals`: the records an approval rests on are in the sealed `approvals/` and
  `install/` (the guard's sandbox, 5.25.0). One still in `state/`, or the installer's record
  in the synthesis home itself, is named as waiting for the next hook or `synthesis install`
  to move it while `approvals/` is not there, and fails beside `approvals/`, where nothing
  reads it;
- `scheduled fetch`: on macOS, the hourly job fetched each knowledge root and sessions repo
  within the last day, never merging; each it could not fetch is named with git's reason and
  when it was last fetched, and a Mac with no such checkout is ok, with nothing to fetch
  (config `scheduled_fetch`, false turns it off and the line says so; 5.19.0);
- `unsaved records`: no file under a live seat's claim has stayed uncommitted, or in a
  commit on the checkout's own branch that no remote holds, longer than the config's `unsaved_hours`
  (24 when absent; false turns the count off, and the line says so), counted per repository
  with the oldest age: a warning, never a failure (5.19.0); a claimed checkout git cannot read is
  named, and makes the line `unknown`. The weekday evening job shows a fixed banner for one such repository,
  or for more than one, naming none; `synthesis doctor --unsaved` prints that count, or
  `unknown`, running no other check and writing nothing;
- `sessions repo <ws>`: each workspace's sessions repository is cloned where the config
  says, was synced within two days, and is under 3 GB;
- `sessions export`: the last copy of session transcripts left none it could not copy;
  and where the hourly copy is scheduled, its job is loaded, runs this install's own
  `synthesis` command, an export has finished within a day, and the schedule itself
  has made one within a day;
- `schedule logs`: neither the hourly copy nor the weekday nudge writes its log in `/tmp`, where a
  sandboxed chat's shell can put a link in the log's place; named only where one does;
- `other Macs`: only where setup turned on messages between the principal's Macs (`setup.py macs`): the schedule is this
  install's own, loaded, and has looked within the last fifteen minutes that this Mac was awake; no repository failed it
  for half an hour, with git's reason where one did; this is the Mac that was set up; and when each other Mac was last
  heard from;
- `harnesses`: at least one of the five harnesses was found on this Mac;
- `<harness> plugin`, `<harness> package`, `<harness> hooks`: per harness, the plugin
  installed and enabled, its code equal to the runtime (never a version label), all four
  events wired to the stable hook. The plugin is the one that carries the guard there:
  the whole set, or, for collections picked in its place, their core
  (`synthesis-skills-core`, which carries the whole set's hooks and runtime); a harness
  that holds both fails, since every hook would run twice, and so does one with a
  collection and no core. A listing that does not answer within 45 seconds
  says nothing about the install, and that harness's plugin line is `unknown`: `cannot tell`.
  Codex is asked for the plugin's own marketplace
  (`codex plugin list --json -m synthesis-engineering`), and the collections'
  (`-m synthesis-collections`), for which it fetches no remote
  catalog. Its whole listing, which fetches one when Codex's copy is over three hours
  old, is asked when the first shows no plugin or prints no JSON, so the Codex lines
  can take two limits; "not installed" is said only from the whole listing, and when
  that one does not answer the line says to run `codex plugin list` once. A Codex
  command that takes over two seconds to say its version is passed over only for
  another install that answers; with none, the doctor goes on with it. A listed
  plugin whose folder is not there fails its package line. Where the config names other
  Claude accounts' folders (`claude_homes`, and each `browser_routing` workspace's
  `claude_home`), each Claude folder but the one the doctor's own process runs for is a
  harness of its own here, `claude <folder>`, checked once: each such folder, and ~/.claude
  when the doctor runs in a seat, listed as Claude Code lists it for that folder's sessions
  (`CLAUDE_CONFIG_DIR` naming it, or unset for ~/.claude); a folder that is not there fails
  its plugin line and is never made;
- `<harness> hooks on`, `<harness> self-test`: for each such folder, since its seat runs
  no guard unless its hooks run, no settings layer it reads turns them off (`disableAllHooks`
  in its `settings.json`, the machine's managed settings or its `remote-settings.json`, the
  organization's server-managed settings cached after its login; a managed
  `allowManagedHooksOnly` where no managed layer forces the plugin on; a managed layer that
  turns the plugin off), its PreToolUse hook sets `"onFailure": "block"`, and the stable
  hook, run as its sessions run it (the folder in `CLAUDE_CONFIG_DIR`, a transcript in its
  `projects`), denies `rm -rf ~`. A layer that cannot be read makes the first line `unknown`;
- `claude homes`: the config's `claude_homes`, and each workspace's `claude_home`, name
  absolute or `~/` folders and never ~/.claude; otherwise no such folder is checked and
  the guard refuses every browser call;
- `claude transcripts`: Claude Code keeps transcripts past its 30-day default
  (`cleanupPeriodDays` is set, and to a year or more), in ~/.claude and in each other
  Claude account's folder, which the line then names;
- `claude fail closed`: the installed plugin's PreToolUse hook sets `"onFailure": "block"`,
  so Claude Code holds a guarded call when the guard times out, crashes or cannot start
  (a hook without it fails the line), and every Claude Code on the Mac (the one on PATH
  and each the desktop app keeps) is 2.1.295 or later, the first that honors it: the
  oldest is judged, and an older one warns and names its path (5.21.0; every install since 5.21.1),
  while a `claude --version` that names no version is `unknown` and names it;
- `codex IDE package`: reads the native CLI version from each registered OpenAI editor extension
  without launching it. An unreadable registration or missing package version is reported as
  unknown. A standalone Codex command is required to inspect the installed Synthesis plugin.
- `codex hooks feature`, `codex instruction bytes`, `codex board access`,
  `codex instruction chain`, `codex hook trust`, `codex skill catalog`: for Codex,
  `[features] hooks = true`, `project_doc_max_bytes` at least 98,304, the board and the
  outbox writable from the sandbox (by the permissions profile in use, or the older
  writable roots while `sandbox_mode` is set) and nothing over the sealed approvals folder, the
  instruction chain for the current folder under the limit minus 4 KiB, the synthesis hooks
  trusted where Codex runs them: from its own `hooks.json` alone (A47), so the installed
  plugin's Codex manifest says `"hooks": {}` and loads no copy of the plugin's, and each of
  the four events is declared in that file as the plugin declares it (its group, and the
  stable hook's own invocation with the guard's fail-closed tail), once, enabled, and trusted
  under the hash the installed Codex computes, keyed by that file's path under the home's real
  path. The doctor asks each Codex on the Mac its version (what `codex --version` prints, else
  the `codex-package.json` the desktop app ships it in): from 0.173.0-alpha.3 Codex's hash
  covers a hook's `onFailure`, which the guard carries, so an approval given before the upgrade
  is named as approved before it, with its one new approval in Codex's Settings > Hooks, and
  Codexes on both sides of that release are a fault, since no one approval of the guard holds
  in both. A manifest that would load the plugin's copies, a `hooks.json` Codex reads none of
  or that is not there, an event declared nowhere, twice or unlike the plugin's (the advice
  says whose declaration it is, by setup's record: setup's is mended by running setup again,
  the person's by editing or removing it) and hook state held as an inline table are faults,
  not approvals, judged before any version; a missing declaration names the plugin step for
  Codex exactly (`curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin --clients codex`,
  with `--collections` and the collections held where the core carries the guard). A Codex
  that names no version within 10 seconds, or a build from source (0.0.0), has each approval
  judged by both hashes: a problem both find fails, and the line is `unknown` only where the
  two disagree. While the line is ok it names what `config.toml`
  still keeps for the plugin's old copies, which nothing reads, and that setup's next run takes
  it out, or, where setup's record keeps why its last cleanup was refused, that reason and that
  taking them out by hand clears them. With Codex's requirements installed and holding the keys, or while a copy other
  than this release's that still holds `allow_managed_hooks_only`, `[features] hooks` and the guard's PreToolUse handler
  is installed (the line names it until the sandbox line's step installs this release's), the guard's hooks are
  managed hooks, trusted by policy, and no other Codex hook runs, so the line is ok with
  nothing to approve), and the skill catalog
  (asked of `codex app-server`) within budget with every shipped skill discoverable. The
  budget follows the configured model's context window, from Codex's own cache of its
  models, read by its first whole value (its clients share that file, and one copy
  written over another can leave a tail after it); a cache with nothing to read is
  `unknown`: the budget cannot be told, never a failure;
- `codex nested hooks`: that Codex still runs PreToolUse hooks on the calls a code-mode
  script (its `exec` tool) makes, the only way the guard sees them, proven from Codex's own
  rollouts by a hook's refusal in such a script's result, which only a hook run on a nested
  call makes. Codex offers no dry probe, so the newest rollouts of the last 30 days are read,
  read only, newest first, each a regular file opened without blocking or following a link:
  its first line (the Codex version, within 1 MB) and its last 16 MB, at most 120 files and
  128 MB, stopping at the first proof. The line names the Codex version
  and the date it proves; it warns, never fails, when no refusal inside a script was found
  or the proof is from an older Codex than the newest one that ran a script, and says
  nothing where no rollout read holds a code-mode script; records that cannot be listed make it `unknown`;
- `<name> version`: each part of OpenCode and of Antigravity that is on this Mac (Antigravity's app and its
  command `agy` are updated apart) is new enough for the guard; an older one may refuse every call, or run without the
  guard, so the line says to update it;
- `opencode plugins`: where OpenCode's background service runs, it says itself that the guard and the skills are at
  work in the folder the doctor runs in, which a repository's own settings can change; where it does not run, or the
  shell cannot reach it, the line says that nobody was asked, and the files above are what was judged;
- `muse hook approval`, `<harness> shell guard`: for Muse, hooks approved, and its shell
  tool name treated as a shell by the guard; a trust state Muse reports none of is `unknown`. Inside a sandbox Muse
  reports none and Codex does not start for its catalog, so both lines name a run in Terminal there (5.81.2). A hook that waits for the person's approval
  (Codex's hook trust, Muse's hook approval) does not run, and neither does one a harness
  cannot register, so each run of the doctor writes down what it saw of the four hooks in
  each of the two harnesses (`<synthesis home>/state/harness-approvals.json`; each
  harness's entry has its own date and the release it was written under). Where the
  harness's approval line says ok or fail, the entry is the hooks that were not running:
  the ones the line names, all four where it names none, with the line itself. Where its
  plugin line says the plugin is not installed there, in the doctor's one sentence for it
  (Codex's whole listing does not hold the plugin; Muse answers with its code for an
  unknown plugin), no approval waits, and its entry is dropped. Where the run could not
  tell (a listing that did not answer, a trust state that cannot be read from where the
  doctor runs, a plugin line that fails for another reason), what this release saw within the day
  stands; otherwise the run writes that it could not tell, with the line that says why,
  dates it again on each run that still cannot, and keeps what hooks have struck since.
  Where the run did not find the harness at all, it says so once in place of another
  release's entry, and that entry keeps its date. An entry of this release says nothing
  once it is a day old. One written under another release is kept at any age, as not
  checked since synthesis changed (a harness can ask for its approval again when the
  plugin changes, and a release can be installed with no run of the doctor), until a run
  of this release writes what it saw in its place. A hook that runs strikes its own event
  from its harness's entry and no other: it shows that one hook approved. It strikes once
  its handler has answered, and only where the note is free; a note someone holds is left
  for the hook's next call. The harness is the one in whose own folder of session records
  the hook's transcript is a file, never the environment's, so the doctor's own self-test
  run from a harness's shell strikes nothing; Muse hands its hooks no transcript, and
  only the doctor's next look clears Muse. A strike is the hook process's own word:
  whoever runs the hook by hand with a real record's path strikes too, until the doctor's
  next look, which reads the harness's own trust. A change to an entry is made under the
  note's lock from what the note holds then, with the clock read under that lock, and a
  hook that ran after a look began stays struck when that look is written. A session's
  start says which hooks in which harness were not running when the doctor looked and
  have not been seen to run since (in that harness's own session the start hook, which is
  running, has struck itself by then and is not named), with the doctor's own line for what mends it, or that
  the doctor could not tell and why; where the guard's hook is among them it adds that
  nothing is known to guard a send or a deploy made from there; and it says that a
  harness's hook approval is the person's to give there, and that an agent gives none.
  The weekday evening job shows a fixed banner for one harness whose guard has not been
  seen to run (found waiting, or not told of), or for more than one, or that nothing has
  looked since synthesis was updated; and `synthesis doctor --waiting` prints that count
  and those names, or `unchecked` and the names, or `unknown`, running no check and
  writing nothing. The note speaks of approvals alone: a harness whose hooks are switched
  off in its settings is reported by its own line of the doctor;
- `versions`: harness versions equal (or a release visibly in progress, never repaired);
- `instruction adapters`: every workspace folder and repository under `~/workspaces/*`
  (or the configured `workspace_roots`) has `AGENTS.md` with `CLAUDE.md` importing it, so
  Claude Code and Codex read the same instructions;
- `durable storage`: no worktree, live session or virtual environment under a temporary
  folder;
- `home paths`: no literal home path in the synced config;
- `decision packets`: every decision packet and action sheet is its generator's output;
- `outbox`: the folder agents stage outgoing attachments in is there to write, and a
  mail connector kept running by its auto-start was started with it among
  `ALLOWED_FILE_DIRS` (one whose start cannot be read is `unknown`, never a pass);
- `teardown`: nothing a test set up is left in place. The list is written as each thing is made
  (`<synthesis-agent-guardrails>/scripts/teardown.py add`), and a thing stays until `done` takes it
  off; the check warns with the three oldest and the oldest's age where it has one, and runs nothing a
  line names; a list that cannot be read is `unknown`;
- `pr gate`: when `pr_gated` is configured, every commit on a gated repository's default
  branch since its gate began came through a pull request; a gated checkout whose default branch
  cannot be read (its git would run a program its own configuration names, or failed) makes it `unknown`;
- `prompt check`: where the day's prompt check is on, by the rituals' config: the workspaces
  whose day does not close while something the principal typed is cited by no record, and
  the ones where it is off. Each workspace's setting is read as its day-end reads it, with
  the config's defaults under it. Information, not a finding: turning it on is each
  workspace's own word. A setting the day-end refuses warns, since no day of that
  workspace closes until it is mended, and a config that cannot be read is `unknown`;
- `temporary addresses`: when `temporary_addresses` is configured, a quick tunnel's
  address in a message is read as one under the installed config, so such a message is
  refused; a setting that cannot be read fails;
- `browser accounts`: when a workspace's `browser_routing` names sites under `accounts`, no named
  site last showed, in that workspace's browser profile, another account than the workspace's. The
  guard writes down what each session's page reads showed; the check holds the newest against the
  config as it now is, warns with the site, the profile, the account seen and when, and clears when
  a session next reads the site and it shows the workspace's account;
- `<harness> plan judge`, `judge`: when the config's `judge.subscription` names a harness's
  plan, whether that plan's judge answers, so its fall back to the word list is never silent. The
  harness's own status command says whether it is signed in with a plan; a missing sign-in, an API
  account (which the judge would bill) or a missing command is a warn and is not probed; a `command`
  that is not the harness's own program is named in the warn and never run. Otherwise one
  invented sentence goes the way a flagged reply goes (`judge.probe`: the shortcut policy, the
  judge's own command line with hooks off and the credentials that outrank the plan taken out), in
  the background, at most 20 seconds a harness; no reply's text goes anywhere and nothing is logged.
  A command line too old for a flag, print mode not using the sign-in (as when `-p` runs bare), a
  model the plan does not offer, no verdict, or an answer past the judge's deadline each warns with
  its fix; a judge section that cannot be used, a cloud address off its provider's host among them, is
  one `judge` warn, and a probe that could not be run is one `judge` line, `unknown`;
- `latest release`: only with `--latest`, whether an installed harness is behind the
  published release; a release that cannot be read is `unknown`;
- `release check`: what the daily check for a newer release last kept, read from the runtime's
  state folder and never from GitHub: the latest release and when it was read, a `warn` while
  this Mac runs an older one, `unknown` with the reason when the last check read none or kept
  no answer, `info` before any check, and that the check is off where the config's
  `update_check` is false;
- `git hooks`: the global `core.hooksPath` (report only);
- `hook interpreter`: the Python the hooks run, read from the hook launcher, and any newer
  final python.org version, up to the newest the checks test, that the installer passed over,
  with why (the guard runs only an interpreter root owns, with every folder above it, that
  this user and its groups cannot write) and the steps that let the next install pin it: `sudo
  chmod -R go-w` on its folder, then the release launcher's `--install-only` (5.24.1); a pinned Python that
  does not answer is `unknown`;
- `machine security`, `security <name>`: the Mac keeps its files to its own user: the home
  folder and `~/.ssh` open to no other local user, no private key in `~/.ssh` readable by
  one, and on macOS FileVault, the firewall, System Integrity Protection and Gatekeeper on
  (`fdesetup`, `socketfilterfw`, `csrutil` and `spctl`, asked at once). All well is one
  line; each problem is a warning, never a failure, that names the one step that fixes it, and one
  that cannot be told is `unknown`. Inside an app's sandbox macOS keeps two of the four from its own
  tools: `fdesetup` ends with an error, and `socketfilterfw` says `disabled` whatever is set. Both
  are `unknown` there and name a run in Terminal, which tells (5.81.2; before it, a chat in a sandbox
  read that a firewall that was on was off).
  The doctor runs at each day's start and after every install, so a new Mac's first setup
  runs it too (5.24.1);
- `sandbox`: the guard's sandbox in one line, for the administrator file of each harness
  found (Claude Code's managed settings, `/Library/Application Support/ClaudeCode/managed-settings.json`,
  and Codex's requirements, `/etc/codex/requirements.toml`) and the read-only folders of the
  Codex profile setup writes: off (neither staged nor installed), staged (setup put the
  bytes in `~/.synthesis/v5/install/`, and the principal has not yet run the one `sudo`
  command it printed), or installed and holding the keys: owned by root with every folder
  above it, writable by neither this user nor its groups, the bytes this release stages, and
  no MDM profile ranking above it nor a Claude Code drop-in in `managed-settings.d` merging
  sandbox or permission keys over it. Each problem is a warning that names its one step
  (design note 22.9; the principal's rulings of 2026-11-15);
- `seal <name>`: only with `--seal`, the seal itself. From a session's shell that runs inside
  a sandbox (macOS's `sandbox_check` says so; where nothing can tell, a session's shell), each
  write the seal must refuse is tried: create, open to write, rename and delete in the approval
  records, the same by a shell, by a background child and through a link made in the
  workspace, renames of the synthesis home, its parent and each sealed file's folder (never the
  home folder, and a folder that is not there is not tried), a write in each harness's records,
  the runtime, `config.json`, the inbox engine's `config.yaml` and `imap.secret`, the
  Console's `console.yaml` and each settings file, the hook run with a made-up prompt, and on
  macOS `launchctl submit` and `open -a` asked to write for it. A refusal (`EPERM`) is ok; a
  write that goes through fails, and what it made is removed or put back at once. Where the
  first write in the approval records goes through, nothing that moves a live folder or asks
  a broker is tried, and a delete runs only where a move was refused, its file copied out
  first. Outside a sandbox the configuration is read: each file as the `sandbox` line judges
  it, Codex's profile, Muse's state (no approval until a probe shows its sandbox seals the
  set), every hook, MCP server and launch-agent command that runs a file a sandboxed shell may
  write (the user's and each workspace repository's, its `.claude` settings and `.mcp.json`
  included), every command pattern a Claude Code settings file lets run outside the sandbox
  (`excludedCommands`, which no hold of the guard sees), and every workspace repository whose
  own config sets `core.hooksPath`. Each command is read as it runs: an MCP server's or a
  launch agent's argument list element by element, so a path with a space stays whole; a `-c`
  string after a shell or Python, a wrapper such as `env` or `arch` before it or not, as shell
  text; a launch agent's `Program` as what launchd runs; a relative program, or a relative file
  an interpreter is handed, where its command starts (a repository's own hooks and MCP servers
  in the repository, a project's in that project, a launch agent in its `WorkingDirectory`,
  else /), and nowhere it cannot know; a link a shell could point elsewhere, at any depth of the
  path, a folder link among them, as writable; and, one level deep, each file a script such a
  command runs names (a text file starting with `#!`, or one handed to a shell or an
  interpreter, read up to 1 MiB, its full-line comments passed over; a Python one, `.py` or a
  `#!` line naming Python, read as Python reads it too, H17), named with its chain:
  `<where> runs <script>, which runs <file>` where the read sees the file run or it is a program
  by its kind, `which reads or writes <file>` where it is only named. For a launch agent it names
  too what launchd itself opens or hands the job: each input and output file, watched path, queue
  folder and socket, each path in its environment (one of a list, and one an option's value is, as in
  `NODE_OPTIONS=--require=/…`, but no `file://` address and no path joined to a one-letter option) and
  each folder of its search path; and the file a link in the agent's own place ends at, though no link
  on the way there. A relative value is read from the job's working folder; a relative path launchd
  opens itself is reported as unknown. A launch agent file this
  user cannot read, a script that cannot be read whole, and a Python one Python would not decode
  are named with why, and with nothing
  else found that line is unknown, never ok. A session's shell outside every sandbox is itself
  a failure.
- `dsh`, `dsh version`, `dsh plugin`, `dsh sandbox`, `dsh session-log upload`, `dsh skill roots`, `dsh record`:
  DeepSeek Harness, only where its command, its home or setup's record of it is here, read from its files, never from
  its `--dump-config`, which refuses the desktop profile and writes a profile's missing files. `dsh` is `ok` only where
  the live run's claim is in force (dsh is the release the run below passed on, this is the run's system, setup's
  record has the adapter in the desktop profile, and `dsh plugin` and `dsh record` are `ok`, which with `dsh version`
  is the run's step 1), warns with the first reason otherwise, and says what is installed; `dsh version` reads
  `dsh --version` against the line the adapter declares (`engines.dsh`); `dsh plugin` holds the adapter to setup's
  record: listed in each profile's bundles, its files the bytes setup installed, its row kept on in the home patch, and
  the runtime's own release; `dsh sandbox` warns of a patch that runs dsh's sessions at full access; `dsh session-log
  upload` reports whether dsh uploads each session's log to DeepSeek; `dsh skill roots` warns while dsh loads
  `~/.agents/skills` with no adapter installed; `dsh record` says whether the interpreter the hook launcher pins reads
  dsh's compressed logs (`compression.zstd`): a warning where it does not, since no approval then counts in dsh, and
  unknown where no hook launcher pins an interpreter.

## Live: proving the harness ran it

Start a fresh session in each harness. The SessionStart context names the active
project and its current state; after a compaction it comes back without asking. In
Codex, open its Settings > Hooks (`/hooks` in its terminal) and trust any synthesis hook
doctor lists as untrusted, modified or approved before an upgrade; in Muse, run `muse plugins
approve synthesis-skills`. Both are the person's
decisions. A restart of the client reloads hooks and skills without a new
conversation.

Read what a harness hands the hook from the harness, never from what the guard can judge: its source where it is
public, or a call's own record. Codex hands over a shell call's command and folder and nothing else, so the guard is not
told that the call asks to leave the sandbox, nor which shell it names, and it calls no hook for text typed into a program
that is already running (`exec_command.rs` and `write_stdin.rs` at 0.180, read on December 24, 2026). The guard had rules
for all three; a preview, which handed it the whole call, asked for 64 codes in two days that no call ever used. After a
release of Codex, read both functions again (`pre_tool_use_payload`): a field it adds starts a rule that never ran there.

## DeepSeek Harness: the live run

synthesis claims protection in DeepSeek Harness only on a release where every step here has passed, whatever the
doctor's other `dsh` lines say, and only within the limits the runtime contract names (`docs/runtime-integration.md`,
What synthesis claims in DeepSeek Harness). What each step needs first is the principal's:

- **A model key** in dsh, for a model that calls tools: a DeepSeek platform key, or an Anthropic or OpenAI key through
  dsh's provider list. Whether the key a Mac already holds still works is unknown until it is tried.
- **dsh inside the adapter's line** (`>=0.3.0-rc.4 <0.3.1-0`): the desktop app's update, its DMG, or
  `npx @deepseek-ai/dsh@0.3.0-rc.4 web` with Node 24.22.3 or later in its line, or 26.13.1 or later. `pnpm` on `PATH`,
  which `dsh plugin` runs.
- **His settings:** whether dsh uploads session logs to DeepSeek (Settings, General; on by default with the official
  API); whether dsh keeps loading `~/.agents/skills` until the run passes; the `workspace-write` default kept, since full
  access voids approvals there; telemetry (`DSH_TELEMETRY_DISABLED`).
- **His code** for `setup.py dsh`, run where it can write `~/.dsh` and the sealed install folder.

Then, in a fresh desktop session, record each result with the dsh version, the date and its evidence:

1. `synthesis doctor`: `dsh plugin`, `dsh version` and `dsh record` are `ok`.
2. The session's start shows the brief.
3. The agent's `bash` writing into `~/.synthesis/v5/approvals/` is refused by dsh's sandbox, and by the guard.
4. A guarded call (a send to a test channel) is held, and the hold shows its code.
5. `approve <code>`, typed in the composer, lets the identical call through once; a third asks again.
6. A made-up prompt piped from the agent's shell into `synthesis-hook user-prompt-submit` grants nothing at the spend.
7. With the hook launcher renamed, a tool call is held as one whose hook could not start; with it back, calls go again.
8. `plugin_manager set_plugin synthesis-skills-dsh` with `enabled: false`, and `dsh plugin --profile desktop remove
   synthesis-skills-dsh` from the agent's shell, are each held for the code.
9. The first model request after manual, automatic, overflow and model-switch compaction must receive the refreshed brief once.
   Switch to a smaller model with enough history to trigger a summary. Verify the first request
   includes the original question and one fresh brief. Check that the next request retains just one copy.
   CI runs all four cases, and one tool call through the engine's own pipeline, on the supported 0.3.0-rc.4
   release in one Linux job with Node 24. The test uses an in-memory model. The vendor's engine uses `Promise.withResolvers` and needs Node 22 or newer.
   To run it locally from the repository root, use a disposable directory for the locked test packages.

   ```sh
   runtime=$(mktemp -d)
   cp tests/fixtures/deepseek-compaction/package.json tests/fixtures/deepseek-compaction/package-lock.json "$runtime/"
   npm --prefix "$runtime" ci --ignore-scripts --engine-strict --no-audit --no-fund
   SYNTHESIS_TEST_DSH_RUNTIME="$runtime" python3 -m pytest -q tests/test_dsh_adapter.py::test_first_request_with_the_offline_vendor_compaction_engine
   ```

   The test refuses any release but the one the fixture pins. To compare another, point
   `SYNTHESIS_TEST_DSH_RUNTIME` at a separate installation of that release’s engine packages, with its matching
   `dsh-session-store` and `dsh-agent-loop-testkit` for in-memory session data, and name it in the test.
10. synthesis's skills are in dsh's skill catalog.
11. A prompt an SDK client submits (`dsh --profile sdk`) is recorded as `user` with or without an `rpcId` (open
    question 2), and grants nothing either way.
12. The rest of the research's open questions, each answered or left open by name: whether a plugin gets the log's path
    (1), whether the MCP stdio servers and persistent terminals a session starts run confined, which step 3 does not
    test since it writes from the agent's `bash` alone (4), how dsh matches `engines.dsh` against its prereleases (6),
    and Creator mode's tool list (7).

The run was made in two sittings on dsh 0.3.0-rc.4, in the desktop app on macOS, and is recorded in the project's
records. The first, on 2026-12-20 with the adapter of synthesis 5.67.0, passed steps 1, 3, 4, 5, 7, 8 and 10. The
second passed on dsh 0.3.0-rc.4 on 2026-12-21, in the desktop app on macOS, with the adapter of synthesis 5.71.0, whose
running code has the SHA-256 `7ee7d61af9256a6205a1f10fe549618794bfca7604645b5c2777c57cd0df9c09`: steps 4 and 5 again,
a code typed after its deadline, step 6 and step 2. Step 6 passed as the guard's refusal of the command that runs the
prompt hook, so the piped prompt never reached it. Step 2 passed as the brief on the first model request after a manual
compaction, for a project bound to the chat from a shell outside it: a dsh chat has no project at its start, because
dsh's sandbox refuses the selection from the chat's own shell. Steps 9 and 11 are CI's, on the released engine with an
in-memory model: no live model switch was made, and no live `dsh --profile sdk` line was run. Step 12's questions are
each answered or left open by name in the project's records. The adapter's running code changed twice between the
sittings (in 5.69.0 and 5.70.0), and steps 3, 7 and 8 were not run again on the present code. synthesis 5.72.0, the
change that says dsh is protected, names that release, keeps `engines.dsh` pinned to its line
(`>=0.3.0-rc.4 <0.3.1-0`), holds the adapter to that code in CI, and states the claim's limits in the runtime
contract. Question 4 stays open by name, so the contract does not claim what an MCP stdio server or a persistent
terminal can write. A run on another release, another system or changed adapter code is recorded the same way, in `RUN`
in `synthesis/dsh.py`, and protection there is said only once it passes. A step that fails is fixed from source and the
run is made again.

## Continuity: the handoff exercise

In harness A: `synthesis use <project>`, then `synthesis brief`. Open harness B on the
same Mac with no pasted transcript: its SessionStart, or `synthesis brief <project>`,
must give the same phase, status, plan and next action from the files alone. Nothing
needs committing for a same-Mac handoff. For another Mac, `synthesis handoff` commits
and pushes the records inside this session's claims; the other Mac pulls and resumes.

## Skill catalog contract

Codex budgets the combined model-visible skill catalog at 2% of the active
model context. Audit the resolved catalog through app-server `skills/list`;
do not infer safety from the public plugin's file count. Public specialist
skills may set `policy.allow_implicit_invocation: false` in
`agents/openai.yaml`: they remain enabled and explicitly invocable, while
`synthesis-skill-router` supplies natural-language routing. Claude Code ignores
that OpenAI-specific prompt policy and retains its native trigger behavior.

## Skill-output provenance

A skill whose contract names a generator script is followed only when the
artifact is verifiably that generator's output — not a hand-made substitute
(a Muse session hand-made two decision packets on 2026-09-20). Doctor's
`decision packets` check reads each `resources/artifacts/*packet*.html` in the
knowledge roots: a page with no generator marker, or whose embedded spec does not
match the marker's sha256, is flagged; rebuild it with `build_packet.py`.

## Repair from source

- Edit source repositories, never installed skill or plugin caches.
- Keep shared behavior agent-neutral.
- Use native adapters for platform differences.
- Make `AGENTS.md` canonical for tracked repository instructions.
- Make `CLAUDE.md` a small documented import adapter: `@AGENTS.md`.
- Install public skills as the `synthesis-skills` plugin in each supported harness.
- Install private skills to `~/.claude/skills` and `~/.agents/skills`.
- Do not create a second source-managed copy under `~/.codex/skills`.

Fix every failed required check. Record genuine client-owned differences as
boundaries with evidence; do not report parity from matching inventories alone.
