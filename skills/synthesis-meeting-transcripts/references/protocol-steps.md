# Protocol steps 1 to 6: one meeting

The single-meeting path. A request that names one meeting runs these steps for that meeting; a ritual sync runs
Steps 2 to 5 for every declared member from Step 0 ([declared-window-sweep.md](declared-window-sweep.md)). Date
verification and the daily-rituals hand-off follow the steps.

Contents:
- Step 1: Resolve the meeting
- Step 2: Find the Gemini meeting doc
- Step 3: Fetch the doc content (stable tab IDs, envelopes, coverage reasons)
- The Gemini email is for discovery only
- Step 4: Save to the local transcript archive (the header block)
- Step 4.5: Verify that both halves landed (`verify_transcripts.py`, the no-source marker, skipped file names)
- Step 4.6: Resolve attribution from the verbatim transcript
- Step 4.7: Extract candidate commitments (`extract_commitments.py`)
- Step 4.8: Stamp confirmed commitments with their owner
- Step 5: Update indices; Step 6: Cleanup and commit
- Date Verification
- Integration With synthesis-daily-rituals

### Step 1: Resolve the meeting

From the meeting the user names ("today's standup", "Monday's design sync", "the 2 pm design review"), resolve:

- **Meeting name:** look it up in `meeting_patterns`; otherwise use `generic_pattern` with the name substituted.
- **Date:** parse a relative date ("today", "yesterday", "Monday") against the system date, checked with `date`.
- **Account:** `google_account` from the config, unless the user names another configured account ("from my work
  account", "from my personal account").

### Step 2: Find the Gemini meeting doc

Search Drive with the session's Drive search tool for docs matching the resolved pattern, with a `modifiedTime`
filter that brackets the target date. A typical query:

```
name contains "Daily Standup" and name contains "Notes by Gemini" and modifiedTime > "2026-04-21T00:00:00" and modifiedTime < "2026-04-22T00:00:00"
```

When no doc matches, widen the search in this order:

1. Search again a day wider on each side, since time zones shift `modifiedTime`.
2. Search Gmail for the Gemini notes email (`from:gemini-notes@google.com`, the meeting name in the subject, on the
   target date); it usually links to the doc.
3. Report to the user that no doc was found, and stop. A guessed or reconstructed doc is never saved.

When several docs match, take the one whose name contains the date exactly; if more than one remains, list them
and ask the user to pick.

With workspace-mcp, `fetch-meeting.py` runs this search by name and modified date. A Drive shortcut is a pointer,
and the search does not show what it points at, so the fetch never takes one for a document. It reads the document
when exactly one matches and tells how many shortcuts it set aside. No document, more than one, or a search with
more results than one page stays open. Review the document and run the named fetch with `--document-id <ID>`: that
reads the reviewed document with no search. It is refused when the saved meeting names another Google document or
another transcript tab, and when the document no longer holds the saved tab.

### Step 3: Fetch the doc content

Fetch the whole doc with the session's Drive file-read tool. A Gemini notes doc usually has two tabs:

1. **Notes:** the summary, next steps and paraphrased details with timestamps.
2. **Transcript:** the word-for-word transcription with speaker attribution.

Unwrap every JSON-RPC or MCP tool-result envelope before reading the text (the optional client's
`mcp_client.call_tool_text` does this). An outer or nested tool error means coverage is unknown.

Select the transcript by the document's stable tab ID (binding rule 5); position, or a regular expression over the
flattened text, never selects it. A tab title selects only when exactly one tab in a complete tab list carries it;
record the chosen tab's ID either way. With workspace-mcp, `fetch-meeting.py` lists the tabs
(`inspect_doc_structure`) and reads each one (`get_doc_as_markdown`).

Each failure keeps its own reason: an unreadable tab list, an incomplete tab list, a title two tabs share, an absent
declared tab, an empty returned tab and a tool error. Only a complete tab list establishes `transcript-tab-absent`;
an error or a flattened summary never justifies the no-source marker (binding rule 7). Keep every returned notes
and transcript byte, and the provider's tab IDs. A connector that cannot list tabs leaves the choice to you: read
the document and say which part you saved.

### The Gemini email is for discovery only

Gemini sends an email when meeting notes are generated. The email is a summary of the summary: the high-level recap
and the next steps, without the transcript's speaker dialogue and timestamps. Saving the email in place of the doc
is the most common way a fetch loses most of the meeting record, because the verbatim transcript lives only in the
Drive doc.

Find the Drive doc ID (from the email's "Open meeting notes" button, or with the Step 2 search) and fetch the full
doc with the file-read tool. The email is for finding the doc, never for content. Step 4.5's verifier catches an
email saved as a transcript mechanically, by counting timestamps and speaker lines in the saved file rather than
trusting a sense that the file looks complete.

### Step 4: Save to the local transcript archive

Write to `{transcripts_repo}/{transcripts_path}/meetings/{meeting-slug}-{date}.md` with exactly this header:

```markdown
# {Meeting Title} — {Weekday}, {Month} {Day}, {Year}

**Source:** Gemini meeting notes + full transcript
**Google Doc:** {doc URL}
**Source ID:** {provider}:{source document ID}
**Transcript tab ID:** {stable provider tab ID, when present}
**Fetched via:** {tool used} ({google_account}) — {fetch date}
**Meeting start:** {time if known} | **Duration:** {duration if known}

---

{full doc content — both tabs}
```

When a file already exists at that path:

- If it is identical to what was just fetched, report "already synced" and skip it.
- If it differs (Gemini sometimes regenerates its notes), save the newly fetched version and keep the old one as
  `{path}.old-{timestamp}.md`, so nothing is lost.

#### When recordings overlap

A recorder can keep running through a break and capture a second meeting. Compare the speakers, the time and
the conversation itself. Use a passage present in both recordings to align their clocks. For consecutive
portions, look for the exchange that connects them. Give a separate conversation its own meeting record,
even if it fell inside the same booking. Where the evidence leaves the boundary uncertain, identify the
unassigned interval and retain both originals.

Keep the original exports in the meeting's private archive. Record each provider, its recording or document
ID, its local timestamps and the digest of the archived bytes. Name the contributing sources in the canonical
meeting header. For example, `` > Sources: Gemini doc `example-doc` and Plaud recording `example-recording` ``.
If one original spans two meetings, cite the interval each meeting uses.

When one Google document contributes to several meetings, copy its source snapshot line into each file you
checked against that document. The digest covers the provider's notes, transcript and tab selection.
Keep the saved manifest from filing, with the absolute path and SHA-256 of each finished meeting.
For a single exchange or a split, keep the exact passage under `## Verbatim transcript` in each file.
The fetcher matches each passage to the source regardless of the order of the filenames.

When the same exchange repeats, one source contributes separate passages or another meeting interrupts this one,
identify which lines of the primary source each file preserves. Supply `source_ranges` on that file's
manifest entry for the source being verified. Each triple gives the first and last source lines inclusive
and the first matching line in the saved verbatim section. Count nonblank lines starting at 1 on each
side. For example, `"source_ranges": [[1, 6, 1], [10, 12, 9]]` means the first six lines agree. The
recorder supplied lines 7 and 8 in the saved file. Source lines 10 through 12 resume at saved line 9.
In that example a second meeting file accounts for source lines 7 through 9. Inspect each boundary
and check additional material against its own primary export. The check establishes coverage of the
selected source alone. Keep ambiguous passages open. Neither an added sentence in the notes nor
a new digest of a shortened file can supply missing speech.

Before filing a meeting that combines recordings, check the exports together. For the example above,
the recorder's manifest lists only the first meeting. If its export has just the two additional lines,
its range is `[[1, 2, 7]]`. Both manifests must use the same absolute path and SHA-256 for that file.
From the folder with the archived exports and reviewed manifests, run the installed verifier.

```sh
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/verify_transcripts.py" \
  --source-transcript call.txt --saved-manifest call.json \
  --also-source recorder.txt recorder.json --json
```

Repeat `--also-source` once per additional recording, up to 32 sources in total. Check `source_count`
against the inventory. Each export must be fully accounted for. Two exports may point to the same
saved line. When an entire export occurs exactly once in the saved conversation, the joint check
can locate it without a range. It still checks every line on both sides. For an incomplete file,
`failed_sources` identifies failed checks by source number, starting at 1 in command order.
When the verifier can locate the conversation, `unmatched_saved_lines` counts lines without
verified coverage. `unmatched_saved_ranges` lists the first ten gaps as inclusive line numbers.
A mismatch can leave a whole span unverified. Inspect the join against the
originals and retain both if uncertain. Generated notes remain separate. Recheck after any change to a
file or its ranges. The named Google fetch verifies its own source only.

**What the check compares, and what a reviewer may set aside.** Each line is compared by its speaker label,
its time and its words. Formatting is not compared: bold marks around a label, a heading mark before a time,
Markdown's backslash before punctuation, zero-width characters and runs of spaces. A changed word, punctuation
mark, capital letter, time or speaker still fails. The result names the two line numbers and the part that
differs, never the text. A line with no letter or digit needs no entry on either side.

Five more fields on a manifest row record what the reviewer checked. Each holds line numbers, never text.

- `source_context` lists inclusive `[first, last]` pairs of export lines that are the provider's own title,
  date, closing line or notice. An export may have 8 such lines. A turn, or a line that starts with a time,
  is refused, with two exceptions. A title that reads as a turn only for its colon passes when it stands
  above the export's speech, no other line of the export has its label, and no one speaks under that label
  anywhere in the filing. A line that starts with a time passes when what follows introduces a source:
  under a provider's label such as `Source` or `Recording`, or with a link.
- `second_account` lists `[first, last]` pairs of export lines that are a second recording of speech the
  file already carries from another export. Two recorders never write one exchange letter for letter, so the
  exchange is saved once and the other account is declared. It belongs to the joint check only. In every
  stretch of 40 words, starting at each word, at least 30 percent of the account's runs of three words must
  also appear in lines the other exports carry. Where they do not, `uncorroborated_source_ranges` lists the
  lines. Carry those lines into the file: no field waives them. An account of fewer than 40 words is too
  short to compare, so carry it. The measure finds a passage of about 30 words that no other export
  carries. A shorter one can pass, so read the second account for anything said only there. Keep the
  original export. Where the two accounts differ on a name, a number or a decision, carry both versions.
  Next to the lines the file carries from the same export, the account must go on with the words the file
  holds there. Where it holds three or more words first, the result names the source line and the saved
  line. Those words are in no line of the file, so carry that line. `second_account_differences` counts
  each place where the account and the file say something else, by line number and size, and lists the
  first 20. `second_account_speakers` lists each turn whose words the file gives to another speaker. A
  numbered speaker is compared once it has a reviewed name. `second_account_labels_not_in_the_file` gives
  the first line of each name the file does not have. None of the three fails the check. Read each place
  in both originals. Times in a second account are not compared.
- `split_turns` lists `[source line, saved line]` pairs for a turn that a saved line holds in part: a
  recording that starts or stops inside a turn, a turn the file writes on two lines, or one saved line that
  one export begins and another ends. The part is the beginning or the end of the turn, word for word and
  under the same speaker. A saved line that begins the turn keeps its time. List a source line twice when
  two saved lines hold it between them: they must hold every word once. Parts from two exports must cover
  every word of their saved line and share at least three words where they meet. The words of the turn
  that the saved line leaves out must be the file's next words on that side. A word missing at the cut
  fails, and so do words written on both sides of it. That rule belongs to the joint check. Checked alone,
  as the named fetch checks a Google document, an export may list a turn only where its saved lines hold
  every word of it and its time; a turn whose other words stand on another export's line needs the joint check.
  The saved line may carry one mark where the recording changes, at the cut: first on a line that holds
  the end of the turn, last on one that holds its beginning. A mark is a word with no letter or digit, or
  one note in square brackets, parentheses or an HTML comment, such as `[switch to the recorder]`. It reads
  as no turn and gives no time, no other export may hold that line, and the words beside it are checked
  as if it were not there. `accounting` counts such lines under `switch_marks`. A mark anywhere else, two
  marks, or a mark on a line carried whole, is a difference in the words. Every line an export places,
  carried or held in part, must stand in the file in the export's own order.
- `speaker_names` gives the reviewed names of a recorder's numbered speaker, such as
  `{"Speaker 2": ["Ada Quill"]}`. One numbered speaker can be several people. A saved label that cites a
  number, such as `Ada Quill (Plaud Speaker 2, mapped)`, needs no entry and must cite the number the
  recorder gave. A name the recorder itself gave cannot change.
- `saved_context` lists `[first, last]` pairs of saved verbatim lines that are the filer's own, such as a
  list of sources or a table of speakers. A line that starts with a time, or a turn of any speaker in the
  filing, is refused, with two exceptions. A line that starts with a time and introduces a source passes,
  as in `source_context`. So does a row of a table that compares the exports. Each cell that starts with a
  time, or is a turn of a speaker in the filing, must quote an export word for word, and the row must hold
  one such quotation. A quotation may run across turns and time blocks. A row with no quotation passes
  when it pairs the exports' times: each cell that holds a time alone gives a time of an export, digit for
  digit, and two of those cells give times of different exports. A time beside a note alone is refused.
  Who said the words, when, and whether two paired times are one moment, stays with the reviewer.

A recorder can write a turn's time on the line above it. The saved turn may carry that time itself when the
time, the speaker and the words are the same. The same holds for a turn in `split_turns`. A time may run to
the millisecond, as in `00:05:00.250 - 00:05:15.730`, in a turn, on a line of its own or in a comparison cell.
Times compare as written: every digit, the point or comma, and both ends of a range. A saved turn that gives
the start of the recorder's range alone fails, and the result says so. An export with no
speech takes `"source_ranges": []` beside `source_context`.

`--propose` drafts these rows. Give it the same exports, and manifests with only `path` and `sha256` (and
the reviewed sections, where a file has them). It pairs turns by their words and prints `manifest_rows`, the
line numbers it could not place under `review`, and `counts`. It verifies nothing and writes nothing. Check
each boundary against the originals before copying a row into a manifest. `--control-source` adds a transcript
of another meeting, to show how much wording unrelated speech shares with this filing. `counts` holds numbers
only. The other two parts can hold names from the saved file.

Under `review`, each source also lists where an export and the file differ, by line number:
`lines_that_differ` pairs a source line with the saved line that holds its words and names the part that
differs (the time, the speaker label or the words), and `second_account_differences` and
`second_account_speakers` list the places in a second account. Add `--readings` to print both readings of
each place with the two lines either side of it. Those are the meeting's own words, so keep that output on
this machine. The proposal sets a title aside only above speech that carries a time. In an export with no
time, the line stays with the reviewer.

In the result, `accounting` counts every saved line (carried, reviewed context, without a letter or digit)
and every line of each source, with the lowest shared wording of each second account. It also counts the
saved lines that hold a turn in part and the context lines that compare the exports. The
`unverified_remainder` says what the reviewed fields leave to the reviewer.

In an older filing, count speech in a Plaud opening, the Google Meet conversation and a
Plaud continuation in that order. Exclude the three section headings from line numbers.
Use one heading level for all three. Leave speaker names, timestamps and speech exactly
as recorded. A quotation in an appendix or in the recorder notes cannot fill a gap.

An earlier filing receipt without this check stays open in a sweep. Review the original export and
the saved files before replacing that receipt using the previous digest as described below. Run the
original named fetch with `--record-filing <saved-manifest.json>`. It checks the full list, the recorded bytes
and the source snapshot. Commit the private filing record it returns together with the meeting files.
The commit gate passes a short meeting that is whole only when its filing record is in the same commit or already in
the repository ([the commit gate](transcript-primary-and-commit-gate.md#the-commit-gate)).
The record uses filenames relative to the meetings folder, so it can move with the archive to another Mac.

To try a registration first, run the named fetch with `--check-filing <saved-manifest.json>` in place of
`--record-filing`. It runs the same checks, reports `checked-only` and writes nothing. A failed check lists
what to look at for each file under `file_reasons`, by line number. The named fetch reads the document as
Markdown. When the saved copy came from a plain export, its first line differs: run `--propose` with the
Markdown the fetch returns and list that line under `source_context`. For a file with reviewed sections,
the row's `source_sha256` is the 64 digits of the fetch's source snapshot line, and the filing record keeps
the sections. A second account belongs to the joint check, so the named fetch refuses it, and it accepts a
`split_turns` pair only where the document's turn is held whole by the saved lines listed. A filing record
that holds reviewed fields needs this release or a later one to read it.

**An older filing may name the Google document and lack a source snapshot line.** Leave its bytes intact.
Run the named fetch and inspect the returned document ID, `canonical_files` and `source_snapshot`.
Compare the selected tab and notes against the archived originals. Confirm that each file names this
document in its source header. Review all the saved hashes, passages and ranges before registering.
With `--record-filing`, add `--reviewed-snapshot` followed by the 64 hexadecimal digits after `sha256:`
from the reviewed snapshot. The private filing record can then hold that snapshot for these files.
Registration requires the same source on the new read and full transcript coverage. A conflicting
snapshot, missing transcript, changed source or missing provider ID keeps the filing open.
The normal rule for replacing a previous receipt still applies. Repeat reads need no extra options.

A repeat fetch checks that private record. An unchanged ordinary export keeps its original fetch date,
even when read on another day. A different account cannot replace the export with `--force`.
The daily window rechecks the Google document for a reviewed filing or ordinary export. A
`local-only` result locates an earlier file for review. It cannot verify the original words.
Run the joint check above for any additional recordings.

**Google signs a new address for the same image from time to time.** The digest in a snapshot line covers
those addresses, so an earlier read's digest can stop matching while the notes and the speech are unchanged.
The fetch tells the cases apart. When only image addresses differ, the saved copy stays as it is and the
result carries `image_links`: how many addresses the document has, and how many of them the saved copy or
the filing record does not hold. The window lists the document under `image_links_changed`. The meeting
still counts as saved and a filing stays filed. Changed notes or changed speech keep the filing open, as
before. A filing whose header carries an earlier read's stamp passes its first check only when the saved
files hold the document's notes word for word apart from those addresses. Registration then records that
stamp, and the difference is told at every read until a registration records the document as it is. No
image is fetched or compared. A changed access key alone counts as no changed address, because a key is
never kept. A filing record written before this release holds no digest that sets addresses aside: after
a changed address it stays open until it is renewed with `--replace-filing`.

A changed word, a missing meeting or an extra meeting that names
the source requires reconciliation. A window sweep keeps a registered source on its unsaved list if a
file is missing or its bytes changed. For older combined files without a record, recover the originals and
verify all their intervals before registering the set. To amend an established filing, keep its history,
review the new bytes against the originals, and run the named fetch with the new saved manifest and
`--replace-filing <previous-filing-sha256>`. The previous digest appears in the fetch report.

Copy the spoken turns in order. An identical exchange can appear once with pointers into both sources.
Preserve conflicting wording or speaker labels alongside their source pointers. Use a name when the recording
establishes it and retain an unknown speaker otherwise. Mark a gap where neither recorder supplies words.
A four-second recording with no speech accounts for an empty capture. It supplies no words for the gap.
Give generated notes their own section.

Before removing a redundant local copy, read back each canonical file under Step 4.5. Trace every source
interval to its meeting or its documented gap. Recover each archived original and compare its digest. Update
references to the old local file and open them at their intended meeting or passage. Repeat the import with
the same provider IDs and verify that it resolves to the recorded meetings without creating another copy.
An incomplete read, an unresolved interval or a missing original keeps cleanup open. Keep the upstream
recordings and documents in place.

### Step 4.5: Verify that both halves landed

A meeting counts as fetched only when the saved file holds both the notes summary and the verbatim transcript
(binding rule 6). A summary-only save fails silently and costs hours later, when someone needs the actual dialogue
and finds only paraphrase. Run the verifier on the exact file just saved:

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/verify_transcripts.py" \
    --file {exact-newly-saved-file} --json
```

It prints a row per file with its status (`OK`, `INCOMPLETE` or `OK (no-source-transcript)`) and its timestamp and
speaker counts, then a `Total:` line, and exits 0 when every file is complete, 1 when one is incomplete and 2 on a
bad path. Pass every newly saved file with a repeated `--file`, or give `--saved-manifest` a JSON list of the exact
absolute paths and SHA-256 digests this save produced. A missing, changed, aliased, unreadable or duplicate path
refuses verification. A directory scan is a separate diagnostic of the whole corpus and never stands in for
verifying the exact set.

The verifier counts timestamps and speaker lines. A short conversation can fall below both thresholds.
For an exact file check, `--source-transcript <primary-export.txt>` compares the entire verbatim section
with the archived primary transcript, including its timestamps and speaker labels.
The check recognizes earlier headings such as `## Full transcript` and `## Transcript (verbatim)`
and stops before a separate notes or summary section. Two transcript headings are ambiguous.
Keep new filings under `## Verbatim transcript`. A low count alone calls for a comparison with
the original before adding anything to a short file.
Do not use a count of speakers or timestamps to conclude that all the words survived.
A saved manifest lets the check cover several files in one pass. Each can hold a distinct passage.
The verifier compares all nonblank lines in order within each passage, including timestamps and
speaker labels. It requires each line of the selected export exactly once across the set. The
ordinary redaction of image access keys applies before comparison. A run without primary text
can check file integrity and structure only.
The named Google fetch makes that comparison against the selected transcript tab. If a file still reads
`INCOMPLETE`, inspect the source tab and the saved file. Recover any missing speech before marking it filed.

**Reading the summary line.** `--only-incomplete` narrows the listed rows, never the counts: the `Total:` line
always describes the whole audited corpus and adds `(listing filtered to incomplete only)`. A clean run reports the
real corpus size with `0 incomplete`, so an empty listing under a real total is the all-clear, not a failed run. A
wrong path is a different outcome: `ERROR: not a directory` (or `no .md files found`) on stderr, exit code 2. In
`--json`, `total_files` is the corpus and `listed_count` is the rows.

What the verifier catches:

- the Gemini email body saved instead of the Drive doc;
- only the first tab of a multi-tab doc read;
- a curated summary written over the email, with the verbatim half missing;
- an abbreviated form returned by the Drive file-read tool.

The step exists because agents have saved a summary where the protocol requires the verbatim transcript, silently
putting paraphrase in place of the substance, so it runs on every save.

When the verifier is missing or will not run, report verification as unavailable and keep the saved bytes and the
gap. A grep threshold cannot stand in for an exact saved-file receipt, and it does not move the watermark.

When the source doc has no transcript (Google Meet recorded without transcription, which is common for casual 1:1s,
training sessions and meetings hosted by people who don't run Gemini), add the literal marker
`<!-- VERIFIER: no-source-transcript -->` to the local file, with a one-line explanation beside it so later readers
know why there is no transcript section. The verifier then reports `OK (no-source-transcript)` instead of
`INCOMPLETE`.

File names the verifier skips without auditing:

- `_*.md`: meta, TODO and index files (for example `_BACKFILL_TODO.md`);
- `gdoc-*.md`: Google Doc imports, not meetings;
- `email-*.md`: synced email threads, not meetings.

To keep one of these in the meetings folder and still audit it, rename it without the skipped prefix.

### Step 4.6: Resolve attribution from the verbatim transcript

Before a quote, approval, warning, decision, action owner or close paraphrase cites a meeting record, find the moment
in the verbatim transcript (the saved file, or transcript lines the user supplies) and take the actor from the
speaker line there. When that line names the actor, the attribution is settled; write it. A tool summary, a
"Decisions" section or an action-item list is a lossy derivative: it can say what happened, never who did it.
Passive constructions in AI notes ("he was warned", "it was decided") have lost their actor. When the transcript
does not settle who acted, keep the passive form or say the actor is unknown; never fill the slot with the most
salient person. The hierarchy of evidence is in
[transcript-primary-and-commit-gate.md](transcript-primary-and-commit-gate.md), and the incident that taught it in
the v0.4.0 release note ([release-notes.md](release-notes.md)). `verify_transcripts.py` (Step 4.5) is what tells a
transcript from a summary; a file it calls `INCOMPLETE` cannot support attribution.

### Step 4.7: Extract candidate commitments

After Step 4.5 verifies a newly saved transcript, scan it for anything owed. Verification proves the transcript is
faithful; this step asks whether anything in it is owed.

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/extract_commitments.py" \
    {saved-file} [--speaker "{principal}"]
```

It prints `extract-commitments <version>: <n> dialogue lines`, then one line per candidate,
`[timestamp] Speaker (shape): quote`. It flags first-person commitment shapes (`I'll`, `I will`, `of course`,
`let me`, `send me`, `I promise`, `by <date>`) with their timestamps and speakers. A Gemini timestamp carries across
its whole dialogue block until the next timestamp or section boundary; a missing time stays null. `--speaker` limits
it to one speaker, and `--json` prints the candidates as JSON (`candidates`, each with `timestamp`, `speaker`,
`shape` and `quote`).

Present every candidate for the principal to confirm in the same turn as the filing: timestamp, speaker, quote
(binding rule 9). The scanner never creates tasks, files or calendar entries, and neither do you on its output
alone: an unconfirmed candidate is not an obligation. This step governs the scanner's output; a request about who
committed to what in transcript lines is answered from those lines by Step 4.6, with no confirmation step.

### Step 4.8: Stamp confirmed commitments with their owner

A confirmed commitment belongs to exactly one workspace (§3). Route it by the daily-rituals ownership rules
(manifest owner, deletion-unit test, movable-item seat) and record the stamp with the item:

```bash
python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/extract_commitments.py" \
    --stamp --owner "{workspace}" --owner-rule "{1|2|3|candidate-confirmed}"
```

It prints `owner: <workspace>` and `owner_rule: <rule>`. `candidate-confirmed` covers a commitment no rule claimed
that the principal placed by hand in the confirmation turn. Other seats record nothing for this commitment, not even
a pointer. The stamp refuses (exit 2) a blank owner or an unknown rule rather than guessing either.

### Step 5: Update indices (optional)

When the project's daily action plan or CONTEXT.md tracks meeting transcripts:

- add a reference to the saved transcript;
- note the decisions and action items the Notes section surfaced, with each actor and owner taken from the
  transcript (Step 4.6).

### Step 6: Cleanup and commit

- Leave nothing in `~/Downloads/`: this skill exists to replace that path (binding rule 11).
- Commit the new transcript file to the transcripts_repo with a descriptive message; its pre-commit gate checks it
  ([transcript-primary-and-commit-gate.md](transcript-primary-and-commit-gate.md)).
- Push when the repository is normally pushed on save.

## Date Verification

Before writing a dated file, cross-check the target date against at least two independent signals (binding rule
10):

1. the system date (`date`);
2. the Google Doc's `modifiedTime` from the Drive search results, which is in UTC, converted to the meeting's time
   zone;
3. the user's stated meeting date, when given;
4. the date in the doc's name, which Step 2 matches.

The sibling Slack sync skill in this repository applies the same check. The session's `currentDate` is captured at
session start; when a session crosses midnight it goes stale, and dates taken from it are wrong.

## Integration With synthesis-daily-rituals

The daily rituals run this skill in each sync: the day-start sync (3c), the mid-day sync and the day-end sync (step
1) run Step 0 for the window ([declared-window-sweep.md](declared-window-sweep.md)), the automated alternative to
scanning the Downloads folder by hand, and record the window with the meetings watermark. The rituals skill holds
the integration contract.
