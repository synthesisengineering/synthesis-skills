# A workspace on a new Mac

## Contents

- [Why this is one command with no required flags](#why-this-is-one-command-with-no-required-flags)
- [What it does](#what-it-does)
- [What it never does](#what-it-never-does)
- [Starting a workspace from nothing](#starting-a-workspace-from-nothing)
- [Workspace instructions](#workspace-instructions)

## Why this is one command with no required flags

Enrolling the second Mac by terminal paste on 2026-09-20 failed four ways in an hour,
including a clone that ran silently long enough to look hung (lesson 2026-09-20, fleet
onboarding must be flag-free). So the command finds what it can, asks once for what it
cannot, prints a line per repository as it lands, and resumes after any interruption.

```bash
python3 <checkout>/skills/synthesis-onboarding/scripts/setup.py workspace
python3 <checkout>/skills/synthesis-onboarding/scripts/setup.py workspace --kb URL-or-path [--workspace NAME]
```

The full `setup.py` run offers the same step ("Bring a workspace's repositories onto this
Mac?").

## What it does

1. **Finds the knowledge repository.** With no `--kb`, it asks `gh repo list` for
   repositories named `ai-knowledge-*`. If `gh` needs a sign-in, it starts
   `gh auth login` on the terminal. One match is used; several are offered as a
   numbered choice; none means one question, with a hint of what the URL looks like.
2. **Derives the workspace** from the repository name (`ai-knowledge-<name>`), or asks.
3. **Clones the knowledge repository** to `~/workspaces/<name>/ai-knowledge-<name>`.
4. **Reads the repository list in `.agents/repos.yaml`.** With a URL, preview and restore
   both use the published default branch. If local work prevents the knowledge checkout
   from advancing, setup can still find newly listed repositories. The workspace links
   keep pointing to the local checkout. Reconcile the two lists before relying on routine
   sync. To restore from a local list instead, pass the checkout's path to `--kb`.
   For each listed repository at `~/workspaces/<name>/<path>`:
   - absent: clones it beside the target, selects the files, runs the configured
     checkout hook and adds its other remotes (`upstream`, …). It moves the clone
     into place only after these steps succeed. A failure names the partial directory.
   - present and clean: fetches and inspects the incoming paths. It fast-forwards
     to the inspected commit only if the branch and both tips still match. If
     the update changes a reserved project setting, setup names the path and
     leaves the checkout in place for its owner to review;
   - present with uncommitted changes, unpushed commits, a diverged branch or no
     upstream: skips it and says so by name;
   - `status: dormant` (or archived): not cloned, and listed.
   Progress prints as `[3/12] repo ...` then `[3/12] repo: cloned`.
5. **Links the workspace** to its knowledge repository: each unreserved `*.yaml` and `*.json` in its `.agents/`
   (`repos.yaml`, `mailboxes.yaml`, `rituals.json` and the rest; a file already there is kept), and
   `AGENTS.md` to `.agents/workspace-AGENTS.md` with `CLAUDE.md` as `@AGENTS.md`.

On a first restore, setup names any tracked `.mcp.json`, `.claude/settings.json`
and `.claude/settings.local.json` it leaves out of the working directory, including
in subdirectories. Git retains the files in the commit. The new clone uses sparse
checkout only when it needs exclusions. Preview reads the configuration directly
under `.agents/` and omits those settings too. An existing local `.agents/.mcp.json`
stays in place and gets no workspace link. See [Git in a Mac sandbox](#git-in-a-mac-sandbox)
if initialization stops before checkout begins.

If one active repository fails or setup skips it to protect local work, setup
still checks the others. It names the affected repositories and exits with
status 1. A missing list or an active entry without a safe path and origin also
leaves the restore incomplete. Setup keeps successful clones and waits to create
workspace links or refresh instructions. Resolve the reported problem and run
the same command again. Dormant, archived and retired entries need no action.
In a preview, a predicted skip is a finding and the preview itself can succeed.

Ctrl-C prints "run the same command again to resume; finished steps are kept", and a
rerun skips what is done (finished repositories report `current`).

`--dry-run` previews all of it and writes nothing: it reads `repos.yaml` from a clone of
the knowledge repository in a temporary folder it removes, never signs in to `gh`, and
prints `would clone`, `would skip: <reason>` or `would fetch, then fast-forward if behind`
for each repository (an existing checkout is judged against its upstream as last fetched),
then the links and instruction files it would write. `workspace --new NAME --dry-run`
counts the seed files it would write.

### When a repository has more than one default branch

With `default_branches: [main, release/next]`, a new checkout opens on `main`.
Setup also creates a local `release/next` branch tracking `origin/release/next`.
The daily repository scan can then check both. The knowledge repository itself
can list its branches too. Its first entry must agree with the published default.
Giving setup a local knowledge directory uses its list without changing that repository.

Preview lists the branches a new clone would track. On a clean existing checkout,
setup can add a missing tracking branch without switching branches. It verifies
the local tips and upstream names. A work branch outside the list stays in place.
If an inactive local branch differs from its counterpart on the server, setup
names it and stops updating that repository. Review it with the
[repository scan](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.0/skills/synthesis-mac-sync/references/repo-sync.md).
Setup never moves an existing inactive branch.

If a new clone lacks a requested branch, setup reports the partial directory
and keeps it separate from the intended destination. Check the published names
and access to the repository before retrying.

## What it never does

- Repoint a checkout whose `origin` differs from the manifest: it stops and says so.
  For the knowledge repository this stops the whole run, since nothing else can be read.
- Overwrite a folder that is not a git checkout.
- Pull over uncommitted work, or merge a diverged branch.
- Clone repositories the manifest does not list (curated clones only).

## Starting a workspace from nothing

`setup.py workspace --new NAME [--kb URL]` creates `~/workspaces/NAME/ai-knowledge-NAME`
from `assets/workspace/`: `AGENTS.md` with `CLAUDE.md` importing it, `projects/index.yaml`,
`lessons/`, a `source/` bundle declared in `.agents/knowledge-base.yaml` (which the
knowledge-base skills read before editing), `.agents/workspace-AGENTS.md`, a
`.agents/repos.yaml` listing the repository itself, and `.agents/sharing-policy.md`, the
sharing policy's template from synthesis-kb-edit. The contract does not name it, so the
phrase scan does not run and edits ship as before; adopting it is a deliberate step the
person takes when ready, with their own phrases (`kb_config.py adopt-sharing-policy`,
one `--phrase` for each; the output says so). Every seed is the person's from the
moment it exists and is never rewritten. Setup checks for a Git identity before
creating anything. It verifies that Git recognizes the knowledge directory
as its own checkout, adds `origin` when `--kb` names one, commits exactly the new
files and checks that the commit contains them before linking the workspace.

For a new directory, setup prepares the repository beside its destination and
moves it into place only when complete and the destination is still free.
An interruption leaves the partial folder at the path reported by setup.
A retry leaves that folder alone. Inspect it for local work before cleanup.
An existing empty directory or verified checkout keeps its location. If setup
finds a starter file added or removed outside the last commit, it stops for
review. It never commits a file on the strength of its name alone.

## Git in a Mac sandbox

A sandbox can protect the Git hooks directory even in a new repository.
Git normally writes disabled example hooks there. When setup verifies the
installed Synthesis commit checks and recognizes Git's default template,
it keeps the description and local ignore rules and omits only the examples.
This applies to new workspaces, restores, previews and organization clones.
Setup verifies the hook configuration again in the new repository before
checkout or the first commit.

Custom templates and hooks follow Git's own rules. If Git cannot create
the repository, setup stops before writing any starter files. Leave the
sandbox and the hook configuration in place. An owner who
already has an initialized checkout can use it at the expected location.
An interrupted Git directory needs inspection even when Git commands there
appear to work. Git may have found a repository above it.

## Workspace instructions

If the workspace already has an `AGENTS.md` or `CLAUDE.md` that setup did not create,
it is kept and named. `--adopt-workspace-instructions` replaces them, after moving both
to `~/.synthesis/v5/archive/<timestamp>/`. Edit the tracked source in the knowledge
repository, never the workspace entry points.

## Agent conversations on a new Mac

A workspace that keeps its agent conversations in a sessions repo (config `sessions_repos`; synthesis-context-lifecycle,
references/session-transcripts.md) lists that repo in its `repos.yaml` like any other, so the new Mac clones it, at
the path `sessions_repos` names. The new Mac then reads the other Macs' sessions with `synthesis sessions list`,
`recent`, `show` and `search` at once; its own sessions join the repo at its first handoff or day-end.
`synthesis doctor` names any configured sessions repo that is not cloned.

Where the chats on the other Macs message each other, turn that on here too, with the name the person calls this Mac by:
`setup.py macs --name <name>` ([Chats on another Mac](harness-install.md#chats-on-another-mac)).
