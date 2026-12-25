---
name: synthesis-skills-manager
description: "Release the synthesis-skills plugin and keep installs true to source in Claude Code, Codex and Muse. Use to release or update skills."
license: "CC0-1.0"
depends_on: ["synthesis-onboarding"]
metadata:
  author: "Rajiv Pant"
  version: "3.13.3"
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
  format: v5
  category: core
---

# Synthesis Skills Manager

Skills are executable methodology kept in three source repositories (public, personal,
team-shared). This skill releases the public plugin and keeps every installed copy equal
to its source, resolving drift by synthesis merge in source rather than by overwriting.

## Binding rules

1. **Source is the only edit point.** Never edit an installed copy or a harness cache; edit and commit in source, land the change the way the repository takes changes (a pull request whose checks pass where it is PR-gated or protected, otherwise a push to every configured remote), then install. Edits made anywhere else leave three states of the truth (2026-04-29).
2. **Push is part of the update, not a separate decision.** Permission to update a skill is permission to push its source; pausing between commit and push is the failure pattern. In a PR-gated repository the push is the branch's, and the pull request, its checks and the merge belong to the same update (2026-11-09: 61 direct pushes to one gated `main`).
3. **A release is done only when each harness's installed bytes equal the tag.** Pushing is publishing, harness installs do not follow the remote, and version labels lie (2026-08-24).
4. **One releaser at a time.** Claim the release train before authoring the version bump and hold it through the release; two sessions overtook each other five times on 2026-09-01.
5. **CI on the pull request is the only test gate.** Never release a commit CI has not passed, and never bypass a hook with `--no-verify`.
6. **Reference stable paths, never a version folder.** Pinned version paths go stale on the next release.
7. **Resolve drift in source with a synthesis merge.** Keep both sides' legitimate changes; ask the user only when both changed the same instruction differently.
8. **Hook trust is the person's decision.** Report the Codex (Settings > Hooks) and Muse approvals that a release needs; never approve them.
9. **Use scarce CI once per required gate.** Before the first push or a revision, compare the proposed IDs and tree with the [whole backlog](https://github.com/synthesisengineering/synthesis-skills/blob/v5.79.0/skills/synthesis-autopilot/references/plan-file.md#ready-work). Combine compatible changes across skills. Run focused checks locally, then freeze the reviewed candidate. Diagnose capacity failures and retry only affected jobs where supported. Verify every required result on the exact PR and merged trees.
9. **Never trim a skill to fit.** Over 8,000 bytes, reorganize: move whole passages word for word into `references/`, leave a one-line pointer, keep binding rules in SKILL.md, and show the principal the move before committing (`docs/skill-format.md`, rule 3; 2026-10-22).

## Contents

- **Procedure** (below): release, update one skill, private and shared skills.
- [references/release.md](references/release.md): why release is a script, every refusal and why, each harness's commands, why self-reports are not evidence, the release train and stable-path history. Read before any release.
- [references/source-update-protocol.md](references/source-update-protocol.md): the non-negotiable edit-commit-push-install-verify sequence, the must-nots, and the 2026-04-29 incident. Read before editing any skill.
- [references/skills-and-provenance.md](references/skills-and-provenance.md): the three repositories, deployment targets, `.source.json` provenance, dependency hierarchy, configuration separation, the install/update/status/drift/merge commands and worked examples. Read when installing private or shared skills or resolving drift.
- [references/directory-package.md](references/directory-package.md): the starter edition for OpenAI's plugin directory, hook-free: what it holds and withholds, how the full system replaces it, the build and check commands, what fails a skill, what a submission asks of the owner. Read before building or submitting it, or when its check fails.
- [references/collections.md](references/collections.md): the five collections built from the flat folder, the guard in the core, published by the release as the `collections` branch and installed by setup's `--collections`: what decides a skill's collection, what a folder holds, the build and check commands, what fails, installing one. Read before changing a skill's collection or when the build refuses.
- [references/coverage-map.md](references/coverage-map.md): where every section of 2.9.3 went (ruling D8).
- [references/preserved.md](references/preserved.md) and [references/preserved-release-protocol.md](references/preserved-release-protocol.md): the 2.9.3 SKILL.md and release protocol verbatim. Read only to review what was cut.

## Procedure

### Release the public plugin

1. Claim the train: `synthesis claim <main checkout>/CHANGELOG.md --goal "release vX.Y.Z"`.
2. In a pull request, bump the four manifests (three plugins, dsh's package) together and add the CHANGELOG
   entry for that version. Merge once CI passes.
3. From a clean checkout of the merged default branch, run the release launcher the installed
   runtime carries, alone on the line with absolute paths; run so, it needs no code, while a
   checkout's copy waits for the person's code ([release.md](references/release.md)):

   ```bash
   ~/.synthesis/v5/bin/synthesis-release --repo-root <absolute checkout path> --dry-run
   ~/.synthesis/v5/bin/synthesis-release --repo-root <absolute checkout path>
   ```

   It prints a line per stage: preflight, the push read back from the remote (with the five
   collections, built from a fresh clone of GitHub's commit and checked, as the `collections`
   branch), then per harness, and per other Claude folder the doctor checks (each the config
   names, and `~/.claude` when the release runs from another account's seat), `verified, the
   installed files at <folder> equal vX.Y.Z` or `NOT verified:` with each missing, differing
   or extra file, then the installed runtime's own `synthesis doctor`, and finally
   `release complete: vX.Y.Z` (exit 0) or `release NOT complete` (exit 1).
4. On `NOT verified`, fix the cause and run `--install-only --tag vX.Y.Z`, which installs
   and verifies that tag from a fresh clone without publishing again (also the new-Mac path).
5. Relay doctor's hook-trust lines to the person if a hook definition changed, and tell
   them to restart each harness so it loads the new skills and hooks.
6. The script releases the train on success; on failure it stays claimed by this
   session until the release completes or the person frees it.

### Update one skill

Follow [references/source-update-protocol.md](references/source-update-protocol.md):
edit in the source repository, review `git status` and `git diff`, commit with a generic
message, then land it: in a PR-gated or protected repository push the branch, open the
pull request, wait for its checks and merge; otherwise push to every remote in
`git remote -v`. Then install (the release above for public skills; the repository's
installer for private and shared ones) and prove zero drift.

### Private and shared skills

Use [references/skills-and-provenance.md](references/skills-and-provenance.md): the
repository's own installer copies to `~/.claude/skills/` and `~/.agents/skills/`, never
`~/.codex/skills/`; check the dependency hierarchy (public depends only on public); and
resolve drift by the synthesis merge protocol in source.
