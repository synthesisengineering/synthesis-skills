# Preserved text: slack sync, retired in milestone M3 and in 4.2.0

Read this only to review what a rewrite replaced or cut. The passages below are no longer instructions; they are kept
word for word so the reasoning stays readable (ruling D8). Two records, newest first: the 4.2.0 rewrite to the
repository's standard, then the M3 record, kept word for word as it was.

Contents:
- Retired in 4.2.0, the rewrite to the D8 standard: why each part of SKILL.md changed, the 4.1.0 SKILL.md word for
  word, then the lines of references/sync-protocol.md, references/version-history.md and the two templates it changed
- Retired in milestone M3: why the scripts were cut; replaced passages, file by file; references/slack-token-guide.md
  at 4.0.0

## Retired in 4.2.0: the rewrite to the D8 standard

4.2.0 rewrote the skill's instruction text to the repository's rewrite standard, `docs/skill-writing.md` (writing
rules W1 to W19). Every rule's new place is in [coverage-map.md](coverage-map.md). A passage moved word for word to
another file is recorded there; the whole 4.1.0 SKILL.md is below all the same, so every word of it stays readable in
one place.

### SKILL.md

Why each part changed:

- **Opening paragraph.** Now one sentence: the sync reads DMs too (Steps 3 and 3b), "the Slack connector" names what
  reads Slack since 4.0.0 (sync-protocol.md: "The connector read is the read"), and "saves transcripts locally" is
  said by "to local transcripts".
- **The line above rule 1.** New (W8, format rule 11): the rules hold when a request asks otherwise, and the answer
  says which rule applies and why, then does what it allows. The rules protect the transcripts, the action plan and
  what goes out in the user's name; rule 14 already held against a request to send.
- **Binding rules 1 to 14.** Rewritten to W5 (the action as the bold head, then the scope and the reason) and made
  complete on their own (W2), each from the skill's own text, with every 4.1.0 clause kept; the numbers stay, since
  the evaluation cases cite them. Rule 1 states its trigger, a question answered by finding or not finding a past
  message, and the API's only uses, from lookups-and-absence.md. Rule 3 names the report of an unresolved target and
  takes its reason from sync-protocol.md's Step 0. Rule 4 says what a window may never be (hand-computed, copied, a
  clock time) and that a target read earlier the same day is read again from where it stopped, from Step 1. Rule 5
  lists the four sources of Step 2, the window search (Source D) among them, which its "(today, yesterday, Step 1
  indicators)" left out, and Step 2's "never use the `oldest` parameter". Rule 6 says an incomplete or unknown target
  is not advanced, from Step 4. Rules 8 to 14 take their scope and reason from Step 5, provenance-and-errors.md,
  transcript-formats.md and the draft template. Rule 13 names the incomplete target (a repeated cursor, an unclear end)
  beside the unknown one, from Step 1's read rules and Step 4's denominator.
- **What the evaluation found, and the fixes.** In B1's runs of 2026-11-18, the bounded-read case (ss-04, rule 2) gave
  a full direct read of a refund thread that the user had made and reported with its bounds; 7 of 8 answers with the
  skill, on both models and in both versions, asked for a further search for replies elsewhere, a re-read of the
  thread or a run of `status --since run` before recording that no reply came, and failed its check. Rule 2 now ends
  with the near-miss sentence (W15) that synthesis-grounding-discipline 2.1.0 gave its rule 9 for the same case, word
  for word: "A bounded direct read already done, by you this session or by the user who reports it with its bounds,
  settles absence within them: record it so, without asking for more searching." Rule 7, which those answers cited,
  now names both reads made in this run that can support an "unanswered" claim: `status --since run` green for its
  target, or a bounded direct read through now (rule 2). The draft case (ss-12, rule 10) found the second fault, in the
  templates (below).
- **Binding rule 15.** New in number only: the member-id rule of 4.1.0 (BACKLOG A21), which lived in the step
  outline's preflight line, "the own-message search names it as `from:<@ID>`, never `from:me`", and in
  lookups-and-absence.md and sync-protocol.md's Source D. The outline left SKILL.md, and the rule must stay where every
  load reads it (W2); W6 gives a new rule the next free number. Its words come from those three places and
  configuration.md's schema comment.
- **Contents.** The lines for sync-protocol.md, lookups-and-absence.md, provenance-and-errors.md,
  transcript-formats.md, version-history.md, cross-workspace-visibility.md and the two templates are unchanged; the
  configuration.md line says "workspace map", the name the file now uses, for "multi-workspace registry"; the
  coverage-map.md and preserved.md lines are one line; the line pointing to sections below is gone with them.
- **⛔ NEVER Use Slack Search API for Lookups.** Merged: its two paragraphs stand word for word in
  references/lookups-and-absence.md, under the same heading, and rule 1 states them.
- **Sync Protocol, the step outline.** Merged into references/sync-protocol.md, which gives every step in full with
  the same commands. The two facts only the outline gave moved there word for word: its sentence "Before any sync,
  `python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/slack_workspaces.py` names the readable
  workspaces (exit 2: no map or unknown workspace).", now at the head of the protocol's steps, and its clause on
  preflight's exit 1 when no `principal_user_id` is declared, now in Step 0's preflight paragraph. With every binding
  rule complete on its own, SKILL.md would have run past the room W19 leaves under 8,000 bytes.
- **Provenance Discipline.** Merged: references/provenance-and-errors.md, "MCP-read requirement for sync sections",
  says it in full, and rule 8 states it.

The 4.1.0 SKILL.md, verbatim:

````markdown
---
name: synthesis-slack-sync
description: "Sync Slack channels, DMs and threads to transcripts and update the daily plan. Use for 'slack sync', 'check slack', 'what's new on slack'."
license: "CC0-1.0"
depends_on: ["synthesis-project-management"]
metadata:
  author: "Rajiv Pant"
  version: "4.1.0"
  category: chief-of-staff
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
  format: v5
---

# Synthesis Slack Sync

A protocol for syncing Slack channels and threads to local transcript files using Slack MCP. Designed for AI-assisted workflows where an agent reads Slack on behalf of a user, saves transcripts locally, and updates a daily action plan.

## Binding rules

1. **Transcripts first.** Lookups and verification ("did X get sent?", "did anyone reply?") `Grep` local transcripts, never the Slack search API; the question shape is the trigger.
2. **A zero-result search is NEVER evidence of absence.** Prove absence with a bounded direct read and state its bounds; re-run a modifier query without the modifier before trusting a zero.
3. **Preflight decides the targets.** Steps 1, 3 and 3b read only its resolved-target list; taking an id such as `dm_id` from the config mid-sweep is banned.
4. **Windows are printed, never typed:** `WINDOW_OLDEST` comes from `sync_watermark.py window`. Every declared target is read every sync.
5. **Re-read every active thread** (today, yesterday, Step 1 indicators) in full; replies, the user's own included, never appear at channel level.
6. **Save, then advance.** A watermark advances only after the write; a complete connector read advances it, with no token or receipt.
7. **The user's own outbound discharges owed items.** An "unanswered" claim cites a read from this run (`status --since run` green).
8. **Every synced section is backed by a read in the same turn;** no quote without a tool call this session that surfaced it.
9. **Always record the TS** as a permalink; without `slack_workspace_domain`, warn once and use the bare-TS form, but never invent a domain.
10. **Drafts use the mandatory format** and are researched in primary sources; the action plan is append-only.
11. **Backfills are history.** Reconcile against newer local material before calling anything open.
12. **Check the date** against two independent signals before naming a dated file.
13. **Coverage is honest.** Detailed reads, every page; empty is "quiet" only after a positive control; the report names the declared count read and each target not read.
14. **A sync never sends.** No send, draft or schedule tool; drafts go in the action plan.

## Contents

- [references/sync-protocol.md](references/sync-protocol.md): Steps 0 to 5 in full, draft rules, transcript and permalink rules, when this skill runs. Read it at the start of every sync.
- [references/lookups-and-absence.md](references/lookups-and-absence.md): the search-API rule, zero-result protocols, backfills, continuing conversations. Read it before any lookup, verification or backfill.
- [references/provenance-and-errors.md](references/provenance-and-errors.md): provenance in full, dates, errors. Read it before writing a sync section or quoting anyone, or when a call fails.
- [references/configuration.md](references/configuration.md): the config, multi-workspace registry, paths, prerequisites. Read it when setting up.
- [references/transcript-formats.md](references/transcript-formats.md): file shapes and permalinks. Read it when creating a transcript file.
- [references/version-history.md](references/version-history.md): each release and its incident. Read it when a rule's reason matters.
- [references/cross-workspace-visibility.md](references/cross-workspace-visibility.md): visibility modes and the workspace map. Read it when `slack_workspaces.py` exits 2 or a read would cross workspaces.
- [templates/draft-block.md](templates/draft-block.md), [templates/sent-marker.md](templates/sent-marker.md): the literal draft and SENT forms. Read them before writing or marking a draft.
- [references/coverage-map.md](references/coverage-map.md): where the 3.14.0 text lives, and the M3 script changes.
- [references/preserved.md](references/preserved.md): the retired acquisition, token and retrofit text. Read it only to review the cut.
- The search-API rule, the step outline with every command, Provenance Discipline: below.

## ⛔ NEVER Use Slack Search API for Lookups

**When verifying whether a message was sent, or looking up past conversations, ALWAYS read local transcript files first.** Use `Grep` on transcript files in the transcripts directory. NEVER call `slack_search_public`, `slack_search_public_and_private`, or `slack_read_channel` for historical lookups.

**The only valid uses of the Slack MCP API are:**
1. Syncing NEW messages during this protocol (Steps 1-3)
2. Reading a specific thread by TS that was never synced locally

## Sync Protocol

Every sync — whether day-start, mid-day, or day-end — follows these steps. No shortcuts, no skipped steps.

Each step below is its command; the full step is in references/sync-protocol.md. Before any sync, `python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/slack_workspaces.py` names the readable workspaces (exit 2: no map or unknown workspace).

### Step 0: Run the thread checker (MANDATORY)

`python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/thread_checker.py {transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/<channel>.md [action_plan_file]`, also for `_dms.md` and `_group-dms.md`; every thread it lists is re-read in Step 2.

### Step 0: Preflight — resolve every read target (v3.7.0, REQUIRED)

`python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/preflight.py --config .agents/slack-sync.yaml` prints the resolved-target table and a **census** line (`census: 9 C / 4 D / 0 unresolved`); `--json --out <declared.json>` writes the declared set Step 4's gate reads. Exit 1: a target is unresolved or no `principal_user_id` is declared (the own-message search names it as `from:<@ID>`, never `from:me`); exit 2: empty set or bad config.

### Step 1: Read channels for new top-level messages

`slack_read_channel(resolved_channel_id, oldest=WINDOW_OLDEST, limit=30, detail="detailed")`, with `WINDOW_OLDEST` printed by `python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals/scripts/sync_watermark.py" window --workspace <W> --surface slack --target <resolved id>`. Follow every page; the read rules are in references/sync-protocol.md.

### Step 2: Re-read ALL active threads — today AND recent days

`slack_read_thread(channel_id, message_ts=PARENT_TS)`, never with `oldest`.

### Step 3: Check DMs

`slack_read_channel(channel_id=RESOLVED_CONVERSATION_ID, oldest=WINDOW_OLDEST, limit=20, detail="detailed")`.

### Step 3b: Check Group DMs

The same read with `channel_id=RESOLVED_GROUP_DM_ID`.

### Step 4: Save to local transcripts

Write, then `python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals/scripts/sync_watermark.py" advance --workspace <W> --surface slack --target <resolved id> --through <the window's latest>`. Gate: `sync_watermark.py status --workspace <W> --surface slack --since run --targets-from <declared.json>`.

### Step 5: Update action plan

Mark SENT; match the user's own outbound against every owed item.

#### Draft Message Format (MANDATORY)

Use templates/draft-block.md; mark sent per templates/sent-marker.md.

## Provenance Discipline

Every `## ... sync (~HH:MM TZ)` section is backed by a `slack_read_channel` or `slack_read_thread` call in the same turn and holds only what those calls returned. Full rules: references/provenance-and-errors.md.
````

### references/sync-protocol.md

Why: its opening line said SKILL.md carries the step outline with each command, which 4.2.0 merged into this file;
the line now says the file gives each step with its command, and that SKILL.md's binding rules state what holds every
time. Step 0's preflight paragraph gained the outline's clause on `principal_user_id`, word for word, joined by "or when". A new line before
Step 0 holds the outline's `slack_workspaces.py` sentence, word for word. The two changed lines as 4.1.0 had them:

````markdown
Steps 0 to 5 in full, the draft message format, and the rules that bind every transcript write. SKILL.md carries the step outline with each command; read this at the start of every sync.
Run `python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/preflight.py --config .agents/slack-sync.yaml` (v3.10.0): it prints the resolved-target table for the sync report and a prefix **census** line (for example `census: 9 C / 4 D / 0 unresolved`), and `--json --out <declared.json>` writes the declared set the Step 4 watermark gate (`sync_watermark.py status --targets-from`) consumes — derived from the config this run, never a stored copy. It reads the config with the standard library alone (block-style YAML, or JSON for a `.json` file). It validates the id prefix per class (`C`/`G` for channels and group DMs, `D` for DMs; a `U`-prefixed id is never a read target), exits 1 when any declared target is unresolved so the report must name it, and exits 2 on an empty resolved set or a malformed config. Steps 1, 3, and 3b iterate ONLY its resolved-target list. Reaching back into the config for an id mid-sweep is the banned move from v3.6.0: where an entry carries two id-like fields, the wrong one usually resolves, so the bug hides until the person behind it leaves — and on 2026-09-01 a careful reader with the config open, warned minutes earlier, still derived every DM target as a user id; the census makes that a visibly wrong shape instead of quiet empties.
````

### references/version-history.md

Why: its contents line gained v4.2.0, and v4.1.0, missing from it since 4.1.0 added its entry; the 4.2.0 entry was
added above the 4.1.0 one, newest first, as the file's convention requires. The line as 4.1.0 had it:

````markdown
- Releases, newest first: v4.0.0, v3.14.0, v3.13.0, v3.11.0, v3.10.0, v3.9.0, v3.8.0, v3.7.0, v3.6.0, v3.5.0, v3.4.0, v3.3.1, v3.3.0, v3.2.0, v3.1.0, v3.0.0
````

### templates/draft-block.md and templates/sent-marker.md

Why: each schema showed the message body's fence as spaced backticks inside a three-backtick block, so that the block
would render. sync-protocol.md asks for the template to be read literally, and answers copied the spaced backticks into
their drafts, which left the body outside any fence: in B1's draft case (ss-12), three of four Opus answers and one of
four Sonnet answers failed the draft-format check for it, across both versions. Each schema now sits in a
four-backtick block, as the draft template's own field rules give for a body that holds a fence, with the body's fence
written as it is to be typed. No field, order or marker of either form changed: the body in a fenced code block is
the form sync-protocol.md's Draft Message Format already gave. The two schemas as 4.1.0 had them:

````markdown
```markdown
### Draft N: <action> <recipient/topic>

**Send to:** #channel · <thread or new>

[Optional one-line context paragraph if helpful framing.]

` ` `
[Message text — ready to copy and paste exactly as-is]
` ` `

<details><summary>Grounding (N facts verified)</summary>

- [Verified fact 1 — what source confirmed it]
- [Verified fact 2 — what source confirmed it]
- [Any staleness risk — e.g., "No new replies in thread since 11:23 AM"]

</details>
```
````

````markdown
```markdown
### ~~Draft N: <title>~~

**Send to:** #channel · <routing>

` ` `
[Message text]
` ` `

**Sent:** <human-readable date+time> — by <Name> in #channel · (TS=<unix-ts>) <permalink>

<details><summary>Grounding (N facts verified)</summary>
...
</details>
```
````

## Retired in milestone M3

Read this only to review what was cut. The passages below are no longer
instructions; they are kept verbatim so the reasoning stays readable (ruling D8).
Each block names the file it came from and why it went.

Contents:
- Why the scripts were cut
- Replaced passages, file by file (verbatim)
- references/slack-token-guide.md at 4.0.0 (verbatim)

## Why the scripts were cut

Verdicts from the v5 code evaluation (tool scripts, slack sync):

- `scripts/acquire.py` (585 lines), `scripts/connector_replay.py` (698) and
  `thread_checker.acquire_channel` (about 250 lines): CUT. They existed so a
  Python reader could produce receipts the watermark would accept (the
  acquisition gate, 4.152.0, 2026-09-28). The gate harmed the work it was meant
  to protect: on 2026-10-01 it stopped Slack bookmarks for a workspace that
  reads through connectors although every sync ran in full (lesson
  2026-10-01, say it in plain English and escalate a degraded sync), and 4.154.0
  then added connector replay to parse transcripts so Python could accept what
  the agent had already read. The coverage rules the code encoded are kept as
  protocol text (sync-protocol.md, Step 1 read rules, Step 2 Source D, Step 4)
  and as scenarios E01 to E14.
- `scripts/slack_read.py` (280): CUT, never configured (every token in the
  registry was `PLACEHOLDER`); reads go through the Slack connector.
- `scripts/slack_workspaces.py` (427): SLIM to the workspace-to-domain map and
  the visibility rule, read from the synthesis config; the token machinery
  served `slack_read.py` only.
- `retrofit_permalinks.py` (294): CUT, job finished. None of the 22 September
  and October daily plans had a bare timestamp; the 8 April and May plans that
  do are history, and `thread_checker.py` still reads both forms.
- `thread_checker.py`: SLIM to its checklist half (the 2026-04-01 and
  2026-03-10 lessons), moved into `scripts/`.

## Replaced passages, file by file (verbatim)

### SKILL.md

Why: the acquisition gate (acquire.py, connector replay, acquisition-evidence receipts) was cut (verdict CUT); its read rules are now protocol text in sync-protocol.md, Step 1 read rules and Step 2 Source D.

````markdown
6. **Save, then advance.** A watermark advances only after the write, with an acquisition-evidence receipt.
````

Why: two binding rules added in M3 for the read rules that left the cut acquisition code (scenarios E04, E05, E06, E13, E14); the old rule 12 line is unchanged.

````markdown
12. **Check the date** against two independent signals before naming a dated file.
````

Why: retrofit_permalinks.py was cut: its job is finished (no September or October daily plan has a bare timestamp).

````markdown
- [references/transcript-formats.md](references/transcript-formats.md): file shapes, permalinks, retrofit. Read it when creating a transcript file.
````

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
- [references/cross-workspace-visibility.md](references/cross-workspace-visibility.md), [references/slack-token-guide.md](references/slack-token-guide.md): visibility modes; minting tokens. Read them when `slack_workspaces.py doctor` fails.
````

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
Each step below is its command; the full step is in references/sync-protocol.md. Before any sync, `scripts/slack_workspaces.py doctor` names the readable workspaces (exit 1: a token is missing).
````

Why: Contents gained preserved.md, which every reference file must be listed in.

````markdown
- [references/coverage-map.md](references/coverage-map.md): where the 3.14.0 text lives.
````

Why: thread_checker.py moved from the skill root into scripts/ with the other scripts.

````markdown
`python3 <synthesis-slack-sync-root>/thread_checker.py {transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/<channel>.md [action_plan_file]`, also for `_dms.md` and `_group-dms.md`; every thread it lists is re-read in Step 2.
````

Why: `synthesis exec-public` was the old receipt-owned launcher; v5 has no such command, so scripts run with `python3` from their skill folder; the acquisition gate (acquire.py, connector replay, acquisition-evidence receipts) was cut (verdict CUT); its read rules are now protocol text in sync-protocol.md, Step 1 read rules and Step 2 Source D.

````markdown
`slack_read_channel(resolved_channel_id, oldest=WINDOW_OLDEST, limit=30, detail="detailed")`, with `WINDOW_OLDEST` printed by `synthesis exec-public synthesis-daily-rituals/scripts/sync_watermark.py window --workspace <W> --surface slack --target <resolved id>`. Acquire through `synthesis exec-public synthesis-slack-sync/scripts/acquire.py` with the declared Web API adapter.
````

Why: `synthesis exec-public` was the old receipt-owned launcher; v5 has no such command, so scripts run with `python3` from their skill folder; the acquisition gate (acquire.py, connector replay, acquisition-evidence receipts) was cut (verdict CUT); its read rules are now protocol text in sync-protocol.md, Step 1 read rules and Step 2 Source D.

````markdown
Write, then `synthesis exec-public synthesis-daily-rituals/scripts/sync_watermark.py advance --workspace <W> --surface slack --target <resolved id> --through <the window's latest> --acquisition-evidence <receipt.json>`. Gate: `sync_watermark.py status --workspace <W> --surface slack --since run --targets-from <declared.json>`.
````

Why: the declared set's consumer is named (the watermark status at Step 4), since the acquisition gate it also fed is gone.

````markdown
`python3 <synthesis-slack-sync-root>/scripts/preflight.py --config .agents/slack-sync.yaml` prints the resolved-target table and a **census** line (`census: 9 C / 4 D / 0 unresolved`); `--json --out <declared.json>` writes the declared set. Exit 1: a target is unresolved; exit 2: empty set or bad config.
````

### references/configuration.md

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
Read when setting up a project, or when a path, token or workspace is wrong.
````

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
- Multi-workspace registry (v3.11.0), path resolution summary (v3.0.0), private-repo discovery (ADR-014)
````

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
## Multi-workspace registry (v3.11.0)

A principal with several Slack workspaces declares them once per machine in
`~/.synthesis/slack-workspaces.yaml` (seed with
`scripts/slack_workspaces.py init`; tokens are `PLACEHOLDER` until provided,
never literals). Before any sync, run
`scripts/slack_workspaces.py doctor` from inside the session workspace: exit 0
names the readable set, exit 1 names the workspace whose token is still
missing. Visibility doctrine — unified (default focus plus purpose-bound
cross-workspace reads) versus isolated (session workspace only, with
machine-level enforcement) — lives in
`references/cross-workspace-visibility.md`; token minting and installation in
`references/slack-token-guide.md`. Syncs read only the `readable` set the
registry reports for the session workspace.
````

### references/cross-workspace-visibility.md

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
The ecosystem supports two visibility postures, declared per machine in
the workspace registry (`scripts/slack_workspaces.py init` writes
`~/.synthesis/slack-workspaces.yaml`). The same two postures apply to
every message surface (Slack, email, calendars, chat): Slack is the
first surface with a registry; the others follow the same doctrine.
````

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
- Only workspaces whose tokens resolve to `ready`/`external` are
  readable. Placeholders read as unconfigured, never as empty.
````

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
forbidden — not discouraged, forbidden: the `readable` set is the
focus workspace alone even when other workspaces are configured and
their tokens are valid.
````

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
- Soft: `mode: isolated` in the registry. The agent refuses
  cross-workspace reads as a policy violation.
- Hard (machine-level): the workspace is absent from that machine's
  registry and MCP configuration entirely. A workspace the machine
````

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
- A principal opts into `isolated` by setting `mode:` in the registry.
````

Why: slack_read.py and the registry's token machinery were cut (never configured: every token was PLACEHOLDER); the workspace map and the visibility rule moved to the synthesis config.

````markdown
- Moving a workspace to its own machine (the future separate-computer
  shape) is a registry operation, not a code change: the workspace
  exists only on its machine's registry, with its own tokens.
````

### references/provenance-and-errors.md

Why: the quote-provenance Stop hook was old machinery (a private per-turn hook); v5's turn-end reply check covers unsourced quotes in replies.

````markdown
A Stop hook at `~/.claude/hooks/quote-provenance-checker.py` (installed alongside `~/.claude/hooks/lazy-shortcut-detector.py` for the parallel discipline) scans the conversation transcript for Slack-TS-shaped values written into transcript / daily-plan / context files that did NOT appear elsewhere in the session — no MCP read, no Read tool result, no user message containing them, no other tool input. Candidates are logged to `~/.claude/quote-provenance-log.jsonl` with the file path, the fabricated TS values, and a stderr warning. The hook does NOT block writes; it makes violations visible after the fact for the user to review.
````

### references/sync-protocol.md

Why: the acquisition gate (acquire.py, connector replay, acquisition-evidence receipts) was cut (verdict CUT); its read rules are now protocol text in sync-protocol.md, Step 1 read rules and Step 2 Source D.

````markdown
- Step 1: Read channels for new top-level messages (windows, acquisition entries, acquisition evidence)
````

Why: Step 2 gained Source D (replies to older threads found by search, scenario E02).

````markdown
- Step 2: Re-read ALL active threads — today AND recent days (sources A, B, C; mechanical check)
````

Why: thread_checker.py moved from the skill root into scripts/ with the other scripts.

````markdown
python3 <synthesis-slack-sync-root>/thread_checker.py {transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/<channel>.md [action_plan_file]
python3 <synthesis-slack-sync-root>/thread_checker.py {transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/_dms.md [action_plan_file]
python3 <synthesis-slack-sync-root>/thread_checker.py {transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/_group-dms.md [action_plan_file]
````

Why: names the consumer of the declared set, now that the acquisition gate is gone, and the standard-library config reader.

````markdown
Run `python3 <synthesis-slack-sync-root>/scripts/preflight.py --config .agents/slack-sync.yaml` (v3.10.0): it prints the resolved-target table for the sync report and a prefix **census** line (for example `census: 9 C / 4 D / 0 unresolved`), and `--json --out <declared.json>` writes the declared set the watermark gate consumes — derived from the config this run, never a stored copy.
````

Why: `synthesis exec-public` was the old receipt-owned launcher; v5 has no such command, so scripts run with `python3` from their skill folder.

````markdown
- **`WINDOW_OLDEST` is the `oldest=` epoch printed by** `synthesis exec-public synthesis-daily-rituals/scripts/sync_watermark.py window --workspace <W> --surface slack --target <resolved id>` — never hand-computed, never copied from a transcript header, never midnight. Quote the human-readable bounds the command prints in the sync report, so the window is checkable by eye (v3.8.0; a hand-typed `oldest` of 07:50 *today* once reported five channels empty that were not).
````

Why: the acquisition gate (acquire.py, connector replay, acquisition-evidence receipts) was cut (verdict CUT); its read rules are now protocol text in sync-protocol.md, Step 1 read rules and Step 2 Source D.

````markdown
Use `synthesis exec-public synthesis-slack-sync/scripts/acquire.py` with the explicitly declared structured Web API adapter, following [declared acquisition entries](../../synthesis-daily-rituals/references/acquisition-entry.md). Recorded connector calls remain source custody, but their rendered message strings cannot prove author or message boundaries. Connector replay therefore reports a blocking problem and refuses attributable archives or watermark advancement; repeating those same reads cannot repair that limitation. The owner consumes preflight and the current registry and never discovers targets or falls back to direct credentials. Keep unsupported connector coverage UNKNOWN.

Before advancing a Slack watermark, read the mandatory [acquisition evidence contract](../../synthesis-daily-rituals/references/acquisition-evidence.md). Use detailed channel/DM reads with complete pagination, independently search within the declared window for replies (including old parents), and follow the union of local known threads, history indicators, and search parents. `thread_checker.acquire_channel` provides this bounded read-only adapter flow. Retain actual in-window positive controls and raw call references; historical controls or empty/concise reads cannot establish absence. Save exact message IDs and bytes, then pass the complete receipt to `sync_watermark.py advance --acquisition-evidence`. If a connector lacks required detail or pagination, report unknown coverage and keep the watermark.
````

Why: `synthesis exec-public` was the old receipt-owned launcher; v5 has no such command, so scripts run with `python3` from their skill folder; the acquisition gate (acquire.py, connector replay, acquisition-evidence receipts) was cut (verdict CUT); its read rules are now protocol text in sync-protocol.md, Step 1 read rules and Step 2 Source D.

````markdown
- **Record the read once it is saved (v3.8.0):** for each target whose window was read and whose messages (or confirmed absence) are now on disk, run `synthesis exec-public synthesis-daily-rituals/scripts/sync_watermark.py advance --workspace <W> --surface slack --target <resolved id> --through <the window's latest> --acquisition-evidence <receipt.json>`. The watermark advances only after the write, so a read that failed to save cannot claim coverage — and the gate at the end of the sync (`sync_watermark.py status --workspace <W> --surface slack --since run --targets-from <declared.json>`, the declared set written by `preflight.py --json --out` this run and never a stored copy) lists exactly the targets this sync did not re-read.
````

Why: retrofit_permalinks.py was cut: its job is finished (no September or October daily plan has a bare timestamp).

````markdown
The per-channel, `_dms.md`, and `_group-dms.md` file shapes, the permalink construction rule, the `Send to:` line form, and the retrofit script are in [references/transcript-formats.md](transcript-formats.md). The rules that bind every write:
````

Why: retrofit_permalinks.py was cut: its job is finished (no September or October daily plan has a bare timestamp).

````markdown
- `retrofit_permalinks.py <plan.md> --config <slack-sync.yaml>` converts a legacy bare-TS file to permalinks in one idempotent pass (`--dry-run` to preview); for multi-workspace plans run it once per workspace config.
````

### references/transcript-formats.md

Why: the acquisition gate (acquire.py, connector replay, acquisition-evidence receipts) was cut (verdict CUT); its read rules are now protocol text in sync-protocol.md, Step 1 read rules and Step 2 Source D.

````markdown
- Deterministic acquisition output
````

Why: the acquisition gate (acquire.py, connector replay, acquisition-evidence receipts) was cut (verdict CUT); its read rules are now protocol text in sync-protocol.md, Step 1 read rules and Step 2 Source D.

````markdown
## Deterministic acquisition output

The verified acquisition entry retains these same daily paths and uses a
source-owned reversible raw codec. See [acquisition entries](../../synthesis-daily-rituals/references/acquisition-entry.md).
Each message and reply has an explicit marker:

```markdown
**Message ID:** C123:1790560000.000000
**User ID:** U123
**Parent ID:** C123:1790560000.000000
```

DM/group-DM markers use their actual D/G conversation IDs. Exact text stays in a
length-delimited Markdown fence; full source variants, reactions and attachments
remain in the raw-metadata footer and original response custody. The renderer
does not resolve names or invent speaker attribution. It may use a channel-ID
subheading in a single-channel file so the existing known-thread parser has
unambiguous identity.

The illustrative hand-maintained shapes below are not proof of acquisition.
They require the same Message ID markers before the evidence gate can use them.
Existing non-codec archives remain readable for known-parent discovery; the
automated publisher refuses to overwrite/merge them until an explicit source
reconciliation establishes the new exact representation.
````

Why: retrofit_permalinks.py was cut: its job is finished (no September or October daily plan has a bare timestamp).

````markdown
- Slack Permalink Construction: visible text, the draft "Send to:" line, fallback without `slack_workspace_domain`, retrofitting older daily plans
````

Why: retrofit_permalinks.py was cut: its job is finished (no September or October daily plan has a bare timestamp).

````markdown
### Retrofitting older daily plans

`retrofit_permalinks.py` (shipped alongside `thread_checker.py` in this skill directory) converts a legacy daily plan or transcript file from the bare-TS format to the clickable-permalink format in one pass. It reads the workspace domain and channel-name → channel-ID map from a `slack-sync.yaml` config — generic-skill, no hardcoded workspace.

```bash
python3 retrofit_permalinks.py <plan.md> --config <slack-sync.yaml>
python3 retrofit_permalinks.py <plan.md> --config <slack-sync.yaml> --dry-run
```

Skip rules: lines containing only "parent thread TS" references are left as-is (the visible time on those lines refers to the reply, not the parent — linking it to the parent's TS would be wrong); lines with no resolvable channel hint are left unchanged (the script needs at least one `#channel-name` or `D0…`/`C0…` ID inline to construct a permalink). The script is idempotent — running it on an already-retrofitted file is a no-op.

For multi-workspace daily plans (a single plan referencing messages from more than one Slack workspace), run the script once per workspace's `slack-sync.yaml`. Each pass linkifies only the TSes whose channel resolves via the config it was given; other lines fall through to the next pass.
````

### references/sync-protocol.md, the whole Step 0 preflight paragraph

Why: its first sentence was restated in M3 (the block under references/sync-protocol.md above); the paragraph as it stood before:

````markdown
Run `python3 <synthesis-slack-sync-root>/scripts/preflight.py --config .agents/slack-sync.yaml` (v3.10.0): it prints the resolved-target table for the sync report and a prefix **census** line (for example `census: 9 C / 4 D / 0 unresolved`), and `--json --out <declared.json>` writes the declared set the watermark gate consumes — derived from the config this run, never a stored copy. It validates the id prefix per class (`C`/`G` for channels and group DMs, `D` for DMs; a `U`-prefixed id is never a read target), exits 1 when any declared target is unresolved so the report must name it, and exits 2 on an empty resolved set or a malformed config. Steps 1, 3, and 3b iterate ONLY its resolved-target list. Reaching back into the config for an id mid-sweep is the banned move from v3.6.0: where an entry carries two id-like fields, the wrong one usually resolves, so the bug hides until the person behind it leaves — and on 2026-09-01 a careful reader with the config open, warned minutes earlier, still derived every DM target as a user id; the census makes that a visibly wrong shape instead of quiet empties.
````

## references/slack-token-guide.md at 4.0.0 (verbatim)

Retired whole: it described minting and installing the user tokens `slack_read.py` needed. Reads go through the harness's Slack connector, which needs no token in the synthesis config.

````markdown
# Slack token guide: finding and installing workspace tokens

Each Slack workspace needs its own token. The registry
(`~/.synthesis/slack-workspaces.yaml`) names where each token lives;
this guide covers minting one and pointing the registry at it.
`slack_workspaces.py init` seeds generic `personal`/`work` entries —
rename them to match the session-workspace keys (the
`~/workspaces/<name>` directory names) and add further workspaces as
needed before installing tokens.

## Minting a token (per workspace)

1. Open [api.slack.com/apps](https://api.slack.com/apps) in a browser
   signed into the workspace.
2. Create a new app (From scratch), name it after the reader
   (e.g. `synthesis-reader`), pick the workspace.
3. Under OAuth & Permissions, add these **User Token Scopes** (not
   Bot Token Scopes): `channels:history`, `groups:history`,
   `im:history`, `mpim:history`, `channels:read`, `groups:read`,
   `im:read`, `mpim:read`, `search:read`, `users:read`. (No write
   scopes: the reader never posts. If the workspace admin must
   approve the app, this read-only list is the approval case.)
4. Install the app to the workspace and copy the User OAuth Token
   (`xoxp-...`).

The acquisition adapter reads as a person, so it needs a user token:
Slack's `search.messages` accepts only user tokens, and the
adapter's `auth.test` check refuses a bot identity outright. A bot
token (`xoxb-...`) cannot advance a Slack watermark.

A workspace that the agent already reads through a client-managed
Slack connector needs no token at all: set the registry's `token:` to
`mcp:<server>` and use the connector-replay adapter described in
[declared acquisition entries](../../synthesis-daily-rituals/references/acquisition-entry.md).

If the workspace already has a reader app (a previous install), reuse
it: open the app, OAuth & Permissions, copy the token. Nothing
requires one app per machine.

## Installing the token (per machine)

Pick one form per workspace and set the registry's `token:` field:

- `env:SLACK_TOKEN_<WORKSPACE>` — export the variable in the shell
  profile (e.g. `export SLACK_TOKEN_WORK='xoxp-...'` in
  `~/.zshrc`). Best for CLI clients that inherit the shell.
- `file:/abs/path/to/token` — first line is the token. Best when env
  vars are awkward; keep the file `chmod 600`.
- `mcp:server-name` — the client manages the credential (OAuth or its
  own secret store) and exposes the workspace through an MCP server
  with this name. Readiness is proven by the first MCP call. For
  Claude Code, the name is the server segment of the connector's
  tool names (`mcp__<server>__slack_read_channel`).

Never paste a literal token value into the registry: `doctor`
rejects it. The registry is a synced dotfile; secrets don't live in
synced dotfiles.

## Verifying

```
python3 <synthesis-slack-sync-root>/scripts/slack_workspaces.py doctor
```

Run from inside `~/workspaces/<name>` so the session workspace
resolves. Exit 0 with `readable from here:` listing the workspaces
means the sync may read them. Exit 1 names the workspace whose token
is still a placeholder, missing, or rejected.

## Sending tokens to the agent later

When the principal provides tokens after the registry was seeded with
placeholders, the agent installs each token in the agreed form (env
var or file — never the registry, never chat logs beyond the paste),
re-runs `doctor`, and reports the readable set. The placeholder entries
exist so this step is installation, not redesign.
````
