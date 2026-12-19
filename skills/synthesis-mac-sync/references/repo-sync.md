# Repository sync across Macs

Read before a git sync across Macs, a repo scan, or any change to a repo manifest.

Contents: Push policy · Fetch and fast-forward · Per-workspace repo manifests ·
Git repository sync protocol · Git remote sync protocol · Manifest merge protocol · Automation
policy · Summary format · Git repository manifest format.

### Push Policy (v1.3.0)

Each repo in the manifest may have a `push_policy` field. When set, the sync protocol MUST respect it — refusing to push to any remote that violates the policy.

| `push_policy` | Meaning |
|---------------|---------|
| unset (default) | Push to all remotes configured in the repo |
| `owner-only` | Only push to `origin` when origin points to the owner's personal GitHub account. Never push to a client org, another GitHub org, or a third-party Git host. Used for `ai-knowledge-*-private` repos that carry Type 3 (personal-client) content. |
| `pr-required` | Never auto-push; user must review and open a PR |

For `owner-only` repos:
- Before any `git push`, verify `git remote -v` shows ONLY the owner's personal-GitHub URLs
- If any non-owner remote exists, abort with an error and alert the user
- These repos exist per ADR-013 (workspace-private repos); the `-private` suffix is also a discovery protocol filter (ADR-014)


### Compare local branch tips

For a read-only comparison, verify each machine against the inventory first. On each computer
run the following from the installed runtime. This mode reads the manifests of active workspaces
under the supplied folder. It includes secondary branches and manually synchronized repositories.
It leaves archived and dormant entries out. It never fetches, moves a branch or stages a file.

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals/scripts/repo_state.py" --local-tips "$HOME/workspaces"
```

The report records the start and end times. Each row lists a branch identifier, commit,
whether the main working copy has edits or untracked files, and whether that branch is checked out
there. The identifier uses the first 16 hexadecimal digits of SHA-256 over the UTF-8 text
`workspace/repository:branch` without a trailing newline. Names and file contents stay local.
Someone with the same names could reproduce the identifiers. Keep this report private.

For an authorized comparison, add `--compare-tips` and the path of the other computer's saved
JSON report. Match by identifier. Check the time window, number of workspaces and repositories,
missing branches, mismatched commits and working copy differences. A matching commit can have
unsaved work on either computer. The report describes each main working copy and omits linked
worktrees, stashes, claims and ignored files. Check those separately before any update.

Exit 1 means a difference, edits or another branch checked out. Exit 2 means an incomplete
read or invalid request. Neither grants permission to change anything. A fresh comparison with
the origin requires separate network access. A local match alone cannot establish publication.

### Fetch and fast-forward

For each subscribed active workspace, use the same scanner the daily ritual uses. Supply
`--skip NAME` for each checkout another session is using. With `workspace` set to its root:

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals/scripts/repo_state.py" \
  --workspace-root "$workspace" --fetch --ff --json
```

The report lists every declaration, including entries excluded from ritual sync. A requested
full inventory also compares the subscribed manifest with the checkouts on disk. Use
`--discover "$workspace" --fetch --json` to inspect their checked-out branches. Account for
missing clones, extra checkouts and additional remotes separately. A count from the ritual
alone cannot confirm that the full subscription is current.

Immediately before a requested fast-forward the scanner checks the local board for
claims under the checkout and verifies the branch, tips and working tree again. A
live claim or an unreadable claim list stops the update. Edits in the main working
tree also protect secondary branches. Coordinate with other computers separately.

The scanner fast-forwards a checked-out branch only when the incoming files can be written
without replacing local work. Git can hide a local file from `git status` because it is
ignored. If an incoming commit would replace it, the report names the collision. If another
worktree has the branch checked out, the report leaves the update for its owner. Both cases
return `DECISION`. Keep their local files, branches and indexes in place.

## Per-Workspace Repo Manifests (v1.6.0) — the decentralized inventory

As of v1.6.0 (2026-07-08), the repo inventory is decentralized: each workspace owns its own list, and only a thin router stays central.

**Canonical file:** `<workspace-private-repo>/.agents/repos.yaml`, symlinked to `<workspace>/.agents/repos.yaml` (plus `.claude/` and `.codex/` back-compat) by the Workspace Config Symlinks layer (v1.4.0). A personal workspace without a `-private` repo carries it in the personal ai-knowledge repo. Cross-machine propagation is git (the context repo pushes/pulls, with its usual history, diffs, and conflict detection) — not iCloud.

**Schema — facts vs policy.** Fact fields (`path`, `remotes`, `default_branches`) are refreshed by scans. Policy fields (workspace-level `status: active | dormant`, per-repo `ritual_sync`, `push_policy`, `category`, `notes`) are declared by the user or their agent and are NEVER changed by a scan.

**Scan behavior per workspace (replaces the central-yaml scan for repo entries):**

- Refresh fact fields from `git remote -v` and local branch listings.
- Repo on disk but not in the manifest → PROPOSE adding it (facts pre-filled); the user confirms the policy fields.
- Repo in the manifest but not on disk → a clone decision, not an auto-clone (see Clone semantics).
- NEVER remove an entry, and NEVER delete a local clone. **Retention rule:** leaving a client, or a client shutting down, retires a workspace to `status: dormant` — retained on disk, sync paused, nothing deleted. Deletion is a rare, explicit, manual act outside every sync flow.
- Dead remotes (org deleted, Git host sunset): report once, keep the clone indefinitely — the local clone is the durable record.

**Clone semantics (selective-cloning rule):**

- The manifest records CHOSEN clones. Never enumerate a remote org (GitHub/Bitbucket) to clone or list everything the user can access.
- New-machine bootstrap (an explicit "set this machine up" act): read `machines.yaml` for the machine's subscribed workspaces, clone each workspace's context repo, read its `repos.yaml`, clone the curated list (minus any `exclude:` entries).
- Ongoing: a repo listed in a workspace manifest but missing locally is surfaced as a decision; a machine subscription may set `auto_clone: true` to mirror automatically (default: false).

**Router file — `machines.yaml`** (in the iCloud sync folder): machine inventory, per-machine `workspaces:` subscriptions (`all` or an explicit list — supports restricted machines such as client-issued hardware that must never hold other clients' names), optional `auto_clone` and `exclude:`, and the workspace → context-repo bootstrap map. This is the only repo-related state that stays centralized.

**No central repo list.** The per-workspace manifests and `machines.yaml` are the only sources. A setup that still carries a central roster (`git-repos.yaml` with a `repositories:` section, from before v1.6.0) retires it once a three-way comparison of roster, manifests and disk shows every roster entry in a manifest: move the file to a dated name, verify its hash, and point every reader at the manifests (2026-10-20: 69 roster entries, all in manifests, which also held five newer repos and the current remotes). Every repo on disk belongs in some workspace's manifest, a finished engagement's under `status: dormant`, so a scan never proposes it again and a new Mac's bootstrap can restore it.

**Consumers:** synthesis-daily-rituals enumerates day-start/day-end source-code sync from `ritual_sync: yes` entries (`repo_state.py --workspace-root`); this skill reads the same files for repo and remote reconciliation; the strand scan (`repo_state.py --discover`) scans disk independently of any manifest.

---

## Git Repository Sync Protocol

### Repository Discovery

Scan a configured directory (e.g., `~/workspaces/`) recursively:

```bash
find ~/workspaces -maxdepth 3 -name ".git" -type d 2>/dev/null
```

The scan's write target is each workspace manifest's fact fields (see Per-Workspace Repo Manifests above), refreshed in place, never regenerated. See **Git Remote Sync Protocol** and **Manifest Merge Protocol**.

### Per-Repo Sync Procedure

Run the workspace scan above and read each branch result. Record stashes separately. For
a clean, ahead-only branch, check its owner, destination and push policy before an authorized
push. Report a refused push. For dirty files, identify the owning session and the paths that
would need to be committed to reach another Mac. Diverged branches need a merge decision.

### Safety Rules

1. **ALWAYS fetch first** — run `git fetch origin` before checking any status
2. **NEVER force push** — always use regular `git push`
3. **Never sweep uncommitted work** — ordinary sync reports dirty files. When leaving a Mac or at day-end, commit only the paths inside this session's claims, through `synthesis handoff` for project records and by explicit path for source work. Paths you cannot attribute, paths inside another session's claim, or paths a policy gates keep the move blocked, and the report says so.
4. **NEVER bypass hooks without explicit permission** — if a pre-commit hook blocks a commit, STOP and ask the user. Never use `--no-verify` on your own. If the user approves bypassing for a specific commit, that approval does not extend to other commits
5. **Sanitize ALL commit messages** — never include people's names, company names, project codenames, article titles, or meeting topics in commit messages. Use generic descriptions like "Add meeting transcript", "Update context", "Add new blog post". Git history is persistent and can leak private information
6. **Check push policy and ownership** before pushing a clean branch that is ahead only.
7. **Use the scanner's fast-forward** for behind-only branches. Read the branch reason when Git refuses it.
8. **Skip repos with no remote** — report them but don't fail
9. **Skip repos with conflicts** — report and let user resolve manually
10. **Skip repos mid-rebase/merge** — report the state, don't interfere
11. **Keep the current checkout** — declared mode can advance an unused branch without switching branches.
12. **Route each decision** — a worktree in use belongs to its owner. Report a file collision or divergent history to the person who can decide it.

---

## Git Remote Sync Protocol

Remote configurations (name + URL pairs) are per-machine state stored in each repo's `.git/config`. Without explicit sync, a remote added on one Mac won't exist on the other.

The reconciliation source for a repo's remotes is its workspace `repos.yaml` `remotes:` map (fact fields).

### Capture (during scan/refresh)

When refreshing a workspace manifest's fact fields, capture all remotes per repo:

```bash
# For each discovered repo:
git -C "$repo_path" remote -v | grep '(fetch)' | awk '{print $1, $2}'
```

**CRITICAL: refresh fact fields in place. NEVER regenerate a manifest from one machine's scan.** It may hold repos, remotes and policy contributed from other machines that this one doesn't have locally; a destructive overwrite loses them.

This runs as part of the single batched scan script — not as separate tool calls.

### Reconcile (during pull/sync)

When syncing to a Mac, reconcile local remotes against the manifest:

```bash
# For each repo in a workspace manifest, for each remote it lists:
existing_url=$(git -C "$repo_path" remote get-url "$remote_name" 2>/dev/null)
if [ -z "$existing_url" ]; then
  git -C "$repo_path" remote add "$remote_name" "$manifest_url"
  echo "ADDED $repo_name: $remote_name → $manifest_url"
elif [ "$existing_url" != "$manifest_url" ]; then
  git -C "$repo_path" remote set-url "$remote_name" "$manifest_url"
  echo "UPDATED $repo_name: $remote_name → $manifest_url (was: $existing_url)"
fi
```

Execute this as a SINGLE batched script across all repos — not individual tool calls.

### Safety Rules

1. **Never auto-remove remotes** — if a local remote exists but isn't in the manifest, flag it in the summary but do not delete. The manifest captures the last scan from one machine; the local remote may be intentionally machine-specific.
2. **Never overwrite origin with empty** — if the manifest has no `remotes:` field for a repo, skip reconciliation for that repo.
3. **Report all changes** — every add/update goes in the sync summary.
4. **Credentials in URLs are expected** — some remotes include usernames (e.g., `user@bitbucket.org`). These are not secrets (the password is in the credential helper, not the URL). Do not strip or redact them.

### Relationship to setup-git-remotes.sh

If you maintain a `setup-git-remotes.sh` bootstrap script, it serves as a fallback for initial machine setup (before repos are cloned and before the first mac-sync). Once the workspace manifests capture remotes, they are the authoritative source of truth. Keep the bootstrap script consistent with them, or generate it from them.

---

## Manifest Merge Protocol

Read [the machine record](machines-and-symlinks.md#machine-inventory) before choosing
a subscription. Resolve any requested label to the verified host key. Preserve labels
and descriptors when changing subscriptions, and preserve subscriptions when changing
a label.

**Choose the file by what changed.** A confirmed change to a machine or its
subscriptions belongs in the existing host record in `machines.yaml`. Keep all other
hosts, exclusions, settings and workspace mappings. A repository scan never writes
to this file. It updates only the corresponding workspace’s `repos.yaml` through Git.

**CRITICAL SAFETY RULE: a shared manifest must NEVER be generated from scratch and overwritten.** It is shared across multiple machines. Each machine may have repos, remotes, or metadata that other machines don't. A destructive overwrite from one machine's scan silently destroys data contributed by other machines.

### The merge procedure

When refreshing a workspace’s `repos.yaml` on any machine:

1. **Read the existing yaml first.** Parse all entries, their paths, categories, notes, remotes, and any other fields.

2. **Scan the local machine** for repos (`find ~/workspaces -maxdepth 3 -name ".git"`). For each discovered repo, capture its remotes.

3. **Merge — additive updates only:**
   - **Repo exists in yaml AND locally:** Refresh the verified path, remotes and default branches. Keep all policy fields, including category and notes.
   - **Repo exists locally but NOT in yaml:** Propose a new entry with its facts. Wait for the user to confirm the policy fields before adding it.
   - **Repo exists in yaml but NOT locally:** **Keep it.** This machine may not have it cloned. Do NOT remove it.
   - **Remote exists in yaml but NOT locally:** **Keep it.** Another machine may have added it. Do NOT remove it.

4. **Update metadata:** If the workspace records a scan date and host, use the verified host key. If it records a total, count every entry in the merged file.

5. **Write the merged result** to that workspace’s manifest. Read it back and check the changed facts and retained entries before reporting completion.

### What this prevents

- Repo discovered on Machine A doesn't disappear when Machine B runs a scan
- Remotes configured on Machine A survive Machine B's refresh
- Categories, notes, and other metadata contributed by any machine persist
- A machine running an older version of the skill that doesn't know about `remotes:` doesn't strip the field

### Never generate yaml from local scan alone

The correct mental model: the yaml is a **multi-machine document** that each machine **contributes to**. It is not a point-in-time capture of any single machine's state.

---

## Automation Policy

Mac-sync is designed to run fully automated. The assistant should complete the entire sync without prompting, except in specific situations.

### Automated (never prompt)

- Config files identical → skip silently
- Config file changed on one side only → copy the changed version
- Git fetch → always do
- A behind-only branch → use the scanner's protected fast-forward
- An ahead-only branch with a clean checkout → push when permitted by its owner and push policy
- Clean repos → skip silently
- Repos with no remote → skip, note in summary
- Workspace manifest fact refresh → always
- One-time actions for a different machine → skip silently

### Must prompt (show details + ask for action)

1. **Repos with uncommitted changes** → show file list per repo, suggest commit message, ask whether to commit+push. Uncommitted local changes won't reach the other Mac — treating them as informational breaks the sync guarantee
2. **Config file conflict** — both sides changed, can't determine winner from timestamps
3. **Git repo diverged** — both ahead of AND behind remote
4. **Fast-forward refused** — report Git's reason and preserve the local files
5. **Repo in unexpected state** — mid-rebase, mid-merge, or detached HEAD
6. **Auth failure across multiple repos** — stop and alert
7. **Destructive action needed** — force push, hard reset, or branch deletion

### Report but take no action (never prompt)

- Repos with stashes → note in summary
- Non-fast-forward push failures → report, move on
- Repos with `push_policy: pr-required` → report unpushed commits

## Summary Format

Present a summary after sync completes:

```
## Mac Sync Complete

### Actions Taken
- Pulled X repos (list with commit counts)
- Pushed X repos (list with commit counts)
- Synced X config files from iCloud/to iCloud

### Needs Attention (prompt user for these)
- Repos with uncommitted changes: [file list per repo + suggested commit message] — ask whether to commit+push
- Diverged repos: [list] — need merge strategy decision
- Merge conflicts: [list] — need manual resolution
- Repos in unexpected state: [list] — mid-rebase/merge/detached HEAD

### Informational (no action needed)
- Repos with stashes: [list]
- Push failures (non-fast-forward): [list]
- Repos with no remote: [list]
- Clean repos: X repos
```

Only prompt for items in "Needs Attention." Everything else is informational.


### Workspace repo manifest (`<workspace>/.agents/repos.yaml`)

```yaml
workspace: work
status: active            # active | dormant (retained, sync paused; never deleted)
repos:
  - name: app
    path: app/                       # fact
    remotes:                         # facts, refreshed by scan and reconciled on other Macs
      origin: https://github.com/org/app.git
      mirror: https://github.com/other-org/app.git
    default_branches: [main]
    ritual_sync: yes                 # policy: the daily ritual syncs every `yes` on every run
    push_policy: pr-required         # policy: default | owner-only | pr-required
    category: work
```

The `remotes` map is the source of truth for remote topology across machines: when mac-sync runs on a second Mac, it reconciles local remotes against it. See **Git Remote Sync Protocol** above.
