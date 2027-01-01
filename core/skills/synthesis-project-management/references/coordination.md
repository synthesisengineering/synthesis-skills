# Parallel sessions: claims, context ownership and messages

Many root sessions (Claude Code, Codex, Muse) share one Mac and often one
repository. Durable project files solve handoff across time; they do not
prevent two live sessions from writing the same files at once. The `synthesis`
board does: each session is one small file under `~/.synthesis/v5/board/`,
listing its harness, project, goal and claims, so no hook ever re-reads a large
shared file.

The board has its own folder (since 5.1.18) because Codex runs commands in a
sandbox that writes only the workspace and the folders its config grants. The
board is one of the synthesis places granted there (onboarding setup writes the
permissions profile and [lists them all](../../synthesis-onboarding/references/harness-install.md)),
so a Codex session can claim and post; another is the outbox, `~/.synthesis/v5/outbox/`,
where a session stages a file it attaches to a message. Approvals and send windows stay in `~/.synthesis/v5/approvals/`, out of any
sandboxed agent's reach. Use the installed board commands for claims, releases,
messages and browser tab use. The guard refuses direct file and shell writes there.

## Contents

- [Quickstart](#quickstart)
- [How claims behave](#how-claims-behave)
- [Claim scope over the task lifecycle](#claim-scope-over-the-task-lifecycle)
- [Different projects](#different-projects)
- [The same project: one context owner](#the-same-project-one-context-owner)
- [projects/index.yaml has many writers](#projectsindexyaml-has-many-writers)
- [Uncommitted work in a shared checkout (2026-10-20)](#uncommitted-work-in-a-shared-checkout-2026-10-20)
- [Integration from a clean checkout (2026-12-01)](#integration-from-a-clean-checkout-2026-12-01)
- [Priority, stale claims and takeover](#priority-stale-claims-and-takeover)
- [Addressing a peer session](#addressing-a-peer-session)
- [A colleague's request](#a-colleagues-request)
- [Browser tabs shared by chats](#browser-tabs-shared-by-chats)
- [Shared repositories and worktrees](#shared-repositories-and-worktrees)
- [Release trains](#release-trains)
- [Digests: what survives a crash](#digests-what-survives-a-crash)
- [Pauses, crashes and merge requests](#pauses-crashes-and-merge-requests)
- [Newer state and version skew](#newer-state-and-version-skew)
- [Durable work placement](#durable-work-placement)
- [Across Macs](#across-macs)

## Quickstart

The order of operations for every root session, in any harness:

1. **Anchor.** Verify the date, run `synthesis who` and `synthesis inbox`, and
   read your project's `CONTEXT.md`, `REFERENCE.md`, latest session entry and
   plan (`synthesis resume <project>` prints them with warnings). Trust
   `git log`, not cached prose.
2. **Claim.** `synthesis claim <absolute paths> --project <id> --goal "<goal>"`.
   The harness's own session id is your identity; `synthesis who` shows its
   six-letter short name. Claim the smallest coherent area the current task
   needs.
3. **Isolate.** Same-file work in parallel needs separate worktrees:
   `synthesis worktree create <repo> <absolute path> <branch>` claims the path
   first, then adds the worktree; `--from <remote>/<default>` starts it from
   the fetched upstream, which its branch then tracks.
4. **Work.** Review claim scope at checkpoints and task or phase changes.
   Claim more before writing outside the claim; release finished areas with
   `synthesis release <paths>`, which commits the completed work under them.
   Keep the plan current at phase boundaries; it survives a crash.
5. **Close.** Update the project tiers, message affected sessions, release
   claims with `synthesis release` (it commits the completed work under them),
   and retire merged worktrees with `synthesis worktree retire <path>`, never
   by hand.

## How claims behave

- A claim is an absolute path or pattern, and it covers everything beneath what
  it names: it is held with a trailing `/**`, unless it names an existing file.
  Relative, `~` and symlinked spellings are resolved to one real path, so two
  spellings of one file conflict. `*` matches within one segment, so
  `notes/*.md` never reaches into `notes/sub/`.
- That covers a folder named alone (until 5.1.4 such a claim covered none of its
  files, so handoff skipped them and printed READY over nine staged files,
  2026-10-22), the folders a pattern matches (until 5.1.18 `preps/2026-11-02-*`
  covered none of the files inside them, and handoff printed READY over two,
  2026-10-29), and a folder claimed before it is made.
- A claim may name a path that does not exist yet, such as a new worktree or
  file, and still conflicts with overlapping claims. Claim first, then create
  (lesson 2026-09-17, "create then claim for greenfield seats").
- An overlapping claim is refused with the holder's id, harness, project and
  goal. A refused claim stops the dependent operation: never ignore the refusal,
  run the effect in parallel, or treat a later retry as proof of the cause.
- Re-claiming adds to what the session holds; omission never shrinks a claim,
  so a re-claim written from a compacted context cannot silently drop areas.
  Shrink only with `synthesis release <paths>`.
- The git pre-commit check refuses a commit that touches a file inside another
  live session's claim, with the holder named.

## Claim scope over the task lifecycle

Claims reserve the smallest coherent area needed for the current authorized
task. Use exact files for independent edits. A directory claim is appropriate
when the task requires coordinated changes across that directory, such as a
multi-file implementation and its tests; directories are not categorically
forbidden. Naming a project does not by itself require claiming its whole repo.

Before writing outside the accepted area, expand the claim and verify that the
expansion was accepted without overlap. Do not reserve speculative future work,
adjacent projects, or whole repositories merely because they might become
useful later. An intended expansion is not write authority.

At each task or phase change and each normal execution checkpoint, compare the
held areas with what remains to do. Release completed areas promptly after
their required closure is complete; keep only the paths still needed for actual
work or its unfinished checkpoint. At a pause or task completion, release the
remaining claim explicitly. A read-only refresh reports any recommended scope
change without changing claims.

Only change the claims this session owns. Broad scope, age, app closure or a
quiet session never authorizes releasing a foreign claim. Coordinate an overlap
through the owning session or the user's explicit direction.

Claims remain resource-based. Two different synthesis projects can still
conflict when they edit the same repository or home configuration, so project
ids alone never grant write safety. Advisory does not mean optional: the
filesystem cannot stop every tool, so the claim and the commit check make the
shared obligation visible.

## Different projects

Different projects may run at the same time. Each session reads the board and
its own project context; claims its areas under its project id; shares a
checkout with another live session only with disjoint claims, else uses an
isolated worktree; commits only its own paths; and updates project state and
releases its claims before pausing.

## The same project: one context owner

Same-project parallelism uses a single-writer, multiple-contributor model:

- one root session is the **context owner**: only it writes `CONTEXT.md`,
  `REFERENCE.md`, `sessions/`, the controlling plan and the project's
  `projects/index.yaml` entry;
- other root sessions are **contributors**: their implementation claims never
  overlap, and each writes its result to
  `resources/artifacts/contributions/<short id>.md`.

The board on this machine sees local sessions. Check `synthesis who` before
claiming shared records. A live wait keeps a seat active until the time shown.
If a session already owns the records, contribute separately and contact it.

### Two machines working at once

Claims stay on the machine where they were made. A chat on the other one is reached with
`synthesis msg <address>@<Mac> "<text>"` where the principal's Macs carry messages
([chats-across-macs.md](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.1/skills/synthesis-machine-sync/references/chats-across-macs.md)), so settle there who writes what.

Agree on the writer before starting parallel work. Each machine keeps its own
checkout. Use distinct branches for implementation and divide the source paths
between the sessions. The writer claims the project context, runs
`synthesis handoff --writer-id`, adds one line `**Record writer:** <key>` to
`CONTEXT.md` using that result, then publishes it with
`synthesis handoff --records-only CONTEXT.md`. Confirm the published copy.
The key identifies this root session on this machine. It contains neither
the host name nor the chat ID in plain text. It grants no repository access.

Each contributor fetches the published checkpoint into a clean checkout and
resumes the project. The brief gives the contributor its own note path under
`resources/artifacts/contributions/`. Use that path in place of the short ID
above. Claim it and publish that file alone. Keep the writer's context,
reference, session log, plan and index entry with the writer. Keep the original
notes when recording which contributions went into the checkpoint. This
includes notes saved under a short ID or a chat ID before the writer was
assigned. Leave those files in place and put new work in the assigned note.

Local claims check the writer in the checkout. The Synthesis commit hook
compares the committed writer to the staged files. An unstaged change to
the writer has no effect on that check. A handoff also checks the
published writer after each fetch, including a retry if another machine wins
the push. Even without an assigned writer, a full handoff stops if combining
edits would change the project files the session meant to publish. Keep both
commits and compare the actual files together. A clean line merge can still
pair a new decision with an obsolete action.

To transfer the role, the receiving session supplies its key. The current
writer publishes that key in its last checkpoint, then releases its claims.
The recipient verifies the new writer in the published copy before editing.
To end parallel work, the writer publishes `**Record writer:** released`.
If the writer is unreachable, keep working in separate notes and have the
project owner reconcile unpublished edits before authorizing a replacement.
No timeout transfers ownership. Use Synthesis handoff on both machines.
Older clients lack the role check. A direct Git push skips the comparison
with the latest published checkpoint.

The contribution artifact records the claimed scope and branch or worktree;
files changed and commits created; tests and checks that actually ran;
remaining risks or gates; and the exact context changes the owner should
reconcile. Use this shape:

```markdown
# Contribution — <short id>

**Project:** <project id>
**Claim:** <claimed paths>
**Worktree:** <absolute path>
**Branch:** <branch>
**Status:** ready for reconciliation

## Result

<what changed>

## Commits and files

<commit ids and changed paths>

## Verification

<commands and results that actually ran>

## Context reconciliation

<specific CONTEXT/REFERENCE/session/plan updates for the owner>

## Gates or conflicts

<none, or exact unresolved boundary>
```

The context owner reads all new contribution artifacts as a set, verifies their
claims against git and test output, merges or integrates the implementation,
updates canonical project context once, then records which artifacts were
reconciled. This prevents last-writer-wins corruption of the durable project
record.

## projects/index.yaml has many writers

The index is one file that every project's status change touches: the shape of
the single-slot problem a lock alone cannot fix (lesson 2026-09-02). Before
editing it, claim the file itself, re-read it after the claim is granted, make
the one edit, commit it with `git commit -o`, and release the claim:

```bash
synthesis claim "$KB/projects/index.yaml" --project <id> --goal "set <id> to paused"
# re-read, edit one entry, commit only that path
synthesis release "$KB/projects/index.yaml"
```

A second session that needs the index waits for the release or messages the
holder; no entry is lost to a concurrent overwrite.

For one field of one entry (status, last_session, wake_when, completed_date and the other scalar fields), use
the command instead. It refuses while another session claims the index, snapshots the checkout, commits only its
own change against HEAD through the commit hooks, and writes the working tree atomically, so another session's
uncommitted edit in the file is kept and never committed under this change:

```bash
synthesis index set <project> last_session 2026-10-20
```

The command publishes nothing. Its commit goes out with this session's next records publish (`synthesis handoff
--records-only <records>`), which carries the session's own index commits along with the selected records, or
with its `synthesis handoff`. Until then the checkout is ahead of its upstream, and every other session's publish
from it goes around that commit. Hold no claim on the index for this command: it needs none, and a claim there
stops every other session's `index set` (2026-12-22).

## Uncommitted work in a shared checkout (2026-10-20)

On 2026-10-20 a session's script emptied the index by opening it for writing before reading it. Another session's
uncommitted edit in that file, covered by no claim, was lost. Five protections now hold:

- **Claims hold when a file is written.** The guard refuses a write (file tools, shell redirects, copiers,
  `sed -i`, `apply_patch`) into a path another live session has claimed, not first at commit.
- **Release leaves nothing unowned.** `synthesis release` commits the uncommitted changes under the released
  paths, a new file no commit holds among them, every hook running (the close's checkpoint, below), and refuses,
  keeping the claims, when that commit is refused. `synthesis release --hand-to <session|project:id>` instead hands
  work in progress over uncommitted, and tells the receiver.
- **Claim names what is already there.** A claim over files with uncommitted changes, untracked files among them,
  lists them, with the session that last claimed them from the claims log.
- **A journal keeps it recoverable.** At every claim, release, commit and session start, synthesis snapshots the
  checkout's uncommitted changes as one commit of the working tree, written through a temporary index, so the
  files, the index and the stash list are untouched. At a claim, a release and a commit it also keeps the untracked
  files `.gitignore` does not exclude, each up to 2 MB and 20 MB or 1,000 files in all, the claim's own first;
  the session start, inside the hook's time budget, keeps tracked changes alone, and its journal line says so.
  A file past a limit, one git cannot read, and one holding a credential (the commit check's built-in patterns)
  are named in the journal and not kept; a tracked one is kept as HEAD has it. Every such file under the claim is
  named, and up to 50 others. When something is staged, what the index held is the snapshot's second parent
  (`synthesis journal --show <sha>^2 <path>`), as `git stash create` kept it. What Finder writes (`.DS_Store`,
  `._*`, `Icon\r`) is not a record. Git reads the checkout for a snapshot through a git directory of synthesis's
  own, so no configuration, hook, filter or promisor of the checkout's or the user's starts a program; a file
  whose attributes name a filter is kept as its bytes. The snapshot's commit and its ref, under
  `refs/synthesis/journal/`, are kept outside the checkout, in a bare repository of synthesis's own for that
  checkout that borrows its objects (in `~/.synthesis/v5/state/journal/`, or in `~/.synthesis/v5/board/journal/`
  for a command inside a sandbox, which may not write the first), at least 14 days, and its journal line as long;
  snapshot refs earlier releases kept in the checkout itself go once 14 days old. `synthesis journal <path>` lists
  the snapshots holding a file or naming it as not kept, and `synthesis journal --show <sha> <path>` writes it back
  byte for byte.
- **Records do not stay on one Mac unnoticed.** `synthesis doctor` warns when a file under a live seat's claim has stayed
  uncommitted, or in a commit on the checkout's own branch that no remote holds, past the config's `unsaved_hours`
  (24 by default), counted per repository, and when git cannot read a claimed checkout at all; the weekday
  evening job shows a banner that names nothing. The hourly job that copies transcripts also fetches each
  knowledge root and sessions repo (never merging, writing no `FETCH_HEAD`, asking for nothing), so `git status`
  says how far a checkout is behind its remote, and the doctor says when each was last fetched and why one
  could not be.

## Integration from a clean checkout (2026-12-01)

### Publish a checkpoint and continue in the same workspace

Run `synthesis handoff --records-only CONTEXT.md sessions/YYYY-MM.md` from the current chat. Give literal
file names relative to its bound canonical project. Claim the files first. For a valid selection the command
reports all missing claims together and distinguishes the files held by another session. Check the intended
selection and coordinate with the holder before retrying. The command never takes a claim for you.

The command checks the board before saving and again just before each push, including from an integration
checkout. If the project or claims change during preparation, the local commit can exist even when the remote
received nothing. Check the reported commit and remote branch before retrying the same selection.

The command commits the selected changes with the usual hooks, publishes just their commits, then reads
back the remote branch and compares the selected files. It then lands the checkout as any handoff does, or
names the commit that keeps the checkout back and tells that commit's owner. A first handoff from a clean
checkout can give
the published commits different IDs. The next handoff checks where the remote matches the local series,
including the contents, file modes and deletions across the entire selection. If two edits to one record
already reached the remote, the next handoff can publish the third edit alone. Unrelated work on either
computer stays in place.

The same check can leave older commits that mix selected and unselected files in place. A needed commit
that includes an unselected file requires reconciliation. The refusal names that local commit. If a later
checkpoint covers only selected files, the report identifies its parent and the fetched upstream revision,
then counts how many selected paths differ, including changes in file mode. Review those paths from a clean
checkout of the upstream branch. The original chat can keep its workspace. A failed readback leaves the outcome open. Read the
branch again before attempting another publication.

The process can make a temporary Git checkout for integration. It keeps the current chat open in its original
workspace, leaves claims and unread mail with their owner, and leaves other sessions' staging and working files
in place. This operation needs the harness's ordinary permission to write the records and publish to their
configured upstream. A full cross-machine handoff also syncs conversation archives and carried mail.

**If a chat has already moved**, run `synthesis sessions workspace <session-id>` locally. A unique ID prefix
also works. Add `--json` for one observation per line. Compare the last observation before the switch with the
first one after it. Each line gives the harness, session, archive record number and available timestamp.
Codex labels the session-start directory separately. Its turn records give the directory, recorded workspace
roots, write entries and permission-policy fingerprint where present, with the turn ID where supplied. A return
or a permission change in the same directory has its own record. Claude Code observations come from the owning
session's rows and include the event ID and permission mode when recorded. Missing fields remain unknown.
For an older Claude archive, use `synthesis sessions export --rebuild --session <session-id>` on the Mac
that still has the original transcript. The exporter appends the workspace facts it can tie to a native
event and an existing archive record. The workspace command cites the original record number. The usual
sync carries observations from records shared between Macs. A tool result and its observation stay local.
To check a return to a previous workspace, add `--compare BEFORE AFTER` with two record numbers from that list.
The result names the fields that changed and any missing evidence. Exit 0 means the recorded fields match,
1 means at least one differs, and 2 means the comparison is incomplete. Codex records roots, write entries
and a policy fingerprint. Claude Code reports its directory and permission mode. Each result describes the
two archived observations. It grants no permissions and does not move the chat.

To recover a particular workspace, first select the observation immediately before the temporary checkout
became current. Add `--show-directories` to that comparison to see the exact earlier and later paths
together, including an enclosing directory that contains several repositories. The two citations identify
the source of each path. Missing permission evidence stays visible. Omit this option when sharing a
comparison that should reveal only the names of changed fields.
Some Codex turns record the effective filesystem policy but omit the workspace-roots list. Matching
directories and write permissions then leave the full comparison incomplete.

Codex can continue one chat in a second rollout file. The command uses the chat ID in the
archived session headers to connect the files. Each keeps its own record numbers. Use
`--compare 'ARCHIVE#NUMBER' 'ARCHIVE#NUMBER'` from the listing when a number occurs in both.
Each archive needs a distinct, time-zoned observation to order a cross-file comparison.
Older turn records report the directory alone. The other Mac can resolve a continued chat
after the originating Mac syncs the archive with a version that records the chat ID.

The listing and comparison read the exported archive without opening conversation blobs or changing the chat. An older or
partial archive can lack turns. Consult the original native records when a needed observation is missing. The source
repository on a worktree attachment can sit inside the original workspace. Confirm the binding, claims and unread
mail through Synthesis separately. A changed directory and an intact project binding can occur together.

Use a harness recovery control only if it offers that exact workspace and preserves the shared checkout.
Codex's **Hand off → Local** can move Git state and select a local branch. If it offers a nested repository,
or someone else's edits would move, leave it untouched. Verify the directory and permissions in a fresh native
turn after recovery. A chat can already belong to the right sidebar project while its primary checkout is elsewhere.
Moving its sidebar entry or changing a shell's directory cannot establish recovery. A coordinated switch to the
Codex CLI can request a working root with `codex resume --cd <original-directory> <session-id>`. Confirm the other
client is idle and inspect a fresh native turn before relying on it. This does not restore the desktop attachment.

**For the client that owns the Codex chat**, use the following checks on the Mac with the original
rollouts. Keep the chat idle. Record the project binding, claims, unread mail, index and working files
before the move. Leave the publication checkout in place. The person chooses whether to return.

1. Run `synthesis sessions workspace THREAD --json --resume-request 'ARCHIVE#NUMBER'` with the full
   chat ID and the archived turn before the move. Keep the returned JSON privately as a receipt.
   It contains both directories. Preparation reads local rollout metadata for this chat, including
   continuations. It finds the last turn in the selected directory before the move and the latest
   displaced turn, even when the export omitted repeats. Check both turn IDs and the exact target.
   A prepared request grants no authority and changes nothing.
2. Only the initialized app-server client with exclusive control of this idle chat can use
   `synthesis.sessions.resume_codex_workspace(thread, plan, request)`. Pass the approved chat ID,
   the reviewed JSON object and the owner's synchronous `request(method, params)` returning the
   protocol result. The helper rechecks the plan and `thread/read` before one `thread/resume` with
   only `threadId` and `cwd`. It leaves permission choices to the client. A matching reply still
   awaits a native turn. If the outcome is uncertain, inspect that client before any retry. Do not
   start a competing server, change permission settings or use a Git handoff to approximate this move.
3. Have the owner inspect one fresh turn without writes. Run
   `synthesis sessions workspace THREAD --json --verify-resume RECEIPT` with the unmodified saved
   file. The previous turn must be the one named in the request. Check the original and fresh native
   turn IDs. Exit 0 means the recorded workspace fields match. Exit 1 means a difference. Exit 2 covers
   stale requests and incomplete evidence, including absent roots. Check missing fields in the owning
   client. Verify the project, claims, inbox and other writers' files separately before resuming work.

The desktop chat still needs a native control that selects the enclosing workspace on that same
thread. A result from another client cannot establish its desktop attachment.
[Codex app-server protocol](https://developers.openai.com/codex/app-server/)

Claude Code can locate a session by ID with `claude --resume <session-id>` from another directory.
Its `/cd` command moves the session into the destination's project storage. Confirm the owning
session's directory and permission mode after resuming. [Claude Code sessions](https://code.claude.com/docs/en/sessions)

In DeepSeek's SDK, reopen the recorded ID with `resumeSession(id)` and read its directory with
`getWorkingDirectory()`. Call `setWorkingDirectory(originalDirectory)` on that same session when a move
is needed. Reopen the same ID and read the directory again to verify persistence. Check the sandbox's
reported permissions separately. [DeepSeek SDK client](https://github.com/deepseek-ai/deepseek-harness/tree/dsh-v0.2.2-rc.5/packages/sdk/client)

A Claude Code child's transcript does not establish its parent's workspace. DeepSeek's native hook payload can
report the working directory, sandbox mode, primary sandbox root and additional writable roots. The archive
command covers Codex and Claude Code. An unavailable DeepSeek sandbox leaves its write scope unknown.
Both Claude Code and DeepSeek can run the shared publisher in their current
workspace. Compare only fields the harness actually reports and keep transcripts and permission details private.

In DeepSeek’s interactive chat, run `/synthesis-workspace` before continuing work after a checkout change or
harness update. Read both comparisons. A chat can use a linked checkout even when its file sandbox still names the
starting folder as its primary writable folder. If either comparison is unexpected, select the intended workspace
in the client and check again before editing files. A missing comparison identifies which native setting DeepSeek
could not report. The command reads the session’s reported paths and file policy, keeps the names private and
uses no model call. The Synthesis project binding, claims and inbox still have their own checks.

### Integrate a full handoff

On 2026-12-01 several sessions with disjoint claims shared one checkout of a records repository. The checkout's main
and the remote's main had both moved on. One session's tracked edits and untracked files, one of them at a path the
remote now tracked with other bytes, blocked another session's merge and push, and nothing kept each session's work
apart. Disjoint claims keep sessions off each other's files; they give no session a clean place to integrate. So no
session merges, rebases, stashes or pulls in a checkout that holds another session's work:

- **Concurrent writers keep apart.** Source work in parallel goes in worktrees of its own, made from the fetched
  upstream (`synthesis worktree create <repo> <path> <branch> --from <remote>/<default>`), whose branch then tracks
  it, so its handoff publishes there. Records stay in the canonical checkout (binding rule 1) under narrow claims:
  exact files, or one project's folder.
- **Completed, claimed work is committed.** `synthesis handoff` and a close (`synthesis release`) commit the changed
  files under the session's claims, every hook running, and record the commit as the session's in the board's
  commits log (`~/.synthesis/v5/board/commits.jsonl`, kept 14 days). A close does not publish: on a branch with an
  upstream it says that its commit is not published and that `synthesis handoff` publishes it. Releasing an area as
  it finishes
  (`synthesis release <paths>`) is the checkpoint during work. Work in progress stays uncommitted under its owner's
  claim, or goes to a named owner with `--hand-to`.
- **A handoff publishes only the session's own commits, from a clean checkout of the upstream.** It fetches. A branch
  that holds nothing but the session's commits on top of the upstream is pushed as it is. Otherwise (the remote moved
  on, or the branch holds another session's commits) the session's own commits are applied oldest first on the
  fetched upstream in a temporary worktree of it, each committed there with `git commit` so every hook judges it,
  and pushed as a fast-forward. The worktree holds only the files those commits change, and each `.gitattributes`. A
  repository with hooks of its own names what they read in `.githooks/reads` (`synthesis-git-hooks`,
  references/per-repo-overrides.md), and the worktree holds that too. Where it names nothing, and with a merge driver
  or any other hook of its own, which may read any file, the worktree holds them all. In a large repository that copy
  takes minutes, and git is stopped after 30: run the handoff in the background there, since a shell with a shorter
  limit would stop it midway. An upstream that moves meanwhile is fetched and tried again, three times in all.
  A conflict publishes nothing and names the files; the session's work stays committed in its checkout for it to
  reconcile, by hand or in a worktree of its own. A commit is the session's when the commits log records it so.
  One the log gives to another live session is never published; any other is the session's when every file it
  changes lies inside its claims and no other local branch holds it.
- **Landing moves a checkout to its upstream past work it does not touch.** After publishing, the handoff lands its
  checkout on the upstream, a publish of selected records (`--records-only`) included, and `synthesis worktree land`
  and `retire` land the main checkout, when every commit it
  holds is there already by content (a copy published from a clean checkout counts) and no uncommitted file,
  modified, staged, untracked or ignored, lies at a path the move writes: by a fast-forward, or by
  `git reset --keep`, whose old tip stays in the reflog. A fast-forward can keep an unrelated staged edit.
  The second operation replaces the entire index, so it waits for all staged work, even in another project.
  A checkout that holds the upstream's files under other commit IDs, every commit a copy published from a clean
  checkout, needs neither operation: the branch alone moves, and only from the commit that was inspected. No file
  or index entry changes, so staged work stays as it is, and a commit made at that moment stays on the branch.
  The handoff can still publish the sender’s changes from a clean checkout. The report names whose staging
  needs to finish before the shared checkout can move. An ignored file where Git would write also stops
  the move. A live claim by another session protects even a clean file the update would change. The
  update stops if it cannot check the file list, local changes, Git operation or claims, or if the branch
  or commit changes during inspection. A checkout in the middle of a merge, rebase, cherry-pick or revert someone began is left as it
  is, since moving it would end that for them.
- **Review project settings before updating a shared checkout.** If the incoming
  change adds, replaces or removes a sandbox-reserved settings file, the checkout
  stays on its current commit. This applies to handoff, landing and the update
  after retirement. A published commit can therefore be on the remote while
  the local checkout waits for the project owner. Report both states. An
  unchanged settings file leaves ordinary updates free to proceed.
- **Waiting work is surfaced to its owner, never moved.** When a commit no remote holds, or uncommitted work where
  the upstream changed, keeps a checkout from landing, the line names each piece and whose it is (`id (project ·
  harness)`, from the live claims, else the claims log), and each owner hears it on the board at its next prompt,
  once an hour at most. Nothing of it is stashed, discarded, reset over or committed by another session; its owner
  publishes it with its own handoff, or keeps it in a worktree of its own.
- **Every reader counts by content.** `synthesis resume`, the doctor's unsaved records, the strand scan and
  `synthesis review` count a commit whose copy was published from a clean checkout as neither behind nor unpushed
  (the strand scan reports it as `published`), and name `synthesis worktree land <repo>` as the step for a checkout
  that holds such commits and is behind its upstream.

## Priority, stale claims and takeover

- **Autonomous claims keep priority.** When an autonomous session (an autopilot
  run) and an interactive session overlap, the autonomous session keeps its
  claim; the interactive session yields unless the principal explicitly
  reorders them. Ask the holder to release with `synthesis msg` first.
- **Stale claims are advisory, never deleted by hand.** A session quiet for
  8 hours shows as STALE in `synthesis who --all`. Its claims stop blocking
  commits, but its session file and claims stay on the board, and a new
  overlapping claim is still refused until you ask for the takeover. The one
  sanctioned transfer is `synthesis claim <paths> --take`: it removes the stale
  holder's overlapping claims, grants yours, and posts a notice the holder sees
  when it wakes. Never release, edit or delete another session's claims or session file.
- **Live but idle is not stale.** A live holder is asked, not overridden: post a
  message, and when it does not answer, ask the principal.
- **A seat in a live wait stays listed.** A session that holds a live wait
  (`synthesis wait`, the synthesis-waiting skill) is listed by plain
  `synthesis who` for the wait's whole bound, marked `waiting until HH:MM`, and
  a message still reaches it. Once it has been quiet for 8 hours its row also
  says STALE and its claims go stale like any other's: the wait keeps the seat
  reachable, not its claims.

## Browser tabs shared by chats

Claude Code can record a new Chrome tab automatically when its verified workspace device has a [local tab profile](../../synthesis-agent-guardrails/references/config.md#keys). A create request alone leaves the tab unclaimed. At the next browser call, a shell check of `synthesis tabs mine`, turn end or resume, Synthesis matches the extension's success to the same call, chat, agent, profile, selection and browser lifetime. Look for the new task in `synthesis tabs mine`. Finish that task once. A recorded hold survives a turn ending. It gives no permission to close the page.

On that same verified connection, page reads, navigation, clicks, form entry, uploads and page scripts take a hold before using an existing tab. Listing available tabs takes none. A missing or ambiguous tab ID protects the whole profile. The chat and each of its helpers have separate holds. Repeated reads share one hold until that reader finishes. Finish the hold only when all work that uses it is complete, even if the browser call failed. Borrowing a page never establishes that the chat created it.

When another chat reserves a close, the page call waits. The reserving chat can read the exact page or take a screenshot for its final inspection. Cancel the reservation before resuming work. If a batch includes an unavailable tab, the whole batch waits and the other tabs gain no partial holds.

For a missing or uncertain result, verify the native identity before manual registration. A create call returns a creation result, alone or as a step of a batch. A batch records each tab its create steps opened when every step's part of the result reads as the extension writes it; any other result records nothing, and the tab is then registered by hand. A navigation called alone, outside a batch, returns a creation result in two cases. With `newTab`, the extension names the tab it opened. With no tab named, it lists the group it called for first and says that group's tabs were opened for this task: a group that holds only the tab the navigation ran on, with no selected tab, is one that call made. A navigation that names no tab also holds the whole profile, since its tab is unknown until it answers: finish that hold once `synthesis tabs mine` shows the new tab. Listing tabs with `createIfEmpty`, called alone, returns a creation result when the listing shows a group that call made: one tab, at the browser's new-tab page, with no selected tab, in a group whose number no earlier result in the agent's own record holds. A listing that records nothing says nothing, so look in `synthesis tabs mine` after one that opened a tab. Record by hand, before the first page call in it, a tab that a navigation or a `createIfEmpty` listing opened as a step of a batch, a tab whose creating call returned any other result than those described here, and a tab that a page opened itself: that page call holds the tab as borrowed, and a borrowed tab cannot be claimed afterward. Use the manual steps below for other clients, unmapped profiles and popups without their own verified creation result. A browser may close temporary tabs at turn end. Use its own handoff control as well as a hold for any unfinished work. A changed number or a restored page needs fresh evidence.

A chat answers for the work it does in a tab. Use the same local Synthesis board from Codex, Claude Code or DeepSeek Harness. At the first browser action, verify the ordinary browser profile and record a short opaque task reference in the project's private checkpoint. Keep page titles, addresses and the reason the tab matters in that project. Use the same identifier for the physical browser profile in every project that uses it. If the connector cannot establish that profile or the chat cannot record its hold, keep the affected tab open and record the gap in the task. Never infer a free tab from an unavailable board.

- When an authorized browser opens a new tab for your task, confirm the returned tab and record `synthesis tabs opened --browser chrome --profile PROFILE --instance RUN --tab ID --task REF`. For an existing tab, use `hold` before working in it. A borrowed tab stays under its original owner's control. Multiple chats or tasks can hold the same tab. On handoff, the recipient takes its hold before the sender finishes its own.
- For a local Mac browser, `synthesis tabs instance --browser chrome` (or `safari`) reads the running app's process and launch time without opening a window or reading a page. Obtain it before and after resolving the tab. Both reads must agree. Registration and close reservation check the lifetime again. Use a common, browser-native tab ID from the authorized browser connection. An extension's `browser.tabs` ID is suitable when the connection establishes that namespace. A provider-specific handle, a Safari tab position, a URL or the frontmost window alone cannot establish it. In a harness's sandbox, where macOS lists no processes, the command goes by the process Chrome's own lock file names and gives the same answer; Safari keeps no such file. There, and on platforms without a verified lifetime reader, use a profile hold.
- If the connection cannot prove the exact tab, take a **profile hold** with `synthesis tabs hold --browser BROWSER --profile PROFILE --task REF` before using the profile. Release it when done. When an exact hold becomes possible, take the exact hold first. The profile hold protects tabs even when chats use different browser tools. Never inspect a private window or another profile to resolve an ambiguous handle.
- At task completion and before parking a chat, read `synthesis tabs mine`. Use `finish` with the same scope and task for each tab you no longer need. Keep references for unfinished work in the checkpoint. A turn ending, a crash or an idle chat leaves its holds intact. At resume the owning chat gets a reminder. If the work is complete, it may also close its own released tab after the save and live-state checks in the weekly ritual.
- When the person asks you to leave a page open for them, record the handoff in the private checkpoint and run `synthesis tabs keep --browser chrome --profile PROFILE --instance RUN --tab ID --task REF` with the verified browser and the task you hold. This finishes that one use. The board protects the tab even after the last other chat finishes. A later inspection uses `hold` and `finish` and leaves that protection intact. For a transfer to another chat, have it take its own hold before you finish yours. If you cannot verify the exact tab, keep the protective hold and record why.
- Before a close, check `status` for that exact tab. An owner attached to a completed-looking task gets one question through the normal board, grouped by task. Wait for its actual answer. A missing answer leaves the tab open. For a retired or unreachable chat, take the specific question and task evidence to the principal. An old untracked tab needs its own decision. The board stores no browsing history and cannot observe a person's unsaved work.

At the first review after installation, have each identified chat reconcile its outstanding browser tasks from its own checkpoint. For an older tab, use a saved task record or an actual browser-tool receipt to find its likely owner. Ask once about the related tabs. The original chat can record an untracked tab as opened if its successful creation receipt and a fresh read identify the same native tab and browser lifetime. It can then release finished work in that pass. A matching URL or timestamp cannot establish who opened a tab. When all contacted owners are unreachable, record that observation as `owner_unreachable` in the private weekly inventory so the next review brings the principal one concrete decision.
- On `reserve`, take an exclusive reservation on that tab. A new hold and the reservation cannot both succeed. Re-read the actual tab, profile, browser lifetime, human use, drafts and saved link. The weekly reviewer checks the entire profile again and supplies its own new `read_id` with the tab. Cancel if anything changed. Act on `close` only after this check. Confirm the close in that same browser lifetime as described below: from the extension's own results when Claude Code closes its own reserved tab, and with `closed --read FILE` otherwise. An interrupted close appears in the reserving chat's `mine`. When the weekly review says `verify-close`, confirm the missing tab before recording completion. On an uncertain outcome keep the reservation and inspect before any further action. All browser permissions and confirmation dialogs apply.

A task can end while another chat holds the page. After the last reader or profile hold ends, `synthesis tabs mine` lists the tab for its opener as `review`. A reservation moves the work to the closer. Cancellation returns the review to the opener. Review alone never authorizes a close. Read the private task record and recheck the live page. If you cannot reconcile them, keep the page open.

On any day the opening chat can use the [single-tab review](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.1/skills/synthesis-daily-rituals/references/weekly-and-longer.md#friday-browser-tab-review) with `--ritual task-complete`. It checks the exact tab before reservation and checks a new read after it. When the rituals collection is unavailable, keep the same checks manually. Use the browser's normal UI for any close, or the extension's own close call for a tab you reserved. The identifier returned with a reservation belongs only to that check.

**If the browser closed a tab first.** At task completion, finish your hold as usual. Check `synthesis tabs mine` for the original identity. The weekly reviewer can also discover a missing released tab across workspaces. It returns `reserve-missing` when the normal and popup inventories agree and all remaining tabs have native IDs from the same verified browser lifetime. This is a request to check the record. Leave the visible tabs untouched. Reserve only the missing identity. If another reader intervenes, leave that reader's hold in place. A successful reservation needs the new read below. A restart calls for retiring the old identity, and an uncertain profile leaves the record open.

**Confirm your own close from the extension's results.** The Claude Code Chrome extension shows a chat only its own tab group, so that chat cannot take the complete read described next. On a verified connection with a local tab profile, the chat that holds the reservation closes that tab with `tabs_close_mcp`, called alone, outside a batch. Once that result arrives, it lists its group one time with `tabs_context_mcp`, the same way and without `createIfEmpty`. At the next browser call, shell check of `synthesis tabs mine`, turn end or resume, Synthesis reads both results in that chat's own record. It records the close when the close result names that exact tab and the listing called after it no longer holds the tab, both in the reservation's browser lifetime. The extension's answer that the group no longer exists counts as such a listing. `synthesis tabs mine` then stops listing the tab as `closing`. A listing alone confirms nothing: the extension itself says a tab missing from the group may still be open. A close by a helper, a close or listing inside a batch, a tab that a person or the browser closed first, and a result that reads any other way all leave the close pending. Keep the reservation, inspect, and settle it with the complete read that follows or at the weekly review.

**Confirm one disappearance.** Identify another ordinary tab in the verified profile before closing. If the browser already closed the temporary tab, skip the click. Take a fresh inventory of all tabs in that profile and independently check the tabs in normal windows and popups. Use only nonprivate windows. In `window_tabs`, list the window/tab IDs from each check. An empty list requires a successful check of that window type. Keep the read private. Run `synthesis tabs closed --browser BROWSER --profile PROFILE --instance RUN --tab ID --read FILE` for the reserved identity. Use the profile review format with today's date, the latest reservation's `read_id` and the other known tab's native number as `control_id` at the top level. For example, if 81 was reserved and 93 remains, the caller supplies a record like this with the actual values.

```json
{
  "scope": {"workspace":"sample","host":"HOST","browser":"chrome","profile":"PROFILE"},
  "verified_profile":"PROFILE", "observed_on":"YYYY-MM-DD", "all_normal_windows":true,
  "window_tabs":{"normal":["w1-t93"],"popup":[]},
  "final_read":true, "read_id":"READ_ID", "control_id":93, "tab_count":1,
  "tabs":[{"id":"w1-t93","profile":"PROFILE","private":false,
           "native":{"kind":"browser.tabs","instance":"RUN","id":93}}]
}
```

The board checks the supplied observations. It cannot see the windows itself. Omit addresses, page content and titles. If the view is incomplete, lacks a control, or still shows the reserved identity, leave the close pending. Inspect again before acting. A replacement ID carries no authority to close it.

When the browser has restarted, finish only your own completed tasks against their original identities. To retire your pending review or interrupted close, use `synthesis tabs retire --browser BROWSER --profile PROFILE --instance OLD_RUN --tab OLD_ID`. This checks that the running browser has a different lifetime. It leaves other holds in place and records no successful close. A restored page has its own identity, even if its address or number matches. Treat it as borrowed. If the lifetime cannot be verified, keep the review pending.

## Addressing a peer session

Seven recorded misdeliveries (2026-08-19 through 2026-09-02, one of them the
day after the resolver shipped) share one shape: an agent chose a target by a
display name at the moment of sending. The protocol removes that moment.

- An address is a session id, its short name, or `project:<id>`. One on another of the principal's Macs ends in
  `@<Mac>`, as `synthesis who` prints it.
  `synthesis msg <address> "<text>"` delivers to exactly one live session.
  Its next prompt shows up to five complete messages in order. If one exceeds
  1,500 characters, it and later messages stay unread. Run `synthesis inbox`
  before acting. The last line can change the request. Use `synthesis inbox --peek`
  to inspect without marking anything read. The assignment receipt identifies
  the message in both the prompt and inbox. Reading it leaves acceptance open.
- The sender checks the exact text and destination in the inbox before reporting
  delivery or waking the recipient. A short address stays in `to`. The separate
  `session` field identifies the resolved chat. If verification fails, check the
  reported message ID in the destination before retrying. A write may have
  succeeded. Delivery, a wake, acceptance and a verified result are separate.
- A project with two live sessions refuses and lists both; nothing is
  broadcast or guessed. Display names, chat titles and `[ref]` labels are never
  addresses.
- Every message carries the sender's id, so the reply resolves without
  guessing. The same text to a second session within an hour is refused as a
  broadcast.
- A plain project message reaches the sessions working the project now; a
  session that joins later does not see it. `--durable` (project addresses only)
  reaches every session on this Mac that works on the project, now or later, once
  each: use it for handoffs that must survive session turnover. On another Mac it
  is read as a carried record, once on that Mac (below).
- **A durable message travels with the project** (5.20.0). The board lives on one
  Mac, so `synthesis handoff` writes each durable message to a project that no
  session on this Mac other than its sender has been shown (`synthesis inbox --peek`
  marks nothing) into `projects/<p>/inbox/<message id>.md` (a header with the id,
  sender, address and time, then the words) and commits it with the records, when
  the session's claims cover the file. The handoff checks the exact files in the
  local commit and again on the shared branch. Only that second check marks them
  carried. The receiving session still has to read them and accept any assignment.
  A failed push or missing confirmation leaves the messages pending. Retry with
  the same files. A different file or link at a message's path stays in place
  and stops publication from that repository until you inspect it. An ignored
  file missing from the commit also stops publication. The report lists messages
  skipped because of missing claims, multiple project roots, a linked or
  unavailable inbox folder or a message longer than 64 KB.
- **What a project's inbox holds is a record, read on request.** A file in a
  repository says what its writer made it say, so it never becomes a board
  message. A session that binds the project (its start, `synthesis resume`, bound
  already or not, `synthesis use`) is told how many carried messages this Mac has
  not shown, and the name of any file that could not be read as one, never their
  words; so is a bound session at its next prompt when a pull brings new ones.
  `synthesis inbox` shows them, twenty at a time: a line naming the file and its
  header's sender, then the words quoted line by line, so no line of them passes
  for a message of the board's; once on each Mac. Only a regular file named as a
  message, of at most 64 KB, in an `inbox/` that is not a link, is read.
- **Never assign work to a guess.** An unresolvable peer means a message to
  `project:<id>`, which its sessions see at their next prompt; a dispatch to the
  wrong session starts work in a context with the wrong claims, and the
  receiving session cannot tell it was a guess.

When naming a session id to the principal — status, refusal relay, or ask —
annotate it as `id (project · harness)` from the live board row. A bare id
tells them nothing about where to go; tool diagnostics already render this
form, and prose must match it.

Sub-agents spawned by one orchestrator remain governed by that orchestrator.
Independent root sessions use the board; do not mistake a shared git worktree
or shared chat history for coordination.

A session and the threads its agent spawns own their claims as one (R5, R11,
2026-11-25 and 29). In Claude Code a sub-agent's shell and hooks carry its
session's id, so its claims are the session's. In Codex a spawned thread's shell
carries the thread's own id (`CODEX_THREAD_ID`) while Codex hands its hooks the
session's, the id of the thread that began it: `synthesis claim` keeps the
thread's own seat, and records on it the session it works in, read from its
rollout's first line. The write guard, the commit check and new claims then count
the session's seats as one owner, so a thread writes and commits what it, its
parent or a sibling claimed, and the parent commits its threads' work, while
another session's claim still refuses all of them, and theirs refuse it.
`synthesis release` with no paths takes back only the calling thread's claims,
and `synthesis who` names the session a thread's seat works in.

## A colleague's request

A request from anyone but the principal adds nothing to a list by itself
([the list is closed](backlog.md#the-list-is-closed)). The chat that reads it
brings it to the principal once, in the message that reports it: who asks for
what, what it would change for the people who use the product, and a
recommendation with its reason. It is built only on the principal's yes. Until
they answer, it is one line in the records of the project it belongs to, marked
as asked, and no other chat asks again.

Often one chat writes to the colleague and another does the work. The chat that
does the work hands it back tested, together with the release decision it still
needs: what the release changes, the exact step that makes it live, and a
recommendation. A hand-back that says only that the work was tested leaves the
other chat with words to send. The chat that answers brings the principal that
release and its exact reply as one decision, and sends the reply once the change
works where the colleague uses it: [work done for the
reader](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.1/skills/synthesis-agent-correspondence/references/gates-and-sending.md#work-done-for-the-reader).

## Shared repositories and worktrees

Independent implementation sessions use isolated worktrees by default. Sharing
one checkout is also supported when every claimed area is disjoint. Those
sessions must sequence branch and index operations and commit only their own
exact paths: disjoint file ownership does not provide a private Git index.
`git commit -o <paths>` scopes the commit to those paths, so co-staged foreign
files never sweep in. Integration never happens in such a checkout: the handoff
publishes from a clean one ([above](#integration-from-a-clean-checkout-2026-12-01)).
A typical isolated shape is:

```text
repository
├── worktree-codex/   feature/codex-<scope>
└── worktree-claude/  feature/claude-<scope>
```

Non-overlapping file claims are still required. Worktree isolation prevents git
index and branch collisions; resource claims prevent semantic collisions.

`synthesis worktree` takes every path explicitly and never picks a repository
from the current directory:

- `create <repo> <path> <branch> [--from <ref>]` claims the path and inspects the
  selected commit before checking out files. If the commit tracks project settings
  reserved by the sandbox, the command prints their names and leaves them out of
  the linked worktree at every depth, including names that differ only in case.
  Other files follow the source checkout's
  selection, including any existing sparse checkout rules.
  Git can enable `extensions.worktreeConfig` in the shared configuration on
  first use. Confirm authority for that change. If another writer holds the
  configuration lock, leave it in place.
  This also applies outside the sandbox because an agent's worktree can later be
  opened by a harness that loads project hooks or servers. A new branch from
  `<remote>/<default>` tracks it. If creation fails before checkout starts, the
  command can remove an empty registration after taking Git's index lock and
  confirming that the index is absent. It releases a claim it acquired. Once checkout
  starts, or if the index, its lock or working files may hold data, it keeps the
  worktree, branch and claim for inspection.
- `retire <path> [--delete-remote]` removes a worktree only when nothing would
  be lost: it refuses dirty trees (ignored files included, naming them), work
  not merged into the freshly fetched remote default branch (a squash merge
  counts only by identical content), the main checkout, a locked worktree, the
  current directory's tree, and a tree inside another live session's claim.
  "Merged on the remote" is the bar; a stale local ref proves nothing.
- `land <path>` moves the main checkout to the remote default branch when it
  is on that branch, holds nothing the remote lacks by content and the update
  clears the checks above. Uncommitted work elsewhere never blocks it. The
  command identifies a reserved path or tells the owners of blocking work.

## Release trains

Path claims keep concurrent sessions off each other's files, but some
resources are not files: a repository's release identity (its `main`, its
version number, its changelog top) is one shared slot that every releasing
session mutates. Five same-day overtakes between two parallel release
trains (2026-09-01) showed that message-based sequencing fails exactly when
it matters — an autonomous session mid-transaction does not re-read the
board between authoring a version and merging.

The pattern: claim the one path that stands for the release, as the release
skill names it (R7.7), from version authoring through the gated release, and
release it immediately after. Identical claims conflict, so the claim is the
lock. A dead holder's claim goes stale after 8 hours; take it over only with
`--take` after messaging the holder, or on the principal's word.

## Digests: what survives a crash

Semantic continuity does not come from copying chat transcripts. The durable
digest of a session is the controlling plan file updated at every phase
boundary (decisions, evidence, open loops, approval gates, user
instructions), plus the session-log entry written at close. A session that
dies mid-flight loses at most the work since its last plan-file update —
which is why the update belongs at every phase boundary, not at the end.
Contributor sessions get the same protection from their contribution
artifact. No separate digest artifact exists, deliberately: a second place
to record decisions is a second place for the record to drift.

## Pauses, crashes and merge requests

A pause is a coordination event: write the project checkpoint or contribution
artifact; message any affected session; release the claims. When the work will
continue on another Mac, also run `synthesis handoff`.

A crashed or closed session's claims go stale after 8 hours and stop blocking
commits; its successor takes over only the overlap it needs, with `--take`.
Removing a live session's claims is the principal's decision, never another
agent's.

A merge or fast-forward request sent to another session names the target head
it was tested against (`fast-forward clean as of main=<sha>`); the receiver
re-runs `git merge-base --is-ancestor <current-target-head> <source-head>`
against the target's current head, not the named sha, before acting, and any
advance of the target since the named head invalidates the claim.

## Newer state and version skew

A plugin release reaches the sessions on a Mac at different times, so version
skew between the files and the code reading them is a permanent condition, not
a transition (origin, 2026-09-01: a session on an older cache read a freshly
migrated board and reported the board itself as corrupt). When you, a hook or a
script meet a board file, record or format written by a newer version than the
one running, say which version you run (`synthesis version`) and that the
plugin needs updating. Never rewrite, migrate or "repair" the newer file to
make an older reader happy.

## Durable work placement

Create long-lived worktrees, source copies, virtual environments and sole
recovery evidence under the durable workspace, for example
`~/workspaces/example/.worktrees/feature-review`. System temporary directories
and session scratchpads have no durable retention contract. Their retention
varies by OS, administrator policy, storage pressure and file timestamps; never
promise a universal number of safe days or keep them alive by touching files.
`synthesis worktree create` warns when the path is under a temporary directory.

A vanished worktree or tracked file is unexplained loss evidence, not
retirement. Preserve the common Git directory, refs, surviving files and logs
before any separately authorized recovery. Never prune to make disappearance
look like retirement.

## Across Macs

The board is per Mac: claims coordinate sessions on one machine. Git carries
project records between Macs. Hand work over with `synthesis handoff` on the
source Mac and verify its final READY line. On the destination, fetch the
knowledge repository's upstream. Fast-forward a clean checkout that is only
behind. Then run `synthesis resume <id> --refresh` and check the newest
session entry. If the fetched checkpoint differs, the refresh names its
commit and shows the role assigned to this session there alongside the local
brief. An assignment in the preview grants no permission to edit. When the
committed project directories match, a handoff that combined several commits
into one counts as current even if the repository histories differ. Check
local edits and unpublished branches separately. If the fetched project
matches an earlier checkpoint on your local branch, resume shows the number
of differing paths and names up to ten. Compare them before combining the
records. The same result can mean that you saved another decision locally
or that the other Mac reversed one. A match in history gives neither copy
priority. The staged files, working files and current branch stay in place.
If the fetch fails, tell the user which local checkpoint is available.
Simultaneous writes to the same records from two Macs are prohibited. A branch
that only diverged is integrated by the handoff from a clean checkout; a
conflict between two copies is reconciled by hand, never by which copy is newer
by date.
