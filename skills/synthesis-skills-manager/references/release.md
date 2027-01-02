# Releasing the public plugin (v5)

## Contents

- [Why release is a script](#why-release-is-a-script)
- [The procedure](#the-procedure)
- [Run from the installed runtime, with no code](#run-from-the-installed-runtime-with-no-code)
- [What the script refuses, and why](#what-the-script-refuses-and-why)
- [An install asks nothing about tests](#an-install-asks-nothing-about-tests)
- [Each harness's own commands](#each-harnesss-own-commands)
- [Why a client's own version report is not sufficient evidence](#why-a-clients-own-version-report-is-not-sufficient-evidence)
- [The closing check: the installed runtime's own code](#the-closing-check-the-installed-runtimes-own-code)
- [The release train: one publisher at a time](#the-release-train-one-publisher-at-a-time)
- [The stable path: never pin a version](#the-stable-path-never-pin-a-version)
- [The merge gate: branch protection and auto-merge](#the-merge-gate-branch-protection-and-auto-merge)
- [After the release](#after-the-release)

## Why release is a script

`scripts/release.py` exists because the release sequence has exactly one failure mode
that matters and it is silent: the repository is the plugin (the marketplace manifests
carry no version and point at `./`), so pushing IS publishing — but each client keeps a
**version-pinned installation that does not follow the remote**. A
pushed-but-uninstalled release leaves the running clients behind their own source with
nothing visibly wrong. Muse rotted that way for weeks because nothing reinstalled it
(lesson 2026-09-18, unverified client installs rot silently).

v5 keeps only what that needs: preflight, the release train, publication, installation
with each harness's own commands, and byte verification. PR CI is the only test gate;
the script does not rerun the suite.

## The procedure

1. **Claim the train before authoring the version bump:**
   `synthesis claim <main checkout>/CHANGELOG.md --goal "release vX.Y.Z"`.
2. In a pull request, bump `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.muse-plugin/plugin.json`, `.antigravity-plugin/plugin.json`, `.dsh-plugin/package.json`, `.opencode-plugin/package.json` and `synthesis/adapters/opencode/guard/package.json` together and add the CHANGELOG entry for that
   version. Merge once CI passes.
3. From a clean checkout of the merged default branch, run the release launcher the installed
   runtime carries, alone on the line with absolute paths
   ([below](#run-from-the-installed-runtime-with-no-code)):

   ```bash
   ~/.synthesis/v5/bin/synthesis-release --repo-root <absolute checkout path> --dry-run
   ~/.synthesis/v5/bin/synthesis-release --repo-root <absolute checkout path>
   ```

   It prints one line per stage, then `release complete: vX.Y.Z` (exit 0) or
   `release NOT complete: vX.Y.Z` (exit 1). Its closing check is the installed runtime's own
   `synthesis doctor` ([below](#the-closing-check-the-installed-runtimes-own-code)).
4. A harness line reading `NOT verified` names each missing, differing or extra file.
   Fix the cause and rerun; `--install-only --tag vX.Y.Z` installs and verifies that tag from
   a fresh clone without publishing again (also the command for a new Mac, where no runtime is
   installed yet: there the checkout's copy runs it, `python3
   skills/synthesis-skills-manager/scripts/release.py --install-only --tag vX.Y.Z`).
5. On success the script releases the train claim. On failure the claim stays with
   this session, on purpose: the next attempt is still this session's.

## Run from the installed runtime, with no code

Since 5.22.1 the guard holds a program that names synthesis's writers or runs from the
protected runtime until the principal types a code, so every release waited for one. The
principal's ruling of 2026-11-15: run releases from the protected installed tool, without a
code. The runtime carries the release tool and what it imports (the scripts of this skill
and of `synthesis-onboarding`), and install, and every session start after it, write the launcher
`~/.synthesis/v5/bin/synthesis-release` beside the hook's. Every launcher runs the
interpreter pinned at install: its own real path, owned by root with every folder above it,
writable by neither this user nor its groups, with `-I -S` under `env -i`, keeping only the
variables the runtime was measured to read, with the system's own folders first on PATH. So
no `python3` placed earlier on PATH, user site file, `PYTHONPATH`, `DYLD_*` variable or
compiled file in Apple's cache runs inside it (review round 1 of 5.23.1, P1, P3 and A4).

Choose Claude Code, Codex, Muse, OpenCode and Google Antigravity with a comma-separated `--clients` list of `claude`, `codex`, `muse`, `opencode` and `antigravity`. Each named app runs once. An unknown name or missing entry in a list stops the command before release preflight. The release tool accepts an explicitly empty list for zero client installations and reports a live run with no verified client as incomplete. Add `--dsh` to request the DeepSeek adapter. Its separate package approval covers the initialized profiles.

### Conditional release

When the person approves publication after CI, record the exact tree, destination,
client list, required checks and latest UTC start in the preview. Carry that decision
into the installed launcher with `--approved-tree <full-tree-id> --start-by <YYYY-MM-DDTHH:MM:SSZ>`.
Use both options together for a release. The tool checks the tree in its fresh clone after
main CI passes and rechecks it and the deadline immediately before the first remote push.
Time spent building collections counts toward the deadline. A different tree or an
elapsed deadline requires a new decision. A timely publication can finish its install
and verification afterward. If the person cancels before dispatch, cancel the pending
release. The flags record limits on a release the person already authorized.

The guard lets exactly that launcher run with no code: alone on the line in plain words (no
quote, variable, pipe, redirect or second command), by its absolute path, with only the options
the tool documents (`--repo-root` by an absolute path for a release, or `--install-only --tag
vX.Y.Z`; `--dry-run`, `--clients`, `--dsh`, `--session` as the asking session's own id; no
abbreviation), on the canonical checkout above. `--dsh` installs synthesis's adapter into DeepSeek
Harness from the clone as `setup.py dsh` does, after the runtime, and only when given: that step waits
for the principal's own code, a release whose dsh step waits or fails is not complete, and synthesis
claims protection in dsh only as far as its live run passed (`docs/runtime-integration.md`). The same line passes from Codex's shell tool
(`bash -lc <line>`). The tool run by its own path, a checkout's copy of it, one elsewhere, or a
program that loads its modules (found by file, so a project's own `release` or `setup` runs as
before) runs nothing and goes back to the chat, asking nobody: the launcher does the same with no
code (5.84.0). The launcher with other options or on another checkout runs, and the tool itself
refuses what it cannot release. An install by the setup script it carries waits for the
principal's code.

The checkout only says what is released, and the commit preflight read is the one released.
Everything built, pushed, exported and installed comes from a fresh clone of the repository
that the run makes from GitHub, with git's own config left out, in a folder of its own in the
protected releases folder of the launcher's own home (its name the run's pid and a random
part): git computes each object's id as it fetches it. The collection files go into the clone's
objects from memory with `git fast-import`, and the tree written is held to the ids their bytes
give. The stable runtime is installed from that clone, its staged copy checked against the tag's
listing before `current` moves, and the release refuses a version older than the running runtime
or GitHub's highest version tag (read from its tags by git, never by a `gh` found on PATH).
`install.install` replaces an installed runtime only on the principal's code for exactly the
staged copy, or with the one grant the hook writes when it lets the release launcher's line
through: an install of that tag, spent once, only for the tool's fresh clone whose HEAD is the
commit GitHub's tag names, its tracked tree clean and its staged copy that commit's files (it
trusts no main program or interpreter flag). The harness commands a release runs (`claude`,
`codex`, `muse`, `gh`) are found where this user writes, so the release reads the install's
listing from the verified commit before any of them runs and holds its clone to that commit
after each one, stopping where one changed it. A release
older than the running one is a rollback, which needs his code on every route, and no keyword
passes that. One install runs
at a time in a synthesis home, under a lock (its file is one this user may only write, so no
program that only reads can hold it). Review rounds 1 to 4 of 5.23.1 found and closed the rest
(A1 to A3, N2, N3, N7, N8, N10, M2, M4, Q4).

## What the script refuses, and why

Before anything is pushed it refuses when:

- the repository root is an installed plugin copy (a harness cache or Muse bundle), not
  a source checkout;
- the checkout is not the canonical one: origin, and every remote's address for fetching
  and pushing as git uses it after any rewriting, the synthesis-skills repository on
  GitHub; on `main`; its own git config, and a worktree's, setting only keys that run no
  program and send git nowhere (a file monitor, hooks, a credential helper, a proxy or an
  include is refused before git can run it);
- the tree has uncommitted changes;
- HEAD is not the tip of that repository's `main` as GitHub serves it (read with git's own
  config left out), or GitHub already has the version's tag at another commit; for
  `--install-only`, GitHub serves no such tag, or its commit is not on `main` and `stable` in
  the fresh clone;
- the version is older than the running runtime or than GitHub's highest version tag, or
  GitHub's tags cannot be read;
- the fresh clone cannot be made at that commit, or does not hold that version;
- the four manifests (the three plugins' and the DeepSeek Harness adapter's package) disagree or lack a version;
- the CHANGELOG's newest entry is not that version;
- the version's tag already names another commit;
- CI has not passed for HEAD on that repository (read with `gh run list -R
  github.com/synthesisengineering/synthesis-skills --commit`; unknown is not passed). While HEAD's own run has not
  ended, or where it failed only because GitHub gave some of its jobs no machine (each job that did not pass is listed
  as cancelled, with no step begun and no machine named, and the summary job `ci` failed with them), the run of the
  pull request whose merge HEAD is stands for it, only where
  GitHub and a fresh clone show every part of this: GitHub names that pull request, into `main` from a branch of
  this repository, its base never changed and never moved back; HEAD is the merge of its head that left the head's
  files as they were; merging the head into each commit `main` has that the head has not (twenty at most) gives
  those files again, so whichever commit `main` stood at when the run began, it tested these files; every pull
  request from that branch was into `main`; and every run for the head passed, the pull request's own in every
  job, none skipped. The release's output then names the run it went by. What is not shown is not assumed: the
  release waits for HEAD's own run, and a run of HEAD that failed in any other way is never stood for. An install by
  tag asks nothing about CI ([below](#an-install-asks-nothing-about-tests));
- another live session holds the release train;
- the five collections, built from HEAD's commit by the clone's own `build_collections.py
  --tree` in a process of its own, fail a check, the clone holds no such script, or the
  collections file cannot be read ([collections.md](collections.md)); a dry run builds and
  checks them too. The release that first ships this is made with its own release tool:
  install the merged checkout's runtime first (`synthesis install <checkout>`).

Publication pushes `main`, `stable`, the tag and the collections to every push remote,
one atomic push per remote, so a channel or pin never moves without the others. The
collections go as the `collections` branch: a commit whose tree is the five built
folders and their two marketplace files, on top of that remote's head of the branch, so
no release rewrites it; a run again reuses a head that already holds the same tree.
Success is read back with `git ls-remote`, never from an exit status: a piped push once
reported success while nothing moved (lesson 2026-09-21, release train quiet tree and
exit codes).

Then the GitHub release: for each GitHub remote, the script creates the release for the
tag (`gh release create --verify-tag --latest`, titled "Synthesis X.Y.Z", its notes the
version's CHANGELOG entry) unless it exists, and reads `gh release list` back until that
tag is the latest. A visitor reads GitHub's release list as the current version; before
5.3.9 v5 releases created none, and the list showed a 4.x release as latest.

Then the Homebrew formula, for the canonical repository only (a fork's release leaves it
alone). The script reads `Formula/synthesis.rb` on the tap's `main`, downloads the tag's
archive with `curl` and computes its sha256 as Homebrew will, and, unless `main` already
serves that archive, opens a pull request on the tap from a `synthesis-X.Y.Z` branch that
sets the formula's `url` and `sha256`, then sets it to merge when its checks pass (`gh pr
merge --auto`). The tap's own checks install and test every formula, so a formula that
cannot install never merges. A rerun reuses the open pull request. The pull request goes
up before the harnesses install, so its checks run meanwhile; after the closing doctor
the script waits up to 30 minutes for the merge and reads the formula back from `main`.
Failed checks, a closed pull request, no merge in time, or a `main` that does not serve
the tag leave the release not complete. From 5.0.3 to 5.3.11 no release moved the
formula, so `brew install synthesisengineering/tap/synthesis` installed 5.0.3's
onboarding, without the prerequisite checks and `--dry-run` that 5.3.3 added. The
formula is part of what a release publishes, so the approval to release covers the tap's
merge. The tap deletes each merged pull request's branch itself (its `delete_branch_on_merge`
setting, on since 2026-11-05; set it once with `gh api -X PATCH repos/OWNER/homebrew-tap -F
delete_branch_on_merge=true`). Once the merge is read back, the script deletes its own branch
if the tap has not, and reports one it cannot delete, which fails nothing.

GitHub's API sometimes answers with a server error (HTTP 5xx, or an empty error body that
`gh` reports as "unexpected end of JSON input"), sometimes after doing what was asked. A
stage that fails that way runs again, up to three times, 20 and then 40 seconds apart, and
the CI read in preflight does the same. Each stage reads what is already published before it
acts, so a second run finishes the first one's work: a release GitHub created while
answering 502 is found and not created twice, and a pull request it did not open is opened.
Any other error stops the release at once. On 2026-11-05 GitHub answered 502 to the
release's GitHub release and to its tap pull request, and the release took three runs by
hand.

A tap check whose jobs GitHub never gave a runner (each failed job cancelled before any
step ran, so the summary `ci` check failed) is run again, up to three times, and the
script keeps waiting for the merge; a check whose run is already running again is waited
for. A job that failed in its steps stops the release at once. On 2026-11-05 GitHub's
macOS runners turned away a job on `main`, on a pull request and on the tap within one
day, and the tap's stopped that day's release.

## An install asks nothing about tests

The tests run before a release is published, and never on the Mac being updated. An install
(`--install-only --tag`, the line an update runs too) runs none and asks GitHub nothing about
them, so it needs neither `gh` nor a GitHub account. The tag's commit must be on GitHub's `main`
and its `stable`: a release moves `stable` once its preflight has read that the tests passed, and
a first install, by setup or by a harness's own marketplace, reads that branch too. GitHub
protects both branches, from administrators as well: each requires the check `ci` and takes no
forced push. What an install checks is the Mac: each harness's files against the tag's, and the
installed runtime's own `synthesis doctor`.

Through 5.81.0 an install read the tag's CI again, by the release's own rule, so a Mac without
`gh` signed in to GitHub could not take the line at all. And GitHub runs the tests on `main` once
more after each merge. On 2026-12-25 one group of that second run was cut off at its ten minutes
twice, on a maintainer's busy Mac, with no test failing, and another Mac refused 5.81.0, a
published release whose files had passed every job before the merge.

An install is made by the tool of the version a Mac already runs. A Mac on 5.81.0 or older
therefore asks about the tests one last time, on its way to a newer release: before you send
anyone from there, see that the run on `main` has ended with success. If it refuses all the
same, the second line that `synthesis update` prints asks nothing about tests.

## Each harness's own commands

Installation calls onboarding's `scripts/setup.py`, so release and setup cannot drift:

- **Claude Code:** `claude plugin marketplace update synthesis-engineering`, then
  `claude plugin update synthesis-skills@synthesis-engineering`.
- **Codex:** `codex plugin marketplace upgrade synthesis-engineering` **before**
  `codex plugin add synthesis-skills@synthesis-engineering`, because Codex installs
  *from* its git marketplace snapshot — skipping the upgrade installs the previous
  release while appearing to succeed.
- **Muse:** the tag is exported into the local bundle Muse installed from (its recorded
  path must be absolute), then `muse plugins update synthesis-skills`. A first install
  uses `muse plugins install <bundle>`; Muse refuses a second install from another path.
- **OpenCode and Antigravity:** setup writes the skills bundle from the tag into `~/.synthesis/v5/install/harness-plugins/synthesis-skills`, which OpenCode's link and Antigravity's list of plugins point at. OpenCode's guard plugin is part of the runtime.

**Every Claude folder the doctor checks.** Another Claude account's seat runs Claude Code
from a folder of its own (`CLAUDE_CONFIG_DIR`), listed in the config's `claude_homes` or
bound by a `browser_routing` workspace's `claude_home` (the guardrails'
references/config.md), and the doctor checks each such folder as it checks the default one
(its `claude <folder> plugin`, `package` and `hooks` lines). So the release runs the same
Claude Code commands for each folder the doctor checks beside its own process's, with
`CLAUDE_CONFIG_DIR` naming the folder (unset for `~/.claude`, which a release run from
another account's seat counts among them), and verifies the files there against the tag
as it does the default folder's, each folder on a line of its own (`claude ~/.claude-team:
verified, …`). It asks `claude auth status --json` there first: a folder whose Claude Code
is not signed in, or does not say, is installed and verified all the same, with a `note:`
line, since the config and the doctor say to install before a seat signs in (a folder
listed before its first sign-in, or whose sign-in lapsed, would otherwise stay behind). A
folder that is not there (it is never made), or whose install or verification fails, is
named with the step that finishes it, and the release is not complete; so is every such
folder when Claude Code is not on the Mac, and a config whose Claude folders cannot be
read. The step is an install of the release for Claude Code alone, `--install-only --tag vX.Y.Z --clients claude`, which leaves the other harnesses as they are. Before this (A49), the
release installed only into the folder its own process names, each other folder fell a
release behind, and the release stayed not complete until setup ran there by hand,
`CLAUDE_CONFIG_DIR` naming it, on the principal's code. A release runs the installed
runtime's release tool, so this takes effect from the release after the one that ships
it: once that one has installed the new runtime, `--install-only --tag vX.Y.Z --clients
claude`, run then by the new tool, installs into the other folders.

A harness that is not on the Mac is skipped, not failed. Codex hook trust and Muse hook
approval stay the person's decisions: when a hook definition changed, doctor names
what to approve in Codex's Settings > Hooks and with `muse plugins approve synthesis-skills`.

Codex ties its approval of a plugin's own hooks to a fingerprint of the plugin's files
(Codex 0.166), and every release changes them, so the plugin ships no hook to Codex (its
Codex manifest says `"hooks": {}`, A47): after it installs the runtime, the release keeps
the four hooks declared in Codex's own `hooks.json` in step with the Codex folder it
verified, the only copy Codex runs, which Codex trusts by its declaration alone. The
declaration is made by the setup of the runtime it just installed, `setup.py codex-hooks
--plugin-root <that folder>` in a process of its own, never by its own copy's setup, the
release before's (A56: 5.36.0's install declared with the old setup, which copied the new
plugin commands' folder argument into Codex's `hooks.json`, and Codex dropped its approval
of three hooks); from the release after the one that ships this, since a release runs the
installed runtime's tool. A declaration it cannot write leaves the release not complete; what it
cannot take out of `config.toml` for the plugin's old copies, which nothing reads, setup
leaves as it is with a note, and the declaration stands. Codex
asks for an approval again only when a release changes a declaration or an upgrade changes
how Codex hashes one (from 0.173.0-alpha.3 the hash covers the guard's `onFailure`, A54);
the release then completes and prints the approval as waiting on the person, since no
release can give it.

## Why a client's own version report is not sufficient evidence

A client can report the intended version while the tree it actually loads is
older — a stale marketplace snapshot, a partial install, or a hand-made cache
directory all produce that state, and a report-only check passes green through
every one of them. This was not hypothetical: it is the regression that
motivated the script, and on 2026-08-24 a skill edited without a version bump left
`plugin update` a no-op while both clients reported current and one loaded stale files.

The general rule this encodes, worth applying beyond releases: **when a
verification asks a system to describe itself, verify the description against
the artifact.** A self-report is a claim, not evidence.

So the script compares every file tracked at the tag with the file in the folder each
harness reports loading, byte for byte (a missing file, a different file, or an extra
file a harness would load all fail), and also requires the reported version to match.

## The closing check: the installed runtime's own code

A release runs the installed runtime's release tool, which is the release before the one it
installs, and two of its last steps ran that older code against the newer install. Its install
moved `current` to the new release, then wrote every launcher with its own `launcher_text`, so a
release that changed that text (5.35.0 added five DeepSeek variables) kept the older launchers
until a session start ran the new hook's `refresh_launchers`, and meanwhile the new doctor failed
its `hook script` line: on 2026-12-01 the principal spent a code on `synthesis install` to put
them right. And its closing check was its own doctor, in its own process, so the older doctor
judged the newer install by its older rules, its rule for what waits on the person among them.
Since A55 the release finishes with the installed runtime's own code:

- **The launchers.** Once `current` leads to the new release, the install writes the launchers
  with its own text for the interpreter it pins, then runs the new release's own
  `refresh_launchers` for the home in a process of its own: the interpreter the launchers pin,
  `-I -S`, no environment, the home passed as an argument, its imports writing no compiled code.
  That keeps the interpreter and writes the release's own text, and where it rewrote a launcher
  it compiles the release, as the install does after it. Where the release's code cannot (before
  5.24.0 it has no `refresh_launchers`; the run fails or does not end), the install writes its
  own text over whatever the run wrote, as every install did before, and its line says so: why
  (the run's last line on stderr, or the limit), and that a session start writes the release's
  own with no code. Not `~/.synthesis/v5/bin/synthesis-release --install-only`: the launchers here
  are not the installed runtime's own yet. The installed doctor then fails `hook script` and says
  to run install, and `synthesis install` would ask a code for the same thing.
- **The doctor.** The closing check runs `~/.synthesis/v5/bin/synthesis doctor --json`, the
  launcher the install just wrote, in a process of its own, for up to ten minutes (the doctor
  bounds each question it asks). The release prints that doctor's checks with its own report and
  calls them healthy when no check fails but those that wait on the person, as each check's
  `waits_on_person` says: the installed doctor's own rule, where an older tag's doctor, which
  names none, leaves the tool's own rule to decide. It fails closed: a doctor that cannot start,
  does not finish, prints no report the release can read (no JSON object, no checks, a field
  that is not text, a status the tool does not know, a `waits_on_person` that is neither true nor
  false), or exits otherwise than its report says (the doctor exits 1 where a check fails and 0
  where none does) gives no verdict, and the release is not complete, on one line that says why. The
  installed doctor also writes down what waits under the installed release's version, so the next
  session start reads it as this release's own; the older doctor's note was another release's to
  it, read as not yet checked.

A release runs the installed runtime's tool, so this takes effect from the release after the one
that ships it; after that one, `synthesis doctor`, which runs the installed runtime's own code,
gives the verdict by its rules.

## The release train: one publisher at a time

On 2026-09-01, two agent sessions releasing this repository in parallel
overtook each other five times — each merge to `main` turned the other's open
PR CONFLICTING with checks never run — and once both authored the same
version number. Coordination-board messages failed as a serializer because
an autonomous session mid-transaction does not re-read the board between
authoring a version and merging.

Serialization is mechanical. In v5 the train is a board claim on the main checkout's
`CHANGELOG.md` (the main checkout's, so two worktrees of the repository collide on the
same path). The board's claim-overlap refusal is the mutual exclusion, and
`release.py` takes the claim itself, refusing with the holder's session id and goal
when another live session has it. Claim it before authoring the version bump, hold it
through merge and release, and let the script release it on success. A crashed holder
blocks the train by design; the user — never another agent on its own initiative —
frees it. A session quiet for eight hours is stale, and its claims with it:
`synthesis who --all` lists it marked `STALE` with its claims, and plain `synthesis who`
leaves it out unless it holds a live wait, when its row says `STALE` and
`waiting until HH:MM`. Taking a stale claim over (`synthesis claim --take`) is the
principal's call.

## The stable path: never pin a version

Instruction files and long-lived sessions that pin a versioned cache path
(`…/synthesis-skills/4.59.0/…`) go stale on the next release — on 2026-09-01
a session on a months-old engine read the shared coordination board as
corrupt, and a workspace's own day-start commands pinned a release twenty
versions behind. Hooks that named a harness-owned version folder broke a running Codex
task when a Codex update deleted that folder (2026-09-02, CHANGELOG 4.90.2).

v5 has two stable paths, both outside the harnesses' caches:

- `~/.synthesis/v5/bin/synthesis-hook` is what every hook calls. Its path never changes
  between releases, so a deleted plugin folder never breaks a running task; since 5.24.0
  its text names the interpreter pinned at install. A hook approval is another matter:
  Muse has kept its approval across every release so far; Codex trusts the hooks setup
  declares in its own `hooks.json` by their declaration, so it asks again only when a
  release changes one or an upgrade changes how it hashes one, and `release.py` names that
  approval as waiting.
- `~/.synthesis/v5/current` is the runtime. At each session start the hook passes the
  plugin folder the harness loaded, which installs the runtime only where none exists
  (the first install), and rewrites any launcher that differs from what the runtime writes;
  an install writes them as the release it installs writes them
  ([the closing check](#the-closing-check-the-installed-runtimes-own-code)).
  Since 5.24.0 a session start never replaces an installed runtime from a harness's folder,
  which the guard does not protect (the release launcher installs from a clone of GitHub it
  verified, on the grant the hook writes for its line; in a session the guard holds the
  CLI's `synthesis install <folder>`, in any spelling, for the principal's code wherever a
  runtime is installed, whatever the install would change, and only a first install into a
  home no runtime has been in needs none): a
  session start on a newer plugin says so once and names
  `~/.synthesis/v5/bin/synthesis-release --install-only --tag v<version>`, and the
  doctor warns while the two differ. Nothing older than the running runtime installs, and
  `synthesis doctor` fails when `current` is missing or its files changed. The install
  itself, run where no guard holds it, says so and spends neither a code nor a grant where
  it would change nothing (A48): `current` the link to the release it takes, that folder
  the staged copy to the byte (by the hash computed from the copy, never one the source
  names), every launcher and day-end copy a regular executable file of its own holding
  what it writes. On the code, a folder of the release's name that differs (a file
  changed, missing or extra, a wrong HASH, a link in its place) goes to the archive and
  the staged copy takes its name, `current` leading to a whole copy at every step, so the
  doctor's "run install" for changed files is the repair.

Instruction files and scripts call `synthesis` (or `~/.synthesis/v5/bin/synthesis`),
never a versioned folder.

## The merge gate: branch protection and auto-merge

"Merge only after CI passes" written as a rule is a convention any session can break by accident; the repository
enforces it instead. The CI workflow ends with one job, `ci`, that depends on every test job and passes only when all
of them passed; it runs even when one fails, so it never leaves a pull request waiting. Branch protection on `main`
and `stable` requires that one check, for admins too, since agents act with the maintainer's rights. Requiring the
summary job, not each matrix job by name, keeps the protection valid when the matrix changes. With auto-merge allowed,
`gh pr merge --auto --merge` merges a pull request the moment its checks pass, and a watcher on `main` releases it.
The release script is unaffected: it pushes `main` at the commit already there, and `stable` to a commit whose `ci`
check passed. A branch need not be current with `main` before it merges (`strict` off): `main`'s own CI on the merge
commit gates the release.

Set it once for each repository whose `main` reaches users:

```bash
gh api -X PATCH repos/OWNER/REPO -F allow_auto_merge=true
gh api -X PUT repos/OWNER/REPO/branches/main/protection --input protection.json
```

with `protection.json` holding `{"required_status_checks": {"strict": false, "contexts": ["ci"]}, "enforce_admins":
true, "required_pull_request_reviews": null, "restrictions": null}`, and the same for `stable`.

## After the release

- Read the doctor output the script prints, the installed runtime's own. Codex `hook trust`
  and Muse `hook approval` failures that ask an approval need the person (in Codex, after a
  release that changed a declaration or an upgrade that changed its hashing); the script
  prints them as waiting on your approval. Say so plainly.
- Tell the person which harnesses to restart: a restart reloads hooks and skills
  without a new conversation (lesson 2026-08-17).
