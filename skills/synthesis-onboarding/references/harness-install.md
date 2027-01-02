# Installing in each harness (setup.py)

## Contents

- [What setup does, in order](#what-setup-does-in-order)
- [Each harness's own commands](#each-harnesss-own-commands)
- [Codex settings setup owns](#codex-settings-setup-owns)
- [The guard's sandbox: two administrator files](#the-guards-sandbox-two-administrator-files)
- [The runtime, the commit check and the CLI](#the-runtime-the-commit-check-and-the-cli)
- [The day-end launcher and nudge](#the-day-end-launcher-and-nudge)
- [The hourly copy of session transcripts](#the-hourly-copy-of-session-transcripts)
- [First config](#first-config)
- [Hook trust stays with the person](#hook-trust-stays-with-the-person)
- [Codex runs the guard from its own hooks file](#codex-runs-the-guard-from-its-own-hooks-file)
- [Restart, verify, uninstall](#restart-verify-uninstall)
- [A newer release](#a-newer-release)
- [DeepSeek Harness, only when asked (`setup.py dsh`)](#deepseek-harness-only-when-asked-setuppy-dsh)
- [Coming from the starter edition (Codex)](#coming-from-the-starter-edition-codex)
- [Pick your collections (`--collections`)](#pick-your-collections---collections)

## What setup does, in order

`python3 <checkout>/skills/synthesis-onboarding/scripts/setup.py` with no command does
everything, asking only what it cannot detect: the plugin in every harness it finds except DeepSeek Harness, which has [a step of its own](#deepseek-harness-only-when-asked-setuppy-dsh), Codex's settings, the stable runtime, the commit check (asked), a first config (fresh
installs only), then optionally a workspace or an organization. Each part is also its
own command (`plugin`, `workspace`, `org`, `sandbox`, `uninstall`). Every run prints one line per
step and ends with the restart sentence. `--no-input` never asks and names the flag it
needed.

`--dry-run`, with any command, says what each step would do, in conditional wording
(`would clone`, `would install`, `would write it`), and writes nothing in the person's
folders or synthesis state: no harness command beyond reading its plugin list, no fetch
into an existing checkout, no sign-in, and no skill copy, ledger, record, archive,
runtime file or instruction file. What it must read to say that, an organization's
configuration and skills or a knowledge repository's `repos.yaml`, it clones into a
temporary folder that it removes; an existing checkout is judged against its upstream as
last fetched. `onboard.sh` with `--dry-run` runs setup from a temporary clone too and
leaves `~/.synthesis/v5/source` as it is. A dry run ends with "Dry run: nothing was
changed." instead of the restart sentence. (2026-10-20: `setup.py org --dry-run` had
cloned, copied the organization's skills and rewritten `AGENTS.md`.)

A harness that is not on the Mac is skipped with a line saying so; it never fails the
run. The Codex CLI ships inside the ChatGPT desktop app and is on PATH only in Codex's
own shells, so setup looks in the app's install folders too (the same finder doctor
uses; `SYNTHESIS_CODEX_BIN` overrides it, and an empty value means "absent"). The Claude
desktop app keeps its own Claude Code under
`~/Library/Application Support/Claude/claude-code/<version>/`, off PATH; setup uses the
newest version there when no `claude` is installed elsewhere (`SYNTHESIS_CLAUDE_BIN`
overrides it). (2026-10-30: a Mac with only the desktop app had nothing to install into.) OpenCode is looked for on PATH, in `~/.opencode/bin` and inside its desktop app (`SYNTHESIS_OPENCODE_BIN` overrides it). Google Antigravity is found as the app or as the `agy` command (`SYNTHESIS_AGY_BIN` overrides it); the app alone is enough.
Before each harness's install, setup prints a line naming it, because the harness's own
commands fetch the plugin with nothing else printed for up to a minute. When none of the
harnesses asked for is on the Mac, setup stops before changing anything and names the app
to install; it no longer installs a runtime that nothing would use.

Setup keeps a compaction brief in each synthesis workspace's instructions (a folder whose
`CLAUDE.md` is `@AGENTS.md`): the `## Compact Instructions` section in
`references/compact-instructions.md`, between `synthesis-setup:begin/end compact-instructions`
markers. Claude Code follows that section when it compacts, also from an `AGENTS.md` the
`CLAUDE.md` imports (tested 2026-10-31 with a marker line in the summary); Codex can only replace
its whole compaction prompt, globally, and Muse has no setting, so they rely on the files and the
session-start hook. Whether DeepSeek Harness, OpenCode and Antigravity follow that section has not been tested; they rely on the same two. A workspace made by setup and an organization's generated instructions get
the block when they are written. A file the person wrote gets it only with their yes, or with
`--compact-brief`; a block already there is refreshed on every run, since it is setup's own.

`onboard.sh` checks its own prerequisites before it fetches anything. On a Mac without
Apple's Command Line Tools (`xcode-select -p` fails), which provide `git` and `python3`, it
runs `xcode-select --install`, says to click Install, and waits up to an hour for the tools
before carrying on, the way Homebrew's installer does; a dry run stops there instead. A
missing `git` or `python3`, or a `python3` older than 3.9, is named and nothing is fetched.

## Each harness's own commands

Setup reads each harness's plugin list as JSON (Claude Code may print a list or a
`plugins` map; Codex prints `installed`). A list it cannot parse stops that harness with
a message that carries the harness's own last line; it is never taken to mean "not
installed". The JSON is read past any words a command prints before it.

Codex is asked for the plugin's own marketplace first
(`codex plugin list --json -m synthesis-engineering`), the one setup installs from: its
whole listing fetches Codex's remote plugin catalog again when its copy is over three
hours old (73 MB and 52 s on 2026-11-13), and asked for one marketplace it fetches none,
so an update, which is every release, does not wait on the catalog. What that marketplace
does not show, and a Codex that does not know the option, are asked of the whole listing,
which gets five minutes where the first gets one: "not installed" is said only from
there. A listing that does not answer within its limit stops that harness, and the next
listing is not started after it. `synthesis doctor` asks in the same order with its own
limit of 45 seconds for each listing; where the whole one does not answer, its line says
to run `codex plugin list` once, since the limit stops the fetch each time.

A copy of the plugin installed from another marketplace (a fork's, by its name in the
listing) is not given a second copy beside it: setup stops, names the copy and the
command that removes it. Uninstall removes the copy that is there, by that name.

A Codex command that takes longer than two seconds to say its version is passed over
when another install answers, and is still the Codex on the machine when none does:
setup, a release and the doctor go on with it, and its own commands then say what is
wrong if it answers nothing. A command that exits with an error is not Codex.

- **Claude Code**, new: `claude plugin marketplace add synthesisengineering/synthesis-skills@<ref>`,
  then `claude plugin install synthesis-skills@synthesis-engineering`. Update:
  `claude plugin marketplace update synthesis-engineering`, then
  `claude plugin update synthesis-skills@synthesis-engineering`.
- **Codex**, new: `codex plugin marketplace add synthesisengineering/synthesis-skills --ref <ref>`,
  then `codex plugin add synthesis-skills@synthesis-engineering`. Update:
  `codex plugin marketplace upgrade synthesis-engineering` before `codex plugin add`,
  because Codex installs *from* its git marketplace snapshot — skipping the upgrade
  installs the previous release while appearing to succeed.
- **Muse** installs from a local bundle: setup exports the checkout into
  `~/.synthesis/v5/muse-bundle` and runs `muse plugins install <bundle>`. Muse records
  that absolute path and refuses a second install from another path, so later runs
  refresh the recorded bundle in place and run `muse plugins update synthesis-skills`.
  Setup first confirms this Muse build's `plugins` command offers list, install and
  update; a build without them is refused before anything is staged. A record pointing
  at a folder setup does not own is refused with the removal command to run.
- **OpenCode** (2.7.0 or newer): setup links two plugins into `~/.config/opencode/plugins`. `synthesis-guard` is part of the runtime; `synthesis-skills` comes from the bundle in `~/.synthesis/v5/install/harness-plugins/synthesis-skills`. They are two so that a skill OpenCode cannot read never switches the guard off. Setup adds two policy lines to `~/.config/opencode/opencode.json`, and names both plugins in a setting that OpenCode's background service starts with (`OPENCODE_CONFIG_CONTENT` in `service.json`): they keep both on where a repository's settings would turn them off.
- **Antigravity** (app 2.41.1 or newer, `agy` 1.6.1 or newer): setup lists `~/.synthesis/v5/install/harness-plugins` in `~/.gemini/config/plugins.json`, and adds one entry to `~/.gemini/config/hooks.json`, keeping everything else in both files. The entry's name is `synthesis-` and eight characters drawn on that Mac, since a repository's own hooks file could turn off an entry whose name it knew. The hooks are there and not in the plugin because Antigravity's `/swarm` workers skip a plugin's own hooks. It needs no `agy`.

`--ref` picks the marketplace ref: `stable` (the default for a new install), `main`, or
an exact `vX.Y.Z` pin. Without `--ref`, an existing install keeps the ref it follows, so
an update never downgrades an install that follows a newer channel. With `--ref` set to a
different ref, setup removes the marketplace and adds it again on that ref (a marketplace
added earlier on another ref answers "already" and is re-added). An installed but
disabled plugin is reported, never silently enabled.

**Previewing a Codex install.** An exact pin older than `v5.41.0` uses the earlier hook
layout. Setup stops before changing the runtime or the guard. To switch from that pin,
run `sh onboard.sh plugin --clients codex --ref stable --dry-run` from the source checkout.
Review the marketplace change, then remove `--dry-run` to apply it. To keep the pin, take
no action. The preview can read the hooks of an installed plugin that matches its current
version tag. For `stable`, `main` or another branch, the incoming version and its hooks
remain unknown until Codex fetches it. A replacement version tag names the requested
release, but its hooks still need verification. Setup reads the installed plugin after
the update and checks its manifest before changing the guard declaration or clearing
the earlier plugin's hook settings.

**Another Claude account's folder.** A seat signed in to a second Claude account runs Claude Code with
`CLAUDE_CONFIG_DIR` naming a folder of its own (`~/.claude-team`), whose settings, plugins, records and login are its
own. Setup installs into it when run with that variable set: the plugin through Claude Code's own commands, which
then act on that folder, its marketplace read from that folder, and `cleanupPeriodDays` in that folder's
`settings.json`. List the folder in the config's `claude_homes` first (the guardrails' references/config.md), then
`synthesis doctor` checks it as it checks ~/.claude, before anyone signs in there. Listing it adds it to the sealed
set, so the doctor's sandbox line asks for Claude Code's managed settings and Codex's requirements again
(`setup.py sandbox`, then the command it prints); staged from that seat's process or any other, they are the same
files, and nothing is staged while a Claude folder the config names cannot be read. Setup run for such a folder from
the installed runtime asks no code at its runtime step, since the runtime is already the release it installs (below).
A release installs into each such folder too, with Claude Code's own commands run with `CLAUDE_CONFIG_DIR` naming it,
and verifies its files against the tag. A folder whose Claude Code is not signed in is installed all the same, with a
note, so a folder listed before its first sign-in is ready for it; one that is not there, or whose install fails, is
named with the step that finishes it, and the release is not complete (the skills manager's references/release.md).
That holds from the release after the one that ships it, since a release runs the installed runtime's tool. After the
release that ships it, run `~/.synthesis/v5/bin/synthesis-release --install-only --tag vX.Y.Z --clients claude` once (by
then the new tool), or setup as above for each other folder; until one of them runs, the doctor's `claude <folder>
package` line says that folder's plugin differs from the runtime.

## Claude Code setting setup owns

Claude Code deletes a session's transcript 30 days after its last use unless `cleanupPeriodDays` is set. When the
key is absent, setup sets it to 3,650 in Claude Code's `settings.json`, after copying the file to
`~/.synthesis/v5/backups/`, so the record outlives every export interval (`synthesis sessions export`). A value the
person set stays; the doctor warns when it is under a year and fails when it is unset.

## Codex settings setup owns

Setup changes only these keys in `~/.codex/config.toml`, after copying the file to
`~/.synthesis/v5/backups/`:

- `[features] hooks = true`, inside a marked block. If the person set `hooks = false`,
  it stays, and setup says no synthesis guard will run in Codex.
- `project_doc_max_bytes` at least 98,304 (raised if lower, added if absent). Codex's
  default, 32 KiB, truncates the global rules plus a workspace's instructions.
- `project_doc_fallback_filenames = ["CLAUDE.md"]` when the key is absent; an existing
  list without `CLAUDE.md` is reported and left as set.
- The board folder, `~/.synthesis/v5/board`, and the outbox, `~/.synthesis/v5/outbox`,
  made writable from Codex's sandbox, which otherwise writes only the workspace and temp
  folders, so a Codex session can claim files and post on the board, and stage a file it
  attaches to a message. Codex reads permission profiles (0.166): setup adds each folder
  as a `write` rule to the person's own default profile; when the default is a built-in or
  unset, it writes a `synthesis` profile that extends it (`:workspace` when unset) with
  those rules, inside a marked block, and names it in `default_permissions`. A config that
  still sets `sandbox_mode` gets the folders in `[sandbox_workspace_write] writable_roots`
  instead, which is what Codex reads then: these two and no other synthesis folder. A profile
  gets every place a session keeps its own records in (listed below) in the same way, and an
  install that granted fewer gains the rest on the next run. `~/.synthesis/v5/approvals` holds
  approvals and send windows, which no sandboxed agent may write: the doctor fails a grant that
  covers it, as it fails a config that leaves one of those places out.
- The guard's sandbox, in the profile form only (design note 22.9, 4.3): what the guard
  trusts made read-only to Codex's shells, with `read` rules for `~/.synthesis` (every
  ancestor of the sealed folders, so none can be renamed away), `~/.synthesis/v5/approvals`
  (stated again), `~/.claude`, `~/.claude.json` (Claude Code's MCP servers), `~/.codex`,
  `~/.local/share/muse`, `~/.config/muse`,
  `~/Library/LaunchAgents`, `~/Library/Application Support/Claude`, `~/.local/share/claude`
  and `~/.local/bin`. The `write` rules for the places in the next item come with every
  setup, these read-only ones with `setup.py sandbox` alone. A narrower rule wins in Codex, so
  those places stay writable inside the read-only `~/.synthesis`. For a session started in a workspace nothing that
  works today changes; a session started in the home folder loses those folders. A rule of
  the person's own for one of them is named and left as written, and a config that sets
  `sandbox_mode` gets none of them, since the older settings have no read rule: the doctor
  names both. The list lives in the runtime (`synthesis/sandbox.py`), the one place the
  sealed set is written down.
- The places a session keeps its own records in, writable in both harnesses' sandboxes and
  nowhere beside them. In `~/.synthesis/v5`: `board`, `outbox`, `state/requests` (the requests
  the principal answers), `state/autopilot` (an unattended run), `sync-watermarks`,
  `rituals/history.jsonl`, `rituals/lapse.lock`, `teardown.jsonl` and `audio/freebusy.json`;
  beside it, `~/.synthesis/chief-of-staff/holds`. One list names them (`paths.places`). Setup
  makes each, since a sandbox lets a session write in a place, never make it, and refuses one
  that lies behind a link: Codex starts no command at all while a place it may write does. A
  release that adds a place grants it in the same config itself, where setup had granted the
  board before, and changes nothing else there. The archive of transcripts stays sealed:
  `synthesis sessions prompts` reads what was typed since the last export from each harness's
  own records and writes nothing. Whether audio is allowed (`synthesis audio on` and `off`) is
  the principal's to set outside the sandbox.
- Nothing of synthesis's is written through a link in those places. A sandboxed shell can put
  one where any folder or file there was, and the hook, a commit and the principal's own
  commands run outside the sandbox: through it they would write, mark or delete what it leads
  to, the approval records or a harness's settings among them. So each folder there is opened by
  its own name and a link refused, and no SQLite database is kept there, since SQLite acts on a
  journal that lies beside one. A planted link cannot be told from one the principal made, such
  as a board moved to a synced drive: a session's start says in one line that a link stands
  there, `synthesis doctor` names each on its `links` line, and the guard goes on answering.
  What this does not cover: a link is still read through; a pipe in the place of a file makes
  the command that reads it wait (the guard itself then blocks, after 4 seconds); and git or
  another program run outside the sandbox acts on what a session wrote in a workspace.

Other keys, including feature keys the Codex app writes itself, are never touched. A
rerun changes nothing.

## The guard's sandbox: two administrator files

The guard's approvals hold only if no agent's shell can write what they rest on: the
approval records, the hook's code and configuration, each harness's records and its hook
and sandbox settings (design note 22.9; the principal's rulings of 2026-11-15). The same
seal covers files beside the synthesis home that a program run with full access reads: the
inbox engine's `~/.synthesis/inbox-cleanup/config.yaml`, which a scheduled purge reads,
the fallback password `imap.secret` beside it, and the Console's `~/.synthesis/console.yaml`,
which it reads from its start at login: each sealed whether it is there or not. Each harness's
own operating-system sandbox enforces that, set by one file owned by root that a session
cannot change. Every `plugin` or full run of setup stages the exact bytes of each file in
`~/.synthesis/v5/install/` (a sealed folder, so no session changes a staged file before it
is installed); setup never installs either, and never writes `/Library` or `/etc`.

Install them in the sandbox's rollout, never because an ordinary setup or doctor run names
them. Start the pilot from the intended checkout in the person's interactive terminal.
`setup.py sandbox-pilot` checks Claude Code's native sign-in in this process's profile
and creates and removes a temporary directory and file under its transcript root. In
a new profile the probe removes the root it created if still empty. No chat starts.
If a scheduled process reports a failure, check that process's access separately. A
successful check elsewhere cannot clear it. Keep the existing work and protections.

Only `setup.py sandbox-pilot --start` opens Claude Code. It repeats both checks in
the launching terminal and passes this release's managed settings directly as
`--settings` for that session. It sends no prompt and writes no settings. Neither a
preflight nor a clean exit proves the sandbox held. Run `synthesis doctor --seal`
in the session, verify a day's ordinary work, and confirm that Codex runs the guard's
hooks inside its sandbox.
Only then run `setup.py sandbox`. It makes the Codex profile in `config.toml` read-only where
the guard trusts it, and it alone prints the one command that installs each file. Each
command first checks the staged file's SHA-256 against the bytes setup staged, so a copy
changed since then installs nothing. The principal runs it with his password, once per Mac
and again when a release changes a file; setup prints each with its digest in place of
`<sha256>` and the full path. The shell reads the file, so no checker parses its name:

```bash
shasum -a 256 < ~/.synthesis/v5/install/managed-settings.json | grep -qxF '<sha256>  -' && sudo install -d -o root -g wheel -m 755 "/Library/Application Support/ClaudeCode" && sudo install -o root -g wheel -m 644 ~/.synthesis/v5/install/managed-settings.json "/Library/Application Support/ClaudeCode/managed-settings.json"
shasum -a 256 < ~/.synthesis/v5/install/requirements.toml | grep -qxF '<sha256>  -' && sudo install -d -o root -g wheel -m 755 /etc/codex && sudo install -o root -g wheel -m 644 ~/.synthesis/v5/install/requirements.toml /etc/codex/requirements.toml
```

Install Claude Code's file first, and check it before Codex's. Only a session started in a
terminal takes settings of its own, so the desktop app's Code tab, which reads the same
managed settings, cannot be tried before the file is there. Right after the install, open a
new session in the Code tab, run `synthesis doctor --seal` in it and do some ordinary work. If
that fails, the principal takes the file away, and a new session runs as before:

```bash
sudo rm "/Library/Application Support/ClaudeCode/managed-settings.json"
```

- Claude Code's managed settings,
  `/Library/Application Support/ClaudeCode/managed-settings.json`: the sandbox on
  (`enabled`, and `failIfUnavailable`, so no session runs unsandboxed for want of one), its
  write area a session's own folders and temp plus `~/workspaces` and `~/.Trash`, with the
  places a session keeps its own records in, as Codex's profile names them, the three things
  [everyday programs](#everyday-programs-in-the-sandbox) need open, an `Edit`
  deny rule for every sealed path (it binds the file tools in every mode and the shell's
  sandbox alike), and Claude Code's own records denied to the shell alone (`denyWrite`, so the
  file tools keep the memory files the guard allows). From 5.85.0 it has no ask rule for a
  command run outside the sandbox: in auto mode that rule asked the principal each time. Every
  repository's `.claude` settings and
  `.mcp.json` are denied too: with unsandboxed commands allowed, Claude Code honors a
  repository's settings that loosen the sandbox (an `excludedCommands` entry runs a command
  outside it before it was tried inside), and their hooks and MCP servers run with full access, so
  the principal edits those files himself; `~/.claude.json`, which holds the user's and each
  project's MCP servers, is denied for the same reason. Managed values outrank every other settings file,
  and once they configure the sandbox's folders only managed settings can turn it off.
- Codex's requirements, `/etc/codex/requirements.toml` (Codex's own documentation names it
  for macOS and Linux): a profile of its own, `synthesis-sealed`, with the rules above,
  pinned as `default_permissions` and allowed with `:read-only` alone by the table form of
  `[allowed_permission_profiles]` (Codex ignores an array there, and a profile the file
  defines may not share a name with one in `config.toml`); `allowed_sandbox_modes` without
  full access, so neither `--sandbox danger-full-access` nor the bypass flag widens it; and
  the guard's four hooks as managed hooks with `[features] hooks = true` pinned and
  `allow_managed_hooks_only = true`. The guard's PreToolUse hook says `onFailure = "block"`,
  as the plugin's does: from Codex 0.173.0-alpha.3 a guard that times out, or prints output
  Codex cannot read, holds its call; an earlier Codex ignores the key, and the command's own
  ending still holds a guard that cannot start or crashes. Managed hooks are trusted by
  policy, so no release asks for an approval in Codex's Settings > Hooks again, and no
  session can switch them off; the cost is that no other Codex hook runs (user, project,
  session or plugin), the user-level declaration setup writes included, which is what keeps
  the guard from running twice. What may leave the sandbox is Codex's to decide, by its own
  reviewer or by the person at its prompt: it does not tell the hook that a command asks to, so
  the guard judges that command's text as it judges any other.

The doctor reads both back on every run in one `sandbox` line: off, staged, or installed
and holding the keys (root's, with every folder above it, and the bytes this release stages;
an MDM profile that outranks a file, or a Claude Code drop-in that merges over it, is named).
Each problem names its one step. `synthesis doctor --seal`, run from a session's shell,
tries each write the seal must refuse and fails loudly on any that goes through, removing
what it made; run outside a sandbox, it reads this configuration and every command that
runs outside the sandbox from where a session writes, one level into each script such a
command runs, naming each file a sandboxed shell may write with the chain that reaches it and
whether that file runs or is read or written. For a launch agent that includes the files, watched
paths and queue folders launchd opens for the job, the paths in its environment and each folder of
its search path.

### Everyday programs in the sandbox

Claude Code's sandbox stops more than a write to a sealed folder. A command that has to leave it
asks nobody for a code (5.85.0): it runs outside when it is made with
`dangerouslyDisableSandbox: true` and

- it starts a program that has no way inside, on the line itself or in a script it runs:
  `ps`, `top`, `crontab`, `traceroute`, `kill`, `pkill`, `killall`, `ping`, `dig`, `nslookup`,
  `ssh`, `scp`, `sftp`, `iostat`, `nettop`, `sysctl`, `footprint`, `log`, `dscl`, `diskutil`,
  `fdesetup`, `tccutil`, `lpstat`, `mdls`, `mdfind`, `qlmanage`, `pbcopy`, `pbpaste`, `brctl`,
  `fileproviderctl`, `shortcuts`, `open`, `osascript`, `launchctl`, `docker`, `ollama`, `swift`,
  `xcrun`, `xcodebuild`, `sandbox-exec`, `gcloud`, `gsutil`, `bq`, `aws`, `az`, `claude`, `codex`
  or `muse`;
- it runs the `synthesis` command or a script of the installed release, and nothing beside it on
  the line could write: `synthesis handoff` and `synthesis sessions` write the sealed archive; or
- this chat has run the same command inside before. The guard sends any other back to be tried
  there first.

A chat is told this list at its start where the administrator file stands. The guard judges the
command by every other rule as it judges one inside: a send, a deploy or a deletion still waits
for its code. Such a command runs outside: made without the flag, it goes back before anyone is
asked, so that no approval is used up on a run the sandbox stops. A command the sandbox kept out
of the folders the approvals rest on does not run outside: nothing would stop it there. One it
kept out of the guard's or a harness's settings, a login job or a harness's program waits for a
code, as a write there by any other way does. Then Claude Code's own mode decides, as for any
command: auto mode's check judges it, and Manual mode asks the person.

Outside the sandbox only the guard's reading of the command protects the sealed folders, so run
inside what works there.

From 5.81.0 the managed settings open three things that everyday programs lacked in a pilot on
December 25, 2026: the hosts of GitHub and Bitbucket, by name; the macOS service that checks
certificates, without which `gh` and other programs written in Go trust no server; and the one
that lists processes. None of them writes a file for the shell. Data can leave through a named
host and, as Claude Code's documentation warns, through the certificate service: this sandbox
keeps a shell out of the sealed folders, and does not keep data in. The rest stays shut. An
administrator file installed before 5.81.0 opens none of the three until it is replaced, and
`synthesis doctor` names that step.

| In the sandbox | What to do |
|---|---|
| `gh`, and git over HTTPS to GitHub or Bitbucket | They work. For another host, name it in the command's `allowed_domains`, or answer Claude Code's question. |
| `gh run view --log` | Put `XDG_CACHE_HOME="$TMPDIR"` before it, since its cache lies outside the write area, and allow the log's host, which the refusal names. |
| Git over SSH, `ssh`, `dig` | They can fail: the sandbox hides most of `~/.ssh` and the key agent, and `ssh` and `dig` do not use its way out to the network. An HTTPS address for the repository works. |
| `git clone`, `git init` | They work in `$TMPDIR`, and can fail in a new folder beneath the session's own, where the sandbox protects `.git/config` and hooks. |
| `git push -u`, `git config`, `git remote set-url` | The push arrives, but the repository's `.git/config` can stay as it was, for the same reason. |
| `ps`, `top`, `crontab` | They do not start: run them outside. `pgrep -afl <words>` gives each process's number and command line, not its age or memory, and `uptime` the load. |
| `kill`, `pkill` of a job an earlier command started | Refused inside: each command has a sandbox of its own. Start the job with the Bash tool's `run_in_background` and stop it with `TaskStop`, or run the line outside. |
| `mktemp` | It fails without a path, because it writes in a folder of macOS's own. `mktemp "$TMPDIR/x.XXXXXX"` works. |
| `textutil`, `sips` | They fail when they write a file, for the same reason. `cupsfilter` makes a PDF of a text, and a Python or Node library makes a Word document or a picture. |
| `uv`, and any tool whose cache lies outside the write area | Point the cache into `$TMPDIR`: `UV_CACHE_DIR="$TMPDIR/uv"`. |
| A program that listens on a port, or talks to one on this computer | Refused, a test that starts a local server among them. A connector may answer on a local port with no sign-in, and would then act for the shell with full access. |
| `open`, `osascript`, a job started through `launchctl`, Docker, Xcode's tools and the iOS Simulator, `swift build` | Run them outside: each has a program there act for the shell, or needs a sandbox or services of its own. `launchctl print gui/$UID` lists the jobs inside. |
| `synthesis doctor` | It works. From 5.81.2 FileVault, the firewall, Muse's approval of the hooks and Codex's skill catalog read as `unknown` there, since the sandbox can hide them. That is no fault: a run in Terminal tells, and so does each update. |
| `mdfind` | It finds nothing and reports no error. Use `find`, or `git ls-files` in a repository. |
| `gcloud`, `aws`, `az` | They can say that nobody is signed in, or fail to start: the sandbox hides their saved sign-ins. Run them outside. |
| `/usr/bin/log`, `fileproviderctl`, `brctl`, `dscl` | They refuse to run in a sandbox. Run them outside. |
| A shell's write to iCloud Drive, or anywhere else outside the write area | Refused. The file tools can write there, except in a sealed folder. |

Never list a command in `excludedCommands`: that runs it outside every time, tried inside or not,
and `synthesis doctor --seal` names each entry as a fault.

### Working with Git in the sandbox

Use `synthesis worktree create` for a linked checkout. It reports and omits
tracked `.claude/settings.json`, `.claude/settings.local.json` and `.mcp.json`
at any depth. The original checkout keeps its files. The first sparse checkout
can enable Git's per-worktree configuration in the shared repository. Check
with the repository owner before changing shared settings.

An existing checkout can handle edits and commits even when the sandbox
blocks Git from creating its disabled example hooks. For a new repository,
[workspace setup](new-mac.md#git-in-a-mac-sandbox) checks the installed
launchers and the global and effective Git hook paths. It can omit the
examples from a recognized default template. A custom template or an
unverified configuration keeps Git's normal behavior. Test initialization
and cloning separately. Keep an interrupted directory and report which
step stopped. Direct Git commands still use their own templates.

Before updating a shared checkout, Synthesis checks for changes to the reserved
paths. If a change needs review, the checkout stays on its original commit.
Plain Git commands have no such preflight. A blocked write can leave the branch
and files disagreeing. Check both before resuming work.

## The runtime, the commit check and the CLI

Setup installs the runtime from the checkout to `~/.synthesis/v5/current`, with the
stable hook at `~/.synthesis/v5/bin/synthesis-hook` (a harness's SessionStart installs it
only into a home no runtime has been in, and never moves an installed one, since 5.24.0).
Over an installed runtime the install waits for the principal's code (`--session` names the
session he types it in, from his own terminal), unless it would change nothing: where
`current` is already the release setup installs (its hash computed from the staged copy,
never one the folder names, and every file, its HASH record, each launcher and day-end copy
a regular executable file of its own as install writes it, and git's hooks already pointed
where `--git-hooks` asks for them), the step prints `synthesis runtime <hash> unchanged, and
no code asked: …` and moves nothing (A48). On the code, a release folder that differs is
rebuilt from the staged copy, the old one kept in `~/.synthesis/v5/archive`. It links
`~/.local/bin/synthesis` to `~/.synthesis/v5/bin/synthesis` only when that name is free; another install's launcher
is left alone and setup says to put `~/.synthesis/v5/bin` first on PATH.

The commit check (secrets, unapproved disclosures, other sessions' claims) runs for every
repository only with `--git-hooks` or a yes to setup's question: it points the global
`core.hooksPath` at `~/.synthesis/v5/git-hooks`. The value it replaces is recorded and
named in the output, because git stops running hooks from the old path; uninstall
restores it unless the person changed it since. Each repository's own
`.githooks/pre-commit` and `.git/hooks/pre-commit` still run after the check.

## The day-end launcher and nudge

Every install copies the rituals skill's `day-end` launcher and `day-end-nudge.sh` into
`~/.synthesis/v5/bin/`, so they ride each release beside the runtime the nudge reads.
`--day-end [auto|codex|claude]` then links `~/.local/bin/day-end` to that copy (a real
file at that name is refused, never replaced), records which agent the launcher opens
(`~/.synthesis/v5/agent-cli`, which names the program the launcher runs with full access, so
an agent's write of it by hand waits for the principal's code, H9), and writes the LaunchAgent
`~/Library/LaunchAgents/com.synthesis.day-end-nudge.plist`, which runs the installed nudge
at 16:55 on weekdays (the evening banner, the critical-deadline alert, and a fixed banner
when a harness's guard has not been seen to run since the doctor, within a day, found its
hooks waiting for approval, or when nothing has looked since synthesis was last updated),
with the folders the install was made with (as the hourly copy
below). It writes `~/Library/Logs/synthesis/com.synthesis.day-end-nudge.log`. An older
schedule under that label is archived first and unloaded;
the new one is loaded with `launchctl bootstrap`, or only written with `--no-launchctl`.
The banner text is generic and fixed (others see banners on screen-shares). Uninstall
unloads and removes only a schedule and a link that point at this install's copies: a
schedule is this install's when the program its line runs is this install's nudge, the
whole path (see the next section).

## The hourly copy of session transcripts

`--sessions-export` writes the LaunchAgent `~/Library/LaunchAgents/com.synthesis.sessions-export.plist`, which
runs the installed `synthesis sessions export --all --scheduled` and then `synthesis sessions sync` every hour and
at login, through a login shell so git finds the person's credentials. It writes
`~/Library/Logs/synthesis/com.synthesis.sessions-export.log`. launchd opens a job's log with the account's full
access, through any link, so neither schedule logs in `/tmp`, where a sandboxed chat's shell can put one; a schedule
written before 5.78.0 does until this command writes it again, and `synthesis doctor` says so. The scheduled export then fetches each knowledge root and sessions repo,
never merging (config `scheduled_fetch: false` turns it off). `--scheduled` marks the run as the schedule's own: `synthesis doctor`
knows the schedule by that mark, and fails a loaded schedule that has made no run of its own in a day, since
launchd runs what it loaded and a file replaced since does not show there.
The sync runs whatever the export's exit status: an export that could not copy something exits 1, and what it
did copy still reaches the sessions repos.
The job runs with the folders the install was made with: each of `SYNTHESIS_HOME`, `CLAUDE_CONFIG_DIR`, `CODEX_HOME`
and `XDG_DATA_HOME` that was set when the schedule was installed is set again in the job, after the login shell's
own, so the job reads the transcripts and writes the archive of the install whose command it runs. One that was
not set is left to the login shell. After moving any of those folders, run the command again. The weekday nudge's
job carries them the same way.
One label holds one schedule: another install's schedule under that label is archived first
(`<synthesis home>/archive/<time>/`, and the setup says where), since its hourly copy stops when this one
replaces it; this install's own older schedule is replaced in place. Whichever was loaded is unloaded first;
`--no-launchctl` writes the file without loading it.
`synthesis doctor` then checks that the schedule is loaded, that it is this install's and that an export
finished within a day. Uninstall unloads and removes only a schedule that is this install's. A schedule is this
install's when every command it runs is: the program each command of its line runs is this install's `synthesis`,
the whole path. A schedule whose command only ends or begins like that path, that hands the path to another
program (`echo`, `env`, a shell's words) or sets it as a variable, that runs another program beside it, or whose
file cannot be read, is not this install's. The setup and the doctor ask the same test (`install.runs_only` in the
plugin's core). Uninstall keeps such a schedule and says so. The doctor fails on it, since this home's stamp can
be fresh from its own sessions while the label's one schedule copies for another install: it names the program
the schedule runs and this install's command, and running `--sessions-export` again puts this install's schedule
back, setting the other aside. Without the schedule, transcripts are copied only when a session runs resume,
handoff or a ritual.

## Chats on another Mac

`python3 "$S" macs --name Home`, once on each of the person's Macs, lets the chats on them see and message each other. What
that gives, and its limits, are in
[chats-across-macs.md](../../synthesis-machine-sync/references/chats-across-macs.md).

- **`--name`** is what the other Macs' chats write after the `@`: letters, digits and hyphens. A name that another Mac
  has is refused.
- **`--through <workspace>=<address>,…`** names the private repository that carries each workspace's messages, over HTTPS
  or SSH. Use the same ones on each Mac. Without it they are the repositories that keep this Mac's agent conversations
  (config `sessions_repos`). The first one named also carries for a chat that works in none of these workspaces.
- **Setup reads each repository first.** One that git cannot read or that anyone can read is refused, and so is an
  address with a password in it. Nothing is kept then.
- **It writes two files:** the name and the addresses in `~/.synthesis/v5/install/macs.json`, and the LaunchAgent
  `~/Library/LaunchAgents/com.synthesis.carry.plist`. That one runs the installed `synthesis carry` at login, once a
  minute, and as soon as a chat leaves a message. It writes `~/Library/Logs/synthesis/com.synthesis.carry.log`, a line
  only when it carried something or began to fail.
- **It then waits for the first look** and prints what that found: `macs: the first look read every one of them.` and the
  chats on the other Macs. A look that fails is said with git's own words. It runs with none of the shell's settings, so
  a repository that a terminal can read may still ask it to sign in. For GitHub, `gh auth login` and then
  `gh auth setup-git` settle that; run this command again after them.
- **macOS shows a notice** that `synthesis` can run in the background, and lists it in System Settings, under Login Items
  & Extensions. Messages stop while it is off there.
- **An agent's run of this command waits for the person's code.** Run again with no options, it keeps the name and the
  addresses and loads the schedule anew. `--dry-run` says what it would do. `--no-launchctl` writes the schedule without
  loading it.
- **`--remove`** carries what is left, takes this Mac off the others' lists, and removes the setting and this install's
  own schedule. Uninstall does the same.

## First config

On a fresh install (an empty `~/.synthesis/v5/config.json`), the interactive run asks two
questions and writes the answers: the knowledge repositories to read (blank finds
`~/workspaces/*/ai-knowledge-*`) and words or phrases never to send. Home paths are
written as `~`. Without config, every send or draft still asks for the person's approval
of the exact text, and deploys need approval too; no guard silently blocks. An
unreadable config makes the send and deploy guards, and every MCP tool that may write,
block until it is fixed; setup names the file and says the send guard blocks.

## Hook trust stays with the person

Run `synthesis doctor` on the Mac you installed to see which hooks need your approval.

**Codex.** Open Settings > Hooks (`/hooks` in the terminal) and approve each Synthesis
hook. Codex remembers the four user-level hook definitions across ordinary Synthesis
updates. A change to a definition or to how Codex computes its hash can require fresh
approval. The next section explains why setup declares the hooks in Codex's own file.

**Muse.** Setup checks the installed plugin after each update. If all four hooks
are trusted and enabled, you have no approval to repeat. If Muse requests review,
open `/plugins` in Muse, choose Installed, select the Synthesis plugin and open
Runtime. Review each pending hook there. Start a new Muse session after approval.
If setup cannot verify trust, check the Runtime panel and run `synthesis doctor`
on that Mac before relying on the hooks.

Running `muse plugins approve synthesis-skills` in Terminal grants trust to the
plugin's current runtime capabilities as soon as you press Return. For a collections
install, use `muse plugins approve synthesis-skills-core`.
Muse includes the installed package's contents in its trust decision. Even a skills-only
edit can make it ask again on the next plugin update. Setup leaves that decision to you.
[Muse's approval command](https://meta-models.github.io/muse-code-sdk/1.4/guides/plugins/reference/cli/#approve-and-reject)

**DeepSeek Harness, OpenCode and Antigravity** ask for no approval of the hooks.

## Codex runs the guard from its own hooks file

Codex keeps a hook declared in its own `hooks.json`, beside `config.toml`, trusted by its
declaration alone, also when the script it runs changes (codex-rs hooks discovery; probed on
Codex 0.167, 2026-11-13 and 14). All four synthesis hooks run one stable path,
`~/.synthesis/v5/bin/synthesis-hook`, which each release updates, so declared there they are
approved once and stay approved through every release that leaves the declaration, and how
Codex hashes it, as they are. The plugin's own copies were the opposite: Codex fingerprints
the whole plugin folder with each approval, so every release left them waiting, and between
a release and the approval Codex ran no send guard, deploy guard, reply check or
session-start context (six times on 2026-11-13). Codex's Hooks panel then listed the
plugin's four copies, needing review and switched off, beside the user-level ones that ran,
and on a default install those copies were the only ones (A47, 2026-12-02).

So the plugin ships no hook to Codex. Its Codex manifest, `.codex-plugin/plugin.json`, says
`"hooks": {}`: a `hooks` value there replaces Codex's reading of the plugin's
`hooks/hooks.json`, and an object with no events gives no plugin hook at all, where null,
`[]` and `""` would fall back to the file (codex-rs core-plugins, 0.150 to 0.173). The
collections' core says the same. Claude Code, which reads `hooks/hooks.json` by its place,
and Muse, which reads its own manifest, are unchanged. The user-level declaration is the
only copy of the guard in Codex, and setup writes it for every Codex install, with no option:

- `setup.py codex-hooks --plugin-root <a Codex plugin folder>` makes that declaration, with the
  `config.toml` cleanup that goes with it, from that folder's `hooks/hooks.json`: a release runs the installed runtime's own copy of it once
  the runtime is installed, in a process of its own (A56), and a refusal exits 1 with setup's
  reason, which the release names.
- `setup.py plugin` (or with no command) declares the plugin's four events in
  `$CODEX_HOME/hooks.json` (`~/.codex/hooks.json` when `CODEX_HOME` is unset), once the
  runtime those hooks run is in place: setup installs the runtime before any harness's
  plugin, and where `~/.synthesis/v5/bin/synthesis-hook` is still missing it declares
  nothing and says so, since a declaration that runs a missing hook holds every guarded call
  in Codex (5.21.1). Each group is as the plugin's `hooks/hooks.json` writes it, its matcher,
  timeout and `"onFailure": "block"` included, each command the plugin's own where it runs
  the stable hook as its program, and the session start the stable hook alone: the plugin's
  runs a wrapper that hands the stable hook the plugin's folder, so that a first run can
  install the runtime, and setup has installed it by then. The guard's command ends so that
  a stable hook that cannot start or crashes is exit 2 with one line of reason, which Codex
  blocks on (5.21.0).
- Setup's groups go after the person's own for the same event, and the person's hooks stay
  as they are. An event the person already declares with the stable hook (as the program its
  command runs, not a mention) is kept as written and not declared twice where theirs runs as
  the plugin's declaration: the same group and command, the hook's path spelled as `sh`
  finds it (`$HOME` or `${HOME}`, bare or in double quotes, or a bare `~`), and the guard's
  command with its fail-closed tail (5.21.1): without it, a missing runtime exits 127, which
  Codex lets through. One without the tail, one narrower than the plugin's, or one that does
  anything else with the guard's answer (sends it to `/dev/null`, ends `|| true`, runs it in
  the background) is kept as written, and setup declares its own beside it, since no copy of
  the plugin's guards the rest; a path `sh` never finds (`"~/…"`, `'$HOME/…'`) runs no hook,
  so setup declares its own beside it too. Wherever an event runs twice, setup names it and
  the cost: a call both copies judge is held even once approved, since one copy spends the
  approval and the other asks again; edit or remove yours. Setup records the groups it wrote
  (`~/.synthesis/v5/install/codex-user-hooks.json`) and treats only those as its own.
- It takes out of `config.toml` what synthesis kept there for the plugin's own copies, which
  nothing reads now: each `[hooks.state."synthesis-skills@synthesis-engineering:hooks/hooks.json:…"]`
  table (and the core's, `synthesis-skills-core@synthesis-collections:…`), with the switch an
  older setup marked `# synthesis-setup: codex-user-hooks`, the approvals Codex recorded for
  those copies and older unmarked ones, however a key is spelled (a dotted key, a key under
  `[hooks]` or `[hooks.state]`). It moves the fingerprint Codex pinned for those copies in
  `~/.codex/.hook-trust/` to `~/.synthesis/v5/backups/`. Comments, the person's own settings
  and hooks, other plugins' state and every approval of a user-level hook stay. Setup reads
  its edit back before it writes: one that would change anything else, or leave a file Codex
  refuses, changes nothing.
- It says to approve the four once in Codex's Settings > Hooks; that stays the person's to
  do. Codex asks again only when a release changes a declaration, or an upgrade changes how
  Codex hashes one: from 0.173.0-alpha.3 Codex's trust hash covers a hook's `onFailure`,
  which the guard carries to stay fail-closed, so the first Codex at or past it asks for the
  guard once more (A54), and the doctor says so. Setup asks the Codex it installed into for
  its version and says by it whether a changed declaration keeps the approval Codex holds;
  where it cannot tell, it says to approve again where Codex asks.

The doctor also checks Codex registered in VS Code, Insiders, VSCodium, Cursor and Windsurf.
It reads the native CLI version inside the editor's installed extension without running the extension.
The editor's extension version and its bundled Codex CLI have separate version numbers. A missing or
unrecognized package is reported as unknown. A standalone Codex command is needed to check plugin
installation. When every identified client predates the newer hook schema, the doctor can report
which declarations need correcting before an upgrade while checking those clients' current approvals.

A rerun changes nothing. Each of these stops it before anything is written: a `hooks.json`
Codex would not read (not JSON, a top-level key other than `hooks` and `description`, a hook of
a type Codex does not know, an `onFailure` other than `continue` or `block`); a plugin whose
Codex manifest does not say `"hooks": {}`, which a marketplace pinned to an earlier release
keeps (Codex would run its copies beside the declaration, each call twice, so setup keeps their
state too; a ref other than `stable` or `main` it names, with `--ref stable` to move it, and on
those it says the plugin predates this release and names the two Codex commands that bring it
current); and the runtime missing. The declaration is written on its own, `hooks.json` and setup's record of
it, and a write of it that fails puts back what was written. The cleanup comes after it and
never takes it back (review round 1 of A47, S3): a `config.toml` that is not UTF-8 text or does
not parse, hook state held as an inline table (`hooks = {...}`, `state = {...}`), an edit that
would not parse once composed or would change more than synthesis's entries (setup reads it
back with its strict reader, and with Python's own `tomllib` where Python has it), and a file
that changed while setup was editing it, say Codex recording an approval, each leave
`config.toml` as it is, and a cleanup write that fails puts back what it wrote; setup says
which, and that the declaration stands, so a release counts the guard declared. Each file is
copied to `~/.synthesis/v5/backups/` before a change. A symlinked file is written through to
its target, a file keeps its mode (a new one is 0600), no temporary file outlives a failure,
and both files keep their line endings. Setup's `plugin` command and the release script keep
the declaration in step with the plugin Codex holds after each install or update: a release
that changes the plugin's `hooks/hooks.json` (5.13.0 added `shell_command` to the shell hook's
matcher) changes the user-level copy in its place, and Codex asks once for the changed
declaration. The release declares it after it installs the runtime, which a new Mac does not
have before.

`setup.py uninstall` takes the groups setup recorded out of `hooks.json`, and the file where
setup created it and nothing else is left, before it removes the runtime those hooks run: if
it cannot, uninstall removes nothing and exits 1. While a hook of the person's own in that
file runs the stable hook, uninstall removes nothing at all, names those events and exits 1:
without the runtime, Codex would hold every guarded call, and nothing inside Codex could put
it back (5.21.1). `synthesis uninstall`, which does not read setup's record, refuses the same
way while anything in that file runs the stable hook, and names `setup.py uninstall`.
Approvals Codex recorded stay, as Codex's own.

What this gives up is Codex's second look at a hook whose code changed. With a plugin's own
hooks, Codex asks again whenever a release changes what they run, which protects anyone
installing someone else's plugin from an update they did not look at. With the user-level
declaration, one approval covers whatever a later release puts at the stable path, which
only the runtime's install changes, on the principal's code or from the release launcher's
verified clone. A Codex session's start hands the stable hook no plugin folder, since a
user-level hook has none to name, so it installs no runtime and names no newer plugin: setup
installs the runtime before it declares the hooks.

`synthesis doctor`'s `codex hook trust` line requires the installed plugin's Codex manifest
to say `"hooks": {}`, and each of the four events declared in Codex's own `hooks.json` as the
plugin declares it, once, enabled, and trusted under the hash the installed Codex computes.
Codex keys each by `hooks.json`'s path under its home's real path, then the event, group and
place; the doctor asks each Codex on the Mac its version, all at once, waiting up to 10
seconds (the probe that finds Codex waits 2), and Codexes on both sides of 0.173.0-alpha.3
cannot share one approval of the guard, which it names as a fault. A manifest that would load
the plugin's copies, a `hooks.json` Codex reads none of or that is not there, an event
declared nowhere, twice or unlike the plugin's (setup's own mended by running setup again,
the person's by editing or removing it) and hook state held as an inline table are faults,
not approvals the person gives, and are judged before any version (review round 1, S1). A
missing declaration names the plugin step for Codex exactly, with `--collections` and the
collections held where the core carries the guard. An approval given before an upgrade to a
Codex that hashes `onFailure` is named as such, with its one new approval in Settings >
Hooks. A Codex that names no version, or a build from source, which says 0.0.0, has each
approval judged by both hashes: a problem both find fails the line, and it is `unknown` only
where the two disagree. While the line is ok it names what `config.toml` still keeps for the
plugin's old copies, which nothing reads, and what takes it out: setup's next run, which a
release after this one makes too, or, where setup's last cleanup was refused, the reason setup
kept in its record, and that taking them out by hand, or setup once that no longer holds, does.

**Upgrading from 5.40.0 or earlier.** Codex reinstalls the plugins of its git marketplaces at
its start (core-plugins `PluginGitMode::Automatic` with `ForceReinstall`, seen at
0.171.0-alpha.13.2), so once this release is on stable a Codex whose only guard was the
plugin's copies, the default before it, runs no synthesis hook until the plugin step
declares the four in its own `hooks.json`. Every Codex install made before this release runs
it once:

```bash
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin --clients codex
```

A collections install adds `--collections` with the collections it holds, `core` among them.
Then approve the four once in Codex's Settings > Hooks. Until the step runs, the doctor fails
`codex hook trust`: this release's names this command, and 5.40.0's, installed until the step
replaces it, asks for approvals of the plugin's copies, which Codex no longer lists; the step
answers both. Where 5.40.0's setup had declared them in `hooks.json`, by the option it then
offered, that declaration is this release's, and Codex keeps running it with its approval. Over
an installed runtime the step's move of the runtime waits for the principal's code; it declares
the four all the same, from the plugin Codex holds, and they run the runtime installed now until
the code is typed and the step run again (review round 2 of A47). It does nothing else until
then: no plugin installed in any harness, which would leave one newer than the runtime and have
Muse ask for its approval again, and no other setting, the old copies' entries included. A
plugin Codex has not yet upgraded, which still loads its own hooks, is refused as ever, and its
copies stay the guard. A home no runtime has run in gets none declared until the runtime is in
place.

## Restart, verify, uninstall

- Restart each harness after setup: a client restart reloads hooks and skills without
  a new conversation (lesson 2026-08-17), so the person can resume where they were.
- `synthesis doctor` then reports every part; `synthesis doctor --latest` also compares
  with the published release.
- `setup.py uninstall [--dry-run]` removes the plugin with each harness's own command
  (`claude plugin uninstall … --yes`, `codex plugin remove …`, `muse plugins remove …`), takes the two links out of OpenCode's folder and its own entries out of OpenCode's and Antigravity's settings,
  takes out the hooks setup declared in Codex's own `hooks.json` (above; it refuses,
  removing nothing, while a hook of the person's there runs the runtime), restores `core.hooksPath`, removes only files the install wrote that are
  unedited, and keeps `config.json` and `state/` (settings, board, approvals), saying
  what it kept.

## A newer release

Synthesis looks for a newer release by itself, once a day on each Mac, and no session waits for it. A session start
reads only what the last check kept (`~/.synthesis/v5/state/update.json`). When that is a day old, it starts the check
in the background: one `git ls-remote --tags --refs` of the public repository, with no credentials, for five seconds
at most. A check that fails or is slow changes nothing; `synthesis doctor` shows it on its `release check` line, with
the reason and the release read before it. A synthesis home in a temporary folder, a trial's or a test's, starts no
check.

While GitHub has a release newer than the installed runtime, the first prompt you type each day in Claude Code, Codex, Muse or OpenCode has that chat offer you the update at the end of its reply: "synthesis 5.66.0 is out, and this Mac runs
5.65.0. Want me to update it?" On your yes it runs `synthesis update`, which asks GitHub again, and then the line that
prints. Nothing installs by itself.

The offer counts once a reply has made it. Until then, the next prompt you type, in any chat, carries it. A prompt
nobody typed carries none and uses none up: a scheduled task's, a background task's report, a run of `claude -p` or
`codex exec`, a thread an app starts for itself. A DeepSeek or Antigravity chat makes none, since its sandbox refuses an install's writes.

`synthesis update` asks GitHub at once and prints the installed version, the latest release and the one line that
installs it:

```text
installed: 5.65.0
latest release: 5.66.0
to update, run this line alone: ~/.synthesis/v5/bin/synthesis-release --install-only --tag v5.66.0
if it refuses, run this one in your own terminal: curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin
```

In a terminal it then asks `Install 5.66.0 now? [y/N]` and on yes runs that line; anywhere else, an agent's shell
included, it only prints. The line is the release launcher's: it installs the tag in every harness on the Mac but DeepSeek Harness, and the runtime from a fresh clone of the tag. An agent that runs it alone on its line in a session needs no code. Started any other
way, from `synthesis update` in a terminal included, its runtime step waits for the person's code, typed in a session;
the launcher says what to type, and the same line run again then finishes.

An update runs no tests on your Mac and asks GitHub nothing about them, so it needs neither `gh` nor a GitHub account.
A release passes its tests before it is published, and the line installs what the repository's `main` and `stable`
branches hold, as a first install does. What it checks is your Mac: that each harness's files are the release's, and
that `synthesis doctor` finds nothing wrong. A Mac on 5.81.0 or older still updates with its own older launcher, which
asks about the tests with `gh` one last time; if it refuses, run the second line that `synthesis update` prints.

The launcher installs the whole set. Where collections are installed, or where no launcher is, the line is the
onboarding update instead, for the person to run in their own terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin
```

It fetches the release into `~/.synthesis/v5/source` and leaves that checkout detached, so `git pull` there fails;
rerun `onboard.sh` to update a clean source checkout. `synthesis doctor --latest` says whether a newer release exists.
The offer names the same line as `synthesis update`, for when that cannot reach GitHub. Under the launcher's line
`synthesis update` always prints the onboarding one, in case the launcher refuses.

`"update_check": false` in `~/.synthesis/v5/config.json` turns the daily check and the offer off;
`synthesis update` still asks when it is run. In an organization's workspace, rerunning the organization install stays
the update of the workspace's instructions and skills: `synthesis update` covers the synthesis release alone.

## DeepSeek Harness, only when asked (`setup.py dsh`)

synthesis claims protection in DeepSeek Harness (`dsh`) only as far as its adapter's live run passed
(`docs/runtime-integration.md`, What synthesis claims in DeepSeek Harness): setup's lines say what is installed, and
one of them says, in the doctor's words and from the doctor's own `dsh plugin` and `dsh record` lines, whether that
claim is in force for it. Setup never installs it on its own;
`setup.py dsh` does, and only:

1. Reads the selected command's `dsh --version`. An explicit `SYNTHESIS_DSH_BIN` selects the command.
   With an initialized desktop profile on a Mac, setup prefers the command bundled in the app
   (`/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh`). Quit DeepSeek Desktop before
   installing or removing its plugins. The standalone npm command can manage the web profile. A release
   outside the line the adapter declares in `engines.dsh` (`>=0.3.0-rc.4 <0.3.1-0`) is refused before anything changes.
2. Builds the adapter bundle from the plugin folder: `.dsh-plugin/` (its tests left out), synthesis's skills and both
   licenses, packed as npm packs a tarball, with `tarfile`, so the same files give the same bytes.
3. On a repeat, checks the recorded version, enabled profiles, retained archive, installed files and home settings.
   An exact match finishes with a readback. A change needs the principal's code for that bundle, home and set of profiles.
4. Installs it into the `desktop` and `web` profiles that are here, and no other, with
   `dsh plugin --profile <p> add <tarball>` (dsh hands that to pnpm, which must be on `PATH`), the tarball kept in the
   sealed install folder where the profile's dependency points. Setup verifies the native registration and the files at
   `$DSH_HOME/profiles/<p>/node_modules/synthesis-skills-dsh/`. During an upgrade, a working profile stays available
   if another fails. Setup reports each profile's state. A new authorized run can finish the missing update. If a first
   installation began with empty profiles, setup tries to remove its additions and reports anything left. The completion
   record advances only after the selected profiles and archive verify.
5. Keeps the adapter's row on in `$DSH_HOME/cordis.patch.yml`, a marked block after the file's own rows (or in place of an
   empty `[]`): that file outranks each profile's own `cordis.patch.yml`, which dsh's `plugin_manager` tool writes. A
   profile's own patch is never edited, and a home patch of another form stops setup, naming the lines to add.
6. Records dsh's home, its sessions root (the only folder the hook reads a dsh log in), the profiles, the version and the
   files' digest in `install/registrations.json`, where the doctor reads them.

Then restart the DeepSeek Harness app, and any `dsh web`: a running profile keeps the bundles it started with.
`setup.py dsh --dry-run` says what it would do and changes nothing. `setup.py dsh --remove` takes the adapter out of each
profile with `dsh plugin --profile <p> remove synthesis-skills-dsh`, its block out of the home patch (the file too, where
setup made it and nothing else is left) and the record, on the principal's code. `setup.py uninstall` stops, removing
nothing, while the adapter is installed, since it runs the runtime the uninstall takes away. A release installs it only
with `--dsh`, from its own clone, through the same steps and the same code.

What the principal decides in dsh itself: its model key; whether it uploads session logs to DeepSeek (Settings, General:
on by default with the official API); whether dsh keeps loading `~/.agents/skills` before the adapter is in place; and
keeping its `workspace-write` default, since full access voids approvals there. The doctor reports each.

### Trying DeepSeek Web in a disposable workspace

Before entering a test prompt, check which directory the Web session will use. DeepSeek Harness creates its first
default workspace under the **Web host's** Documents directory. This can be on a different machine from the browser.
On macOS, a Web process launched with a temporary home and working directory can still use the account's real Documents
folder. For an interactive trial, pick an empty test directory on the host, open the chat in that workspace and confirm
the path in the session.

For an automated first launch in a fresh test profile, add this row to its patch. Replace the example path with the
absolute path to a disposable directory on the host.

```yaml
- id: workspace-controller
  config:
    documentsDirectory: /absolute/path/to/test-documents
```

Inspect the composed profile with `dsh --profile web --patch trial.yml --dump-config`. An eligible first launch creates
`deepseek-harness/default-workspace` under the configured directory. An existing profile keeps its registered default
when this setting changes. Check the selected workspace and the new session's working directory before sharing a file
with a model. Skill discovery, log uploads and the model account each have their own settings.
[DeepSeek's first-workspace behavior](https://github.com/deepseek-ai/deepseek-harness/blob/22a53e17f6b4c38096bfa655da76c46f2f9887b3/packages/api/workspace-controller/README.md#first-use-workspace)

After reopening a chat, enter `/synthesis-workspace` in the Web or desktop chat composer. The reply tells you
whether the current folder matches the chat’s starting folder. In workspace-write mode it also compares the
current folder with the primary writable folder and counts any additional writable folders the policy lists.
Folder names stay out of the command result. The command uses no model credit and leaves the workspace and
permissions as they are. Use the client’s workspace controls to select another folder.

## Coming from the starter edition (Codex)

OpenAI's plugin directory lists a starter edition, `synthesis-skills-starter`: the method skills
that are safe without the guard, and no hooks (synthesis-skills-manager's
references/directory-package.md). Every skill in it is also in synthesis, so after Codex's install
setup looks for a copy in Codex's plugin cache, and only then reads Codex's whole plugin list. A
copy whose every skill the install holds (the whole set, or the core and the collections picked) is
removed, since each skill would otherwise load twice: `codex: removed the starter edition (<id>):
synthesis holds all N of its skills, which beside it would load twice`. A copy with a skill in no
collection installed stays, and the line names those skills and how to replace it: add the
collections that hold them with `--collections`, or `codex plugin remove <id>`. `--dry-run` says
`would remove`; a removal that fails fails the run.

## Pick your collections (`--collections`)

The principal's ruling C8 (2026-11-20): someone may want only the Synthesis Writing skills, and
the core skills and the guards those need come with them; adding another collection later is
easy. So setup takes `--collections` with `plugin` or the full install:

```bash
python3 "$S" plugin --collections writing          # the writing collection, the core and the guard
python3 "$S" plugin --collections engineering      # later: adds engineering, keeps writing
python3 "$S" plugin                                # an update: keeps and updates the ones chosen
```

`onboard.sh` passes the same (`curl -fsSL .../onboard.sh | sh -s -- plugin --collections writing`).
The names are the collections file's: core, project-management, engineering, writing and
chief-of-staff, comma-separated; a name that is none of them is refused, with all five named,
before anything changes. With no `--collections` and none chosen before, the whole set stays
what setup installs. `--dry-run` lists the build, every harness command, the record and the
runtime, and writes nothing.

### The design: the core carries the guard

Each release builds the five collections with the skills manager's `build_collections.py` and
publishes them as the `collections` branch. The core collection (`synthesis-skills-core`) now
carries the whole set's guard as well as its skills: `hooks/hooks.json`, which Claude Code reads
by its place (the core's Codex manifest declares no hooks, as the whole set's does, so Codex loads
none from it: A47); the hooks Muse's manifest registers, with their scripts; and the runtime
those hooks run, exactly what the runtime's install takes (`install.takes`: the runtime package,
the scripts of each skill it keeps at a stable path, and the CHANGELOG), every byte the whole
set's. Its runtime therefore hashes as the whole set's, so the doctor's package check holds a
collections install to the runtime as it holds the whole set, and a first session start can
install the runtime from the core's own folder. The other four hold no hook; each depends on the
core. The build refuses a core that does not hold the guard as the whole set holds it, and a hook
in any other collection.

Setup builds the same five folders from the files git tracks in its own checkout
(`~/.synthesis/v5/source`, or the git checkout it runs from; a copy that is no git checkout is
refused) into `~/.synthesis/v5/install/collections`, checked before anything changes: a
build that fails its check, or whose core lacks a hook, a hook script or the runtime's hook entry,
installs nothing. The folder is inside the sealed install folder because Claude Code reads the
core's hooks there in place: the guard refuses a file tool's write there, and the guard's sandbox
denies it (`Edit(~/.synthesis/v5/install/**)`), as it denies the whole set's copy in Claude Code's
plugin cache (review round 1 of C8, B2: in `~/.synthesis/v5/collections` a Write could have emptied
the core's `hooks/hooks.json`). It installs the runtime first, as for the whole set, then the core and the chosen collections in every harness it finds except DeepSeek Harness, the core first (OpenCode and Antigravity get one copy that holds those skills alone), so a harness whose core does
not install gets no collection. The choice is recorded in
`~/.synthesis/v5/install/collections.json`: a later `setup.py plugin` keeps it, and `--collections`
adds to it. The collections installed are this checkout's release; `--ref` picks only the whole
set's.

### What each harness supports, and what setup runs

Probed with Claude Code 2.1.316 and Codex 0.169.1 in empty homes on 2026-11-20:

- **Claude Code** adds a folder as a marketplace: `claude plugin marketplace add
  ~/.synthesis/v5/install/collections`, then `claude plugin install synthesis-skills-core@synthesis-collections`
  and each collection. It installs a plugin's declared dependency with it (a collection names the
  core), runs an enabled plugin's hooks with no approval step, and reads a folder marketplace's
  plugin in place: its list names the folder (`readFromFolder`), `claude plugin update` says there
  is nothing to update, and edits there take effect at the next session start. So a rebuild of
  the folder is the update; setup runs `claude plugin marketplace update synthesis-collections`
  and installs only what the harness does not hold yet. Removing a marketplace uninstalls its
  plugins, so a `synthesis-collections` marketplace from elsewhere (the branch on GitHub) is
  removed, added again from the folder, and every collection it held installed again.
- **Codex** adds a local marketplace: `codex plugin marketplace add ~/.synthesis/v5/install/collections --json`,
  then `codex plugin add synthesis-skills-core@synthesis-collections` and each collection. It
  resolves no dependency, so the core is its own line; it copies the plugin into its cache at each
  `add`, so every run adds each again; and `codex plugin marketplace upgrade` refuses a local
  marketplace ("not configured as a Git marketplace"), so setup never runs it there. Codex
  loads no hook from the core, whose Codex manifest declares none, and setup declares the
  guard's four in Codex's own `hooks.json` from the core's `hooks/hooks.json`, as it does for
  the whole set, the only copy Codex runs (A47); the person approves them once in its Settings
  > Hooks. Codex is asked for the whole set's marketplace and the collections' only; its whole
  listing, which may fetch the remote catalog, only when neither shows the guard, since absent
  is said only from there.
- **Muse** installs each collection from its own folder of the build, `muse plugins install
  ~/.synthesis/v5/install/collections/<name> --json`, and records that folder; later runs refresh it
  and run `muse plugins update <plugin> --json`, as for the whole set's bundle. Muse names no
  marketplace for a plugin installed from a folder, so its records are known as the collections' by
  the five names in the collections file, never by how a name starts. Collections Muse holds from
  anywhere else are refused together, with the commands that remove them, the core last, so following
  them never leaves a collection without its guard. The core's hooks wait for
  `muse plugins approve synthesis-skills-core`. Muse was not run in these probes (its launcher
  updates itself and signs in first); its commands are the ones setup already runs for the whole
  set on every release, and the tests hold setup to them.

### One guard in each harness

A harness that holds the whole set has every collection already: `--collections` adds nothing
there, says so with the command that removes the whole set, and updates it as before. A core that
is installed but disabled is a guard that does not run: `--collections` stops in that harness before
anything is installed beside it and names how to enable it (`claude plugin enable
synthesis-skills-core@synthesis-collections`; in Codex, `enabled = true` under its
`[plugins."synthesis-skills-core@synthesis-collections"]` in `config.toml`; in Muse, its plugin
settings), and a core left disabled after an install is a failure. Setup never installs the whole
set beside the core: the whole set's install is refused where the listing shows the core, naming the
command that updates the collections. The doctor holds the core to every check it holds the whole
set to (installed and enabled, its bytes the runtime's, its hooks wired, approved where the harness
asks), and fails a harness that holds both, since each hook would run twice and a call both copies
judge is held even once approved, or a collection with no core.

`setup.py uninstall` takes the collections out of each harness too, the core last, with their
marketplace, the built folder and the record, before it removes the runtime. While a core it could
not remove is still installed, or a harness's plugin list (or Codex's collections listing) cannot be
read, so a guard may still be there, the runtime stays and uninstall exits 1, since that guard's
hooks would hold every guarded call without it.

### Without setup

The published branch holds the same folders, so each harness's own lines install a collection with
the guard: Claude Code brings the core as the collection's dependency, and the Codex and Muse lines
name it. For engineering:

- **Claude Code:** `claude plugin marketplace add synthesisengineering/synthesis-skills@collections`,
  then `claude plugin install synthesis-skills-engineering@synthesis-collections`.
- **Codex:** `codex plugin marketplace add synthesisengineering/synthesis-skills --ref collections`,
  then `codex plugin add synthesis-skills-core@synthesis-collections` and
  `codex plugin add synthesis-skills-engineering@synthesis-collections`.
- **Muse:** `muse plugins marketplace add synthesis-collections https://github.com/synthesisengineering/synthesis-skills.git#collections`
  (Muse names a branch after `#`), then `muse plugins install synthesis-skills-core@synthesis-collections`
  and `muse plugins install synthesis-skills-engineering@synthesis-collections`.

Codex then runs no synthesis hook until the guard's four are declared in its own `hooks.json`, which
setup writes, the core's Codex manifest declaring none (A47); name the collections installed:

```bash
curl -fsSL https://raw.githubusercontent.com/synthesisengineering/synthesis-skills/stable/onboard.sh | sh -s -- plugin --clients codex --collections core,engineering
```

A collections install made with 5.40.0 or earlier runs the same once, since Codex's update brings a
core that declares no hook to it. Then approve the core's hooks where the harness asks (Codex's
Settings > Hooks, `muse plugins approve synthesis-skills-core`). In Claude Code and Muse the first
session start installs the runtime from the core's folder where none is installed, as the whole
set's does; in Codex the plugin step installs it. The branch
follows the latest release, so this runtime moves only with `setup.py plugin` or the release script;
a session start never replaces one. To update after a release: in Claude Code, `claude plugin
marketplace update synthesis-collections`, then `claude plugin update` for the core and each
collection; in Codex, `codex plugin marketplace upgrade synthesis-collections`, then `codex plugin
add` for each again; in Muse 1.4.20, `muse plugins marketplace update synthesis-collections`, then
`muse plugins remove <plugin>` and `muse plugins install <plugin>@synthesis-collections` for each,
since `muse plugins update` refreshes from the snapshot it installed from (each run in isolated
harness homes on 2026-11-14). To move to the whole set, install it as above, then remove each
collection and the core, the core last, so that no hook runs twice: `claude plugin uninstall
<plugin>@synthesis-collections --yes`, `codex plugin remove <plugin>@synthesis-collections`, or
`muse plugins remove <plugin>`.
