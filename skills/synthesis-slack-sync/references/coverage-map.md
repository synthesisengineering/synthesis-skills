# Coverage maps: slack sync

Read when checking where a rule of an earlier text lives now (ruling D8). Newest first: 4.1.0 to 4.2.0, the rewrite
to the repository's standard (`docs/skill-writing.md`), then the 3.14.0 to 4.0.0 map and the M3 script pass, kept word
for word one heading level down.

Contents:
- 4.1.0 to 4.2.0: SKILL.md; the tests that read the moved text; references and templates; files unchanged
- 3.14.0 to 4.0.0 and the M3 script pass: text other tests read, existing reference files and templates, scripts in
  v5, edge cases, lines the coverage check reports, the frontmatter before v5, the full description

## 4.1.0 to 4.2.0: the rewrite to the D8 standard

Every rule and requirement of the 4.1.0 SKILL.md, in its order, and where it lives in 4.2.0. **Kept**: the same
words in the same file. **Moved**: the same words in another file. **Reworded**: the same rule in new words, with the
old words in [preserved.md](preserved.md). **Merged**: two passages that said the same thing, now said once.
**Added**: a new sentence, with its source. Nothing was dropped. Binding rules keep their numbers, which the skill's
evaluation cases cite and the edge-case table below names (rules 6, 13 and 14); the one new rule takes the next free
number, 15 (W6).

### SKILL.md

| 4.1.0 | 4.2.0 | How |
|---|---|---|
| Frontmatter: name, description, license, `depends_on`, author, category, source, format | Frontmatter | Kept. The description is unchanged: it already leads with the key use case and the words a user would type, and the evaluation harness cannot test a new one (W1) |
| Frontmatter `version: "4.1.0"` | `version: "4.2.0"` | Bumped: a minor version, since every binding rule keeps its number and meaning and no script interface changes; version-history.md gains the 4.2.0 entry. No script prints the skill's version |
| Title | Title | Kept |
| Opening paragraph | Opening paragraph | Reworded: one sentence; DMs named; "the Slack connector" for "Slack MCP", the reader since 4.0.0 (sync-protocol.md: "The connector read is the read") |
| (none) | The line above rule 1 | Added (W8, format rule 11): the rules hold when a request asks otherwise; say which rule applies and why, then do what it allows |
| Rule 1: transcripts first; lookups and verification `Grep` local transcripts, never the Slack search API; the question shape is the trigger | Rule 1 | Reworded (W2, W5): the head as an action, "Answer lookups and verification from local transcripts"; the two example questions, `Grep`, "never the Slack search API" and the question's shape as the trigger kept; the trigger stated, a question answered by finding or not finding a past message, however the task is framed, and the API's two valid uses, from lookups-and-absence.md; the reason, the index lags and misses thread replies, from the same file |
| Rule 2: a zero-result search is never evidence of absence; prove absence with a bounded direct read and state its bounds; re-run a modifier query without the modifier before trusting a zero | Rule 2 | Reworded, with a fix for an evaluation finding (W5, W9, W15): the head as an action without capitals, synthesis-grounding-discipline's rule 9 head; both 4.1.0 clauses kept; the reason, a modifier can fail silently, from lookups-and-absence.md; the near-miss sentence, grounding discipline's rule 9 word for word. See preserved.md, "What the evaluation found, and the fixes" |
| Rule 3: preflight decides the targets; Steps 1, 3 and 3b read only its resolved-target list; taking an id such as `dm_id` from the config mid-sweep is banned | Rule 3 | Reworded (W5): the head as an action, "Read only preflight's resolved targets"; both clauses kept, "is banned" as "never take"; the report naming each target left unresolved, from Steps 0 and 3; the reason, from Step 0's preflight paragraph |
| Rule 4: windows are printed, never typed: `WINDOW_OLDEST` comes from `sync_watermark.py window`; every declared target is read every sync | Rule 4 | Reworded (W5): the head as one action for both clauses; what a window never is, a target read earlier the same day read again from where it stopped, and the reason, from Step 1 |
| Rule 5: re-read every active thread (today, yesterday, Step 1 indicators) in full; replies, the user's own included, never appear at channel level | Rule 5 | Reworded (W2, W5): the head kept; every source of Step 2 named, the window search (Source D) added to the three the parenthesis listed; by its parent TS and never with `oldest`, from Step 2's rules; the reason kept, with its consequence from Step 2 (the action plan shows drafts as unsent when the user already sent them) |
| Rule 6: save, then advance; a watermark advances only after the write; a complete connector read advances it, with no token or receipt | Rule 6 | Reworded (W5): the head and both clauses kept; an incomplete or unknown target not advanced, and the reason, from Step 4 |
| Rule 7: the user's own outbound discharges owed items; an "unanswered" claim cites a read from this run (`status --since run` green) | Rule 7 | Reworded, with a fix for an evaluation finding (W5, W15): the head as an action; the matching and marking, from Step 5; the claim cites a read made in this run, `status --since run` green for its target or a bounded direct read through now (rule 2); the reason, from Step 5's origin note |
| Rule 8: every synced section is backed by a read in the same turn; no quote without a tool call this session that surfaced it | Rule 8 | Reworded (W5): the head as an action; both clauses kept, the quote rule "anywhere" (provenance-and-errors.md: "Quote-attribution requirement everywhere"); what a section may hold, from its "MCP-read requirement for sync sections"; the reason |
| Rule 9: always record the TS as a permalink; without `slack_workspace_domain`, warn once and use the bare-TS form, but never invent a domain | Rule 9 | Reworded (W5): the head kept, now the whole sentence bold; the scope, each significant message in a transcript or draft; "once per session" from sync-protocol.md; the reason, from templates/sent-marker.md ("Agent uses this to re-read the message and any thread replies") |
| Rule 10: drafts use the mandatory format and are researched in primary sources; the action plan is append-only | Rule 10 | Reworded (W2, W5): the head as an action; the template's four parts named, from templates/draft-block.md; primary sources over transcripts or memory, marking sent per templates/sent-marker.md and deleting nothing, from Step 5; the reason, from Step 5 ("The user's credibility depends on accuracy") |
| Rule 11: backfills are history; reconcile against newer local material before calling anything open | Rule 11 | Reworded (W5): the head as an action; the clause kept; the scope of each finding and the reason, from lookups-and-absence.md's backfill analysis rule |
| Rule 12: check the date against two independent signals before naming a dated file | Rule 12 | Reworded (W2): the head kept, the whole sentence bold; the signals and the reason, from provenance-and-errors.md's Date Verification |
| Rule 13: coverage is honest: detailed reads, every page; empty is "quiet" only after a positive control; the report names the declared count read and each target not read | Rule 13 | Reworded (W2, W5): the head as an action, "Report coverage honestly"; every clause kept; unknown and incomplete targets, from Step 1's read rules; the report's denominator, from Step 4, as the coverage line's count against every declared target, which names each target not read in that line (the one revision after the first gate, where answers counted against the resolved targets or named the unread ones only below the line); the reason |
| Rule 14: a sync never sends; no send, draft or schedule tool; drafts go in the action plan | Rule 14 | Reworded (W5): the head kept word for word, as `tests/test_slack_sync_protocol.py` requires; "even when asked" (W8); the correspondence skill's approval path, from Step 5; the reason |
| Step 0's preflight line, "Exit 1: a target is unresolved or no `principal_user_id` is declared (the own-message search names it as `from:<@ID>`, never `from:me`)" | Rule 15 | Added in number (W6): the member-id rule of 4.1.0 (BACKLOG A21) as a binding rule, from that line, lookups-and-absence.md ("Name a person by member id, `from:<@U…>`, never `from:me`"), Step 2's Source D and configuration.md's schema comment; the clause also moved word for word into sync-protocol.md's Step 0 (below) |
| Contents: the sync-protocol.md, lookups-and-absence.md, provenance-and-errors.md, transcript-formats.md, version-history.md, cross-workspace-visibility.md and template lines | Contents | Kept word for word |
| Contents: the configuration.md line, "the config, multi-workspace registry, paths, prerequisites" | Contents | Reworded: "workspace map", the file's own name for it |
| Contents: the coverage-map.md and preserved.md lines | Contents: the records line | Merged into one line: where the 4.1.0 and 3.14.0 text lives now, and retired text word for word, read only to review a rewrite |
| Contents: "The search-API rule, the step outline with every command, Provenance Discipline: below." | (none) | Merged: the three sections left SKILL.md (below) |
| ⛔ NEVER Use Slack Search API for Lookups, whole | references/lookups-and-absence.md, the section of the same name | Merged: its two paragraphs stand there word for word; rule 1 states them |
| Sync Protocol: "Every sync — whether day-start, mid-day, or day-end — follows these steps. No shortcuts, no skipped steps." | references/sync-protocol.md, Sync Protocol | Merged: the same words open the protocol's steps there |
| Sync Protocol: "Each step below is its command; the full step is in references/sync-protocol.md." | Contents: the sync-protocol.md line | Merged: a pointer to the file that holds every step |
| Sync Protocol: "Before any sync, `python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/slack_workspaces.py` names the readable workspaces (exit 2: no map or unknown workspace)." | references/sync-protocol.md, before Step 0 | Moved word for word |
| Step 0 (thread checker): its command for a channel transcript, "also for `_dms.md` and `_group-dms.md`; every thread it lists is re-read in Step 2" | references/sync-protocol.md, Step 0 | Merged: the three commands and "You MUST re-read every thread listed during Step 2" |
| Step 0 (preflight): its command, the census line, `--json --out`, exit 1 for an unresolved target, exit 2 | references/sync-protocol.md, Step 0 | Merged: the same command, census example, `--json --out` and exit codes |
| Step 0 (preflight): exit 1 when no `principal_user_id` is declared, "(the own-message search names it as `from:<@ID>`, never `from:me`)" | references/sync-protocol.md, Step 0's preflight paragraph; rule 15 | Moved word for word: "no `principal_user_id` is declared (the own-message search names it as `from:<@ID>`, never `from:me`)", joined to the paragraph's exit-1 clause by "or when" |
| Steps 1 to 5 and Draft Message Format: each step's command and one-line rule | references/sync-protocol.md, the same steps | Merged: each is there in full: Step 1's read and window command, Step 2's thread read without `oldest`, Step 3's and 3b's reads, Step 4's advance and gate commands, Step 5's SENT marking and outbound matching, and the two templates |
| Provenance Discipline | references/provenance-and-errors.md, MCP-read requirement for sync sections | Merged: said there in full; rule 8 states it. With every binding rule complete on its own, SKILL.md would have run past the room W19 leaves under 8,000 bytes |

### The tests that read the moved text

`tests/test_slack_sync_protocol.py` reads SKILL.md and sync-protocol.md: "A sync never sends" and "positive control" in
SKILL.md (rules 14 and 13), each step's rules in sync-protocol.md, and every command either names.
`tests/test_slack_preflight.py` reads "scripts/preflight.py --config", "census", `principal_user_id` and "from:<@" in
the two together (sync-protocol.md's Step 0 and Source D, and rule 15). The repository's runtime-command check
(`tests/test_runtime_skill_scripts.py`) finds `slack_workspaces.py` and `preflight.py` run from the runtime in
sync-protocol.md and configuration.md.

### References and templates

| 4.1.0 | 4.2.0 | How |
|---|---|---|
| references/sync-protocol.md, its opening line: "SKILL.md carries the step outline with each command" | The same line | Reworded: the file gives each step with its command, and SKILL.md's binding rules state what holds every time; old line in preserved.md |
| references/sync-protocol.md, Step 0's preflight paragraph | The same paragraph | One clause moved in word for word from SKILL.md's outline, joined by "or when" (above); old paragraph in preserved.md |
| (none) | references/sync-protocol.md, before Step 0: the `slack_workspaces.py` sentence | Moved word for word from SKILL.md's outline (above) |
| references/version-history.md, its contents line | The same line | v4.2.0 and v4.1.0 added; old line in preserved.md |
| (none) | references/version-history.md, v4.2.0 | Added: the release entry (the standard's step 7) |
| templates/draft-block.md and templates/sent-marker.md: each schema in a three-backtick block, the body's fence as spaced backticks | Each schema in a four-backtick block, the body's fence as written | Reworded to fix the evaluation's draft-format finding (rule 10); old schemas in preserved.md, with the evidence |
| references/preserved.md | The 4.2.0 record first, then the M3 record word for word under "Retired in milestone M3" | The M3 record's title line became that heading; its other lines kept |
| references/coverage-map.md | This section first, then the earlier map word for word one heading level down | Its title line became the new title |

### Files unchanged

references/lookups-and-absence.md, references/provenance-and-errors.md, references/configuration.md,
references/transcript-formats.md, references/cross-workspace-visibility.md, every script and test, and
`agents/openai.yaml`.

## Coverage map: slack sync 3.14.0 to 4.0.0, and the M3 script pass

Read when checking where a rule of the 3.14.0 text lives now (ruling D8). Every part of the 3.14.0 SKILL.md and where it lives now. The prose restructure removed nothing; the M3 script pass below retired the acquisition, token and retrofit text, verbatim in [preserved.md](preserved.md), with the reason for each.

| 3.14.0 section | Now |
|---|---|
| Frontmatter description | Shortened to under 300 characters; keeps Slack MCP, local transcripts, the daily action plan, thread re-reads, and every trigger phrase (slack sync, sync from slack, check slack, read channels, sync messages, sync transcripts, what's new on slack). "Workspace-scoped repos" and "mid-day re-syncs with thread staleness detection" are covered by the binding rules and the step outline |
| Frontmatter `depends_on`, `author`, `source_repo`, `source_type`, `license` | Kept (the modular installer and the source checks read them); version bumped to 4.0.0; `format: v5` added |
| Title and first paragraph | SKILL.md (verbatim) |
| Second and third paragraphs (protocol versus config; pointers to version history, formats and templates) | references/configuration.md, "Protocol and config" (verbatim apart from the pointer line's link paths); the pointers are also SKILL.md Contents entries |
| Configuration (YAML with schema comments) | references/configuration.md (verbatim) |
| Multi-workspace registry (v3.11.0), path resolution summary, ADR-014 paragraph | references/configuration.md (verbatim) until M3, when the registry paragraph was restated for the workspace map in the synthesis config (no tokens; `slack_workspaces.py` without `doctor`); old paragraph in preserved.md. Path summary and ADR-014 unchanged |
| Prerequisites | references/configuration.md (verbatim) |
| ⛔ NEVER Use Slack Search API for Lookups: first paragraph and "The only valid uses" | SKILL.md (verbatim) and references/lookups-and-absence.md (verbatim); binding rule 1 |
| The rest of that section: Slack-search failure paragraph, The question-shape trigger, A zero-result search is NEVER evidence of absence, Backfills and archive imports | references/lookups-and-absence.md (verbatim apart from three link paths); binding rules 1, 2 and 11 |
| Sync Protocol, Steps 0 to 5 and Draft Message Format (MANDATORY) | references/sync-protocol.md (verbatim apart from four link paths; in M3 the two acquisition paragraphs were replaced by the Step 1 read rules, Source D and the Step 4 denominator and Step 5 never-sends bullets were added, and the `synthesis exec-public` and `--acquisition-evidence` commands were restated; old lines in preserved.md). SKILL.md keeps the same step headings, the protocol's opening sentence and a one-line outline of each step carrying its exact command; binding rules 3 to 7 and 10 distill the steps |
| Transcript Files and Permalinks | references/sync-protocol.md (verbatim apart from one link path; the retrofit bullet retired in M3); binding rule 9 |
| Provenance Discipline and its five subsections | references/provenance-and-errors.md (verbatim; in M3 the Automated backstop paragraph, about an old private Stop hook, was restated for v5's turn-end reply check); SKILL.md keeps the heading with a one-line summary; binding rule 8 |
| Date Verification | references/provenance-and-errors.md (verbatim); binding rule 12 |
| Following Continuing Conversations | references/lookups-and-absence.md (verbatim) |
| Error Handling | references/provenance-and-errors.md (verbatim) |
| When This Skill Runs | references/sync-protocol.md (verbatim; moved out of SKILL.md in 5.24.0, when its commands began naming the runtime's path) |

### Text other tests read

Before M3, three tests read this skill's prose: synthesis-daily-rituals' `test_skill_documents.py` and `test_sync_watermark.py`, and this skill's `scripts/test_preflight.py`. The daily-rituals helper removed or rewrote its two in the same milestone. This skill's preflight test moved to `tests/test_slack_preflight.py`; it still requires "scripts/preflight.py --config" and "census" (now read from SKILL.md and references/sync-protocol.md together), the absence of "produced by hand", and that the daily-rituals skill's Markdown names `preflight.py` and "never a stored copy".

### Existing reference files and templates

- version-history.md and transcript-formats.md are over 150 lines, so each gained a short contents list under its title.
- version-history.md gained a v4.0.0 entry, newest first, as its own convention requires, and two broken template links were corrected (see below). In M3 the v4.0.0 entry gained a paragraph on the script verdicts.
- transcript-formats.md: one pointer was corrected (see below). In M3 its "Deterministic acquisition output" section and the retrofit section were retired (verbatim in [preserved.md](preserved.md)); a short "Older daily plans" note replaces the latter.
- cross-workspace-visibility.md: in M3 its registry and token lines were restated for the workspace map in the synthesis config (old lines in preserved.md); the doctrine is unchanged.
- slack-token-guide.md: retired whole in M3 with the token machinery it described (verbatim in preserved.md).
- templates/draft-block.md and templates/sent-marker.md are unchanged.

### Scripts in v5 (M3)

Verdicts from the v5 code evaluation (tool scripts, slack sync). Line counts are `wc -l`.

| Old script (lines) | Verdict | Now (lines) |
|---|---|---|
| `thread_checker.py` (583) | SLIM: keep the checklist half | `scripts/thread_checker.py` (196): every thread parent and every unsent draft's target; a draft's target is now read from its own section only (reading 20 lines past the next heading took the following draft's target) |
| `scripts/preflight.py` (173) | KEEP, "drop the `--json` set it emits for the gate" | `scripts/preflight.py` (251). `--json`/`--out` kept: their consumer is not the cut acquisition gate but the watermark status (`sync_watermark.py status --targets-from`), which the daily-rituals slim keeps, and whose file must be derived this run (2026-09-01). PyYAML replaced by a standard-library block-YAML reader (or JSON), so it runs on Apple's Python 3.9; since 2026-10-05 that reader is the plugin's shared `synthesis/yamlish.py` (its cases in `tests/test_yamlish.py`) |
| `scripts/slack_workspaces.py` (427) | SLIM: the map and the visibility rule | `scripts/slack_workspaces.py` (91), reading `slack_workspaces` from the synthesis config; `init`, `list`, `doctor`, `readable` and tokens gone |
| `scripts/acquire.py` (585), `scripts/connector_replay.py` (698) | CUT: served the acquisition gate | Read rules in sync-protocol.md |
| `scripts/slack_read.py` (280) | CUT: never configured | The Slack connector |
| `retrofit_permalinks.py` (294) | CUT: job finished | — |
| Tests (1,403 lines in `scripts/`) | Kept where they test kept code | `tests/test_slack_preflight.py`, `tests/test_slack_thread_checker.py`, `tests/test_slack_workspaces.py`, `tests/test_slack_sync_protocol.py`; `test_preflight_is_in_the_shared_ci_group` (read the retired `validate.yml`) removed |

### Edge cases and where each is held

| Scenario | Rule | Test |
|---|---|---|
| E01 whole thread re-read, no lower bound | sync-protocol.md Step 2 ("Never use the `oldest` parameter") | `test_slack_sync_protocol.py::test_e01_*` |
| E02 replies to older threads found by search | Step 2 Source D | `test_e02_*` |
| E03 DMs read by `D` id; `U` refused; missing `D` reported by name | preflight | `test_slack_preflight.py::test_e03_*` |
| E04 quiet only after a positive control | Step 1 read rules; binding rule 13 | `test_e04_*` |
| E05 repeated cursor or unclear end is incomplete | Step 1 read rules | `test_e05_*` |
| E06 detailed reads | Step 1 read rules | `test_e06_*` |
| E07 every declared target re-read from its last read moment | Step 1 ("Every declared target is read every sync") | `test_e07_*` |
| E08 a message from another channel is not filed under the requested one | Step 1 read rules | `test_e08_*` |
| E09 a saved connector read advances the watermark, no token or receipt | Step 1 read rules; Step 4; binding rule 6 | `test_e09_*` |
| E10 an unsent draft's target thread is on the re-read list | thread checker | `test_slack_thread_checker.py::test_e10_*` |
| E11 Slack Connect messages saved like any other | Step 1 read rules | `test_e11_*` |
| E12 isolated mode reads no other workspace | cross-workspace-visibility.md; `slack_workspaces.py` | `test_slack_workspaces.py::test_e12_*` |
| E13 a sync calls no send or draft tool | Step 5; binding rule 14 | `test_e13_*` |
| E14 the report names its denominator and every unread target | Step 4; binding rule 13 | `test_e14_*` |

### Lines the coverage check reports, and why

Since M3 the check reports two lines, deliberately: references/version-history.md, "Aggregation conventions", and references/transcript-formats.md, "Channel file", the example channel file names. The 3.14.0 lines named channels of a client workspace; this is a public repository (requirement R7.4), so the examples are now generic (`team-general.md`, `eng-pull-requests.md`) and the old lines are not quoted anywhere in the skill. They are readable with `git show origin/main:skills/synthesis-slack-sync/references/version-history.md` and `.../transcript-formats.md`.

Thirteen lines are not carried over verbatim; `v5-skill-coverage-check.py` reported them until this block quoted them.

- Nine lines of the 3.14.0 SKILL.md moved into references/ with their wording unchanged and only a relative link target adjusted, because a link written for SKILL.md breaks one directory down (`references/x.md` became `x.md`, `templates/x.md` became `../templates/x.md`, `../synthesis-x/...` became `../../synthesis-x/...`): the pointer line to version history, formats and templates (configuration.md); the grounding-discipline paragraph, the backfill analysis rule and the catchup-ledger line (lookups-and-absence.md); the acquisition-entry and acquisition-evidence paragraphs, the two draft-template lines and the transcript-formats pointer (sync-protocol.md).
- Two lines of references/version-history.md had a broken link fixed: the v3.3.0 entry linked `templates/draft-block.md` and `templates/sent-marker.md` relative to SKILL.md's folder since v3.9.0 moved it into references/, so both links pointed at files that do not exist. They now use `../templates/`; the words are unchanged.
- Two lines of references/transcript-formats.md were reworded deliberately: they said the binding rules are summarized in SKILL.md under "Transcript Files and Permalinks", a section that now lives in references/sync-protocol.md. They now point there and to SKILL.md binding rule 9.

The lines below are exactly as 3.14.0 had them, kept only as a record.

````markdown
Version history and the incidents behind each rule: [references/version-history.md](references/version-history.md). Transcript and permalink formats: [references/transcript-formats.md](references/transcript-formats.md). Draft templates: [templates/draft-block.md](templates/draft-block.md) and [templates/sent-marker.md](templates/sent-marker.md).
Absence claims are a grounding problem: a negative result is only evidence if the instrument could have produced a positive one. The general discipline — positive controls, scoped negative findings, truncated-output rules — lives in [synthesis-grounding-discipline](../synthesis-grounding-discipline/SKILL.md); this section is its Slack instance.
**The analysis rule, which matters more than the retrieval.** Everything in a backfill is history, and it all reads present-tense. **Do not report anything from it as currently open without reconciling against newer material already held locally.** A conversation that stops is not a question that stayed unanswered — the thread often continued somewhere else. Scope every finding to where you looked ("unanswered in this conversation through <date>"), and title the output by what it establishes: a list of where conversations stopped, not a list of open loops. The general discipline, with the incident that produced it, is entry 12 of [synthesis-grounding-discipline](../synthesis-grounding-discipline/SKILL.md).
Candidate open items surfaced this way are exactly what [synthesis-catchup-ledger](../synthesis-catchup-ledger/SKILL.md) exists to classify — route them through its still-relevant / obsolete / ambiguous triage rather than reporting them raw.
Use `synthesis exec-public synthesis-slack-sync/scripts/acquire.py` with the explicitly declared structured Web API adapter, following [declared acquisition entries](../synthesis-daily-rituals/references/acquisition-entry.md). Recorded connector calls remain source custody, but their rendered message strings cannot prove author or message boundaries. Connector replay therefore reports a blocking problem and refuses attributable archives or watermark advancement; repeating those same reads cannot repair that limitation. The owner consumes preflight and the current registry and never discovers targets or falls back to direct credentials. Keep unsupported connector coverage UNKNOWN.
Before advancing a Slack watermark, read the mandatory [acquisition evidence contract](../synthesis-daily-rituals/references/acquisition-evidence.md). Use detailed channel/DM reads with complete pagination, independently search within the declared window for replies (including old parents), and follow the union of local known threads, history indicators, and search parents. `thread_checker.acquire_channel` provides this bounded read-only adapter flow. Retain actual in-window positive controls and raw call references; historical controls or empty/concise reads cannot establish absence. Save exact message IDs and bytes, then pass the complete receipt to `sync_watermark.py advance --acquisition-evidence`. If a connector lacks required detail or pagination, report unknown coverage and keep the watermark.
The canonical structural format for a draft block lives in [`templates/draft-block.md`](templates/draft-block.md). Read it as the literal template; this section gives the protocol-level rules for when and how to apply it.
**When marking drafts as SENT** — see [`templates/sent-marker.md`](templates/sent-marker.md) for the canonical form. Summary: wrap the H3 title in `~~...~~`, and append a `**Sent:** <human-time> — by <Name> in <target> · (TS=...) <permalink>` paragraph between the body and the Grounding `<details>` block.
The per-channel, `_dms.md`, and `_group-dms.md` file shapes, the permalink construction rule, the `Send to:` line form, and the retrofit script are in [references/transcript-formats.md](references/transcript-formats.md). The rules that bind every write:
message takes. The binding rules are summarized in [SKILL.md](../SKILL.md)
("Transcript Files and Permalinks"); this file is the literal format.
- [`templates/draft-block.md`](templates/draft-block.md) — active draft template (schema v1)
- [`templates/sent-marker.md`](templates/sent-marker.md) — sent-state marker template (schema v1)
````

### Frontmatter before v5 (verbatim)

The 3.14.0 frontmatter, kept whole so the old description and keys stay on record.

```yaml
---
name: synthesis-slack-sync
description: "Slack channel sync protocol for AI-assisted workflows. Reads channels and threads via Slack MCP, saves to local transcript files in workspace-scoped repos, and updates person-scoped daily action plans. Handles mid-day re-syncs with thread staleness detection. Use when asked to: slack sync, sync from slack, check slack, read channels, sync messages, sync transcripts, what's new on slack."
license: "CC0-1.0"
depends_on: ["synthesis-project-management"]
metadata:
  author: "Rajiv Pant"
  version: "3.14.0"
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
---
```

### The full description

The description in SKILL.md's frontmatter was shortened to fit Claude Code's skill listing (BACKLOG C6, 2026-11-20); this is the full description it replaced, word for word.

```yaml
description: "Sync Slack channels, DMs and threads to local transcripts via Slack MCP and update the daily action plan, with full thread re-reads and watermarked windows. Use when asked to: slack sync, sync from slack, check slack, read channels, sync messages, sync transcripts, what's new on slack."
```
