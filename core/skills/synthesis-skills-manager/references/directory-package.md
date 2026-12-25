# The directory package: the starter edition, without hooks

How the hook-free package for OpenAI's plugin directory is defined, built and checked,
and what a submission needs that this repository cannot supply. Read it before building
or submitting the package, and when its check fails.

Contents:
- What it is, and what it is not
- What it holds
- Build it, check it, and see what changed
- What fails the check
- A skill that fails leaves the list
- A skill that acts is withheld
- Moving to the full system
- What a submission asks of the owner
- What is not yet established

## What it is, and what it is not

OpenAI's public plugin directory does not list a plugin that registers lifecycle hooks
(the programs a harness runs at session start, before a tool call and at the end of a
turn). The synthesis plugin registers four, and its guards, its board, its session brief
and its approvals all hang on them, so the plugin as it ships cannot be listed there.

The directory package is a second package, built for that directory: the starter
edition, the method skills that are safe and useful without the guard (ruling C11,
2026-11-20). Each needs nothing from the runtime, and none acts beyond the conversation:
none sends, deploys or handles credentials. Each file is copied byte for byte, with a
manifest that registers no hook, as one ZIP. It is cut from the same commit as a plugin
release and has no release train of its own.

It is not the synthesis system, and it adds nothing to it: the plugin holds every skill
in the package, so a person installs one or the other, and moving to the full system
replaces it (below). An install without hooks has no
guard: nothing checks a send, a deploy, a commit, a calendar write or a destructive
command, and no approval code exists. It has no session brief, no reply check and no
`synthesis` command, and so no board, claims, doctor or handoff. The package's name and
description say so. A skill that promised a guard, in a package that has none, would
leave its reader trusting a protection that is not there; the check below exists to keep
such a line out.

Building the package submits nothing. The upload is the owner's step: the owner is the
person who publishes this plugin and makes the policy attestations a submission asks for.

## What it holds

- **The skills on the list.** [assets/directory-package.json](../assets/directory-package.json)
  names them under `skills`: the writing, review, planning and thinking methods that
  act only in the conversation. Each
  is whole but for its tests: every tracked file that is not in a `tests/` folder and
  is not named `test_*`. A test is the repository's check on a skill, not part of it,
  and one of them imports the synthesis core, which the package does not carry.
- **One manifest,** `.codex-plugin/plugin.json`: the list's `manifest` object with the
  repository's current version added. It carries the package's own name and its
  description, and has no `hooks` entry.
- **Its images.** Every tracked file of
  [assets/directory-package/](../assets/directory-package/), the folder beside the list,
  carried under `assets/`. The manifest's `interface.logo` and `interface.composerIcon`
  name them as `./assets/` paths; a package in the Codex format must name both. Today
  both name one file, the Synthesis Skills symbol of the suite's identity kit, the owner's
  choice (2026-12-24; the Synthesis Work mark before it). It is the same drawing as
  [the whole set's](../../../assets/synthesis-skills.svg).
- **Nothing else.** No `hooks/` folder, no `synthesis/` core, no second manifest and no
  license text: the manifest names both licenses and links the repository, where
  `LICENSE-APACHE` and `LICENSE-CC0` are.

A listed skill may still name a skill outside the package as related reading: grounding
discipline links four, and others name pull-request review, implementation integrity or
the daily rituals. In this package those names lead nowhere; the description's link to
the full system is where they point.

Under `left_out` the list records each method skill that failed the check, with the
reason. At the first build that is `synthesis-skill-router`: its routing table names the
repository guard, the git hooks and the message guard as routes. The cost is discovery in
Codex. Most listed skills set `allow_implicit_invocation: false` in their
`agents/openai.yaml`, the setting this repository gives a skill that is reached through
the router, so without the router a person invokes them by name
(`$synthesis-writing-craft`). Code planning, grounding discipline and the thinking
framework leave the setting out and stay available without being named.

## Build it, check it, and see what changed

All three commands run from a source checkout, need git and Python 3.9 or newer, and
print one line.

```bash
python3 skills/synthesis-skills-manager/scripts/build_directory_package.py OUT.zip
```

writes the ZIP and prints `built OUT.zip: 32 skills, 235 files, 844523 bytes, version
5.8.2` (exit 0; the numbers are that release's). It writes nothing unless every check
passes. A ZIP that is written is read from the last commit itself, each file as git
holds it, and the list and the version with it: what the checkout's files hold beside
that never reaches it (an edit not committed, a file git was told to assume unchanged,
line ends a checkout converted). So that an edit is not passed over in silence, the
build also refuses while the list, the version or a file it would carry differs from
the last commit: build it from a clean checkout of the release's tag. A build is
repeatable: entries in name order, one fixed date, the executable bit as git records it.

```bash
python3 skills/synthesis-skills-manager/scripts/build_directory_package.py --check
```

runs the same checks and writes nothing: `ok: 32 skills, 235 files, 844523 bytes,
version 5.8.2; nothing written` (exit 0). It reads the checkout's files as they are,
so an edit can be checked before it is committed. On a defect either command
prints `refused: 2 problems; nothing written`, then one line for each problem, and exits
1. CI makes the same checks on every pull request, in
[tests/test_skills_manager_directory_package.py](https://github.com/synthesisengineering/synthesis-skills/blob/v5.79.0/skills/synthesis-skills-manager/tests/test_skills_manager_directory_package.py).

```bash
python3 skills/synthesis-skills-manager/scripts/build_directory_package.py --changed-since v5.7.0
```

says whether a release needs a new submission: `unchanged since v5.7.0: no new
submission is due` (exit 0), or `changed since v5.7.0: the list, its images,
synthesis-preplan; a new submission is due` (exit 1). It names each listed skill with a
packaged file that differs from the tag, `the list` when its `skills` or its `manifest`
differ (what it says of the skills left out, and its own description, are not in a
package), and `its images` when an image does. The version changes with every release
and is not counted.

When the script cannot tell, it prints `cannot continue: <why>` and exits 2: the list or
a manifest cannot be read, the tag does not exist, the folder is not a git checkout, a
listed skill or the image folder holds a symbolic link (followed, one could carry a file
from outside the package), or the ZIP cannot be written.

## What fails the check

The checks read the ZIP that was built, not the folders it came from. It fails when:

1. it holds a `hooks` folder or a `hooks.json`, or its manifest has a `hooks` entry;
2. it holds a file that is not the manifest, an image or a file of a listed skill, or
   it holds a test;
3. a listed name is not a skill in this checkout;
4. a listed skill names, in `depends_on`, a skill that is not listed (the rule holds for
   every listed skill, so the whole chain of dependencies stays inside the list);
5. a packaged file differs from its source;
6. the manifest's version is not the repository's;
7. a packaged file claims a hook, a guard or an approval code at work, sends its reader
   to the coordination board, or needs the runtime;
8. the manifest does not name a logo and a composer icon, each as a `./assets/` path to
   an image the package holds (a dark variant, `logoDark` or `composerIconDark`, is
   held to the same rule when it is named), or the package holds an image that no such
   field names;
9. an image that is text (an SVG) holds a script, or a link or `url()` that leads
   anywhere but into the image itself (`#name`) or to data written in it (`data:`): a
   directory shows the image to everyone who opens the package's page.

Rule 7 is a set of phrases, decided from what the skills outside the list say; the test
file names every one. A file is read a paragraph at a time (its lines up to a blank
one), so a claim that hard wrapping splits is read whole: `until the send` at the end of
one line and `guard has the principal's code` on the next is caught, reported at the
line where it begins. The phrases are: the lifecycle hooks by name (`PreToolUse`,
`Stop hook`), `the git hooks`, `synthesis-git-hooks`, `hooks.json` and
`core.hooksPath`; a guard by name, spaced or hyphenated, so the name of a guard skill
counts (`send guard`, `synthesis-message-guard`), and `the guard`; a hook, a guard or
the commit check doing what only enforcement does (refuse, block, deny, enforce),
with a word between or in the passive too (`the hook refuses`, `the hook will refuse
the send`, `the commit check refuses`, `a send is blocked by the hook`, `each guard
blocks`); `approve <code>`, `approval code` and `waits for the code`; the coordination
board and its claims (`board claims`, `the coordination board`, `the board records
your claim`, `release the claim`); and the runtime itself: the `synthesis` command in
backticks, or one of its subcommands without them at the start of a line, as in a
fenced block (`synthesis doctor`, `$ synthesis who`), or after `python3 -m`;
`~/.synthesis/` and `~/.synthesis/v5`; an import of the core. The same words in their
ordinary senses pass, and the tests pin those too: a writer's hook that lets the reader
in, asks a question or catches them; a React hook that runs after a render; a guard
clause; a write guard on a migration; a project's own git hooks and a commit check that
passes in CI; a pull request someone approved; a board of directors, a board update,
across the board; a press release that claims a result; and a wrapped line of prose
that begins with "synthesis project". For the same reason a hook that holds the
reader, a bare `the commit check` and `git hooks` without `the` are not counted.

## A skill that fails leaves the list

A listed skill that gains a line under rule 7 fails the check in CI, on the pull request
that adds the line. It then leaves the list in that pull request: its name moves from
`skills` to `left_out`, with the reason, where a reader of the diff sees it.

The skill's text is never edited so that it passes, and no phrase is loosened to let one
skill through. A phrase that matches what it was never meant to, an ordinary sense of a
word, is corrected as its own change, with a line under `SPARED` in the tests that shows
the ordinary sense. A skill under `left_out` whose text stops failing is named by a
test, and may return. Adding a skill is the same edit in the other direction: put its
name under `skills`, run `--check`, and read what it reports, then ask whether it acts
(the next section).

## A skill that acts is withheld

The starter holds no skill that acts beyond the conversation: one that sends a message
or a post, deploys, or works with the person's credentials. In the full system the
guard holds each such act for the person's approval; in this package nothing would.
Such a skill may pass rule 7, since its text promises no guard, so the check cannot find
it. It is named under `withheld` in the list instead, with the act that keeps it out:
Bitbucket (its API token, pull requests and comments, and a pipeline that can deploy),
code integration (it deploys) and content distribution (it shares posts). A test holds
each withheld skill to that list alone, with a reason, and to passing rule 7 (one that
fails it belongs under `left_out`). Whether a new skill acts is read from what it tells
its reader to do; that is a judgment made on the pull request that lists it.

## Moving to the full system

The listing says the package is a starter, that the full system adds the guards, and
that it replaces this edition. The full system's one-line install (`onboard.sh`, then
setup, the onboarding skill's script) sets up the guarded core and the collections the
person picks in one step. In Codex, setup then looks in Codex's plugin cache for a copy
of the starter, `synthesis-skills-starter`. Only when there is one does it read Codex's
whole plugin list, which decides what is installed. A copy whose every skill synthesis
now holds is removed, since each would otherwise load twice: `codex: removed the starter
edition (<id>): synthesis holds all N of its skills, which beside it would load twice`.
A copy with a skill in no collection installed stays, and the line names those skills
and how to replace it: the collections that hold them, or `codex plugin remove <id>`. A
dry run says `would remove`. A removal that fails fails the run, naming the command.

## What a submission asks of the owner

From OpenAI's two pages, developers.openai.com/plugins/build/plugins and
developers.openai.com/plugins/deploy/submission, as read on 2026-11-10 and, from the
pages' own text, on 2026-11-12:

- A ZIP uploaded at platform.openai.com/plugins by an organization owner, or a member
  with Apps Management Write, from a verified publisher. Automated checks run, then a
  review with policy attestations. The upload and the attestations are the owner's.
- One review at a time for a plugin. A change to a skill or to the metadata needs a new
  ZIP, so every release that touches a listed skill is a new submission;
  `--changed-since` says which releases those are.
- A skills-only plugin is allowed. A remote MCP server is allowed only over HTTPS, one
  for a plugin, and not with API-key authentication. This package has none.
- A ZIP with lifecycle hooks or with app references (`.app.json`) cannot be submitted.
  This package has neither.

The submission page's field reference was read from the page's own text on 2026-11-12
(the earlier readings went through a tool that summarizes a page). As it stood that day:

- **Icons.** Codex's package validation requires `interface.logo` and
  `interface.composerIcon`: PNG, JPEG, WebP or SVG, at most 5 MiB each, square and at
  least 48 by 48 (an SVG states numeric sides or a square viewBox), named by `./` paths
  from the package's root, every named file included, kept under `./assets/` where
  possible. The package carries both, and a test holds this repository's images to
  those limits. The build itself checks only that the two are named and held (rule 8).
- **Lengths.** `displayName` and `shortDescription` at most 30 characters each (the
  list's are 25 and 26); `description` and `longDescription` at most 4,000;
  `developerName` at most 80; `author.name` at most 120; `name` at most 64, in lowercase
  letters, digits and single hyphens; at most 20 capability labels of at most 120
  characters; at most three starter prompts of at most 128. A brand color is `#RRGGBB`
  with a contrast of at least 2 to 1 against white. The same test holds the list to
  each of these, so an edit that breaks one fails in CI.
- **Required in the Codex format.** `name`, `version`, `description`, `author.name` and
  `interface`, with its `displayName`, `shortDescription`, `longDescription`,
  `developerName`, `category` and `capabilities`. The list has each.
- **Links.** A website, support, privacy-policy and terms link are required of a plugin
  with an MCP server, and not of a skills-only one.

The package's name (`Synthesis Skills: Starter`), its short description and its
paragraph are the owner's to choose. They are in the list file, and changing them
changes nothing else.

## What is not yet established

To find out before any upload:

- whether the owner's OpenAI organization is already a verified publisher, and what
  verification asks for;
- how long a review takes;
- whether the directory accepts skills that carry scripts. Three listed skills do:
  clean-text, content-quality and local-model-runtime. The submission page
  says a required skill scan must finish successfully before a submission, and does not
  say what the scan checks.
