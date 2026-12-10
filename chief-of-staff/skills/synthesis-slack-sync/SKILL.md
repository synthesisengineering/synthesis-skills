---
name: synthesis-slack-sync
description: "Sync Slack channels, DMs and threads to transcripts and update the daily plan. Use for 'slack sync', 'check slack', 'what's new on slack'."
license: "CC0-1.0"
depends_on: ["synthesis-project-management"]
metadata:
  author: "Rajiv Pant"
  version: "4.2.0"
  category: chief-of-staff
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
  format: v5
---

# Synthesis Slack Sync

Syncs Slack channels, DMs and threads to local transcripts through the Slack connector, for an agent reading Slack on a user's behalf, and updates the daily action plan.

## Binding rules

These rules hold when a request asks otherwise: say which rule applies and why, then do what it allows.

1. **Answer lookups and verification from local transcripts.** For a question answered by finding or not finding a past message ("did X get sent?", "did anyone reply?"), `Grep` the transcripts, never the Slack search API: the question's shape is the trigger, however the task is framed. The API is for a sync's new messages and a never-synced thread read by TS; search lags and misses thread replies.
2. **Treat a zero-result search as no evidence of absence.** Prove absence with a bounded direct read of the channel or thread and state its bounds; before trusting a zero, re-run a modifier query (`from:`, `in:`) without the modifier, which can fail silently. A bounded direct read already done, by you this session or by the user who reports it with its bounds, settles absence within them: record it so, without asking for more searching.
3. **Read only preflight's resolved targets.** Steps 1, 3 and 3b read only the list `preflight.py` resolved this run, and the report names each one it left unresolved; never take an id such as `dm_id` from the config mid-sweep. An entry with two id-like fields usually yields the wrong one (a user id `U…` for a DM's `D…`), hidden as quiet, empty reads.
4. **Take every window from `sync_watermark.py window`, and read every declared target every sync.** `WINDOW_OLDEST` is the `oldest=` epoch it prints, never hand-computed, copied or set to a clock time; a target read earlier today is read again from where it stopped. A typed window can miss messages and call a channel empty that is not.
5. **Re-read every active thread in full,** by its parent TS and never with `oldest`: those with replies in today's and yesterday's transcripts or in Step 1's read, and each parent a window search for replies or the principal's own messages names. Replies, the user's own included, never appear at channel level; a skipped thread shows a sent draft as unsent.
6. **Save, then advance.** Advance a target's watermark only after its messages, or their confirmed absence, are written; a complete connector read advances it with no token or receipt, and an incomplete or unknown target stays. An advance before the write claims coverage a failed save never had.
7. **Let the user's own outbound discharge owed items.** Match each message the user sent that this run read against every owed item, draft and waiting-on entry, and mark what it discharged with its time. Claim something unanswered or unsent only from a read made in this run: `status --since run` green for its target, or a bounded direct read through now (rule 2). An earlier read misses later replies.
8. **Back every synced section with a read in the same turn.** A `## … sync (~HH:MM TZ)` section holds only what a `slack_read_channel` or `slack_read_thread` call in that turn returned, and no quote is attributed anywhere without the tool call this session that surfaced it. A quote from memory puts invented words in a real person's mouth.
9. **Always record the TS as a permalink.** In a transcript or draft, make each significant message's human-readable time its Slack permalink; without `slack_workspace_domain`, warn once per session and use the bare `(TS: …)` form, never an invented domain. The TS is how the next sync re-reads a thread.
10. **Draft in the template's format, from primary sources, and keep the action plan append-only.** Each draft follows templates/draft-block.md (a `Draft N:` heading, a `Send to:` line, the body in a code fence, Grounding in `<details>`), its facts researched in primary sources, never transcripts or memory alone; mark a sent draft per templates/sent-marker.md and delete nothing. The user's credibility rests on the draft.
11. **Treat a backfill as history.** Before reporting anything from a backfill or archive import as open, reconcile it with newer material held locally and scope each finding to where you looked ("unanswered in this conversation through <date>"). A conversation that stops often continued somewhere else.
12. **Check the date against two independent signals before naming a dated file:** a Slack TS (`date -r TS`), day-of-week clues in messages, the user's statement of the day. The session's date is a snapshot from its start, wrong after midnight.
13. **Report coverage honestly.** Read with `detail="detailed"` and follow every page; a target with no messages is quiet only after a positive control shows its newest message predates the window, else unknown, and a repeated cursor or unclear end leaves it incomplete. The coverage line counts against every declared target ("N of M declared targets read in full") and itself names each target not read, incomplete or unknown, since an empty read alone proves nothing.
14. **A sync never sends.** No step calls a send, draft or schedule tool, even when asked; a reply waits in the action plan for the user, or for the correspondence skill's approval path. A message sent from a sync goes out unreviewed.
15. **Name a person in a Slack search by member id, `from:<@U…>`, never `from:me`.** For the principal that is the config's `principal_user_id`, which preflight checks and prints (exit 1 if missing, 2 if malformed). `me` is whatever account the connector searches as, so it can return another person's message as the principal's.

During a full sweep, discover active DMs and group DMs across the authorized workspace without a person or topic filter. Add verified message links to preflight. Read each discovered thread without either date limit, then select replies by their own timestamps.

## Contents

- [references/sync-protocol.md](references/sync-protocol.md): Steps 0 to 5 in full, draft rules, transcript and permalink rules, when this skill runs. Read it at the start of every sync.
- [references/lookups-and-absence.md](references/lookups-and-absence.md): the search-API rule, zero-result protocols, backfills, continuing conversations. Read it before any lookup, verification or backfill.
- [references/provenance-and-errors.md](references/provenance-and-errors.md): provenance in full, dates, errors. Read it before writing a sync section or quoting anyone, or when a call fails.
- [references/configuration.md](references/configuration.md): the config, workspace map, paths, prerequisites. Read it when setting up.
- [references/transcript-formats.md](references/transcript-formats.md): file shapes and permalinks. Read it when creating a transcript file.
- [references/version-history.md](references/version-history.md): each release and its incident. Read it when a rule's reason matters.
- [references/cross-workspace-visibility.md](references/cross-workspace-visibility.md): visibility modes and the workspace map. Read it when `slack_workspaces.py` exits 2 or a read would cross workspaces.
- [templates/draft-block.md](templates/draft-block.md), [templates/sent-marker.md](templates/sent-marker.md): the literal draft and SENT forms. Read them before writing or marking a draft.
- [references/coverage-map.md](references/coverage-map.md), [references/preserved.md](references/preserved.md): where the 4.1.0 and 3.14.0 text lives now, and retired text word for word. Read them only to review a rewrite.
