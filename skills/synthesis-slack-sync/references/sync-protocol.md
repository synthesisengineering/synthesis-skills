# Slack sync: the full sync protocol

Steps 0 to 5 in full, each with its command, the draft message format, and the rules that bind every transcript write. SKILL.md's binding rules state what must hold every time; read this at the start of every sync.

Contents:
- Step 0: Run the thread checker (MANDATORY)
- Step 0: Preflight — resolve every read target (v3.7.0, REQUIRED)
- Step 1: Read channels for new top-level messages (windows, and the read rules: detail, pages, positive controls, connector reads)
- Step 2: Re-read ALL active threads — today AND recent days (sources A to D; mechanical check)
- Step 3: Check DMs; Step 3b: Check Group DMs
- Step 4: Save to local transcripts (watermark advance and the end-of-sync gate)
- Step 5: Update action plan; Draft Message Format (MANDATORY)
- Transcript Files and Permalinks

## Sync Protocol

Every sync — whether day-start, mid-day, or day-end — follows these steps. No shortcuts, no skipped steps.

Before any sync, `python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/slack_workspaces.py` names the readable workspaces (exit 2: no map or unknown workspace).

### Step 0: Run the thread checker (MANDATORY)

Before doing anything else, run the thread checker script on each transcript file that exists for today:

```bash
python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/thread_checker.py {transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/<channel>.md [action_plan_file]
python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/thread_checker.py {transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/_dms.md [action_plan_file]
python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/thread_checker.py {transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/_group-dms.md [action_plan_file]
```

Skip any file that does not yet exist (e.g., no DMs synced today). Combine the output from all runs into a single checklist. You MUST re-read every thread listed during Step 2. The script exists because manually deciding which threads to re-read has repeatedly failed — threads get skipped and messages get missed.

It reads both transcript layouts: one line or heading per message with its replies as bullets, and the listed layout, with one bullet per top-level message under a `### #channel (ID)` heading and each thread as such a heading carrying its parent's TS. Exit 2 with `UNPARSED` means the file has message links but no parent the script recognizes: re-read every thread the transcript names, and never read that as an empty checklist. (On 2026-10-21 and 10-22 the listed layout printed "Parent threads found: 0" for every channel transcript, and workers rebuilt thread lists from earlier records.)

### Step 0: Preflight — resolve every read target (v3.7.0, REQUIRED)

Before any read, build the resolved-target list for this sweep. For every surface the config declares — channels, 1:1 DMs, group DMs — record the one id a conversation-read call accepts: the channel id for channels and group DMs, the **conversation id (`D…`), never the user id (`U…`)**, for DMs. A surface whose read id cannot be established is recorded as **unresolved** and reported that way — never as unreadable, never as a config defect, because the sweep has evidence for neither. An empty resolved-target list refuses the sweep rather than reporting a quiet day.

Run `python3 -s ~/.synthesis/v5/current/skills/synthesis-slack-sync/scripts/preflight.py --config .agents/slack-sync.yaml` (v3.10.0): it prints the resolved-target table for the sync report and a prefix **census** line (for example `census: 9 C / 4 D / 0 unresolved`), and `--json --out <declared.json>` writes the declared set the Step 4 watermark gate (`sync_watermark.py status --targets-from`) consumes — derived from the config this run, never a stored copy. It reads the config with the standard library alone (block-style YAML, or JSON for a `.json` file). It validates the id prefix per class (`C`/`G` for channels and group DMs, `D` for DMs; a `U`-prefixed id is never a read target), exits 1 when any declared target is unresolved so the report must name it, or when no `principal_user_id` is declared (the own-message search names it as `from:<@ID>`, never `from:me`), and exits 2 on an empty resolved set or a malformed config. Steps 1, 3, and 3b iterate ONLY its resolved-target list. Reaching back into the config for an id mid-sweep is the banned move from v3.6.0: where an entry carries two id-like fields, the wrong one usually resolves, so the bug hides until the person behind it leaves — and on 2026-09-01 a careful reader with the config open, warned minutes earlier, still derived every DM target as a user id; the census makes that a visibly wrong shape instead of quiet empties.

### Step 1: Read channels for new top-level messages

For an ordinary day opening, full sweep or close, discover direct and group messages throughout the authorized Slack workspace. Keep a requested single-conversation watch within its stated scope. Use a private-capable search with the sweep's time bounds, all participants and no topic keywords. Include both one-to-one and group DMs. Use the connector's exact time bounds where supported. If it needs a calendar-date filter, cover both boundary days and compare each message's timestamp with the exact window. Keep the same bounds on every search page. An unavailable or incomplete private search leaves DM discovery incomplete, even if every configured conversation was read.

For each newly discovered conversation, take a **message permalink** from a search match in that workspace. Supply it to the same preflight with `--dm-link <permalink>` for a direct conversation or `--group-dm-link <permalink>` when the provider identifies a group DM. Use the matched message's own link. Links quoted inside its text belong to the people who wrote it and do not identify the search result. Preflight verifies the configured workspace domain, keeps each conversation in the current target list once, and respects entries marked inactive. Pass its refreshed `--out` file to Step 4. The saved config continues to hold the user's standing choices. If the workspace domain or conversation type cannot be verified, name that gap in the report.

Several workspaces can share an Enterprise address. For a link on that host, keep the provider's URL intact.
Use the approved [workspace ID and exact Enterprise host](configuration.md#configuration).
Request conversation metadata for that workspace from the signed-in connector in this sweep.
Pass `--conversation-context <private-file.json>` to the same preflight. The file holds a JSON list of
[Slack conversation objects](https://docs.slack.dev/reference/objects/conversation-object/).
Keep `id`, `context_team_id` and the provider's `is_im` or `is_mpim` flags. Omit message bodies.
For example, a direct conversation could supply
`[{"id":"D0EXAMPLE01","context_team_id":"T0EXAMPLE01","is_im":true}]`.
Use the current connector response as the evidence. The checker compares those fields locally and cannot
authenticate a hand-written list. Never fill a missing workspace ID from the URL, the sender's profile or
the config. Where this evidence is unavailable, report the conversation as unresolved and keep its read window open.

Some shared direct and group messages carry an organization ID (`E…`) as their context.
Several workspaces can belong to that organization. Check the owner's explicit routing
choice in `slack_shared_dm_enterprise_id` before including these messages in this workspace.
Keep the provider's `is_org_shared`, `is_shared`, `is_ext_shared` and `enterprise_id` fields
where present. Both internal sharing flags must be true. External sharing disqualifies the link.

Use the same signed-in connector to [list its authorized workspaces](https://docs.slack.dev/reference/methods/auth.teams.list/)
from the start, without a filter. Supply that response as `--workspace-context <workspaces.json>`.
Preflight requires a successful first page with exactly the configured workspace and an empty
`response_metadata.next_cursor`. Never trim a list, supply a later page or copy an ID from a
link. With multiple workspaces or incomplete evidence, keep the organization link unresolved.
The workspace list by itself cannot establish the conversation type or authorize a read.

For each channel in the preflight's resolved-target list:

```
slack_read_channel(resolved_channel_id, oldest=WINDOW_OLDEST, limit=30, detail="detailed")
```

- **`WINDOW_OLDEST` is the `oldest=` epoch printed by** `python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals/scripts/sync_watermark.py" window --workspace <W> --surface slack --target <resolved id>` — never hand-computed, never copied from a transcript header, never midnight. Quote the human-readable bounds the command prints in the sync report, so the window is checkable by eye (v3.8.0; a hand-typed `oldest` of 07:50 *today* once reported five channels empty that were not).
- A **bootstrap window** (no watermark yet for that target or surface) reads to the workspace's backfill bound and states that bound in the report.
- **Every declared target is read every sync**, including targets read earlier the same day — the window simply starts where the last read stopped.
- Note the **reply count** on every message that has threads. These will be re-read in Step 2.

**Read rules (v4.0.0).** These were code in the retired acquisition entry; they are the protocol now, because the agent's connector does the reading.

- **Detailed reads only.** Every channel, DM and group-DM read passes `detail="detailed"`: a concise read hides thread replies.
- **Follow every page.** Keep reading while the result carries a next cursor. A cursor that repeats, a page cap reached, or a result whose end is not explicit (no `has_more: false`, no empty next cursor) leaves that target **incomplete** in the report, never complete.
- **A message from another conversation is not this one's.** If a returned message names a channel other than the one requested, do not file it under the requested channel; report that target incomplete.
- **"Quiet" needs a positive control.** A read with no messages in the window is reported quiet only when a read bounded at the window's end shows the conversation's newest message predates the window (and, where search is available, the search index agrees). Otherwise its coverage is **unknown**: an empty result alone proves nothing.
- **Slack Connect messages are messages.** Messages from people in another organization are saved like any other, whatever shape the connector returns.
- **The connector read is the read.** A complete read through the harness's Slack connector, once saved, advances the watermark (Step 4). No token, receipt or replay is required: on 2026-10-01 requiring them stopped every bookmark for a workspace that reads through connectors, although every sync had run in full.
- **Stay inside the readable set.** Read only the workspaces `scripts/slack_workspaces.py` names for this session; under `isolated` that is the session workspace alone.

### Step 2: Re-read ALL active threads — today AND recent days

**This is the most important step. It is the step that gets skipped and causes missed messages.**

Thread replies can be absent from channel history. Use these four sources to find active threads, including the user's own replies.

**Source A: Threads in today's transcripts.** For every message in today's channels, DMs, and group-DMs transcript files that shows a thread (reply count > 0), re-read the full thread.

**Source B: Threads from yesterday's transcripts that may have new replies.** Open yesterday's dated directory `slack/YESTERDAY-YYYY-MM-DD/` and read every per-channel file, the `_dms.md`, and the `_group-dms.md`. For every thread that was active (had replies), re-read it. This catches: overnight replies, the user's own replies to threads from yesterday, and continuing conversations that span days.

**Source C: Threads surfaced by Step 1.** Any message returned by Step 1 that shows "Thread: N replies" must be re-read, even if the parent message is from a previous day. Channel reads return messages in reverse chronological order — a thread from 3 days ago can appear in the channel read if it had recent activity.

**Source D: Replies to older threads, found by search (v4.0.0).** A reply posted today to a thread older than yesterday is on none of the lists above, and the channel read may not surface its parent. For each channel, search the window for thread replies, and search the window for the principal's own messages, as `from:<@principal_user_id>` with the member id the config declares and preflight prints, never `from:me`: on 2026-11-19 a connector's `from:me` returned another person's message as the principal's newest, since `me` is whatever account the connector searches as. Every thread parent a hit names joins the re-read list (lesson 2026-10-01: find threads by search).

```
slack_read_thread(channel_id, message_ts=PARENT_TS)
```

Rules:
- **Never use the `oldest` parameter on thread reads.** It causes missed replies. Read the full thread every time.
- Omit `latest` as well. Follow the thread to its last page using its conversation ID and parent timestamp. Compare **each reply's own timestamp** with the exact sweep window. Keep the older parent for context. Deduplicate replies by conversation ID and message timestamp, including replies already found by search. If a search hit is absent from the thread read or the last page is uncertain, report that conversation as incomplete and keep its watermark.
- **Compare the reply count and latest reply timestamp** against what's in the local transcript.
- **If new replies exist**, append them to the appropriate transcript file for today (channels, DMs, or group-DMs), even if the parent message is from a previous day.
- **If the user sent a message** in a thread, it does NOT appear as a new channel-level message. The only way to detect it is to re-read the thread. If this step is skipped, the action plan shows drafts as "unsent" when the user already sent them.

**Mechanical check:** Before reporting "no new messages" for any sync, verify that:
1. Every thread TS in today's transcripts was re-read and reply counts match.
2. Every active thread from yesterday's transcripts was re-read for new replies.
3. Every thread indicator from Step 1 channel reads was followed.
4. Every thread parent a Source D search hit named was re-read.

**Why Source B matters:** On 2026-03-31, the user replied to an engineer's thread from the previous night. The reply didn't appear as a channel-level message. Because the thread was from the previous day and not in today's transcript, the sync missed it entirely — the daily plan showed the draft as unsent when the user had already sent it.

### Step 3: Check DMs

For each 1:1 DM in the preflight's resolved-target list:

```
slack_read_channel(channel_id=RESOLVED_CONVERSATION_ID, oldest=WINDOW_OLDEST, limit=20, detail="detailed")
```

Use the resolved conversation ID from preflight, including conversations discovered in this sweep. Report unresolved DMs. An empty history can coexist with new replies to a week-old thread. Reconcile the discovery hits with the complete thread reads before reporting a quiet window.

### Step 3b: Check Group DMs

For each group DM in the preflight's resolved-target list:

```
slack_read_channel(channel_id=RESOLVED_GROUP_DM_ID, oldest=WINDOW_OLDEST, limit=20, detail="detailed")
```

Group DMs use channel IDs. Read the group conversations in preflight's refreshed list and follow their thread replies as in Step 2.

### Step 4: Save to local transcripts

**This step is not optional. Never skip it, even if "nothing changed."**

Write each message type to its own transcript file under the workspace directory:

- **Channels:** `{transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/<channel>.md` — channel messages and thread replies from Steps 1-2.
- **DMs:** `{transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/_dms.md` — 1:1 DM messages from Step 3.
- **Group DMs:** `{transcripts_repo}/{transcripts_path}/slack/YYYY-MM-DD/_group-dms.md` — group DM messages from Step 3b.

For each file:
- Record the sync time (e.g., `## Mid-day sync (~14:30 EDT)`).
- If the file doesn't exist, create it with the standard header and create directories as needed.
- If no messages of that type were found, skip that file (do not create empty files).
- **Record the read once it is saved (v3.8.0):** for each target whose window was read and whose messages (or confirmed absence) are now on disk, run `python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals/scripts/sync_watermark.py" advance --workspace <W> --surface slack --target <resolved id> --through <the window's latest>`. The watermark advances only after the write, so a read that failed to save cannot claim coverage — and the gate at the end of the sync (`sync_watermark.py status --workspace <W> --surface slack --since run --targets-from <declared.json>`, the declared set written by `preflight.py --json --out` this run and never a stored copy) lists exactly the targets this sync did not re-read. An incomplete or unknown target is not advanced.
- **In the rituals' concurrent-seats mode too (2026-11-18):** the advance records this run's own read and the gate checks it, with other seats live, as synthesis-daily-rituals' mid-day-and-modes.md says under its rule 4: the store is written under a lock and never backwards, so no live seat's state is changed.
- **The sync report names its denominator (v4.0.0):** how many declared targets preflight resolved, how many were read in full this run, and every target not read, incomplete or unknown, by name (lesson 2026-09-17: a coverage claim must name its denominator).

Meeting transcripts are NOT part of Slack sync — they are handled by the daily-rituals skill and placed in `{transcripts_repo}/{transcripts_path}/meetings/YYYY-MM-DD-<slug>.md`.

### Step 5: Update action plan

Discovery establishes coverage. A thank-you with no remaining request stays in the transcript as FYI. An unanswered request goes in the plan with its owner, source and any due date. Check any reported answer in another channel against the actual sent message and its substance before marking the request answered.

- **Mark sent messages as SENT** with timestamps. Cross-reference messages the user sent against draft messages in the action plan.
- **The user's own outbound is first-class sweep state (v3.8.0).** Every message the user sent that Steps 1-3b returned — in channels, threads, DMs, group DMs — is cross-referenced against every owed item, draft, and waiting-on entry, and each item it discharged is marked with the message time. A claim that something is unanswered or unsent must cite the read that established it, and that read must belong to this run: `status --since run` green for that target, or the claim is not made. Origin (2026-09-01): a question answered by the user at 09:27 was reported unanswered at 17:51, citing a 09:15 read.
- **Update waiting-on-others** table with any new information from thread replies.
- **Note new action items** or signals worth responding to in the "Things to Know" section.
- **Draft replies with grounding research.** When a Slack message requires a response (technical question, status request, bug report), research the answer in primary sources (source code, config files, PRs, deploy scripts, running systems) BEFORE drafting. Never draft a reply based solely on transcripts or conversation memory. The user's credibility depends on accuracy.
- **Use the mandatory draft format below** for every draft message. No exceptions.
- **Do NOT remove content** from the action plan — it is append-only (mark done, don't delete).
- **A sync never sends (v4.0.0).** No step calls a send, draft or schedule tool; a reply waits in the action plan for the user, or for the correspondence skill's approval path.

#### Draft Message Format (MANDATORY)

The canonical structural format for a draft block lives in [`templates/draft-block.md`](../templates/draft-block.md). Read it as the literal template; this section gives the protocol-level rules for when and how to apply it.

The shape (v3.3.0+) is two-tier:

1. **Glanceable summary** — brief H3 title (≤60 char target), compressed `**Send to:**` line, optional one-line framing context, the message body itself.
2. **Click-to-expand detail** — Grounding wrapped in `<details>/<summary>` so verification metadata is one click away rather than crowding the glance surface.

**Protocol rules** (full field-by-field detail in `templates/draft-block.md`):

- **H3 title** is a scannable label. ≤60 char target, ≤80 hard cap. Format: `Draft N: <action> <recipient/topic>`. NEVER include channel IDs, user IDs, thread timestamps, commit hashes, PR numbers, status markers, or compound clauses in the title.
- **Send to** uses `#channel · <thread or new>` shape. Compressed metadata strip, not a verbose paragraph. If thread reply, include author name + human-readable time + `(TS=...)` on the same line.
- **Optional context paragraph** — single plain paragraph between Send-to and the body, used only when helpful framing is needed. Skip if the body speaks for itself.
- **Message body** — fenced code block, ready to paste into Slack. If the body itself contains triple-backtick fences, use 4-backtick OUTER fence per CommonMark (per synthesis-console v0.8.5 structural-axis rule).
- **Grounding** — wrapped in `<details>/<summary>`. Bullets must include what was verified, where (file path / commit / GH Actions run / thread TS), and any staleness or unverified caveats.

**When marking drafts as SENT** — see [`templates/sent-marker.md`](../templates/sent-marker.md) for the canonical form. Summary: wrap the H3 title in `~~...~~`, and append a `**Sent:** <human-time> — by <Name> in <target> · (TS=...) <permalink>` paragraph between the body and the Grounding `<details>` block.

**Backward compat** — the cockpit's parser (synthesis-console v0.8.6+) and `thread_checker.py` accept both the v3.3.0 two-tier form AND legacy pre-v3.3.0 forms (inline Grounding, H3-jammed SENT, etc.). Existing daily-plan files don't need retroactive rewriting; new drafts and rewrites should use the v3.3.0 form.

**Cross-reference** — synthesis-console `docs/cockpit-design.md` "Drafts" section. The template files in this skill and the cockpit's parser are the producer-consumer contract; they must change together.

---

## Transcript Files and Permalinks

The per-channel, `_dms.md`, and `_group-dms.md` file shapes, the permalink construction rule and the `Send to:` line form are in [references/transcript-formats.md](transcript-formats.md). The rules that bind every write:

- **Always record the TS** for every significant message — embedded in a Slack permalink (`https://{slack_workspace_domain}/archives/{channel_id}/p{ts_no_dot}`) whose visible text is the human-readable time. When `slack_workspace_domain` is absent, warn once per session and fall back to the legacy `(TS: 1234567890.123456)` text; never invent a domain.
- **Note reply counts** so the next sync can detect new replies; **separate sync sessions** with a horizontal rule and a timestamped `## … sync (~HH:MM TZ)` header; **each file is scoped to its subject** — mid-day syncs append to the same file and never fan out to new ones.

## When This Skill Runs

This skill is invoked:
- **By the user** typing `/synthesis-slack-sync` or "sync from Slack" or similar
- **By `synthesis-daily-rituals`** during Day-Start (Step 3: Sync), Mid-Day Sync, and Day-End (Step 1: Transcript Sync)
- **Before drafting any Slack reply** — the daily-rituals skill requires re-reading the actual thread before drafting, to avoid stale-information replies
