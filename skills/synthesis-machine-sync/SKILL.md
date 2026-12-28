---
name: synthesis-machine-sync
description: "Move work between Macs, message a chat on another Mac, and bring a Mac in or out. Use to resume on another Mac, set one up or retire one."
license: "Apache-2.0"
depends_on: ["synthesis-mac-sync", "synthesis-daily-rituals"]
metadata:
  author: "Rajiv Pant"
  version: "2.1.1"
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
  format: v5
  category: chief-of-staff
---

# Machine Sync

Keep the principal's Macs working as one system. Work moves; processes do not. Git remotes
carry project records, code and each workspace's settings (its `.agents/` files, ritual settings
included), the iCloud sync folder carries personal config and credentials
(`synthesis-mac-sync`), and everything else is per Mac: each Mac has its own board, its own
sessions and its own claims.

## Binding rules

1. **Clean install only.** Never copy one Mac's `~/.synthesis`, board session files, harness caches or transcript caches onto another; shared state arrives only through its remote or the sync folder.
2. **Leave only when nothing claimed is stranded:** `synthesis handoff` per project, then the strand scan. Dirty, unpushed or upstream-less work means the move is not done, and nothing reports it ready.
3. **Arrive without overwriting:** never pull over uncommitted changes; list them and decide with the principal first.
4. **Resume from the records alone:** project files, git and this Mac's board. No step depends on which harness (Claude Code, Codex, Muse) picks the work up.
5. **Secrets travel only through the sync folder's sensitive files** (`chmod 600`), never through git, a board message, a log or a prompt.
6. **Synced config stays `~`-rooted;** a literal `/Users/<name>/` path breaks on the other Mac. Consumers expand `~` and `$HOME` when they load.
7. **A new Mac is protected before its first commit:** setup, config pull, then `synthesis doctor` healthy. A fresh Mac is where a scanner once failed open.
8. **Judge a move by `git log` and `git status`,** never by the absence of an error line: a refused commit can print nothing that looks like failure.
9. **Never ask the principal to carry words between Macs.** A chat on another Mac is messaged like one here, `synthesis msg <address>@<Mac> "<text>"`. Where that is not turned on, offer to turn it on.

## Contents

- **Procedure** (below): leave, arrive, a new Mac, retire a Mac. Read every time.
- [references/chats-across-macs.md](references/chats-across-macs.md): seeing and messaging the chats on another Mac: turning it on, addresses, what the sender learns, what wakes a chat, what travels, what to do when it fails. Read before the first message to another Mac, and when one does not arrive.
- `synthesis-mac-sync`'s [leaving-and-arriving.md](../synthesis-mac-sync/references/leaving-and-arriving.md): the same steps with the iCloud checks around them. Read when config also moved.
- [references/coverage-map.md](references/coverage-map.md): where every 1.0.0 rule lives now. [references/preserved.md](references/preserved.md): the retired fleet machinery and why, with the 1.0.0 SKILL.md verbatim. Read only to review the rewrite.

## Procedure

`<rituals>` is the runtime's copy of synthesis-daily-rituals, `$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals`.

**Leave this Mac.**

1. In each session that holds a project's claims: `synthesis handoff -m "<generic message>"`. It commits only the records inside that session's claims and publishes only that session's own commits, from a clean worktree of the upstream when the checkout holds other sessions' work or the upstream moved on; it refuses, with the list, when any of its own stays dirty or unpushed, and names the other sessions' work it leaves in place (`synthesis-project-management`, coordination.md, "Integration from a clean checkout").
2. Publish source work by explicit path under each repository's policy; fast-forward pushes only, no `--no-verify`, no force.
3. `python3 -s <rituals>/scripts/repo_state.py --discover ~/workspaces --fetch`. Resolve or name every DIRTY, DECISION, BLIND or UNREACHABLE repository.
4. If config changed, `brctl monitor --wait-uploaded -t 300 "$ICLOUD_BASE"` before writing the arrive note for the other Mac.
5. `synthesis release`.

**Arrive on a Mac.**

1. `brctl download "$ICLOUD_BASE"` and poll until no `.icloud` placeholder remains; pull config (`synthesis-mac-sync`).
2. `python3 -s <rituals>/scripts/repo_state.py --discover ~/workspaces --fetch --ff`: fast-forwards only clean branches that are strictly behind; lists uncommitted files and leaves them alone.
3. `synthesis brief <project>`: the phase and next action from the records, with a warning when the knowledge checkout is behind its fetched upstream or a newer copy exists elsewhere. Resolve the warning before working.
4. Board truth (`synthesis who`, `synthesis inbox`), then claim what this session will write: `synthesis claim <paths> --project <id> --goal "<goal>"`.

**A new Mac.**

1. `python3 <synthesis-onboarding>/scripts/setup.py`. It installs the plugin in each harness, the runtime, its hooks and the global git hooks, and clones the workspace repositories `repos.yaml` declares. Rerun it after any interruption; existing clones are fast-forwarded, and dirty or diverged ones are skipped and named.
2. Pull the synced config and credentials with `synthesis-mac-sync`, then install the private layer.
3. `synthesis doctor`; the first line must say healthy before the first commit.
4. Use the sync folder’s [machine inventory](../synthesis-mac-sync/references/machines-and-symlinks.md#machine-inventory) in `machines.yaml`. Verify `scutil --get LocalHostName` locally. Add the friendly label, model and account to that host’s record. Keep the guide as a pointer.
5. Where the other Macs' chats message each other, turn it on here too ([chats-across-macs.md](references/chats-across-macs.md)).

**A chat on another Mac.** `synthesis who` lists it, below this Mac's own, where setup turned this on (`setup.py macs --name <what the principal calls this Mac>`, once on each). Message it by `<short name>@<Mac>`; the last line says when it arrives.

**Retire a Mac.**

1. Hand off or release every claim the Mac holds (the leave steps above), then `setup.py macs --remove` where its chats are messaged from another Mac.
2. Mark it retired in the machine inventory, with the date, and push or sync the change.
3. Re-point its scheduled jobs, launch agents and runner tokens to a live Mac.
4. Rotate every secret the retired Mac could read, then remove its local synthesis state.
