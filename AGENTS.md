# Repository Instructions: Synthesis Skills

## Purpose

This public repository is the canonical source for portable Synthesis
Engineering skills. It is packaged as one native plugin for Claude Code, OpenAI Codex, Muse, DeepSeek Harness, OpenCode and Google Antigravity while remaining compatible with the Agent Skills standard.

## Canonical Sources

- `skills/` owns every public skill, script, reference, asset, license, and
  Codex interface.
- `.codex-plugin/plugin.json`, `.claude-plugin/plugin.json` and
  `.muse-plugin/plugin.json` own the three client manifests, and
  `.dsh-plugin/package.json` the DeepSeek Harness adapter's (synthesis claims protection in dsh only as far as its live run passed). `.opencode-plugin/package.json` and `synthesis/adapters/opencode/guard/package.json` own the two OpenCode plugins', and `.antigravity-plugin/plugin.json` owns Antigravity's. Their versions must match.
- `.agents/plugins/marketplace.json` and
  `.claude-plugin/marketplace.json` own marketplace discovery.
- `hooks/hooks.json` owns lifecycle-hook registration: Claude Code reads it, and setup declares it in Codex's own
  `hooks.json`, the only copy Codex runs, since the Codex manifest says `"hooks": {}` (A47). Muse registers its own
  in its manifest. DeepSeek Harness's adapter, OpenCode's guard plugin and Antigravity's entry in `~/.gemini/config/hooks.json` call the same hook.
- `skills/synthesis-onboarding/scripts/setup.py` installs the native plugin in each harness (DeepSeek Harness only on `setup.py dsh`); native plugins are the only installation path.
- `skills/synthesis-skills-manager/assets/collections.json` lists the five
  collections, plugins that each release builds from `skills/` and publishes as the
  `collections` branch, and that setup's `--collections` installs; the core carries the
  whole set's guard, its hooks and their runtime, so no collection installs without it.
  Each skill names its own in its frontmatter (`metadata.category`). That branch is a
  build output: never edit it by hand.

Never edit installed plugin caches or user-level skill copies. Make the change
here, verify it, merge it to `main`, then update the installed plugins.

## Implementation Rules

1. Search the existing skills and scripts before adding behavior.
2. Keep shared behavior agent-neutral. Put client-specific metadata and event
   translation in the corresponding adapter.
3. Give each skill one canonical directory under `skills/`.
4. Keep `SKILL.md` under 8,000 bytes in the v5 format (`docs/skill-format.md`); move
   detailed material into `references/`.
5. Keep executable behavior in version-controlled scripts with deterministic
   tests.
6. Protective checks fail closed when required state or dependencies cannot be
   verified.
7. Do not add compatibility shims unless the task explicitly requires them.
8. Do not include credentials, private organization names, personal paths, or
   client-confidential examples in this public repository.
9. Follow the [automation runtime rule](skills/synthesis-code-planning/SKILL.md#automation-runtimes).
   The release launcher pins Python, the DeepSeek engine tests pin Node, and
   Messages uses Apple's JavaScript for Automation through `osascript`.

## Cross-Client Contract

- Every public skill requires `SKILL.md` with an SPDX license identifier in
  frontmatter and `agents/openai.yaml`. The repository-level
  `LICENSE-APACHE` and `LICENSE-CC0` files carry the corresponding terms.
- Every supported harness must load the same skill source and shared scripts.
- `AGENTS.md` is the tracked repository instruction source.
- `CLAUDE.md` is only the Claude Code import adapter: `@AGENTS.md`.
- Plugin-relative paths are required; absolute paths to a local checkout are
  forbidden.
- Runtime conformance must verify enabled plugin state, duplicate direct
  copies, hooks, and project handoff behavior.

## Verification

CI runs exactly what you run locally, and it is the only gate (R7.3):

```bash
python3 -m pytest -q tests/ skills/
```

It runs this command in twelve jobs for each system and Python, the core's tests in eight
parts by file name and the skills' in four by the skill's name, so that no job nears its
ten-minute limit even on a slow runner; a lint test holds that together they run each test
file once.

A test that starts an operating-system sandbox of its own asks for the `need_sandbox` fixture,
and a browser test passes `headless_shell_flags` when it starts Chrome's headless shell. The
system starts no second sandbox inside a first. So where the kernel says a run is already
inside one, a `need_sandbox` test skips, or fails under `SYNTHESIS_REQUIRE_SANDBOX=1`, and the
shell starts with `--no-sandbox`; nowhere else. `SYNTHESIS_SANDBOX_TESTS=elsewhere` leaves the
`need_sandbox` tests out of a run and `=only` runs no others. CI uses the two to run those tests
on GitHub's Mac when their group runs on a self-hosted one (below).

That covers the v5 core (`synthesis/`), every skill's own tests wherever they live
(beside its scripts, at its root or in `tests/`), the format check for
v5 skills (`tests/test_skill_format.py`), the budgets and hook latency
(`tests/test_budgets.py`), and the source lint (`tests/test_source_lint.py`): the plugin manifests agree, the CHANGELOG's newest entry is that version, skill names are
unique, every `depends_on` resolves, every skill is in exactly one collection and depends
only on its own or the core, every skill has an SPDX license and
`agents/openai.yaml`, Muse's manifest lists every skill, Codex's skill catalog fits its
budget, no personal path appears anywhere, and every config a skill documents as
fail-closed ships an example. The lint also fails if any `test_*.py` under `skills/`
would not be collected by that command (a folder pytest skips, or a file name shared with
another test module outside a package). Code must also run on Apple's `/usr/bin/python3` (3.9);
CI runs a 3.9 job.

The browser tests drive Chrome's headless shell. Install it once where they look for it,
or set `SYNTHESIS_TEST_CHROMIUM` to one; without it they skip locally, and CI requires it
(`SYNTHESIS_REQUIRE_CHROMIUM=1`):

```bash
npx --yes @puppeteer/browsers@3.2.7 install chrome-headless-shell@stable --path ~/.cache/synthesis/browsers
```

On a machine with the plugin installed, `synthesis doctor` checks the installed side:
the stable runtime, each harness's plugin bytes against it, hook wiring and trust,
Codex's settings and catalog, instruction adapters and durable storage.

## CI on a self-hosted Mac

Every macOS test group, the core's eight and the skills' four, can run on a maintainer’s
headless Mac. The repository variable `SELF_HOSTED_MAC_SKILL_ACTORS` must list both the person
who started the run and whoever requested this attempt. The code must come from a branch of
this repository. The Linux jobs, the `need-sandbox` job and the `ci` check use GitHub’s machines. A pull request can rewrite `.github/workflows/ci.yml`. So, with any login that can act on this repository:

- never approve a fork's workflow run without reading every change it makes under `.github/`;
- never push another person's unreviewed commits to a branch of this repository;
- never add a `pull_request_target` or `workflow_run` workflow that checks out pull request
  code, a job that asks for more than `contents: read`, or a secret a CI job could read.

The runner on that Mac runs inside the operating system's sandbox, and the system starts no
second sandbox inside it. Two kinds of test therefore run differently when the groups go there:

- Tests that start a sandbox of their own (local messaging's reader and its worker, the
  onboarding tests that reproduce a refused write, and the core's own sandbox tests), and the
  core tests that read the process table with `ps`, a setuid program a sandbox refuses to start
  unless its profile exempts it, ask for `need_sandbox`. A job on the Mac
  leaves them out (`SYNTHESIS_SANDBOX_TESTS=elsewhere`), and the `need-sandbox` job runs only
  them on GitHub's Mac in the same run, on each Python the groups run on, one after the other in
  one job. That job loads only the files that name `need_sandbox`, and a skill that does whole, so
  a test names it in its own file; a run that would leave out one the job does not load stops and
  says which. Where the groups run
  on GitHub's machines, their own jobs run every test and that job is skipped. Either way each
  test runs once for each system and Python: lint tests count it, and hold that the job's
  condition agrees with the groups' routing.
- Browser tests start Chrome's headless shell with `--no-sandbox` there, since the shell's own
  sandbox would be a second one: only where the kernel says the run is inside a sandbox, and
  never on GitHub's machines. The pages are the tests' own files, and the runner's sandbox
  still holds the shell.

A runner started as a background service has no login console, and Apple's `nohup` starts
nothing without one. A test that runs `nohup` for real asserts what it can there and skips the
rest (it probes `nohup true`); the Linux jobs run it whole.

A job's log ends with its receipt: how many sandbox tests it left to the other job, or ran
alone, and the kernel's answer, as in `sandbox tests: 50 left to the job that runs only them;
the kernel says this run is inside a sandbox`. The `ci` check fails an attempt that sends a
group to the Mac while the `need-sandbox` job stayed skipped, which a re-run of the failed jobs
alone can do after the variable changes: run every job again.

## Releases

- Use semantic versioning; bump every manifest together and add the CHANGELOG entry for that version in the same pull request.
- Use a feature branch and a pull request; merge only after CI passes. GitHub enforces it: `main` and `stable`
  require the `ci` check (branch protection, admins included), and with auto-merge allowed,
  `gh pr merge --auto --merge` merges a pull request when its checks pass.
- Ship with the release launcher the installed runtime carries, from a clean checkout of the merged
  default branch, alone on the line, with absolute paths:

  ```bash
  ~/.synthesis/v5/bin/synthesis-release --repo-root <absolute path of the checkout> --dry-run   # the plan
  ~/.synthesis/v5/bin/synthesis-release --repo-root <absolute path of the checkout>
  ```

  The launcher runs the release tool from the installed runtime with the interpreter pinned at install (owned by
  root with every folder above it, writable by neither this user nor its groups), isolated (`-I -S`) and with only
  named environment variables. Run so, the guard asks no code: it lets exactly that launcher run, with only the options
  the tool documents, `--session` only as the asking session's own id, on the canonical checkout (origin and every
  remote the synthesis-skills repository on GitHub, on `main`, its own git config running no program), and grants it
  one install of that tag, which the runtime's install spends for the tool's fresh clone of the tag alone, its HEAD the
  commit GitHub's tag names; a wrapped `<shell> -c '<line>'` counts only for the system's own shell. A release
  from a checkout's copy, or the tool run any other way, waits for the principal's code. The checkout only says what is
  released: the tool refuses unless the tree is clean, the manifests and CHANGELOG agree, HEAD is the tip of GitHub's
  `main` (read with git's own config left out; a tag of the version GitHub already has must name HEAD), the version is
  no older than the running runtime or GitHub's highest version tag, and CI passed for HEAD there. While HEAD's own run
  has not ended, or where it failed only because GitHub gave some of its jobs no machine, the run of the pull request
  whose merge HEAD is stands for it, only where GitHub and a fresh clone show
  that it tested exactly HEAD's files and passed every job, none skipped; the release skill's reference lists what must
  be shown, and what is not shown waits for HEAD's own run. It then makes a fresh clone of the
  repository from GitHub at that commit in the protected releases folder, and everything after comes from that clone.
  It holds the release train (a board claim on the main checkout's `CHANGELOG.md`; another live session holding it
  means another release is under way, and the script names it), builds and checks the five collections from the
  clone's commit with the clone's own `build_collections.py --tree`, in a process of its own, tags, pushes `main`,
  `stable`, the tag and the collections, as the `collections` branch, atomically from the clone and reads them back
  with `git ls-remote`, creates the GitHub release for the tag (its CHANGELOG entry as the notes, read back as latest),
  opens the Homebrew tap's pull request that points the `synthesis` formula at the tag's archive (it merges itself
  when the tap's install tests pass), installs into Claude Code, Codex and Muse with each harness's own commands (Muse from the clone), into DeepSeek Harness only with `--dsh`, into OpenCode and Antigravity through setup, and into each other Claude folder the doctor checks (each the config names in `claude_homes` or as a
  workspace's `claude_home`, and `~/.claude` from another account's seat) with Claude Code's own commands run with
  `CLAUDE_CONFIG_DIR` naming it, verifies each harness's and each folder's installed files equal the clone's tag at the
  folder it reports loading (a folder not signed in is installed all the same, with a note; one that is not there or
  whose install fails is named with the step that finishes it, and the release is not complete; from the release after
  the one that ships this, since a release runs the installed runtime's tool, and `--install-only --tag v<version>
  --clients claude` catches up the release that ships it),
  installs the stable runtime from the clone (its staged copy must hold the tag's listing before `current` moves; an
  install that would change nothing asks nothing; the launchers are then the installed runtime's own, written by its
  `refresh_launchers` in a process of its own, or by the running installer where that code cannot, its line then
  saying so and that a session start writes the release's own with no code), declares the guard's hooks in Codex's own
  `hooks.json` from the Codex folder it verified, which run that runtime, with that runtime's own setup in a process of
  its own (`setup.py codex-hooks`, A56; from the release after the one that ships it), and runs the
  installed runtime's doctor, never its own older one: `~/.synthesis/v5/bin/synthesis doctor --json` in a process of
  its own, what waits on the person being what that doctor says waits, and a doctor that cannot run, does not finish,
  prints no report the release can read or exits otherwise than that report says leaving the release not complete
  (from the release after the one that ships
  this, since a release runs the installed runtime's tool; after the one that ships it, `synthesis doctor` gives the
  installed runtime's verdict), then waits for the tap's pull request to merge and reads the formula back from the
  tap's `main`. A GitHub server error runs its stage again, up to three
  times, since each stage reads what is already published first, and a tap job GitHub never gave a runner is run
  again. A release is not complete until the script
  exits 0; a hook approval only the person can give in a harness (Codex asks again only when a release changes a
  declaration in its own `hooks.json`, or an upgrade changes how it hashes one) is named as waiting, not counted.
- `~/.synthesis/v5/bin/synthesis-release --install-only --tag v<version>` installs a released tag from a fresh clone of
  it, as an update or after drift: GitHub must serve the tag on its `main` and its `stable`, where a release puts it,
  and nothing older than the running runtime or GitHub's highest version tag installs. It asks nothing about CI, so it
  needs no `gh` and no GitHub account: the tests run before a release is published, never on the Mac being updated. A
  Mac on 5.81.0 or older updates with its own older tool, which still asks. On a new Mac, where no runtime is installed
  yet, the checkout's copy runs it
  (`python3 skills/synthesis-skills-manager/scripts/release.py --install-only --tag v<version>`).
- Releasing 5.31.0, the first version whose release tool builds the collections with its fresh clone's own
  `build_collections.py`, starts with `synthesis install <merged checkout>`, which waits for the principal's code:
  every release tool installed before it builds the collections with its own older script and refuses. Later
  releases need no such step.

See `CONTRIBUTING.md` for contribution structure and licensing.
