# Inbox cleanup: architecture, workspace scoping and setup

Moved verbatim from the 1.6.2 SKILL.md; only link paths changed, apart from the v5 engine path (the architecture tree and setup steps 6 and 7; the 1.6.2 lines are in [preserved.md](preserved.md)).

Contents:
- Architecture: public engine, private rules, and what lives under ~/.synthesis/inbox-cleanup/
- Workspace scoping: the scopes.yaml contract, resolve_scope.py and its exit codes
- Setup: install the plugin, run the installer, configure accounts and rules, store the IMAP password, declare the principal, sanity-check

## Architecture: public engine, private rules

```
<synthesis-inbox-cleanup-root>/             ← public (this skill)
  ├── SKILL.md                             ← methodology + rules
  ├── scripts/                             ← Python + AppleScript engine
  ├── templates/                           ← starter manifests
  ├── references/                          ← deeper docs
  └── tests/poisoned/                      ← adversarial fixtures

~/.synthesis/inbox-cleanup/                 ← private (per-user, not in git)
  ├── config.yaml                          ← account list, host, user candidates (sealed)
  ├── rules.yaml                           ← sender rules, never_touch, subject_rules
  ├── scopes.yaml                          ← which accounts each workspace sweeps
  ├── impersonation.yaml                   ← the principal's names and exact addresses
  └── imap.secret                          ← optional credential fallback (sealed)

~/.synthesis/v5/current/skills/synthesis-inbox-cleanup/scripts/
                                           ← the engine at its stable path (v5 runtime)
```

The engine runs from the skill folder the agent loaded (`scripts/...`), or from its stable path above when something outside a session needs it: a private extension that imports `_lib.py`, or a scheduled job. The v5 runtime installs that path at session start and keeps it current across plugin updates, so nothing pins a client's versioned plugin cache (lesson 2026-08-27).

The engine reads its rules from `~/.synthesis/inbox-cleanup/rules.yaml`. The contents of that file — which senders to trash, which domains to never touch, which family-domain subject keywords to spare — is private user data. It never reaches the public repo. The engine is generic; the rules are yours.

A run opens only what it needs in that folder. Every script that reaches a mailbox reads `config.yaml`. Only the sweeps that resolve dispositions (plan, apply, tail and the census) read `rules.yaml`, on first use and before they connect, so a missing or broken manifest stops them before any mail is read, and a run that needs only the config, such as a scheduled purge, never opens it. `imap.secret` is read only when the Keychain gives no password, and only beside the config the engine loaded: the one `SYNTHESIS_INBOX_CONFIG` names, else `config.yaml` here.

`config.yaml` and `imap.secret` are sealed, since a scheduled purge reads them with full access: once the guard's sandbox is installed, no Claude Code session can write either, nor a Codex session while the synthesis home is the default `~/.synthesis/v5`. Muse's sandbox is not shown to seal them and OpenCode has none, so there the guard's hold is the only layer, and today it holds no write to these two files. Change them from your own terminal.

## Scheduled catch-all alias cleanup

The schedule uses the installed runtime copy of `icloud_catchall_alias_purge.py` and the sealed inbox config (the seal holds once the guard's sandbox is installed, as above). Configure your domains, spare recipients, exact alias allowlist, optional alias pattern and spare subject keywords in the config. Add any folders to report under `catchall.review_folders`. Run the program directly in its default dry-run mode and read what it lists before enabling a schedule: each address with its count, then the sender and subject of the first 60 messages per folder.

On macOS, the first command prints the proposed plist and the second compares the installed one with the current runtime. Both start the job's own program with `--check`, which reads the config as a scheduled run would and stops before any sign-in, so a config it cannot use is refused here and not every ten minutes. Neither changes anything:

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-inbox-cleanup/scripts/catchall_purge_agent.py" install --dry-run
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-inbox-cleanup/scripts/catchall_purge_agent.py" check
```

The same script with `install --yes` writes the plist and loads the schedule. A job that runs with no one asking waits for the principal’s code, as `uninstall --yes` does. The schedule itself runs the interpreter pinned by the runtime with `-I -S -B`. The first run starts on load, and subsequent runs start every ten minutes. The schedule passes `--apply` to move matching INBOX messages to Trash.

`check` also reads back the program, arguments and interval launchd loaded from the plist. Before replacing a loaded schedule, the installer checks the previous definition and saves a recovery copy. launchd may still be ending a run of the job when it is asked to take it out, so the installer waits up to 30 seconds until launchd lists the job no more; after that it stops and says to run `check` again in a minute. If loading the replacement fails, or launchd's account of a first install cannot be read, the installer puts back what was there before, the previous schedule or none. A failed recovery reports where to find the saved definition. `install` and `check` also name another launch agent in `~/Library/LaunchAgents` whose own words, or a script it is given by its full path, hold this program's name, such as an older one of your own: take that one out once the new one has run.

Each run logs its start and end, the messages moved or matched and the headers read per folder, and any error, in `~/Library/Logs/synthesis-inbox-cleanup/catchall-purge.log`; no address, sender or subject. `uninstall --yes` stops the schedule and moves its plist to the account Trash.

## Workspace scoping — inbox cleanup as a chief-of-staff duty (v1.5.0)

One person, many mailboxes, several working contexts. The morning ritual of a
**personal operations seat** should sweep every account the person owns; the
ritual of a **client-workspace seat** should touch only that workspace's
accounts — a client engagement's session has no business reading personal
mail, and the boundary should be mechanical, not remembered.

The contract lives in `~/.synthesis/inbox-cleanup/scopes.yaml`:

```yaml
version: 1
all_scope_workspaces: [personal]        # seats whose default is EVERYTHING
accounts:
  - address: you@example.com
    workspace: personal
    stack: icloud-imap
  - address: you@work.example.com
    workspace: acme
    stack: gmail
```

Resolution is by `scripts/resolve_scope.py --workspace <name>` (add `--json`
for rituals): an all-scope workspace resolves to every account; any other
workspace resolves to its own accounts only; `--all` overrides explicitly.
The caller **states its workspace** — rituals know where they run, and an
explicit argument beats environment sniffing that guesses wrong silently.

Guard contract: exit 0 resolved, 1 config defects, 2 unverifiable — and an
**unknown workspace is exit 2, never an empty list**, because a cleanup run
that resolves to zero accounts by typo must not look like a clean sweep.

Sweep results are reported per account against the resolved scope ("7 of 9
accounts in scope, 7 swept; 2 out of scope for this workspace"), so a partial
sweep is always distinguishable from a complete one.

## Setup

```bash
# 1. Install the native plugin in the client you use
codex plugin marketplace add synthesisengineering/synthesis-skills
codex plugin add synthesis-skills@synthesis-engineering

# Claude Code equivalent
claude plugin marketplace add synthesisengineering/synthesis-skills
claude plugin install synthesis-skills@synthesis-engineering

# 2. Run the installer — creates ~/.synthesis/inbox-cleanup/ with seed config + rules
"$HOME/.synthesis/v5/current/skills/synthesis-inbox-cleanup/scripts/install.sh"

# 3. Edit ~/.synthesis/inbox-cleanup/config.yaml — add your account(s)
# 4. Edit ~/.synthesis/inbox-cleanup/rules.yaml — start with the never_touch list

# 5. Store the IMAP app-specific password in the macOS Keychain
security add-generic-password -s inbox-cleanup-imap -a "$USER" -w
# (paste the password when prompted; never in shell history)

# 6. Declare the principal for the impersonation scan, then validate it (no mail is read)
cp <synthesis-inbox-cleanup-root>/templates/impersonation.example.yaml ~/.synthesis/inbox-cleanup/impersonation.yaml
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-inbox-cleanup/scripts/scan_impersonation.py" --check-config

# 7. Sanity-check from the stable runtime
python3 -s ~/.synthesis/v5/current/skills/synthesis-inbox-cleanup/scripts/icloud_census.py
```

The installer prints one line for each thing still missing: a CA bundle to verify IMAP with (certifi's or the system's own; see prompt-injection-defenses.md), the Keychain password, the engine's stable path, or an engine copy left by version 1.x under `~/.synthesis/inbox-cleanup/engine/` (anything still reading that copy runs old code; point it at the stable path and remove the folder). It never overwrites `config.yaml` or `rules.yaml`, and refuses a runtime root that is `/`, your home folder, a symlink or a file.

For Gmail and M365 setup details, see [`references/three-tool-stacks.md`](three-tool-stacks.md).
