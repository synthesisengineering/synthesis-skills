# What counts as primary evidence, and the commit gate

The rules for using a saved meeting record as evidence, and the transcripts repository's pre-commit gate that keeps
a summary from being committed in place of a transcript. The v0.4.0 and v0.5.0 release notes
([release-notes.md](release-notes.md)) tell how each rule was learned.

Contents:
- What counts as primary evidence: the verbatim transcript; summaries kept as labeled appendices; attribution; the
  summary-only warning; headers the agent writes
- The commit gate: the pre-commit hook and its script, a short meeting with its filing record, the check of filing
  records, the fetch-time rule, what the verifier reads

## What counts as primary evidence

1. **The verbatim transcript is the only primary source** (binding rule 4). Fetch it whenever the tool provides one:
   a summary-only fetch is an incomplete fetch. Step 4.5's verifier detects one after the save; this rule applies at
   fetch time.
2. **Keep tool summaries, decisions sections and action-item lists as labeled appendices.** They are lossy
   derivatives, so save them verbatim under a clear label, such as "Tool AI note — lossy derivative; verify against
   transcript before citing". Keep them rather than discard them: they carry provenance and scanning value, they are
   sometimes the only record (some docs ship without a transcript tab), and the tool's exact output is what makes an
   error traceable.
3. **Resolve every attribution-bearing claim against the verbatim transcript** (binding rule 8) before an active-voice
   sentence goes into a context file, plan or draft message: who warned, decided, approved, asked or promised, every
   quote and every action owner. A passive construction in an AI summary ("he was warned", "it was decided") has
   dropped its actor; a later writer fills the slot with the most salient person, usually the meeting counterpart,
   and the misattribution spreads. The v0.4.0 release note tells the 2026-07-07 incident that taught this.
4. **Warn when no verbatim transcript exists.** When the tool provides none, tell the user in the same turn and stamp
   the saved file's header: "⚠️ summary-only — no verbatim transcript exists."
5. **Take the headers and highlights the agent writes from the transcript,** never paraphrased from the tool's summary.

## The commit gate

**1. Install the completeness gate in the transcripts repository's pre-commit hook.** A file added, copied, changed
or renamed under `transcripts/meetings/*.md` must hold a real verbatim transcript, carry the explicit no-source
marker, or be a short meeting that its filing record covers; otherwise the commit is blocked. Put this in the
repository's `.githooks/pre-commit`, or in the pre-commit your hook engine chains:

```bash
# Meeting-transcript completeness gate — a summary cannot be committed in place of a transcript.
# It reads each file as staged, which is what the commit holds.
FILING="${SYNTHESIS_HOME:-$HOME/.synthesis/v5}/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/fetch-meeting.py"
viol=0
while IFS= read -r f; do
  case "$f" in
    transcripts/meetings/gdoc-*|transcripts/meetings/email-*|transcripts/meetings/_*) ;;  # not meetings
    transcripts/meetings/*.md)
      git cat-file blob ":$f" | grep -q 'VERIFIER: no-source-transcript' && continue
      # Count timestamp markers in BOTH formats real transcribers emit:
      #   Gemini  inline HH:MM:SS   ·   Plaud  bracketed [M:SS]/[MM:SS]/[H:MM:SS]/[t-t]
      ts=$(git cat-file blob ":$f" | grep -oE '[0-9]{1,2}:[0-9]{2}(:[0-9]{2})?' | wc -l | tr -d ' ')
      if [ "${ts:-0}" -lt 5 ]; then
        # A short meeting that is whole: a valid filing record in the index lists these exact bytes.
        python3 -s "$FILING" --covers "$f" >/dev/null 2>&1 && continue
        echo "TRANSCRIPT-INCOMPLETE: $f — ${ts:-0} timestamp marker(s); looks summary-only."
        echo "  Fetch the source (Doc's transcript section, or the recorder's get_transcript) and save the"
        echo "  FULL verbatim transcript. If the source genuinely has none, add on its own line:"
        echo "  <!-- VERIFIER: no-source-transcript --> <reason>"
        echo "  A short meeting that is whole passes when its filing record is staged with it."
        viol=1
      fi ;;
  esac
done < <(git diff --cached --name-only --diff-filter=ACMR -- 'transcripts/meetings')
if [ "$viol" -ne 0 ]; then echo "Blocked — see synthesis-meeting-transcripts v0.5.0. Fix and re-commit."; exit 1; fi
```

The gate is cheap on purpose, a floor of timestamp markers rather than a full parse, so it is fast and hard to argue
with; `verify_transcripts.py` is the richer, more precise cross-check for Step 4.5 and periodic audits. The gate is
the boundary that cannot be bypassed.

A meeting can be whole and still short, with a few turns and fewer than five time markers. The no-source marker
would be false there. Register the meeting with `--record-filing` instead: the importer writes its filing record
only after every file it lists passed against the source. The gate then passes the file when
`fetch-meeting.py --covers` finds, in the index, a valid record that lists the file's staged bytes. When the script
is absent or fails, the file stays blocked. The gate and the check read the index, never the working tree, so
`git commit -o <paths>` checks what it commits.

**Check the filing records in the same hook:**

```bash
# Filing records — every file staged in a source-filings folder must be a valid record of its meetings.
FILING="${SYNTHESIS_HOME:-$HOME/.synthesis/v5}/current/skills/synthesis-meeting-transcripts/optional-workspace-mcp/fetch-meeting.py"
python3 -s "$FILING" --staged-filings || exit 1
```

Keep the importer's lock and temporary files out of the repository with two lines in its `.gitignore`:

```gitignore
.filing.lock
.filing-*.tmp
```

Commit each filing record together with its meeting file. `--staged-filings` refuses a file in a `source-filings`
folder that is not a record named for its account and document. It also refuses a record whose meeting files are
not in the index with the bytes it lists, or do not name its document in their headers. Each refusal is one line,
`FILING-RECORD: <path>: <reason>`, and no reason quotes a file. When the script is absent or cannot read the index,
the commit is blocked. A repository whose hook allows only known folders under `transcripts/` adds `source-filings`
with this check. The check leaves every other check of the hook as it is. With it in the hook, a plain `git commit` needs no
approval code from synthesis's guard (from synthesis 5.79.0), as long as the guard can read everything the hook runs: one
that also starts another shell script, `make` or `npm` makes each commit wait. So does a line that does more than read,
stage and commit (`GIT_AUTHOR_DATE=… git commit`, `python3 build.py && git commit`, `git commit … && git push`): commit on a
line of its own.

**2. Save the transcript in full whenever the source has one** (binding rule 4). Saving a summary when the source has
a transcript is a failure, not a shortcut: never abridged, never "omitted for brevity", never replaced by a
paraphrase or a smoothed reconstruction. A summary-only save is legitimate only when the source has no transcript,
and it carries the `<!-- VERIFIER: no-source-transcript -->` marker with a one-line reason (binding rule 7).

**3. What the verifier reads.** `verify_transcripts.py` recognizes the recorder's timestamp-led speaker line
(`**[00:00] Name:**` and the range form `[00:00-00:32] Name:`) and treats a dense run of standalone-timestamp lines
as a complete undiarized transcript, so a full transcript with one diarized speaker, or with none, passes. A count of
timestamps alone cannot tell a transcript from a summary whose "Details" bullets carry inline timestamps (a summary
can even wear a "Verbatim transcript" heading); the structure of standalone-timestamp lines and speaker lines can.
Save real line breaks: a verbatim record saved with escaped `\r\n` sequences reads as summary-only to every tool and
to people.
