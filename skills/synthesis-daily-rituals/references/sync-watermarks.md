# Sync watermarks — contract and rationale

Read when opening, gating or closing any sync. `scripts/sync_watermark.py` keeps, per workspace, the last MOMENT each sync
surface — and each declared read target within a surface — was actually
written to the local mirror. Every sync computes its window from that
record, and a run proves its own coverage before the ritual proceeds.

Contents: Why a moment and not a day · The verbs · Store · Where the ritual calls it · Google
Chat targets.

## Why a moment and not a day (v2.30.0, 2026-09-01)

v2.27.0 introduced per-surface watermarks so a skipped run's hole would be
revisited automatically. They were day-granular, and a day cannot see the
hours. On one day-start a Slack surface was written at 09:15 and counted as
current for the rest of the day; the mid-day passes re-read only the targets
the morning had skipped, on the assumption that a DM read once was still
current; and at 17:51 the agent told the principal a question was still
unanswered, citing the 09:15 read, when the answer had gone out at 09:27.
Four defects were filed from that day and one mechanism closes them:

1. **Day-granular watermarks** → watermarks are ISO-8601 timestamps with
   offset, and `status` judges freshness against an explicit bound.
2. **Mid-day passes not re-reading what the morning read** → a surface
   carries one watermark per declared read target, and `status --since run`
   lists every target this run did not re-read.
3. **The principal's own outbound unmonitored** → the sweep's contract
   (synthesis-slack-sync Step 5) treats the user's own messages as first-class
   sweep state, and an "unanswered" or "unsent" claim must rest on a read
   inside the current run — which the same gate proves.
4. **Window parameters unverified** → `window` computes the epoch `oldest`
   a read call takes and prints it beside human-readable bounds. A first pass
   that morning had used an `oldest` of 07:50 *today* and reported five
   channels empty that were not. A window parameter is a claim about time,
   and it is computed, not typed.

## The verbs

```bash
python3 -s <rituals>/scripts/sync_watermark.py begin   --workspace <W> --label day-start
python3 -s <rituals>/scripts/sync_watermark.py window  --workspace <W> --surface slack --target <resolved id>
python3 -s <rituals>/scripts/sync_watermark.py advance --workspace <W> --surface slack --target <resolved id> --through <latest>
python3 -s <rituals>/scripts/sync_watermark.py defer   --workspace <W> --surface slack --target <resolved id> --reason "<why>"
python3 -s <rituals>/scripts/sync_watermark.py status  --workspace <W> --surface <s> ... --targets-from <declared.json> --since run
```

`<rituals>` is the runtime's copy of this skill, `$HOME/.synthesis/v5/current/skills/synthesis-daily-rituals`. What each prints: `begin` prints `run started <moment>`;
`window` prints `<surface>: <from> → <to> (<span>)` and `oldest=<epoch> latest=<epoch>`;
`advance` and `defer` print JSON (`advance` exits 2 when a watermark refused to move backwards);
`status` prints one row per surface and per stale target and exits 1 while anything blocks,
2 on a usage error such as an empty declared set or an empty `--workspace`.

- **`begin`** stamps the run. Everything the run must re-read is judged
  against this moment. **`begin --cutoff <YYYY-MM-DD | moment>`** makes it a run for a logical day
  that is over, as a close written the next morning is (2026-11-24): a day means its last second,
  with that day's own offset on this Mac's clock, and a cutoff that has not come is refused. Every
  `window` of the run then ends at the cutoff (`to` and `latest` are the cutoff; a target already
  read past it says nothing of that day is left and what to record), and `status --since run` asks
  of each target a read through the cutoff recorded in this run: its last advance, or, where the
  store was already past the cutoff, this run's read through it, which `advance` keeps as the slot's
  `read_at` without moving the watermark back (`received`, exit 0). A run begun without a cutoff is
  judged exactly as before.
- **`window`** prints `<surface>: <from> → <to> (<span>)` and
  `oldest=<epoch> latest=<epoch>`. The `oldest` is what the read call takes;
  copy it, never derive it. With `--target`, the window follows that target's
  own watermark. On the first read of a mailbox, a Slack conversation, a Google
  Chat space, a LinkedIn or Messenger inbox, or a local messaging app, read back
  to the workspace's backfill bound. Other targets with
  no saved read can use the surface watermark, which the output identifies. A bootstrap
  window (nothing written yet) says to read to the workspace's backfill bound
  and to state that bound.
- **`advance`** records a successful write and moves only forward, never into
  the future. `--through` is the read's `latest` — an ISO timestamp, Unix
  epoch seconds as `window` prints them (`latest=1789397434`) or as Slack's
  `ts` carries them (`1789397434.123456`; the fraction is dropped, never
  rounded up), `now`, or a bare `YYYY-MM-DD`, which means complete through
  the **END of that day** and is therefore refused for today until the day is
  over: a mid-day run records the moment it read, not the date. Whatever the
  input form, the store holds ISO-8601 to the second with a UTC offset, so
  `window`'s printed `latest=` is `advance`'s input. With `--target` (repeatable)
  each target's own watermark advances; without it the surface's does — and
  once a surface carries per-target entries, a surface-level advance is
  refused unless `--surface-level` asserts whole-surface coverage
  explicitly (2026-09-01: a wholesale advance on the Chat surface recorded
  coverage no per-space read backed). A target is one id: `window`, `advance`,
  `defer` and `status` refuse one with whitespace or a comma, exit 2, before
  anything is written; pass `--target` once per id (2026-10-21: six channel
  ids joined by spaces were stored as one target, with exit 0).
- **`defer`** records a gap that genuinely cannot close this run, with a
  reason, for one day. A stale deferral is re-surfaced as blocking.
- **`status`** takes the declared set — every surface with `--surface`, every
  read target with `--target surface:id` or `--targets-from` (a JSON object
  `{"slack": ["C…", "D…"]}` or a list of `"surface:id"`) — and one freshness
  bound: `--since run`, `--since <timestamp>`, or `--max-age <duration>`.
  It exits non-zero while any declared surface or target is missing or older
  than the bound and not deferred, and names the keys. The store only knows
  what has been written, so a status without the declared set is refused.

A read made through the harness's own connectors (Slack, Gmail, Drive, Chat tools the session
already has) advances like any other once its result is saved. No extra API token or receipt
is required: on 2026-10-01 a gate that demanded acquisition receipts from direct API readers
stopped every connector-based bookmark from advancing while the syncs themselves ran in full,
and the fix on offer was handing over new read tokens.

## Store

`<synthesis home>/sync-watermarks/<workspace>.json` (the synthesis home is `~/.synthesis/v5`
unless `SYNTHESIS_HOME` says otherwise). Every write (`begin`, `advance`, `defer`) reads the store,
changes it and writes it back under a lock, so workers advancing different surfaces at the same
time cannot write over each other (2026-11-11: two workers each rewrote the file from their own
reading, and 27 of 632 advances vanished though each had printed `moved: true`). Schema 2:

```json
{
  "schema": 2,
  "run": {"started_at": "2026-09-01T11:39:02-04:00", "label": "mid-day"},
  "surfaces": {
    "slack": {
      "through": "2026-09-01T09:15:00-04:00",
      "updated_at": "2026-09-01T09:15:40-04:00",
      "targets": {"C0123": {"through": "2026-09-01T11:45:12-04:00", "updated_at": "…"}}
    }
  },
  "deferrals": {"slack:D0456": {"reason": "member left", "deferred_at": "…"}}
}
```

A run begun with `--cutoff` carries `"cutoff"` beside `started_at`, and a slot that a close read
through its cutoff, behind a store already past it, carries `"read_at"`, the moment of that read.

An empty `--workspace` (an unset variable) is refused: every workspace's reads in one shared
store is the single-slot shape again. Stores written before v5 sit at
`~/.synthesis/sync-watermarks/`; the cutover copies them across.

## Where the ritual calls it

- Day-Start Step 3b and Day-End Step 1 open with `begin`, take every read
  window from `window`, record every saved read with `advance`, and close
  with `status … --since run`.
- The Mid-Day Sync Protocol does the same on every sync request: every
  declared target is re-read every sync. "Already read today" is a statement
  about the past, not about now.
- `synthesis-slack-sync` takes `oldest` from `window` and records each saved
  read with `advance`; it cross-references the user's own outbound against
  owed items and forbids "unanswered" on a read older than the run.
- `scripts/mailboxes.py report` judges each due mailbox from the same store:
  advanced this run, deferred with a reason, or BLIND.
- `scripts/linkedin_messages.py` reads LinkedIn's conversation list, whose
  `linkedin` watermark (one target per inbox) moves only with that reader's
  coverage: a list that loads as it scrolls is read only as far back as it was
  scrolled, the same rule as a local message store
  ([linkedin-messages.md](linkedin-messages.md)).
- `scripts/messenger_messages.py` reads Messenger's chat list the same way: its
  `messenger` watermark (one target per inbox: `chats`, `requests`, `archived`)
  moves only with that reader's coverage, and the coverage dates each row the
  latest its age allows ([messenger-messages.md](messenger-messages.md)). Each list reader's coverage names its inbox, so
  `advance` takes it for that inbox's target alone, never another inbox's or
  the surface's, and `plan` counts an inbox read only through its own
  watermark. A read with no `--since` carries no `through`.

## Google Chat targets

Google Chat has no config that names every conversation, and its space
enumeration (as the tooling returns it) is preformatted text that ignores its
own type filter, pages at 100 with no cursor, orders undocumented, and shows
every DM as "Unnamed Space". So the declared set for `--targets-from` has two
parts, derived every run by `scripts/gchat_preflight.py`:

1. **The config core** — explicit, labeled space ids in `.agents/gchat-sync.yaml`:

   ```yaml
   targets:
     - space: spaces/AAAAdm000001      # the id a message-read call accepts
       label: Jane Doe (DM)            # assigned by the workspace; "Unnamed Space" cannot be audited
       type: DIRECT_MESSAGE            # DIRECT_MESSAGE | GROUP_CHAT | SPACE
   ```

   A `users/<id>` is a person, never a read target; an entry without a
   `spaces/<id>` is reported unresolved.
2. **The saved enumeration** — the text the space-list call returned this
   run (`--spaces <file>`), parsed line by line, filtered client-side by the
   config's `scope`, and marked BOUNDED when the header count exceeds the
   records parsed or the page cap was hit. A bounded set is partial
   coverage: the report names the bound, the surface is deferred with that
   bound as the reason, and nothing advances past it.

Each target is then read with `window --surface gchat --target <space id>`
and recorded with `advance --surface gchat --target <space id>`; the gate
runs `status --surface gchat --targets-from <declared.json> --since run`.
Per-target coverage costs one read per space, so the config core is the
scope that is always swept and the enumeration is the bounded remainder;
the gate names the scope rather than claiming completeness.
