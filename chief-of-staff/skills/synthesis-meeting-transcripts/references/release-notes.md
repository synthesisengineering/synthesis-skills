# Release notes for 1.13.1, 1.13.0, 1.12.0, 1.11.0, 1.10.0, 1.9.0, 1.8.2, 1.8.1, 1.8.0, 1.7.0, 1.6.0, 1.5.0, 1.4.0, 1.3.0, 1.2.1, 1.2.0, 1.1.1, 1.1.0, 1.0.1, 1.0.0, 0.14.0, 0.13.0, and v0.2.0 to v0.5.3

The earlier release notes and rationale are retained in [earlier-version-history.md](earlier-version-history.md). Unknown authentication, tab enumeration, or archive coverage is a visible gap, never a no-source attestation.

The notes for 1.0.0 and later, newest first, then the release notes that opened the 0.14.0 SKILL.md, in their original order, the v0.5.0 and v0.4.0 notes among them; the rules those two set, as they stand now, are in [transcript-primary-and-commit-gate.md](transcript-primary-and-commit-gate.md). v0.6.0 to v0.11.0 are in [earlier-version-history.md](earlier-version-history.md).

Contents:
- 1.13.1 — a commit whose hook runs the check of filing records asks for no code
- 1.13.0 — read a mark where the recording changes, times to the millisecond, and a split one export holds whole
- 1.12.0 — check the joins between recordings, and list where two accounts differ
- 1.11.0 — read a reviewed document, and tell a changed image address from changed words
- 1.10.0 — compare recordings by speaker, time and words
- 1.9.0 — verify older recordings split across named sections
- 1.8.2 — locate overlapping recordings and gaps in a saved conversation
- 1.8.1 — check the saved conversation before the appendix
- 1.8.0 — check a meeting against all its recordings together
- 1.7.0 — verify earlier meeting files in place
- 1.6.0 — check every source line at the first filing
- 1.5.0 — verify the complete filing on a repeat import
- 1.4.0: the connector's autostart runs the runtime's sealed copy
- 1.3.0: the rewrite to the D8 standard; rule 9 covers the scanner's output only
- 1.2.1: every script runs from the runtime's copy
- 1.2.0: the mail connector reads the outbox, and runs one release
- 1.1.1: the second image host
- 1.1.0: the window never suggests passing a meeting still under way
- 1.0.1: saved meetings found by their blockquote source line
- 1.0.0: the v5 script verdicts
- 0.14.0 and 0.13.0
- v0.5.3: a clean audit no longer looks like a broken one
- v0.5.2: inferred-speaker annotation format and version-stamped output
- v0.5.0: fail-closed enforcement, the transcripts repository's commit gate
- v0.5.1: Plaud spaced timestamp ranges
- v0.4.0: transcript-primary sourcing, summaries never trusted for attribution
- v0.3.0: mandatory verification and the do-not-extract-from-email rule
- v0.2.0: workspace-rooted paths

## 1.13.1 — a commit whose hook runs the check of filing records asks for no code

The hook that [the commit gate](transcript-primary-and-commit-gate.md) has a repository run names the installed release, and
synthesis's guard held every commit there until the principal typed a code. From synthesis 5.79.0 the guard reads the hook's own
lines. The page says when a commit still waits. The scripts themselves are unchanged.

## 1.13.0 — read a mark where the recording changes, times to the millisecond, and a split one export holds whole

Four kinds of filing that a review of real meetings found faithful were refused, each for a form the check could
not read. The rules are in [what a reviewer may set aside](protocol-steps.md#when-recordings-overlap).

- A saved line that carries the rest of a turn from a second recording can open with a mark where the recording
  changes, such as `[switch to the recorder]`. The joint check read the mark as words of the turn and refused the
  line. It now reads the words beside the mark: one mark, at the cut, that is no turn and gives no time, on a line
  no other export holds. A word missing, changed or repeated beside it still fails. `switch_marks` counts these
  lines, and the remainder says that what a mark says is the reviewer's to read.
- A recorder that times each turn to the millisecond, as in `00:05:00.250 - 00:05:15.730`, could not be read: its
  time lines, its stamped turns and a comparison cell that quotes it all failed. Such times are now times, and
  they compare as written. A saved turn that gives the start of a range alone still fails, now with that reason,
  because it drops the recorder's end time.
- The named fetch checks a Google document alone, and it refused every `split_turns` pair. It now accepts one
  where the saved lines listed hold every word of the document's turn and its time, as when another recording completes a turn
  the document stops inside. A turn whose other words stand on another export's line still needs the joint check.
- A table that pairs the exports' times, row by row, with a note beside each pair, was refused as context: a row
  had to quote an export's words. A row with no quotation now passes when each cell that holds a time alone gives
  a time of an export, digit for digit, and two of those cells give times of different exports. A time beside a
  note alone still fails. So does a row with a turn of a speaker in the filing, or with words after a time that
  no export holds. Whether two paired times are one moment is the reviewer's to say, and the remainder says so.

Both checks now also hold each export's lines to its own order. A turn held in part could stand anywhere in the
file, with every word present, and pass; it now fails, naming the two source lines and where they stand.

Each form has a test in the shape the review reported: a bracketed ellipsis that ends the beginning of a turn,
where the next recording hears the first two words after the cut differently; a recorder's ranges in brackets, with
an en dash, on lines of their own; and a document's last turn, with no time of its own, that a recorder completes
by one word.

**At commit time.** A short meeting that is whole, with fewer than five time markers, had no true route
through the transcripts commit gate, since the no-source marker would be false. A repository whose own hook allows
only known folders under `transcripts/` also refused the `source-filings` folder. The gate now passes such a file when
`fetch-meeting.py --covers` finds, in the git index, a valid filing record that lists the file's staged bytes. When
the script is absent or fails, the file stays blocked. A second snippet runs `--staged-filings` in the same hook. It
refuses any other file staged in a `source-filings` folder, the importer's lock and temporary files among them. It also
refuses a record whose name is not the digest of its account and source, whose coverage is not `full-v1`, or whose
meeting files are not in the index with the bytes it lists and its document named in their headers. Both modes read
the index alone, as the commit sees it, write nothing and load no config. The gate itself now reads each file as
staged, not as the working tree holds it, and checks copied and renamed files too. A hook that ends with the gate no
longer fails a commit the gate passes. The rules are in
[the commit gate](transcript-primary-and-commit-gate.md#the-commit-gate).

## 1.12.0 — check the joins between recordings, and list where two accounts differ

A hand comparison of filings with their exports showed two faults. The joint check held a filing open
over a line it could not read, and it passed a join it should have stopped. Four kinds of line now pass on
a reviewer's entry: [what a reviewer may set aside](protocol-steps.md#when-recordings-overlap) gives each
one's rule.

- A provider's title that contains a colon read as a turn. It is listed under `source_context` when it
  stands above the export's speech, no other line of the export has its label, and no one speaks under
  that label in the filing.
- A turn that a recording starts or stops inside could not be placed. `split_turns` pairs the source line
  with the saved line that holds part of it. The part is the beginning or the end of the turn, word for
  word, and the rest must be the file's next words on that side. One saved line may hold a turn that one
  export begins and another ends, where the two share at least three words.
- A line that starts with a time and introduces a source was refused as context. It passes under a
  provider's label such as `Source`, or with a link. A time alone, a time with other words and a timed
  turn are still speech.
- A row of a table that compares the exports was refused as saved context. It passes when each cell that
  starts with a time, or is a speaker's turn, quotes an export word for word.

A second account was checked for shared wording in stretches of 40 words and for nothing else. A turn that
only one recording held could be listed as a second account at a join and pass. The check now reads each
join. Next to the lines the file carries from an export, that export's second account must go on with the
words the file holds there. More than two words that the export holds first fail, and the result names the
source line and the saved line. At a cut inside a turn, one missing word fails, and so do words written on
both sides of the cut.

The check also lists what it left unseen. `second_account_differences` counts each place where a second
account and the file say something else: a name, one changed word, a short turn that only one recording
holds. `second_account_speakers` lists each turn whose words the file gives to another speaker, and
`second_account_labels_not_in_the_file` each name the file does not have. None of them fails the check.
`--propose` lists the same places under `review`, with the carried lines that differ, by line number. With
`--readings` it prints both readings of each place and the two lines either side. Those are the meeting's
own words, so that output stays on the machine.

Three limits remain. Times in a second account are not compared. A numbered speaker in a second account is
compared only once a reviewer has named it. A join is read where the file's lines adjoin: where a file
places one recording's passages apart, only the stretch check covers them.

## 1.11.0 — read a reviewed document, and tell a changed image address from changed words

The named fetch found a meeting's document by name and modified date and took every match for a document.
A Drive shortcut with the meeting's name stopped it as two documents, and a document modified on a later
day was not found. The fetch now reads each row's type. A shortcut is set aside and counted, and the fetch
reads the document when exactly one matches. No document, more than one, or a search with more results
than one page stays open. `--document-id <ID>` reads a reviewed document with no search, after checking it
against the saved meeting: [Step 2](protocol-steps.md#step-2-find-the-gemini-meeting-doc) gives the rule.

Google signs a new address for the same image from time to time, and the digest in a snapshot line covers
those addresses. A saved meeting could fail its source check with its notes and its speech unchanged. The
fetch now reports a changed image address under `image_links` and the window under `image_links_changed`.
The saved copy stays as it is, the meeting counts as saved and a filing stays filed. Changed notes or
changed speech keep a filing open, as before. A header that carries an earlier read's stamp passes its
first check only when the saved files hold the document's notes word for word apart from those addresses.
No image is fetched or compared. A filing record written by an earlier release is renewed with
`--replace-filing` to gain the digest that sets addresses aside:
[when recordings overlap](protocol-steps.md#when-recordings-overlap) gives the rule.

## 1.10.0 — compare recordings by speaker, time and words

The joint check asked for every line of every export in the saved file, letter for letter. Real filings
could not meet that: a transcript writes `**Name: **words` where the saved copy writes `**Name:** words`,
a provider adds a title and a closing line, and a second recorder hears the same speech in other words.
The check now compares the speaker label, the time and the words of each line and sets formatting marks
aside. A manifest row can record four things a reviewer checked, by line number:
[what a reviewer may set aside](protocol-steps.md#when-recordings-overlap) gives each one's rule.

- `source_context`: a provider's title, date and closing lines, 8 lines an export at most.
- `second_account`: a second recording of speech the file already carries. Each stretch of 40 words must
  share at least 30 percent of its runs of three words with lines the other exports carry. Lines that do
  not are carried into the file, and so is an account of fewer than 40 words. No field waives them. The
  numbers come from counts on real filings: two recordings of one meeting shared half or more of those runs
  in 99 of 100 stretches, and transcripts of different meetings 31 percent or less. The measure finds a
  passage of about 30 words that only the second recording holds. A shorter one can pass, and the result
  says so under `unverified_remainder`.
- `speaker_names`: the reviewed names of a numbered speaker. A name the recorder gave cannot change.
- `saved_context`: the filer's own lines inside the saved conversation.

A turn's time on the line above it may sit on the saved turn. An export with no speech takes an empty
`source_ranges` beside `source_context`. A failed check names the line numbers and the part that differs.
The result counts every saved line and every source line under `accounting`.

`--propose` drafts the rows and counts what it could not place. It verifies nothing.

The named fetch has `--check-filing`, which runs a registration's checks and writes nothing. It accepts
reviewed sections for the Google document's own lines, bound to its source snapshot, and keeps them in the
filing record. A failed registration lists `file_reasons`. A record with reviewed fields needs 1.10.0 or
later to read it: an earlier release reports it as unverified.

## 1.9.0 — verify older recordings split across named sections

When an older filing has separate headings for the opening and the rest of a meeting, review all recordings together. List every level-two speech heading in order in `primary_sections` on each manifest row. Supply the exact saved file digest, the export’s `source_sha256` and `source_ranges` counting nonblank lines across the complete conversation. Use `--also-source` for each additional export.

If the file opens with recording context, include `introduction_sha256` over the original bytes before the first speech heading, including line endings. Check those bytes against the reviewed record. The verifier rejects a hidden turn or an unlisted heading. It still requires the wording in the filed conversation to match the exports. Keep every source if you see a discrepancy.

## 1.8.2 — locate overlapping recordings and gaps in a saved conversation

The joint check can place a whole export that appears exactly once inside a longer saved
conversation. The check identifies the source numbers that need review and the first ten
unverified stretches of saved lines. Repeated passages still need explicit line numbers.

## 1.8.1 — check the saved conversation before the appendix

An appendix can quote a complete export while the saved conversation is missing a turn.
The comparison now stops before appendices and recorder or source notes. It recognizes
older top-level transcript headings, the original returned transcript and the conversation
from Google Meet. A normal export can still put tool notes before the verbatim section.
The joint check includes the words in a Plaud opening and continuation in saved line order.
Unmatched speakers, times and words require review against the original recordings.

## 1.8.0 — check a meeting against all its recordings together

Two recordings can share an exchange. Saving the exchange once is enough. A duplicated turn at
the join can pass separate checks of both exports. The [joint check](protocol-steps.md#when-recordings-overlap)
reports any saved speech that the reviewed passages leave unexplained. Each meeting counts once,
even when several exports name it. The reviewer still establishes who spoke and where each meeting ends.

The daily sweep checks current Google documents against their reviewed filings and ordinary
exports. A changed sentence under the same document ID reopens the item. A header alone points
to an earlier filing for review. An unchanged export keeps its original fetch date on repeat reads.

## 1.7.0 — verify earlier meeting files in place

An intact short conversation can fall below the structural thresholds. Compare it against the archived
transcript before attempting a repair. The verifier recognizes more transcript and notes headings.
For [an earlier filing](protocol-steps.md#when-recordings-overlap), the reviewed receipt can carry
the source snapshot without changing the saved meeting.

## 1.6.0 — check every source line at the first filing

A reviewed list of files can omit a short conversation or repeat a longer one. A named fetch now verifies every line of the selected transcript before registering the set. A changed word fails even in a long conversation. [Source ranges](protocol-steps.md#when-recordings-overlap) identify each provider's contribution. Review older registrations against the archived originals before renewing them.

## 1.5.0 — verify the complete filing on a repeat import

When a Google document contains more than one meeting, the named fetch records the reviewed files and their digests. On a repeat import it reports which file changed or which meeting is missing. A short conversation can pass when its timestamped speaker lines match the primary transcript. The [filing procedure](protocol-steps.md) explains how to register a filing and review a change.

## 1.4.0 — the connector's autostart runs the runtime's sealed copy

launchd ran, with full access, the `start.sh` of whichever copy `install-autostart.sh` was run from, and run from a
checkout under `~/workspaces` that is a file every sandboxed shell may write (the guard's sandbox pilot, 2026-12-01).
The unit now names the runtime's own copy, through `current`, whenever it is installed; with none, the installer asks
the guard's own seal read whether the copy it was run from is writable, refuses one that is or cannot be judged,
writes no compiled file while judging, and names both ways out. `doctor.sh` fails a unit that runs another copy, a
release's own folder included, and with no runtime copy fails a unit on a writable copy and says unknown where that
cannot be judged. The control-character checks, the plist parse and what the unit carries are unchanged. A launch
agent installed earlier keeps its copy until it is reinstalled from the runtime. The fetch and verify scripts are
unchanged but for their version.

## 1.3.0 — the rewrite to the D8 standard; rule 9 covers the scanner's output only

The skill's instruction text is rewritten to the repository's rewrite standard (`docs/skill-writing.md`), every
rule kept: the coverage map places each one, and preserved.md holds the 1.2.1 text word for word. With the skill
loaded, a model asked the user to confirm a commitment it had read straight from transcript lines the user pasted,
which it did not do without the skill: binding rule 9's "a scanned commitment" meant the scanner's output but read
as any commitment. Rule 9 now names the commitment scanner and covers its output only, rule 8 says to attribute
directly when a transcript line names the actor, and Steps 4.6 and 4.7 say the same. The binding rules keep their
numbers and say what each governs, and a line above them says they hold against a contrary request. Step 0 moves to
`references/declared-window-sweep.md`, its steps in the order they run, and SKILL.md routes each kind of request to
its procedure. The evidence reference states its rules in the present tense, and the v0.4.0 and v0.5.0 notes are
back in this file. The scripts are unchanged but for their version.

## 1.2.1 — every script runs from the runtime's copy

The synthesis runtime now carries this skill's scripts, its server kit included, and the guard trusts only the copy
inside the runtime: a copy in a harness's plugin cache waits for the principal's code when its text names a
protected folder, as the fetcher's does. The skill's commands name `$HOME/.synthesis/v5/current/skills/` paths, and
the server kit's messages name the folder it runs from. A launchd or systemd unit installed from another folder is
reported by the runtime's `doctor.sh`; running the runtime's `install-autostart.sh` once points it at the runtime's
stable path, which plugin upgrades no longer move. The fetch and verify scripts are unchanged but for their version
and their usage lines.

## 1.2.0 — the mail connector reads the outbox, and runs one release

A mail send with a file attached was approved and then refused by the connector, which reads a local file only
from its own attachment folder and the folders it was started with (2026-11-12). The optional connector's
`start.sh` now makes the synthesis outbox and adds it to `ALLOWED_FILE_DIRS`, and runs one release of the server,
`workspace-mcp@2.1.0`, the one whose rules for a local file the send guard copies (`WORKSPACE_MCP_VERSION` names
another). `install-autostart.sh` carries `SYNTHESIS_HOME` into the unit when it is set, escapes every value it
writes for a plist or a systemd unit, refuses by name before writing either a value that holds a control
character (neither can carry one as it is), and quotes a start path systemd would misread. `doctor.sh` reports the
outbox the unit gives the server and reads a quoted start path back. The fetch and verify scripts are unchanged
but for their version.

## 1.1.1 — the second image host

Gemini meeting notes also link screenshots on `docs.google.com/docs-images-rt/…?key=…`, with the same kind of
access key. Redaction, the audit and the commit check knew only `googleusercontent.com`, so 14 live keys were
committed in five records before a day-end sweep found them (2026-10-20). All three now cover both hosts, and
a hand redaction written `key=[REDACTED]` counts as redacted.

## 1.1.0 — the window never suggests passing a meeting still under way

`fetch-meeting.py --window` suggested the end of the day as the new watermark even while meetings were in
progress, which would have skipped their transcripts (reported 2026-10-08). The suggestion is now the earliest
of the window's end (UTC, as Drive reads it), two hours before the run, and one second before each unsaved
doc was created, always with an explicit offset; `advance_reason` says which. Each run names the patterns it
searched, and lists Gemini notes docs no declared pattern found under `undeclared`. A next-page token or an
incomplete-search warning bounds a listing like a full page. The pre-0.2.0 config hint is gone: a config
missing `transcripts_repo` is refused with the missing keys.

Docs screenshots exported to markdown link `googleusercontent.com` with an access key that opens the image to
anyone holding the URL (94 had reached saved transcripts by 2026-10-13). `fetch-meeting.py` now redacts each
key to `REDACTED` when it saves, and `verify_transcripts.py` fails a file that still carries one, naming it,
with `keyed_image_files` in its JSON. A transcript saved by hand is redacted with
`verify_transcripts.redact_image_keys`.

## 1.0.1 — saved meetings found by their blockquote source line

- `fetch-meeting.py --window` also counts a meeting as saved when its file names the doc on a
  `> Source:` line in backticks (``> Source: Gemini doc `<id>` ``), so it no longer reports those as
  unsaved or holds the meetings watermark back.
- `verify_transcripts.py` no longer points at `transcript_primary.py`, which 1.0.0 removed; it names
  the attribution reading rule in `protocol-steps.md` Step 4.6.

## 1.0.0 — the v5 script verdicts

Version 1.0.0 (2026-10-05, milestone M3) applies the v5 code evaluation. The
acquisition machinery of 0.12.0 to 0.14.0 is gone: the Google REST and
workspace-mcp custody adapters, recorder readiness receipts, the source-inventory
seam and the attribution receipt (`transcript_primary.py`). Its rules stay as
protocol text: unknown coverage is a gap, an error is not absence, the transcript
is chosen by tab ID, the watermark never passes an unsaved doc, and attribution
comes from the verbatim transcript. `fetch-meeting.py` is standard-library Python
again, with tab selection folded in and a `--window` listing of saved and unsaved
docs; `mcp_client.py` is a small standard-library client. `verify_transcripts.py`
and `extract_commitments.py` are unchanged in what they detect. The launchd label
is generic (`com.synthesis.workspace-mcp`). The skill and its scripts carry 1.0.0
together.

## 0.14.0 and 0.13.0

Version 0.14.0 adds account-bound workspace MCP observations and transcript
selection by title bound to tab ID. Its rendered Drive inventory omits the
provider completeness flag, so it cannot authorize interval completion or
watermark advancement. Use an explicitly configured structured reader for that
operation; credentials and adapters are never selected automatically.

Version 0.13.0 connects declared Google or MCP acquisition to exact transcript
files, source-bound verification and the existing watermark owner. Google Docs
tabs retain native identities; MCP dispatch requires successful matching protocol
and tools-capability negotiation. Unsupported source identity remains incomplete.

## v0.5.3 — A clean audit no longer looks like a broken one

v0.5.3 (2026-08-11) fixes a reporting defect in `verify_transcripts.py`. It is not a
detector change — no file's status moves — but it changes what an operator concludes
from a run, which is the same thing in practice.

`--only-incomplete` filtered the results list **before** the summary counters were
computed, so every counter described the filtered listing rather than the corpus. On a
clean corpus the script printed:

```
Total: 0 files — 0 incomplete, 0 skipped, 0 no-source-transcript.
```

That is a clean bill of health rendered byte-identical to *"the path was wrong / no `.md`
files were found."* Observed on 2026-08-11 against a 282-file corpus that was actually
0-incomplete, 2 skipped, 19 no-source-transcript; the only way to tell the two apart was
to read the source. `--json` carried the same defect through `total_files`.

This matters because **the daily ritual invokes the script with `--only-incomplete`**, so
the success path was the one that looked broken. That is how a fail-closed control gets
routed around — the same erosion the v0.5.1 false-positive fix existed to prevent,
arriving from the opposite direction. A control has two ways to lose an operator's trust:
crying wolf, and being unable to say "all clear" out loud.

**The fix:** counters and the file total always describe the audited corpus; the filter
narrows only which rows are listed. A run with filtering active now says so:

```
Total: 282 files — 0 incomplete, 2 skipped, 19 no-source-transcript. (listing filtered to incomplete only)
```

An empty listing prints `(none — no audited file matches the active listing filter)`
rather than a bare table. In `--json`, `total_files` stays the corpus count, and new
`listed_count` and `only_incomplete` keys describe the listing, so machine consumers see
the same split. Exit codes are unchanged (`0` clean, `1` incomplete found, `2` bad path).
`test_verify_transcripts.py` gains end-to-end coverage that runs the CLI against a
synthetic clean corpus and fails if the summary ever reports `Total: 0 files` again —
and CI now runs that test file, which it previously did not.

## v0.5.2 — Inferred-speaker annotation format + version-stamped output

v0.5.2 (2026-08-06) fixes two issues found while individually re-verifying 26 files that a
STALE plugin-cache copy (v4.9.0, predating v0.5.0 entirely) had flagged INCOMPLETE — the
live corpus was actually at 0 incomplete under the correctly-installed v4.14.1, but nothing
in the tool's own output could tell a reader which version had produced a given result.

1. **Detector fix: inferred-speaker parenthetical annotations.** When Plaud diarizes only by
   number, our agents annotate the inferred real name inline before the colon —
   `**[10:10] Jordan Lee (Plaud Speaker 4, mapped):**` or
   `**[09:10-09:42] Speaker 6 (Sam Rivera):**`. v0.5.1's speaker regex required the colon
   immediately after the name, so every annotated line silently failed to count. Confirmed
   against a production corpus: dozens of undercounted lines in each of several affected files.
   Every affected file still passed only because it had enough unannotated lines to clear the
   threshold regardless — a file with a different mix of annotated-vs-bare lines would have
   been a genuine false positive. The fix accepts an optional `(...)` annotation, but ONLY on
   the timestamp-led branch of the regex — never on the bare no-timestamp branch, where it
   would start matching ordinary markdown field headers (`**Attendees (Invited):**`, `**Decision
   (Gemini "Aligned"):**`) that appear in genuinely summary-only files. Verified against a
   263-file production corpus: zero status changes, only speaker-count increases on the files
   that actually contained the pattern.
2. **Version-stamped output.** The script previously had no way to tell a reader which version
   produced a given run — the failure mode that caused this incident. Every run now prints its
   `SCRIPT_VERSION` (must match this file's frontmatter `version`) in both the human-readable
   banner and the `--json` output, plus a standalone `--version` flag. If the printed version
   doesn't match what you expect, the copy being run is not the one you think it is — check
   `installed_plugins.json` for the actually-active plugin path rather than a remembered or
   hardcoded version-numbered directory.

## v0.5.0 — Fail-closed enforcement: a summary cannot be committed in place of a transcript

v0.5.0 (2026-07-31) closes the gap between the rule and its enforcement. v0.2.0–v0.4.0 stated the rule (the verbatim transcript is the only primary source) and added a post-save verifier — yet the failure kept recurring: an agent fetches the transcript, saves only the summary, and sometimes writes "full transcript omitted for brevity" or relabels a paraphrase as "verbatim" while doing it. Prose plus an advisory verifier is not enough. The fix is a **fail-closed commit gate** — the same pattern as credential and message guards: a mechanical check at the commit boundary an agent physically cannot skip.

**1. Install the completeness gate in the transcripts-repo pre-commit hook.** Any file added or modified under `transcripts/meetings/*.md` must contain a real verbatim transcript OR carry the explicit no-source marker; otherwise the commit is blocked. Drop this into the repo's `.githooks/pre-commit` (or the pre-commit chained by your hook engine):

```bash
# Meeting-transcript completeness gate — a summary cannot be committed in place of a transcript.
viol=0
while IFS= read -r f; do
  case "$f" in
    transcripts/meetings/gdoc-*|transcripts/meetings/email-*|transcripts/meetings/_*) ;;  # not meetings
    transcripts/meetings/*.md)
      [ -f "$f" ] || continue
      grep -q 'VERIFIER: no-source-transcript' "$f" && continue
      # Count timestamp markers in BOTH formats real transcribers emit:
      #   Gemini  inline HH:MM:SS   ·   Plaud  bracketed [M:SS]/[MM:SS]/[H:MM:SS]/[t-t]
      ts=$(grep -oE '[0-9]{1,2}:[0-9]{2}(:[0-9]{2})?' "$f" | wc -l | tr -d ' ')
      if [ "${ts:-0}" -lt 5 ]; then
        echo "TRANSCRIPT-INCOMPLETE: $f — ${ts:-0} timestamp marker(s); looks summary-only."
        echo "  Fetch the source (Doc's transcript section, or the recorder's get_transcript) and save the"
        echo "  FULL verbatim transcript. If the source genuinely has none, add on its own line:"
        echo "  <!-- VERIFIER: no-source-transcript --> <reason>"
        viol=1
      fi ;;
  esac
done < <(git diff --cached --name-only --diff-filter=AM -- 'transcripts/meetings')
[ "$viol" -ne 0 ] && { echo "Blocked — see synthesis-meeting-transcripts v0.5.0. Fix and re-commit."; exit 1; }
```

The gate is deliberately cheap (a timestamp-marker floor, not a full parse) so it is fast and hard to argue with; `verify_transcripts.py` is the richer, higher-precision cross-check for Step 4.5 and periodic audits. The gate is the boundary that cannot be bypassed.

**2. Fetch-time rule, as a non-negotiable.** Saving a summary when the source has a transcript is a failure, not a shortcut. If the source provides a transcript, it MUST be fetched and saved in full — never abridged, never "omitted for brevity," never replaced by a paraphrase or a smoothed reconstruction. A summary-only save is legitimate ONLY when the source has no transcript, and it MUST carry the `<!-- VERIFIER: no-source-transcript -->` marker with a one-line reason.

**3. Verifier detector hardened.** `verify_transcripts.py` now recognizes the recorder timestamp-led speaker line (`**[00:00] Name:**` and the range form `[00:00-00:32] Name:`), and treats a dense run of standalone-timestamp lines as a complete undiarized transcript. This removes the false positives — full transcripts flagged incomplete because only one speaker was diarized; unattributed running transcripts — that previously trained agents to distrust the verifier. Total-timestamp count alone cannot separate a transcript from a summary whose "Details" bullets carry inline timestamps (a summary can even wear a "Verbatim transcript" heading); **standalone-timestamp-line and speaker-line structure can.** A verbatim record that was saved with escaped `\r\n` sequences instead of real newlines reads as summary-only to every tool and to humans — always save real line breaks.

## v0.5.1 — Plaud spaced timestamp ranges (completeness-gate false positive)

v0.5.1 (2026-08-04) fixes a false POSITIVE in `verify_transcripts.py`. v0.5.0 taught the speaker-line
detector about Plaud's timestamp-before-name format but matched only the UNSPACED range
`[00:00-00:08]`; Plaud actually emits `**[00:00 - 00:08] Name:**` with spaces around the separator.
Both live Plaud transcripts in a production corpus were flagged INCOMPLETE despite carrying 98 and
163 timestamps of real diarized dialogue. Whitespace around the separator is now optional and en/em
dashes are accepted alongside `-`.

Why a false positive matters as much as a false negative: this gate is fail-closed, and a control
that cries wolf on genuine work is a control agents learn to route around. `test_verify_transcripts.py`
ships alongside the script and pins every real-world line shape — Plaud spaced/unspaced/en-dash/em-dash,
hour-length ranges, undiarized `Speaker N`, Gemini bare names — plus negative controls proving a
summary body still cannot clear the thresholds.

## v0.4.0 — Transcript-primary sourcing (summaries demoted, never trusted for attribution)

In v0.4.0 (2026-07-07), the skill codifies the **hierarchy of evidence** for every fetched meeting record:

1. **The verbatim transcript is the only primary source.** Always fetch it when the tool provides one — a summary-only fetch is an incomplete fetch. (The v0.3.0 verification step detects this; v0.4.0 makes the expectation explicit at fetch time, not just at verify time.)
2. **Tool-generated summaries, decisions sections, and action-item lists are lossy derivatives.** Keep them in the saved file — they carry provenance and scanning value — but only as clearly-labeled verbatim appendices (e.g., "Tool AI note — lossy derivative; verify against transcript before citing"). Do NOT discard them: they are sometimes the only record (some docs ship without a transcript tab), and preserving the tool's exact output is what makes error tracing possible.
3. **Never derive attribution-bearing claims from the tool summary.** Who warned/decided/approved/asked/promised, quotes, and action owners must be resolved against the verbatim transcript before any active-voice rendering is written into context files, plans, or draft messages. **Passive constructions in AI summaries ("he was warned", "it was decided") are attribution vacuums** — the summarizer dropped the actor, and a downstream writer will fill the slot with the most salient person (usually the meeting counterpart), which is how misattributions propagate. Canonical incident: 2026-07-07, a Plaud note's "He was warned that previous transitions (X, Y) were disastrous" — where X and Y were actually the WARNERS emailing the user directly — was rendered as a warning from the meeting counterpart and propagated into a draft message before the user caught it.
4. **Summary-only docs get a warning.** If the tool provides no verbatim transcript, tell the user in the same turn and stamp the saved file header: "⚠️ summary-only — no verbatim transcript exists."
5. **Agent-authored headers and highlights** in the saved file must be derived from the transcript, not paraphrased from the tool's summary.

## v0.3.0 — Mandatory verification step + don't-extract-from-email rule

In v0.3.0 (2026-06-03), the skill adds a **mandatory post-save verification step** (new Step 4.5) and an explicit "do not extract from the Gemini email" warning at Step 3. Both changes target a specific failure mode: an agent reads the Gemini-notes email body (which is a summary), writes that to the local file, and never fetches the underlying Drive doc that contains the verbatim word-for-word transcript. The verification step uses the bundled `verify_transcripts.py` script (counts timestamp markers + speaker-attribution lines) to detect summary-only saves before they silently land.

## v0.2.0 — Workspace-Rooted Paths

In v0.2.0 (2026-04-22), meeting transcripts land in the workspace-private repo (`ai-knowledge-<workspace>-<person>-private/transcripts/meetings/`), matching synthesis-slack-sync v2.0.0. The config schema updates accordingly: `ai_knowledge_repo` → `transcripts_repo`, with the workspace no longer included in the path (it's implicit in the repo name).
