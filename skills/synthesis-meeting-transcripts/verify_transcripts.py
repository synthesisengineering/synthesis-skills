#!/usr/bin/env python3
"""
verify_transcripts.py — Detect meeting-transcript files that are missing
the full verbatim transcript section.

The synthesis-meeting-transcripts skill mandates that every saved meeting
file contains BOTH:
  1. Gemini notes (summary + paraphrased details + next steps)
  2. The verbatim word-for-word transcript with timestamps + speaker labels

This script enforces that by counting timestamp markers + speaker-attribution
lines in each file. A real Gemini transcript has timestamp markers every
~1-2 minutes (e.g., "00:01:31") and dozens of speaker-attribution lines
(`**Name:**` or `Name Surname:`). Summary-only files lack both.

Failure threshold (configurable): ≥5 timestamps + ≥10 speaker lines.

Skip rules (a file is NOT audited if any of these apply):
  - Filename starts with `_` — meta/documentation files (e.g., _BACKFILL_TODO.md)
  - Filename starts with `gdoc-` — Google Doc imports, not meeting transcripts
  - Filename starts with `email-` — synced email threads, not meetings
  - File contains the literal marker `<!-- VERIFIER: no-source-transcript -->` —
    explicitly tagged as a meeting where Gemini produced notes but NO verbatim
    transcript (Google Meet "Recording" mode without transcription enabled).
    Use this marker for files where the source-Doc legitimately has no
    transcript section to mirror locally.

Usage:
  python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/verify_transcripts.py" <dir>
  python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/verify_transcripts.py" <dir> --min-markers 10 --min-speakers 20
  python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/verify_transcripts.py" <dir> --json
  python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/verify_transcripts.py" <dir> --only-incomplete
  python3 -s "$HOME/.synthesis/v5/current/skills/synthesis-meeting-transcripts/verify_transcripts.py" <dir> --no-skip       # audit ALL files (debug)

Reporting contract:
  `--only-incomplete` narrows which ROWS are listed. It never narrows the
  summary counters — those always describe the whole audited corpus, so a
  clean run reports "Total: 282 files — 0 incomplete, ..." rather than
  "Total: 0 files", which would be byte-identical to a wrong path. The same
  split holds in --json: `total_files` is the corpus, `listed_count` the rows.

Exit code:
  0 — all audited files have full transcripts
  1 — at least one audited file is incomplete (failures listed)
  2 — directory not found or no .md files

Wire this into:
  - synthesis-meeting-transcripts skill Step 4.5 (post-write verification)
  - synthesis-daily-rituals Day-Start Step 2b
  - Pre-commit hook (optional)
"""

from __future__ import annotations

import argparse
import hashlib
import os
import json
import re
import stat
import sys
from pathlib import Path

# Bump with every detector-affecting change (regex, thresholds, marker names) OR any change
# to what the run REPORTS, and add a matching entry to SKILL.md's changelog. Output changes
# count because the banner exists to tell a reader which behavior produced the numbers they
# are looking at — and a summary line is behavior. Printed in every run's output specifically
# so a stale copy is self-diagnosing: on 2026-08-06 an orphaned plugin-cache directory
# (v4.9.0, predating the v0.5.0 Plaud-format + undiarized-override fixes) was run in place of
# the actually-installed v4.14.1, producing 26 false-positive INCOMPLETE flags on a corpus the
# fixed detector reads as 0 incomplete. The script had no version banner, so nothing in its
# own output could reveal that the copy being run was stale. This constant plus the banner
# line below close that gap — if the printed version doesn't match SKILL.md's frontmatter
# version, the copy being run is not the one you think it is.
SCRIPT_VERSION = "1.13.1"

# A Docs image exported to markdown links googleusercontent.com with an access key that opens the image to
# anyone holding the URL; 94 such keys sat in saved transcripts by 2026-10-13. Saving redacts them, and the
# audit fails a file that still carries one. Gemini meeting notes also link docs.google.com/docs-images-rt/
# with the same kind of key (2026-10-20: 14 of them were committed past a check that knew only the first host).
# `[REDACTED]` counts as redacted too.
KEYED_IMAGE = re.compile(r"((?:https?://)?(?:[A-Za-z0-9.-]*googleusercontent\.com|docs\.google\.com/docs-images-rt)"
                         r"/[^\s)\"'<>]*?[?&]key=)(?!\[?REDACTED\b)[^&\s)\"'<>]+")


def redact_image_keys(text: str) -> str:
    return KEYED_IMAGE.sub(r"\1REDACTED", text)


# Any HH:MM:SS or MM:SS anywhere — Gemini uses bare, bold, heading, and markdown-link forms
TIMESTAMP_RE = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")

# Speaker attribution line at start of line, in any form Gemini, Plaud, or our agents use:
#   - Bolded full name:      **Name Surname:** text...   (newer Gemini output, our agent-curated)
#   - Unbolded full name:    Name Surname: text...       (older Gemini output, March-April vintage)
#   - Bolded first only:     **Name:** text...           (our agent-curated, brevity form)
#   - Plaud (timestamp-led): **[00:00] Name Surname:** text...  or  **[0:20] Speaker 2:** text...
#     Plaud puts a bracketed [MM:SS]/[H:MM:SS] BEFORE the name, so the older name-anchored
#     regex missed every Plaud dialogue line and flagged full Plaud transcripts as incomplete.
#     v0.5.1: Plaud emits SPACED ranges — `**[00:00 - 00:08] Name:**` — and the v0.5.0 pattern
#     only accepted the unspaced `[00:00-00:08]` form, so real Plaud transcripts still failed.
#     Whitespace around the separator is now optional, and en/em dashes are accepted alongside `-`.
#   - Plaud (timestamp-led, INFERRED SPEAKER): **[00:00] Name (Plaud Speaker N, mapped):** text...
#     or **[0:00] Name (Plaud Speaker 1 — inferred, high confidence: <reasoning>):** text... —
#     when Plaud only diarizes by number, our agents annotate the inferred real name with a
#     parenthetical BEFORE the colon. v0.5.1 had no path for this: the parenthetical broke the
#     match immediately after the name, silently undercounting speaker lines (dozens of lines
#     missed per affected file — confirmed 2026-08-06 against a production corpus). The affected
#     files still passed only because they happened to have enough OTHER unannotated lines; a
#     file with fewer bare-name lines and more annotated ones would have been a genuine false positive.
#     v0.5.2 accepts an optional "(...)" annotation, but ONLY on the timestamp-led branch — never
#     on the bare no-timestamp branch, where it would start matching ordinary markdown field
#     headers like "**Attendees (Invited):**" or "**Decision (Gemini "Aligned"):**" that appear
#     in genuinely summary-only files and would erode the detector's precision.
# A real verbatim transcript has dozens of these per file; a summary-only save has none.
# The high min-speakers threshold (default 10) ensures cumulative false positives from
# non-dialogue patterns can't push a summary-only file over.
_NAME = r"[A-Z][a-zA-Z]{2,}(?:\s+(?:[A-Z][a-zA-Z]+|\d{1,3})){0,3}"  # Name, Name Surname, or "Speaker 2"
# A time, to the millisecond where a recorder gives one (00:05:00.250 or 00:05:00,250). Times compare as written.
_TS = r"\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?"
SPEAKER_RE = re.compile(
    r"^(?:\*\*)?"  # optional bold
    r"(?:"
    rf"\[\s*{_TS}(?:\s*[-–—]\s*{_TS})?\s*\]\s*{_NAME}"  # [t] or [t - t] Name (Plaud; spaces/en-dash OK)
    r"(?:\s*\([^()\n]{1,200}\))?"  # optional inferred-speaker annotation — timestamp-led only
    r"|"
    rf"{_NAME}"  # bare Name (Gemini / our agent-curated) — no annotation allowed
    r")"
    r":(?:\*\*)?\s",  # colon, optional closing bold, space
    re.MULTILINE,
)

# A verbatim transcript the host recorded WITHOUT speaker diarization is a running transcript:
# each utterance is preceded by a bare timestamp ON ITS OWN LINE (e.g. exec-offsite: 72 such lines).
# It is still the full primary record, so a high count of standalone-timestamp lines marks it complete
# even when speaker-line count is low. Crucially this is the signal a Details-SUMMARY lacks: a summary
# embeds its timestamps INLINE in prose bullets ("...discussed X (00:05:12)."), never on their own line.
# Total-timestamp-count cannot tell the two apart (a dense summary has 30+ inline timestamps and may
# even carry a "Verbatim transcript" heading); standalone-timestamp-line count can.
STANDALONE_TS_RE = re.compile(
    r"^[ \t]*\*{0,2}\[?\d{1,2}:\d{2}(?::\d{2})?\]?\*{0,2}[ \t]*$",
    re.MULTILINE,
)
DENSE_STANDALONE_TS_LINES = 20

# Files whose names start with these prefixes are not meeting transcripts.
SKIP_PREFIXES = ("_", "gdoc-", "email-")

# Files containing this marker are explicitly tagged as "Gemini notes exist but
# no verbatim transcript was produced at the source" — Google Meet was recorded
# but transcription was not enabled. The verifier accepts these as OK.
NO_SOURCE_TRANSCRIPT_MARKER = "<!-- VERIFIER: no-source-transcript -->"

# Completeness is a corpus diagnostic, not an attribution-authority gate. These
# limits accompany every successful completion signal so a clean detector run
# cannot be mistaken for proof that the files are authentic, exhaustive, or
# source-grade for a particular claim.
CONTROL_CLASS = "diagnostic"
UNVERIFIED_REMAINDER = [
    "whether a no-source-transcript marker truthfully reflects the provider source",
    "capture completeness beyond the bytes in the audited files",
    "attribution-level primary-source eligibility; take the actor from the verbatim transcript (references/protocol-steps.md Step 4.6)",
]


# What a reviewed manifest sets aside is the reviewer's statement. The check bounds it and counts it.
REVIEWED_REMAINDER = [
    "whether the reviewed name of a numbered speaker is the person who spoke",
    "which reading is right where a second account and the file differ (the result counts those places and "
    "--propose lists them), who spoke and when in that account, and any passage of under about 30 words that "
    "only it holds; keep its original export",
    "whether a line set aside as context belongs to the meeting, whether a comparison row gives the speaker "
    "and the time of what it quotes, and whether two times a row pairs are one moment",
]
SPLIT_REMAINDER = "when the later part of a turn was said that two saved lines, or two recordings, share"
MARK_REMAINDER = "whether a mark where a saved line changes recordings says only that"


def count_timestamps(content: str) -> int:
    return len(TIMESTAMP_RE.findall(content))


def count_speaker_lines(content: str) -> int:
    return len(SPEAKER_RE.findall(content))


def count_standalone_timestamp_lines(content: str) -> int:
    """Lines that are ONLY a timestamp (optionally bold/bracketed). This is the fingerprint of an
    undiarized running transcript, and the signal a Details-summary lacks (its timestamps are inline)."""
    return len(STANDALONE_TS_RE.findall(content))


def has_transcript_section_heading(content: str) -> bool:
    """Heuristic: real transcripts carry a heading whose text contains "transcript" —
    e.g. '## Verbatim transcript (primary source)', '## Full transcript', '# 📖 Transcript',
    '## Daily Standup - Transcript'. The word need not immediately follow the '#'; matching
    only heading-initial 'Transcript' missed every '## Verbatim transcript' heading our agents
    write, which broke the dense-transcript override for undiarized recordings."""
    return bool(
        re.search(
            r"(?:📖\s*[Tt]ranscript|^#+[^\n]*[Tt]ranscript)", content, re.MULTILINE
        )
    )


def content_complete(content, min_markers=5, min_speakers=10):
    """The existing diagnostic applied to exact source bytes, never authenticity."""
    return (
        NO_SOURCE_TRANSCRIPT_MARKER in content
        or (
            count_timestamps(content) >= min_markers
            and count_speaker_lines(content) >= min_speakers
        )
        or count_standalone_timestamp_lines(content) >= DENSE_STANDALONE_TS_LINES
    )


def _lines(text):
    """One-based ranges count nonblank lines. Preserve wording, speaker and time exactly."""
    return [line for line in text.splitlines() if line.strip()]


_TIMES = re.compile(_TS)
_STAMP = rf"\[\s*{_TS}(?:\s*[-–—]\s*{_TS})?\s*\]"
_TIME_LINE = re.compile(rf"\[?\s*{_TS}(?:\s*[-–—]\s*{_TS})?\s*\]?")
_LABEL = re.compile(r"\*\*(?P<label>[^*\n]{1,300}?)(?::[ \t]*\*\*|\*\*[ \t]*:)[ \t]*(?P<words>.*)")
_WHOLE = re.compile(r"(?P<mark>\*{1,3}|_{1,3})(?P<body>[^*_\s](?:.*[^*_\s])?)(?P=mark)")
_TURN = re.compile(rf"(?P<stamp>{_STAMP}\s*)?(?P<name>[^:\[\]()\n]{{1,100}}?)\s*(?P<note>\([^()\n]{{1,200}}\))?: (?P<words>.+)")
_PLACEHOLDER = re.compile(r"(?i)speaker \d{1,3}")
_CITED = re.compile(r"(?i)(?<![^\W_])speaker \d{1,3}(?!\d)")
_META = re.compile(r"(?i)(?:date|time|duration|participants|attendees|invited|recordings?|sources?|provider|meeting|"
                   r"location|document|speakers|title|transcript)(?: \d{1,3})?")
_LINK = re.compile(r"\[[^\]\n]+\]\([^)\s]+\)")
# A provider's title, date, closing line and notice. Never a stretch of speech.
CONTEXT_LINES = 8
# A second account of speech the file already carries shares its wording: of each stretch of 40 words,
# at least this share of its three-word runs. Set from counts on real filings (release notes, 1.10.0): two
# recordings of one meeting shared half or more in 99 of 100 stretches, different meetings 31 percent or less.
SECOND_ACCOUNT_RUN, SECOND_ACCOUNT_WORDS, SECOND_ACCOUNT_PERCENT = 3, 40, 30
REVIEWED = ("source_context", "second_account", "saved_context", "split_turns", "speaker_names")


def _key(line):
    """What a line says apart from formatting: its speaker label, its time and its words.

    An export and a saved copy can write one turn as `**Ada: **Hello`, `**Ada:** Hello` or `Ada: Hello`, and
    one time as `### 00:05:00` or `00:05:00`. Only those marks, Markdown's backslash before punctuation,
    zero-width characters and runs of spaces are set aside. No name, time or word is."""
    text = re.sub("[\u200b\u200c\u200d\u2060\ufeff]", "", line).replace("\u00a0", " ")
    text = re.sub(r"\\([^\sA-Za-z0-9])", r"\1", text)
    text = re.sub(r"^[ \t]*#{1,6}[ \t]+", "", text).strip()
    label = _LABEL.fullmatch(text)
    whole = None if label else _WHOLE.fullmatch(text)
    text = f"{label['label']}: {label['words']}" if label else whole["body"] if whole else text
    return " ".join(text.split())


def _wordless(line):
    return not any(ch.isalnum() for ch in line)


def _turn(key):
    """The times, speaker, annotation and words of a turn. None for any other line."""
    found = _TURN.fullmatch(key)
    return found and (tuple(_TIMES.findall(found["stamp"] or "")), found["name"].strip(), found["note"] or "", found["words"])


def _join(above, below):
    """A time on its own line and the untimed turn under it, read as one timed turn."""
    turn = _turn(below)
    return (tuple(_TIMES.findall(above)),) + turn[1:] if _TIME_LINE.fullmatch(above) and turn and not turn[0] else None


def _label(theirs, mine, names):
    """1 when two turns have one speaker label. 2 when a numbered speaker carries its reviewed name. Otherwise 0."""
    if theirs[1:3] == mine[1:3]:
        return 1
    if theirs[2] or not _PLACEHOLDER.fullmatch(theirs[1]):
        return 0  # a name the recorder gave stays as given
    cited = [label.casefold() for label in _CITED.findall(mine[2])]
    # An annotation that cites a numbered speaker must cite this one. Otherwise the reviewed names decide.
    return 2 if (theirs[1].casefold() in cited if cited else mine[1] in names.get(theirs[1], ())) else 0


def _same(source, saved, names):
    """1 when the lines agree. 2 when only a numbered speaker carries its reviewed name. Otherwise 0."""
    if source == saved:
        return 1
    theirs, mine = source if isinstance(source, tuple) else _turn(source), _turn(saved)
    if not theirs or not mine or theirs[0] != mine[0] or theirs[3] != mine[3]:
        return 0
    return _label(theirs, mine, names)


def _differs(source, saved, names, joined=None):
    """Which part of two lines disagrees, for the reviewer. Never the text."""
    if _TIME_LINE.fullmatch(source) and _TIME_LINE.fullmatch(saved):
        return "the time"
    mine = _turn(saved)
    theirs = _turn(source) or (joined if mine and mine[0] else None)
    if not theirs or not mine:
        return "the line"
    time = "the time" + " (the saved line gives the start alone)" * (len(theirs[0]) == 2 and mine[0] == theirs[0][:1])
    return " and ".join(part for part, same in ((time, theirs[0] == mine[0]), ("the speaker label", _label(theirs, mine, names)),
                                                 ("the words", theirs[3] == mine[3])) if not same) or "the line"


def _cells(key):
    """Each cell of a table row, or the whole of any other line: its text, and what follows a time it starts with."""
    for cell in key.split("|"):
        text = _key(re.sub(r"^(?:\s*(?:[>+*-]|\d+[.)])[ \t]+)+", "", cell))
        timed = _TIME_LINE.match(text)
        yield text, (text[timed.end():].lstrip(" \t:–—-") if timed else None)


def _aside(key, speakers=None):
    """Whether a reviewer may set this line aside as context.

    In an export it is no turn, apart from a provider's own label such as Date. In the saved file, where
    `speakers` holds every speaker the filing knows, it is no turn of one of them. A line that starts with a
    time is speech, unless what follows introduces a source: under a provider's label such as Source, or
    with a link."""
    for text, after in _cells(key):
        turn = _turn(text if after is None else after)
        label = bool(turn and _META.fullmatch(turn[1]))
        if (turn and (not label if speakers is None else turn[1].casefold() in speakers)
                or after is not None and not (label or _LINK.search(after))):
            return False
    return True


def _given(keys):
    """Every time an export gives, as written: on a line of its own or in front of a turn."""
    return {time for key in keys for time in (_TIMES.findall(key) if _TIME_LINE.fullmatch(key) else (_turn(key) or ((),))[0])}


def _compared(key, speakers, spoken, given=()):
    """Whether a table row compares what the exports say. `spoken` holds each export's words, spaced, and `given`
    each export's times.

    A cell that starts with a time, or is a turn of a speaker in the filing, must quote an export: its
    words stand there in a row. A time alone says nothing, and any other cell is a note. The row needs
    one quotation, so a time beside a note of the filer's own is still no context. A row with no quotation
    compares the exports' clocks instead: each cell that holds a time alone gives a time of an export, digit
    for digit, and two of those cells give times of different exports."""
    quoted, cited = 0, []
    for text, after in _cells(key) if "|" in key else ():
        words = " ".join(_words(text if after is None else after))
        if words and any(f" {words} " in export for export in spoken):
            quoted += 1
        elif words and not _aside(text, speakers):
            return False
        elif after is not None and not words:
            cited.append({n for n, times in enumerate(given) if times.issuperset(_TIMES.findall(text))})
    return quoted > 0 or all(cited) and any(len(one | two) > 1 for at, one in enumerate(cited) for two in cited[at + 1:])


def _titles(keys, timed=False):
    """Lines above an export's speech that read as a turn only for their colon, such as a meeting's title.

    Each is an untimed line under a label that no other line of the export has. Above it stand only such
    lines, a provider's own lines and lines without a letter or digit. Zero-based positions. With `timed`,
    none unless the speech below starts with a time: where every turn carries one, a line without is no turn."""
    turns = [_turn(key) for key in keys]
    names = [turn[1].casefold() for turn in turns if turn]
    found = set()
    for at, (key, turn) in enumerate(zip(keys, turns)):
        if turn and not turn[0] and names.count(turn[1].casefold()) == 1 and not _aside(key):
            found.add(at)
        elif not (_wordless(key) or _aside(key)):
            return found if not timed or _TIME_LINE.match(key) else set()
    return set() if timed else found


def _part(theirs, mine, names, tail=False):
    """How a source turn and a saved line hold one turn in part, or how they do not, as words to print.

    One is the beginning or the end of the other, word for word and under one speaker. Returns the words of
    the saved line that the source turn holds too, as (first, end), then the source turn's words before
    them and after them. `tail` reads a saved line that could be either as the end. The time stays with
    the turn's beginning: a saved line that starts inside the turn may leave it out."""
    if not theirs or not mine:
        return "differ in the line"
    if not _label(theirs, mine, names):
        return "differ in the speaker label"
    a, b = theirs[3].split(), mine[3].split()
    short, more = (a, b) if len(a) < len(b) else (b, a)
    head, end = more[:len(short)] == short, more[len(more) - len(short):] == short
    if len(a) == len(b) or not (head or end):
        return "hold the same words" if a == b else "differ in the words"
    head = head and not (tail and end)
    if theirs[0] != mine[0] and (head or short is b and mine[0]):
        return "differ in the time"
    if short is a:
        return ((0, len(a)) if head else (len(b) - len(a), len(b))), [], []
    return (0, len(b)), ([] if head else a[:len(a) - len(b)]), (a[len(b):] if head else [])


# A mark where a saved line changes recordings: a word with no letter or digit, or one note in square brackets,
# in parentheses or in an HTML comment.
_MARK = r"(?:[*_]{0,3}(?:\[[^\[\]\n]{1,100}\]|\([^()\n]{1,100}\)|<!--[^\n]{1,100}?-->)[*_]{0,3}|[^\w\s]+)"
_MARKED = (re.compile(rf"(?P<mark>{_MARK})\s+(?P<rest>\S.*)"), re.compile(rf"(?P<rest>.*?\S)\s+(?P<mark>{_MARK})"))


def _cut(theirs, mine, names, tail=False):
    """`_part`, and for a saved turn that differs in the words, `_part` of its words without a mark where its recording
    changes. The mark stands at the cut: first on a saved line that holds the end of the turn, last on one that holds
    its beginning. It reads as no turn and gives no time. Returns the result and the saved words without the mark, or
    None where there is no mark."""
    part = _part(theirs, mine, names, tail)
    for end, form in enumerate(_MARKED if part == "differ in the words" else ()):
        found = form.fullmatch(mine[3])
        cut = found and not _TIMES.search(found["mark"]) and _aside(found["mark"].strip("*_[]()<>!-"))
        cut = cut and _part(theirs, mine[:3] + (found["rest"],), names, tail)
        if cut and not isinstance(cut, str) and cut[2 if end else 1]:
            return cut, found["rest"]
    return part, None


def _pairs(spans, size, name):
    """Reviewed line numbers: ascending inclusive [first, last] pairs inside the text."""
    last = 0
    for first, end in spans:
        if not last < first <= end <= size:
            return f"{name} needs ascending [first, last] line numbers inside the text"
        last = end
    return ""


def _letters(text):
    return re.findall(r"[^\W\d_]+", text.casefold())


def _words(key):
    turn = _turn(key)
    return _letters(turn[3] if turn else key)


def _shared(lines, reference, run=SECOND_ACCOUNT_RUN, size=SECOND_ACCOUNT_WORDS):
    """How much of one account another account also says, in every stretch of `size` words.

    `lines` holds (line number, key) in order and `reference` the other account's words. A stretch starts
    at each word, so no boundary can hide a passage. Returns [first line, last line, percent of the
    stretch's runs of `run` words that the reference holds] per stretch. Fewer words make one stretch."""
    words = [(number, word) for number, key in lines for word in _words(key)]
    if not words:
        return []
    width = min(run, len(words))
    known = set(zip(*(reference[n:] for n in range(width))))
    hits = [gram in known for gram in zip(*([word for _, word in words][n:] for n in range(width)))]
    span = min(size, len(words)) - width + 1  # the runs in one stretch
    total, found = sum(hits[:span]), []
    for begin in range(len(hits) - span + 1):
        total += hits[begin + span - 1] - hits[begin - 1] if begin else 0
        found.append([words[begin][0], words[begin + span + width - 2][0], 100 * total // span])
    return found


def _weak(stretches, percent=SECOND_ACCOUNT_PERCENT):
    """The lines of every stretch under `percent`, as [first line, last line] with touching stretches merged."""
    spans = []
    for first, last, share in stretches:
        if share < percent and spans and first <= spans[-1][1] + 1:
            spans[-1][1] = max(spans[-1][1], last)
        elif share < percent:
            spans.append([first, last])
    return spans


def _uncorroborated(account, reference):
    """The lines of a second account to carry instead, as [first, last] pairs, its lowest shared percent, and why.

    Fewer words than one stretch cannot be compared at all: a few words agree with any meeting."""
    stretches = _shared(account, reference)
    lowest = min((stretch[2] for stretch in stretches), default=0)
    count = sum(len(_words(key)) for _, key in account)
    if count < SECOND_ACCOUNT_WORDS:
        return _spans([number for number, _ in account]), lowest, (
            f"the second account has {count} word(s), too few to compare with the other exports (it takes "
            f"{SECOND_ACCOUNT_WORDS}). Carry those lines into the file")
    weak = _weak(stretches)
    return weak, lowest, (f"the second account shares too little wording with what the other exports carry in "
                          f"{len(weak)} place(s). Carry those lines into the file" if weak else "")


def _runs(words, run=SECOND_ACCOUNT_RUN):
    return list(zip(*(words[n:] for n in range(run))))


def _meets(edge, kept, run=SECOND_ACCOUNT_RUN):
    """Where the words one export alone holds beside a join agree with the saved words on that side.

    Both lists run away from the join. They agree when, read in order, they share `run` runs of `run`
    words, or every run the shorter one has: one run alone can be chance. Fewer words than a run agree
    when the saved words start with them. Returns how many words each holds before the first run they
    share, or None."""
    from difflib import SequenceMatcher
    if len(edge) < run:
        return (0, 0) if edge == kept[:len(edge)] else None
    a, b = _runs(edge, run), _runs(kept, run)
    blocks = SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    return blocks[0][:2] if b and sum(block.size for block in blocks) >= min(run, len(a), len(b)) else None


def _differences(account, reference, run=SECOND_ACCOUNT_RUN):
    """Each place where what one export alone holds and the lines other exports carry say something else.

    `account` holds (source line, word, stretch of lines) in order and `reference` (saved line, word). The
    words pair in order by runs of `run` words that both hold. Returns [first source line, last source
    line, source words, first saved line, last saved line, saved words] per place. A side with no words
    there names the lines either side of the place. Saved words the account never reaches, before its first
    agreement, after its last or between two of its stretches, are no difference. Also returns, for each
    source line and saved line that hold words of one such run, how many."""
    from difflib import SequenceMatcher
    mine, theirs = [item[1] for item in account], [item[1] for item in reference]

    def lines(items, first, end):
        first, end = (first, end - 1) if end > first else (max(first - 1, 0), min(first, len(items) - 1))
        return [items[first][0], items[end][0]] if items else [None, None]

    found, agree, here, there = [], {}, 0, None
    blocks = SequenceMatcher(None, _runs(mine, run), _runs(theirs, run), autojunk=False).get_matching_blocks()
    for i, j, size in blocks[:-1] + [(len(mine), 0, 0)]:
        skip = max(here - i, (there or 0) - j, 0) if size else 0
        if size and size + run - 1 <= skip:
            continue
        i, j = i + skip, j + skip if size else there or 0
        start = j if there is None else there
        if i > here or j > start and account[here - 1][2] == account[i][2]:
            beside = lines(reference, start, j) if size or there is not None else [None, None]  # nothing agrees
            found.append(lines(account, here, i) + [i - here] + beside + [j - start])
        here, there = i + size + run - 1 - skip, j + size + run - 1 - skip
        for at in range(here - i if size else 0):
            pair = account[i + at][0], reference[j + at][0]
            agree[pair] = agree.get(pair, 0) + 1
    return found, agree


def _voices(theirs, mine, shared, names, known):
    """Whether a second account's turn and the saved line that holds its words name two different speakers.

    `shared` counts the words they hold in one run: a run's worth, or every word of the shorter turn. A
    numbered speaker names no one until a reviewer has named it. A label the file does not have is reported
    once, on its own."""
    if (not theirs or not mine or _PLACEHOLDER.fullmatch(mine[1])
            or shared < min(SECOND_ACCOUNT_RUN, len(_letters(theirs[3])), len(_letters(mine[3])))):
        return False
    if _PLACEHOLDER.fullmatch(theirs[1]):
        return bool(names.get(theirs[1])) and not _label(theirs, mine, names)
    return theirs[1].casefold() in known and theirs[1].casefold() != mine[1].casefold()


SPEECH_HEADING = re.compile(
    r"(?im)^#{1,6}[ \t]+(?:📖[ \t]*)?(?:(?:full|verbatim|primary|gemini|plaud)[ \t]+){0,3}"
    r"(?:(?:transcript|conversation) from Google Meet|transcript(?: as returned)?"
    r"(?:[ \t]+(?:\([^\n]*\)|[-–—:][ \t]+[^\n]+))?)[ \t]*\r?$")
NOTES_HEADING = re.compile(
    r"(?im)^#{1,6}[ \t]+(?:📝[ \t]*)?(?:(?:ai[- ]generated|generated|tool|gemini|plaud|ai|source|recorder)[ \t]+){0,2}"
    r"(?:appendix|appendices|notes|summary)\b")
APPENDIX = re.compile(r"(?im)^#{1,6}[ \t]+(?:appendix|appendices|source notes|recorder notes|gemini notes)\b")
RECORDER_SECTION = re.compile(
    r"(?im)^(#{1,6})[ \t]+(opening|continuation) (?:from|captured by|recorded by) Plaud[ \t]*\r?$")


def _verbatim_passage(body, speech):
    """Include each recorder section in saved-line numbering, with its exact labels and times."""
    depth = len(speech[0].split()[0])
    before = list(NOTES_HEADING.finditer(body, 0, speech.start()))
    if any(len(m[0].split()[0]) < depth for m in before):
        return ""
    end = NOTES_HEADING.search(body, speech.end())
    stop = end.start() if end else len(body)
    sections = list(RECORDER_SECTION.finditer(body, 0, stop))
    parts = [speech]
    for section in sections:
        if len(section[1]) != depth:
            return ""
        if section[2].lower() == "opening" and section.start() < speech.start() and parts[0] is speech:
            if before and before[-1].start() > section.start():
                return ""
            parts.insert(0, section)
        elif section[2].lower() == "continuation" and section.start() > speech.start() and parts[-1] is speech:
            parts.append(section)
        else:
            return ""
    ends = [m.start() for m in parts[1:]] + [stop]
    chunks = [body[m.end():limit] for m, limit in zip(parts, ends)]
    return "\n".join(chunks) if all(chunk.strip() for chunk in chunks) else ""


def _reviewed_introduction(prefix, digest):
    """Bind the title, metadata and recording context to the original bytes. A digest cannot exempt speech."""
    if digest is not None and hashlib.sha256(prefix.encode("utf-8")).hexdigest() != digest:
        return False
    prose = []
    for raw in prefix.lstrip().splitlines()[1:]:
        line = raw.lstrip(" \t>").strip()
        if not line or re.match(r"(?i)^(?:[-*_]{3,}$|(?:\*\*)?(?:date|time|duration|participants|attendees|"
                                r"recordings?|sources?|provider|meeting|location|document|speakers|source snapshot):)", line):
            continue
        plain = line.strip("*_")
        if (not digest or count_speaker_lines(line) or count_standalone_timestamp_lines(line)
                or re.match(r"(?i)^(?:#|[-+*]\s|\d+[.)]\s|\[?\d{1,2}:\d\d|\[?speaker\b.*?:|"
                            r"[^:\n]{1,80}:(?:\*\*)?\s|(?:notes?|appendix|summary|highlights?|action items?|decisions?)\b)", plain)):
            return False
        prose.append(plain)
    return not prose or bool(re.search(r"(?i)\b(?:record\w*|captur\w*|speakers?|transcri\w*|sources?)\b", " ".join(prose)))


def _reviewed_passage(content, headings, introduction_sha256=None):
    """One title, then every reviewed level-two speech section in order, before any notes."""
    body = NOTES_HEADING.split(content, maxsplit=1)[0]
    if SPEECH_HEADING.search(body) or re.search(r"(?m)^[ \t]*(?:```|~~~|<!--|<details\b)", body):
        return ""
    marks = list(re.finditer(r"(?m)^[ \t]*#{1,6}(?=[ \t]|\r?$)[^\r\n]*", body))
    if (not marks or not marks[0][0].startswith("# ") or body[:marks[0].start()].strip()
            or [m[0] for m in marks[1:]] != headings):
        return ""
    if not _reviewed_introduction(body[:marks[1].start()], introduction_sha256):
        return ""
    chunks = []
    for mark, end in zip(marks[1:], [m.start() for m in marks[2:]] + [len(body)]):
        if (not re.search(r"(?i)(?:\b(?:session|call|opening|continuation|conversation|dialogue|transcript|verbatim)\b"
                          r"|^## (?:remainder|discussion) captured by \S)", mark[0])
                or re.search(r"(?i)\b(?:appendix|appendices|notes?|summar\w*|highlights?|minutes|decisions?|"
                             r"action items?|recap|agenda|analysis|excerpt\w*|paraphras\w*|edited|generated)\b", mark[0])):
            return ""
        chunk = body[mark.end():end]
        if not (count_timestamps(chunk) and count_speaker_lines(chunk)
                or count_standalone_timestamp_lines(chunk) >= DENSE_STANDALONE_TS_LINES):
            return ""
        chunks.append(chunk)
    return "\n".join(chunks)


def _passage(content, selection):
    """The saved verbatim section the check reads, or "" when the file has none it can read."""
    # An appendix can reproduce the complete original even if the filed conversation is empty.
    body = APPENDIX.split(content, maxsplit=1)[0]
    if selection:
        return _reviewed_passage(body, *selection)
    speech = SPEECH_HEADING.search(body)
    if not speech or SPEECH_HEADING.search(body, speech.end()):
        return ""
    return _verbatim_passage(body, speech)


def _match_source(content, theirs, covered, ranges, matched=None, selection=None, review=None, found=None):
    """Check this file's part of a filing. Only verbatim lines can discharge source lines.

    `theirs` holds the export's lines as keys. Returns "" or what the reviewer should look at. In `covered`
    1 marks a carried line, 3 reviewed context and 4 a reviewed second account. In `matched` 1 marks a
    saved line this export carries."""
    review = review or {}
    if not theirs:
        return "the export has no lines"
    if selection and ranges is None:
        return "reviewed sections need source_ranges on every row"
    if review.get("second_account") and matched is None:
        return "second_account needs the joint check with --also-source"
    passage = _passage(content, selection)
    mine = [_key(line) for line in _lines(passage)]
    if not mine:
        return "no verbatim section the check can read"
    if found is not None:
        found.update(saved=mine, context=review.get("saved_context") or [], names=review.get("speaker_names") or {})
    if matched is not None and not matched:
        matched.extend(bytearray(len(mine)))
    taken = bytearray(len(mine)) if matched is None else matched  # saved lines carried: by every export, or by this one alone
    if ranges is None:
        # A single, unambiguous contiguous portion needs no manual line numbers.
        text = "\n" + "\n".join(theirs) + "\n"
        piece = "\n" + "\n".join(mine) + "\n"
        # Only the joint check proves coverage of the rest of a longer saved conversation.
        inside = matched is not None and len(theirs) < len(mine)
        if inside:
            text, piece = piece, text
        pos = text.find(piece)
        if pos < 0 or pos != text.rfind(piece):
            return "no single placement of this export in the saved conversation. List source_ranges. --propose suggests them"
        at = text.count("\n", 0, pos) + 1
        ranges = [[1, len(theirs), at]] if inside else [[at, at + len(mine) - 1, 1]]
    shape = "source_ranges needs ascending [first source line, last source line, first saved line] triples inside both texts"
    if not isinstance(ranges, list) or len(ranges) > len(mine):
        return shape
    names = review.get("speaker_names") or {}
    last_source = last_saved = renamed = joined = 0
    carried, where, splits = [], {}, {}
    for span in ranges:
        if not isinstance(span, list) or len(span) != 3 or not all(type(n) is int for n in span):
            return shape
        first, last, at = span
        if not (last_source < first <= last <= len(theirs) and last_saved < at <= len(mine)):
            return shape
        if any(covered[first-1:last]):
            return f"a source line from {first} to {last} is already accounted for"
        line, to = first, at
        while line <= last:
            if to > len(mine):
                return shape
            kind, step, both = _same(theirs[line-1], mine[to-1], names), 1, None
            if not kind and line < last:
                # A recorder can put a turn's time on the line above it. One saved line may carry both.
                both = _join(theirs[line-1], theirs[line])
                kind, step = (_same(both, mine[to-1], names), 2) if both else (0, 1)
            if not kind:
                return f"source line {line} and saved line {to} differ in " + _differs(theirs[line-1], mine[to-1], names, both)
            where[line-1] = where[line+step-2] = to - 1
            renamed, joined, line, to = renamed + (kind == 2), joined + (step == 2), line + step, to + 1
        covered[first-1:last] = b"\x01" * (last - first + 1)
        taken[at-1:to-1] = b"\x01" * (to - at)
        carried.append([at - 1, to - 1])
        last_source, last_saved = last, to - 1
    last, marks, timed = (0, 0), {}, {}
    for line, to in review.get("split_turns") or []:
        # A turn that a recording starts or stops inside, or that two saved lines share.
        if not (0 < line <= len(theirs) and last[0] <= line and last[1] < to <= len(mine)):
            return "split_turns needs ascending [source line, saved line] pairs inside both texts"
        parts = splits.setdefault(line - 1, [])
        if covered[line-1] != (5 if parts else 0) or len(parts) > 1 or taken[to-1]:
            return f"split_turns lists source line {line} or saved line {to}, which is already accounted for"
        above = _join(theirs[line-2], theirs[line-1]) if line > 1 and covered[line-2] in (0, 5) else None
        part, bare = _cut(above or _turn(theirs[line-1]), _turn(mine[to-1]), names, tail=bool(parts))
        if isinstance(part, str):
            return f"split_turns lists source line {line} and saved line {to}, which {part}"
        if bare is not None:  # the saved line as the joint check reads it: its mark set apart
            marks[to - 1] = mine[to-1][:len(mine[to-1]) - len(_turn(mine[to-1])[3])] + bare
        span, before, after = part
        if parts:
            # The end of a turn whose beginning another saved line holds. Together they hold it once.
            left = len(parts[0]["after"]) - (span[1] - span[0])
            if not parts[0]["after"] or not before or left:
                return f"split_turns lists source line {line} twice, and its two saved lines " + (
                    "are not its beginning and its end" if not parts[0]["after"] or not before else
                    f"leave out {left} word(s) of it" if left > 0 else f"hold {-left} word(s) of it twice")
            parts[0]["after"], before = [], []
        parts.append(dict(to=to - 1, span=span, before=before, after=after))
        timed[line - 1] = timed.get(line - 1) or (above or _turn(theirs[line-1]))[0] in ((), _turn(mine[to-1])[0])
        covered[line-1] = 5
        if above:
            covered[line-2] = 5
            joined += bool(_turn(mine[to-1])[0])
        last = (line, to)
    for at, parts in splits.items() if matched is None else ():
        # Alone, an export shows only what it places itself: every word of a turn held in part, and its time, must be
        # on the saved lines it lists.
        left = sum(len(part["before"]) + len(part["after"]) for part in parts)
        if left or not timed[at]:
            return (f"split_turns lists source line {at + 1}, and " + (f"{left} word(s) of it are on no saved line it lists: they need"
                    if left else "no saved line it lists gives its time: that needs") + " the joint check with --also-source")
    # Each line the export places, carried or held in part, stands in the file in the export's own order.
    placed = sorted([*where.items(), *((at, part["to"]) for at, parts in splits.items() for part in parts)])
    wrong = next(((a, b) for a, b in zip(placed, placed[1:]) if b[1] < a[1]), None)
    if wrong:
        return (f"source lines {wrong[0][0] + 1} and {wrong[1][0] + 1} stand at saved lines {wrong[0][1] + 1} and "
                f"{wrong[1][1] + 1}, out of the export's order")
    titles = _titles(theirs) if review.get("source_context") else ()
    for name, mark in (("source_context", 3), ("second_account", 4)):
        spans = review.get(name) or []
        problem = _pairs(spans, len(theirs), name)
        if problem:
            return problem
        for first, last in spans:
            if any(covered[first-1:last]):
                return f"{name} lists a source line from {first} to {last} that is already accounted for"
            if mark == 3 and not all(_wordless(key) or _aside(key) or at in titles
                                     for at, key in enumerate(theirs[first-1:last], first - 1)):
                return f"source_context lists a turn or a time from source line {first} to {last}"
            covered[first-1:last] = bytes([mark]) * (last - first + 1)
    if found is not None:
        found.update(carried=carried, renamed=renamed, joined=joined, where=where, splits=splits, marks=marks,
                     aside=review.get("source_context") or [])
    if not (count_timestamps(passage) and count_speaker_lines(passage)
            or count_standalone_timestamp_lines(passage) >= DENSE_STANDALONE_TS_LINES):
        return "the saved conversation needs times with speaker lines, or a running transcript"
    return ""


MAX_FILE_BYTES = 16 * 1024 * 1024


def read_exact(path: Path) -> bytes:
    """The exact bytes of one regular file, opened without following a symlink and checked
    unchanged across the read, so a stale neighbor or an alias cannot stand in for it."""
    path = Path(os.path.abspath(path))
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_FILE_BYTES:
            raise ValueError(f"not a bounded regular file: {path.name}")
        chunks, size = [], 0
        while True:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise ValueError(f"file grew past the bound while read: {path.name}")
        after = os.fstat(fd)
        if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns) or size != before.st_size:
            raise ValueError(f"file changed while read: {path.name}")
    finally:
        os.close(fd)
    return b"".join(chunks)


def saved_file_hashes(manifest, *, sections=None, source_sha256=None, draft=False):
    """Read the unique, absolute paths and digests recorded at filing. A draft has no line numbers yet."""
    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError("duplicate saved manifest key")
        return dict(items)

    rows = json.loads(read_exact(Path(manifest)), object_pairs_hook=unique)
    if not isinstance(rows, list) or not 0 < len(rows) <= 10000:
        raise ValueError("saved manifest must be a nonempty bounded list")
    expected, ranges = {}, {}
    for row in rows:
        path, digest = row["path"], row["sha256"]
        if not isinstance(path, str) or not Path(path).is_absolute():
            raise ValueError("saved manifest paths must be absolute")
        path = os.path.abspath(path)
        if path in expected or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("saved manifest needs one SHA-256 per unique path")
        expected[path] = digest
        names = row.get("primary_sections")
        for key in REVIEWED[:4]:
            if key in row and not (isinstance(row[key], list) and len(row[key]) <= 10000 and all(
                    isinstance(span, list) and len(span) == 2 and all(type(n) is int for n in span) for span in row[key])):
                raise ValueError(f"{key} needs " + ("[source line, saved line] pairs" if key == "split_turns" else
                                                    "[first, last] line-number pairs"))
        given = row.get("speaker_names", {})
        if not isinstance(given, dict) or len(given) > 100 or not all(
                isinstance(label, str) and _PLACEHOLDER.fullmatch(label) and isinstance(people, list) and 0 < len(people) <= 8
                and all(isinstance(name, str) and name.strip() == name != "" for name in people) for label, people in given.items()):
            raise ValueError("speaker_names lists the reviewed names of each numbered speaker, such as Speaker 2")
        if "primary_sections" in row:
            wrong = ("the joint check with --also-source" if sections is None or not source_sha256 else
                     "source_sha256 equal to the SHA-256 of this row's export" if row.get("source_sha256") != source_sha256 else
                     "source_ranges, or for an export with no speech an empty list beside source_context, "
                     "second_account or split_turns"
                     if not (draft or isinstance(row.get("source_ranges"), list) and any(
                         row.get(key) for key in ("source_ranges", "source_context", "second_account", "split_turns"))) else
                     "two to 32 distinct ## headings" if not isinstance(names, list) or not 2 <= len(names) <= 32
                     or not all(isinstance(s, str) and re.fullmatch(r"## [^\r\n]+", s) for s in names)
                     or len(set(names)) != len(names) else "")
            if wrong:
                raise ValueError(f"primary_sections needs {wrong}")
        intro = row.get("introduction_sha256")
        if "introduction_sha256" in row and (not names or not isinstance(intro, str) or not re.fullmatch(r"[0-9a-f]{64}", intro)):
            raise ValueError("introduction_sha256 requires reviewed sections and an exact digest")
        if sections is not None:
            selection = (names, intro) if names else None
            previous, exports = sections.setdefault(path, (selection, set()))
            if previous != selection:
                raise ValueError("source manifests disagree on the reviewed primary sections")
            if names and (draft or row["source_ranges"] or row.get("split_turns")):
                exports.add(source_sha256)  # an export that carries no speech into the file is no second recording
        reviewed = {key: row[key] for key in REVIEWED if key in row}
        if reviewed:
            # The filing keeps what the reviewer set aside together with the ranges it belongs to.
            ranges[path] = dict(reviewed, **({"source_ranges": row["source_ranges"]} if "source_ranges" in row else {}))
        elif "source_ranges" in row:
            ranges[path] = row["source_ranges"]
    return expected, ranges


def audit_files(
    paths,
    min_markers=5,
    min_speakers=10,
    no_skip=True,
    *,
    strict=True,
    expected_hashes=None,
    source_transcript=None,
    source_ranges=None,
    saved_coverage=None,
    sections=None,
    detail=None,
):
    """Verify exactly this saved set; no glob, prefix skip, or stale neighbor can substitute."""
    results = []
    normalized = [Path(os.path.abspath(p)) for p in paths]
    if (
        not normalized
        or len(normalized) > 10000
        or len(set(normalized)) != len(normalized)
    ):
        raise ValueError("exact saved files must be a nonempty bounded unique list")
    primary = _lines(redact_image_keys(source_transcript)) if source_transcript is not None else None
    theirs = [_key(line) for line in primary or []]
    covered = bytearray(len(theirs))
    ranges = {} if source_ranges is None else source_ranges
    if not isinstance(ranges, dict) or ranges.keys() - {str(p) for p in normalized}:
        raise ValueError("source ranges must belong to the reviewed files")
    for path in sorted(normalized):
        size_kb = round(path.stat().st_size / 1024, 1)
        # Skip prefix-based exclusions unless --no-skip
        if not no_skip and path.name.startswith(SKIP_PREFIXES):
            results.append(
                {
                    "file": path.name,
                    "timestamps": 0,
                    "speakers": 0,
                    "has_transcript_heading": False,
                    "size_kb": size_kb,
                    "status": "SKIPPED",
                }
            )
            continue

        if strict:
            # Exact bytes of one regular file, no alias, unchanged while read.
            payload = read_exact(path)
            content = payload.decode("utf-8")
            if expected_hashes is not None and hashlib.sha256(
                payload
            ).hexdigest() != expected_hashes.get(str(path)):
                raise ValueError(f"newly saved file digest mismatch: {path.name}")
        else:
            try:
                content = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                content = ""

        # Explicit marker for source-Doc-has-no-transcript meetings
        if NO_SOURCE_TRANSCRIPT_MARKER in content and primary is None:
            results.append(
                {
                    "file": path.name,
                    "timestamps": count_timestamps(content),
                    "speakers": count_speaker_lines(content),
                    "has_transcript_heading": has_transcript_section_heading(content),
                    "size_kb": size_kb,
                    "status": "OK (no-source-transcript)",
                }
            )
            continue

        timestamps = count_timestamps(content)
        speakers = count_speaker_lines(content)
        standalone = count_standalone_timestamp_lines(content)
        has_heading = has_transcript_section_heading(content)
        # Diarized case: enough timestamps AND enough speaker lines (Gemini or Plaud, incl. [t-t] range form).
        # Undiarized case: enough standalone-timestamp lines (running transcript with no speaker labels).
        # A Details-SUMMARY passes neither — it has few speaker lines and ~0 standalone-timestamp lines,
        # even when it carries many inline timestamps and a misleading "Verbatim transcript" heading.
        problem = ""
        if primary is None:
            ok = content_complete(content, min_markers, min_speakers)
        else:
            entry = ranges.get(str(path))
            review = entry if isinstance(entry, dict) else {}
            spans = None if str(path) not in ranges or (review and "source_ranges" not in review) else (
                review["source_ranges"] if review else entry) or []
            matched = saved_coverage.setdefault(path, bytearray()) if saved_coverage is not None else None
            found = detail.setdefault(path, {}) if detail is not None else None
            problem = ("the file is marked as having no source transcript" if NO_SOURCE_TRANSCRIPT_MARKER in content else
                       "several files need the saved manifest" if expected_hashes is None and len(normalized) != 1 else
                       _match_source(content, theirs, covered, spans, matched,
                                     sections[str(path)][0] if sections else None, review, found))
            ok = not problem
        results.append(
            {
                "file": path.name,
                "timestamps": timestamps,
                "speakers": speakers,
                "standalone_ts_lines": standalone,
                "has_transcript_heading": has_heading,
                "size_kb": size_kb,
                "status": "OK" if ok else "INCOMPLETE",
                "keyed_image_links": len(KEYED_IMAGE.findall(content)),
            }
        )
        if not ok:
            results[-1]["reason"] = problem or "below the structural thresholds. Check the exact file with --source-transcript"
        elif primary is not None and saved_coverage is None and review.get("split_turns"):
            results[-1]["split_turns"] = len(review["split_turns"])  # saved lines that hold a turn in part
    if primary is not None:
        for index, line in enumerate(primary):
            if not covered[index] and _wordless(line):
                covered[index] = 2  # no letter or digit: nothing spoken, named or timed
        left = covered.count(0)
        problem = (f"{left} source line(s) unaccounted for. The saved set does not cover the full source transcript"
                   if left or not covered else
                   f"source_context lists more than {CONTEXT_LINES} lines" if covered.count(3) > CONTEXT_LINES else "")
        for result in results if problem else ():
            result["reason"] = result.get("reason") if result["status"] == "INCOMPLETE" and result.get("reason") else problem
            result["status"] = "INCOMPLETE"
        if detail is not None:
            detail[None] = dict(keys=theirs, covered=covered)
    return results


def _audit_sources(pairs):
    """A source line belongs to one saved interval. Several recordings can support one saved line."""
    if not 2 <= len(pairs) <= 32:
        raise ValueError("a combined check requires two to 32 source transcripts")
    seen = set()
    hashes, coverage, results, sections = {}, {}, {}, {}
    failed, problems, details = {}, {}, []
    for number, (source, manifest) in enumerate(pairs, 1):
        path = Path(source)
        info = path.stat()
        identity = info.st_dev, info.st_ino
        if identity in seen:
            raise ValueError("each source transcript must be a distinct file")
        seen.add(identity)
        export = read_exact(path)
        expected, ranges = saved_file_hashes(manifest, sections=sections, source_sha256=hashlib.sha256(export).hexdigest())
        for name, digest in expected.items():
            if hashes.setdefault(name, digest) != digest:
                raise ValueError("source manifests disagree on the saved file digest")
        if len(hashes) > 10000:
            raise ValueError("too many saved files across source manifests")
        paths = sorted(map(Path, expected))
        details.append({})
        rows = audit_files(paths, expected_hashes=expected, source_ranges=ranges, source_transcript=export.decode("utf-8"),
                           saved_coverage=coverage, sections=sections, detail=details[-1])
        for saved, row in zip(paths, rows):
            if row["status"] == "INCOMPLETE":
                failed.setdefault(saved, []).append(number)
                problems.setdefault(saved, []).append(f"source {number}: {row.get('reason', 'check this export')}")
            if saved not in results or row["status"] == "INCOMPLETE":
                results[saved] = row

    def fail(saved, number, text):
        if number not in failed.setdefault(saved, []):
            failed[saved].append(number)
        problems.setdefault(saved, []).append(f"source {number}: {text}")
        results[saved]["status"] = "INCOMPLETE"

    from bisect import bisect_left, bisect_right
    unplaced = {saved: set(numbers) for saved, numbers in failed.items()}
    files = [(number, saved, info) for number, detail in enumerate(details, 1)
             for saved, info in detail.items() if saved is not None and "saved" in info]
    lines, marked = {saved: list(info["saved"]) for _, saved, info in files}, {}
    for number, saved, info in files:
        for to, key in info.get("marks", {}).items():  # words are read without the mark where a recording changes
            lines[saved][to] = key
            marked.setdefault(saved, {})[to] = number
    carriers = {saved: [set() for _ in keys] for saved, keys in lines.items()}
    for number, saved, info in files:
        for begin, stop in info.get("carried", ()):
            for at in range(begin, stop):
                carriers[saved][at].add(number)
    # Every speaker the filing knows: in an export, in a reviewed name, on a carried line. A line of an
    # export that its reviewer set aside as context is no one's turn.
    speakers = {turn[1].casefold() for detail in details
                for key, mark in zip(detail[None]["keys"], detail[None]["covered"]) if mark != 3
                for turn in [_turn(key)] if turn}
    for _, _, info in files:
        speakers.update(name.casefold() for people in info["names"].values() for name in people)
        speakers.update(turn[1].casefold() for begin, stop in info.get("carried", ())
                        for key in info["saved"][begin:stop] for turn in [_turn(key)] if turn)
    for number, saved, info in files:
        # A line above an export's speech passes as a title only while its label speaks nowhere in the filing.
        # Read once the other exports are placed: an export that is not has no context lines set aside yet.
        for first, last in () if any(numbers - {number} for numbers in unplaced.values()) else info.get("aside", ()):
            if any(turn and not _aside(key) and turn[1].casefold() in speakers
                   for key in details[number-1][None]["keys"][first-1:last] for turn in [_turn(key)]):
                fail(saved, number, f"source_context lists a turn or a time from source line {first} to {last}")
    spoken = [" " + " ".join(word for key in detail[None]["keys"] for word in _words(key)) + " " for detail in details]
    given = [_given(detail[None]["keys"]) for detail in details]
    for number, saved, info in files:
        marks, spans = coverage[saved], info["context"]
        problem = _pairs(spans, len(marks), "saved_context")
        for first, last in () if problem else spans:
            if 1 in marks[first-1:last]:
                problem = f"saved_context lists a carried line from saved line {first} to {last}"
            elif not all(_wordless(key) or _aside(key, speakers) or _compared(key, speakers, spoken, given)
                         for key in info["saved"][first-1:last]):
                problem = f"saved_context lists a time, or a turn of a speaker in this filing, from saved line {first} to {last}"
            else:
                marks[first-1:last] = b"\x03" * (last - first + 1)
        if problem:
            fail(saved, number, problem)
    # A saved line that exports hold in part is carried when their parts cover it, and where two parts
    # meet they share words: a run that both recordings hold is the evidence that the line is one stretch.
    for saved, keys in lines.items():
        held = {}
        for number, name, info in files:
            for part in [part for parts in info.get("splits", {}).values() for part in parts] if name == saved else ():
                held.setdefault(part["to"], []).append((part["span"], number))
        for to, spans in sorted(held.items()):
            if to in marked.get(saved, {}) and (len(spans) > 1 or coverage[saved][to] == 1):
                fail(saved, marked[saved][to], f"saved line {to + 1} has a mark where the recording changes, and another export holds it")
                continue
            size, end, text = len(_turn(keys[to])[3].split()), 0, ""
            if coverage[saved][to] == 1:
                spans = [((0, size), spans[0][1])]  # another export carries the whole line
            for (first, stop), number in sorted(spans):
                if text or stop <= end:
                    continue
                if first > end:
                    text = f"saved line {to + 1} holds {first - end} word(s) that no export carries"
                elif first and end - first < SECOND_ACCOUNT_RUN:
                    text = f"saved line {to + 1} joins two recordings on fewer than {SECOND_ACCOUNT_RUN} words that both hold"
                end = stop
            if text or end < size:
                fail(saved, number, text or f"saved line {to + 1} holds {size - end} word(s) that no export carries")
            else:
                coverage[saved][to] = 1
                carriers[saved][to].update(number for _, number in spans)
    # Every word of the carried lines of each file, in order, and the line each stands on.
    flat = {saved: [(at, word) for at, key in enumerate(keys) if coverage[saved][at] == 1 for word in _words(key)]
            for saved, keys in lines.items()}
    starts = {saved: [at for at, _ in words] for saved, words in flat.items()}
    flat = {saved: [word for _, word in words] for saved, words in flat.items()}
    shared, differences, attributed = {}, {}, {}
    for number, detail in enumerate(details, 1):
        source = detail[None]
        mine = [saved for saved in detail if saved is not None and "saved" in detail[saved]]
        place = {at: (saved, to) for saved in mine for at, to in detail[saved].get("where", {}).items()}
        events = []  # in the export's own order: a word it alone holds, or the saved words it carries
        for at, key in enumerate(source["keys"]):
            if source["covered"][at] == 4:
                events += [(at + 1, word) for word in _words(key)]
            elif at in place:
                saved, to = place[at]
                events.append((saved, to, bisect_left(starts[saved], to), bisect_right(starts[saved], to), 2))
            for saved, part in [(saved, part) for saved in mine for part in detail[saved].get("splits", {}).get(at, ())]:
                base, tokens = bisect_left(starts[saved], part["to"]), _turn(lines[saved][part["to"]])[3].split()
                events += [(at + 1, word) for word in _letters(" ".join(part["before"]))]
                events.append((saved, part["to"], base + len(_letters(" ".join(tokens[:part["span"][0]]))),
                               base + len(_letters(" ".join(tokens[:part["span"][1]]))), 0))
                events += [(at + 1, word) for word in _letters(" ".join(part["after"]))]
        account = [(at + 1, key) for at, key in enumerate(source["keys"]) if source["covered"][at] == 4]
        if (not account and all(len(event) > 2 for event in events)
                or any(unplaced.get(saved, set()) - {number} for saved in detail if saved is not None)):
            continue  # compared once the other exports are placed: the lines they carry are the reference
        # Only a line another export carries can stand for this one. Its own lines cannot.
        reference = [((saved, at), word) for saved in sorted(lines) for at, key in enumerate(lines[saved])
                     if carriers[saved][at] - {number} for word in _words(key)]
        if account:
            weak, shared[number], text = _uncorroborated(account, [word for _, word in reference])
            for saved in [name for name in detail if name is not None] if text else ():
                fail(saved, number, text)
                results[saved].setdefault("uncorroborated_source_ranges", {})[str(number)] = weak[:10]
        runs = []  # each stretch of words it alone holds, with the saved words it carries just before and just after
        for at, event in enumerate(events):
            if len(event) == 2:
                if not at or len(events[at-1]) > 2:
                    runs.append([[], events[at-1] if at else None, None])
                runs[-1][0].append(event + (len(runs),))
            elif at and len(events[at-1]) == 2:
                runs[-1][2] = event
        # Beside a join, the words an export alone holds are the words the file holds on that side. Where
        # a reviewer cut a turn they agree from the first word: a word the export holds first is missing
        # from the file, and words the file holds first cannot repeat the words across the cut. Between
        # whole lines the export may hold two words first: more are missing.
        settled = set()  # a stretch too short for a run of words, which are the file's words beside it
        for index, (words, before, after) in enumerate(runs, 1):
            for piece in (before, after):
                if not piece or coverage[piece[0]][piece[1]] != 1:
                    continue
                saved, to, low, high, slack = piece
                ahead, said = piece is before, flat[saved]
                edge = [word for _, word, _ in (words if ahead else words[::-1])]
                kept = said[high:high + 40] if ahead else said[max(low - 40, 0):low][::-1]
                met = _meets(edge[:40], kept)
                if met and len(edge) < SECOND_ACCOUNT_RUN:
                    settled.add(index)
                side, line = "after" if ahead else "before", (words[0] if ahead else words[-1])[0]
                # No agreement at a cut: the rest of the cut turn is in no line there.
                more = met[0] - met[1] if met else 0 if slack else sum(item[0] == line for item in words)
                if more > slack:
                    fail(saved, number, f"source line {line} holds {more} word(s) {side} saved line {to + 1} "
                                        "that the file does not carry there")
                elif more < 0 and not slack:
                    again = kept[:met[1]] if ahead else kept[:met[1]][::-1]
                    across = said[max(high - 40, 0):high] if ahead else said[low:low + 40]
                    if (set(_runs(again)) & set(_runs(across)) if len(again) >= SECOND_ACCOUNT_RUN else
                            again == (across[-len(again):] if ahead else across[:len(again)])):
                        fail(saved, number, f"the file holds {-more} word(s) {side} saved line {to + 1} that repeat the "
                                            f"words across the cut, and source line {line} does not hold them there")
        places, agree = _differences([word for words, _, _ in runs for word in words if word[2] not in settled], reference)
        for a, b, size, first, last, held in places:
            differences.setdefault(first[0] if first else mine[0], []).append(dict(
                source=number, source_lines=[a, b], source_words=size,
                saved_lines=[first[1] + 1, last[1] + 1] if first else None, saved_words=held))
        # A name the recorder gave that no carried line has: another spelling, or another person.
        voices = {turn[1].casefold() for saved in mine for at, key in enumerate(lines[saved])
                  if coverage[saved][at] == 1 for turn in [_turn(key)] if turn}
        voices.update(name.casefold() for saved in mine for people in detail[saved]["names"].values() for name in people)
        new = {}
        for at, key in account:
            turn = _turn(key)
            if turn and not _PLACEHOLDER.fullmatch(turn[1]) and turn[1].casefold() not in voices:
                new.setdefault(turn[1].casefold(), at)
        for saved in mine if new else ():
            results[saved].setdefault("second_account_labels_not_in_the_file", {})[str(number)] = sorted(new.values())
        # A turn the account gives to one speaker, on words the file gives to another.
        for (line, (saved, to)), size in sorted(agree.items()):
            if _voices(_turn(source["keys"][line-1]), _turn(lines[saved][to]), size,
                       detail.get(saved, {}).get("names", {}), voices):
                attributed.setdefault(saved, []).append(dict(source=number, source_line=line, saved_line=to + 1))
    for saved, row in results.items():
        selection, exports = sections[str(saved)]
        if selection:
            if len(exports) < 2:
                raise ValueError("reviewed sections need at least two distinct exports that carry speech")
            row["reviewed_sections"] = len(selection[0])
        if saved in failed:
            row["failed_sources"] = sorted(failed[saved])
            row["reason"] = ". ".join(dict.fromkeys(problems[saved]))
        marks = coverage[saved]
        mine = [info for _, name, info in files if name == saved]
        for at, key in enumerate(mine[0]["saved"] if mine and len(mine[0]["saved"]) == len(marks) else ()):
            if not marks[at] and _wordless(key):
                marks[at] = 2  # no letter or digit: nothing spoken, named or timed
        row["accounting"] = dict(
            saved_lines=len(marks), carried=marks.count(1), context=marks.count(3), wordless=marks.count(2),
            renamed_speakers=sum(info.get("renamed", 0) for info in mine),
            joined_time_lines=sum(info.get("joined", 0) for info in mine),
            split_turns=len({part["to"] for info in mine for parts in info.get("splits", {}).values() for part in parts}),
            switch_marks=len(marked.get(saved, {})),
            comparison_rows=sum(marks[at] == 3 and not _aside(key, speakers) for at, key in enumerate(lines.get(saved, ()))),
            sources=[dict(source=number, lines=len(detail[None]["covered"]), carried=detail[None]["covered"].count(1),
                          context=detail[None]["covered"].count(3), second_account=detail[None]["covered"].count(4),
                          wordless=detail[None]["covered"].count(2), lowest_shared_percent=shared.get(number),
                          **({"held_in_part": detail[None]["covered"].count(5)} if 5 in detail[None]["covered"] else {}))
                     for number, detail in enumerate(details, 1) if saved in detail])
        for name, found in (("second_account_differences", differences.get(saved)), ("second_account_speakers", attributed.get(saved))):
            if found:
                row[name] = dict(places=len(found), listed=found[:20])
        missing = marks.count(0)
        if missing:
            from itertools import islice
            gaps = re.finditer(b"\x00+", marks)
            row.update(status="INCOMPLETE", unmatched_saved_lines=missing,
                       unmatched_saved_ranges=[[m.start() + 1, m.end()] for m in islice(gaps, 10)])
            row.setdefault("reason", f"{missing} saved verbatim line(s) unmatched across the supplied sources")
    return [results[path] for path in sorted(results)]


def _spans(numbers):
    """Ascending line numbers as inclusive [first, last] pairs."""
    spans = []
    for number in numbers:
        if spans and spans[-1][1] == number - 1:
            spans[-1][1] = number
        else:
            spans.append([number, number])
    return spans


def _spread(values):
    """How a list of percentages is spread, for choosing a threshold. None when there is nothing to measure."""
    ordered = sorted(values)
    pick = lambda share: ordered[int(share * (len(ordered) - 1))]
    return dict(stretches=len(ordered), lowest=ordered[0], first=pick(0.01), fifth=pick(0.05), tenth=pick(0.1),
                middle=pick(0.5), ninetieth=pick(0.9), ninety_fifth=pick(0.95), ninety_ninth=pick(0.99),
                highest=ordered[-1]) if ordered else None


def propose(pairs, controls=(), readings=False):
    """Line numbers for a reviewer to check against the originals and copy into the manifests.

    It verifies nothing and records nothing. Turns pair in order by their words, so a numbered speaker
    meets the name the saved file gives, and a time on the line above meets the saved turn that carries it.
    What it cannot place is listed by line number for the reviewer. `counts` holds numbers only."""
    from collections import Counter
    from difflib import SequenceMatcher
    if not 1 <= len(pairs) <= 32:
        raise ValueError("a proposal takes one to 32 source transcripts")
    sections, digests, sources = {}, {}, []
    for source, manifest in pairs:
        export = read_exact(Path(source))
        expected, _ = saved_file_hashes(manifest, sections=sections, source_sha256=hashlib.sha256(export).hexdigest(), draft=True)
        for name, digest in expected.items():
            if digests.setdefault(name, digest) != digest:
                raise ValueError("source manifests disagree on the saved file digest")
        sources.append(([_key(line) for line in _lines(redact_image_keys(export.decode("utf-8")))], sorted(expected)))
    saved = {}
    for name in sorted(digests):
        payload = read_exact(Path(name))
        if hashlib.sha256(payload).hexdigest() != digests[name]:
            raise ValueError(f"newly saved file digest mismatch: {Path(name).name}")
        saved[name] = [_key(line) for line in _lines(_passage(payload.decode("utf-8"), sections[name][0]))]
        if not saved[name]:
            raise ValueError(f"no verbatim section the check can read: {Path(name).name}")

    def loose(key):
        turn = _turn(key)
        return turn[3] if turn else "\0" + key  # a turn pairs by its words, any other line by all of it

    carriers = {name: [set() for _ in lines] for name, lines in saved.items()}
    plans = []
    for number, (theirs, names) in enumerate(sources, 1):
        state, where, rows, tally, disputed, rests = bytearray(len(theirs)), {}, {}, Counter(), [], {}
        for name in names:
            mine, ranges, ends, people, splits = saved[name], [], [], {}, []
            left = [None if state[at] else loose(key) for at, key in enumerate(theirs)]
            matcher = SequenceMatcher(None, left, [loose(key) for key in mine], autojunk=False)
            for i, j, size in matcher.get_matching_blocks():
                for at, to in zip(range(i, i + size), range(j, j + size)):
                    kind, first, a, b = _same(theirs[at], mine[to], {}), at, _turn(theirs[at]), _turn(mine[to])
                    if not kind and a and b:
                        above = _join(theirs[at-1], theirs[at]) if at and not state[at-1] and not a[0] and b[0] else None
                        if above and above[0] == b[0]:
                            a, first = above, at - 1
                        if a[0] != b[0]:
                            tally["time_added" if not a[0] else "time_removed" if not b[0] else "time_changed"] += 1
                            tally["time_added_is_the_start_of_the_time_above"] += bool(above and above[0][:1] == b[0])
                        elif a[1:3] == b[1:3]:
                            kind = 1
                        elif a[2] or not _PLACEHOLDER.fullmatch(a[1]):
                            tally["named_speaker_differs"] += 1
                        elif _CITED.search(b[2]) and not _label(a, b, {}):
                            tally["saved_label_cites_another_numbered_speaker"] += 1
                        elif not (a[0] or size > 1):
                            tally["numbered_speaker_on_a_lone_untimed_line"] += 1
                        else:
                            kind = 2
                            if not _label(a, b, {}) and b[1] not in people.setdefault(a[1], []):
                                people[a[1]].append(b[1])
                    if not kind:
                        disputed.append((at, name, to))
                        continue
                    tally["renamed"] += kind == 2
                    tally["joined_time_lines"] += first != at
                    for line in range(first, at + 1):
                        state[line], where[line] = 1, (name, to)
                    carriers[name][to].add(number)
                    if ranges and ranges[-1][1] == first and ends[-1] == to:
                        ranges[-1][1], ends[-1] = at + 1, to + 1
                    else:
                        ranges.append([first + 1, at + 1, to + 1])
                        ends.append(to + 1)
            for tag, i1, i2, j1, j2 in matcher.get_opcodes():
                # A turn held in part is the first or the last turn of a stretch that pairs with nothing.
                ours, held = [at for at in range(i1, i2) if _turn(theirs[at])], [to for to in range(j1, j2) if _turn(mine[to])]
                for at, to in sorted({(ours[0], held[0]), (ours[-1], held[-1])}) if tag == "replace" and ours and held else ():
                    above = _join(theirs[at-1], theirs[at]) if at and state[at-1] in (0, 5) else None
                    part = _cut(above or _turn(theirs[at]), _turn(mine[to]), people, tail=state[at] == 5)[0]
                    if state[at] in (0, 5) and not isinstance(part, str) and part[0][1] - part[0][0] >= SECOND_ACCOUNT_RUN:
                        # The check reads every word left of the turn. A rest too short for a run is not listed here.
                        rests[at] = [] if at in rests or len(part[1] + part[2]) < SECOND_ACCOUNT_RUN else part[1] + part[2]
                        state[at] = state[at - bool(above)] = 5
                        splits.append([at + 1, to + 1])
                        carriers[name][to].add(number)
                        tally["split_turns"] += 1
                for at, to in zip(range(i1, i2), range(j1, j2)) if tag == "replace" and i2 - i1 == j2 - j1 else ():
                    a, b = _turn(theirs[at]), _turn(mine[to])
                    if a and b and a[:3] == b[:3] and not state[at]:
                        close = SequenceMatcher(None, a[3], b[3], autojunk=False).ratio() >= 0.8
                        tally["words_differ_slightly" if close else "words_differ"] += 1
                        disputed.append((at, name, to))
            rows[name] = dict(source_ranges=ranges, **({"split_turns": splits} if splits else {}),
                              **({"speaker_names": people} if people else {}))
        titles = _titles(theirs, True)
        rest = [at for at in range(len(theirs)) if not state[at] and not _wordless(theirs[at])]
        context = [at for at in rest if _aside(theirs[at]) or at in titles]
        for at in rest:
            state[at] = 3 if at in context and len(context) <= CONTEXT_LINES else 4 if len(sources) > 1 else 0
        plans.append((theirs, names, state, where, rows, tally, disputed, rests))

    def spreads(account, reference):
        return {f"runs_of_{run}_words_in_stretches_of_{size}": _spread([row[2] for row in _shared(account, reference, run, size)])
                for run in (2, 3) for size in (20, 30, 40, 60)}

    def shown(keys, first, last):
        return [f"{at + 1}: {keys[at]}" for at in range(max(first - 3, 0), min(last + 2, len(keys)))]

    def open_pair(at, name, to, theirs):
        """A source line and the saved line with its words that no export carries, or that gives another name or time."""
        a, b = _turn(theirs[at]), _turn(saved[name][to])
        return not carriers[name][to] or a and b and bool(
            a[0] and b[0] and a[0] != b[0]
            or a[1].casefold() != b[1].casefold() and not (_PLACEHOLDER.fullmatch(a[1]) or _PLACEHOLDER.fullmatch(b[1])))

    # A line an export's proposal sets aside as context is no one's turn.
    speakers = {turn[1].casefold() for theirs, _, state, *_ in plans for at, key in enumerate(theirs)
                if state[at] != 3 for turn in [_turn(key)] if turn}
    speakers.update(turn[1].casefold() for name, lines in saved.items() for at, key in enumerate(lines)
                    if carriers[name][at] for turn in [_turn(key)] if turn)
    spoken = [" " + " ".join(word for key in theirs for word in _words(key)) + " " for theirs, *_ in plans]
    given = [_given(theirs) for theirs, *_ in plans]
    labels = {turn[1].casefold() for keys in saved.values() for key in keys for turn in [_turn(key)] if turn}
    report, manifest_rows, review = [], [], dict(sources=[], files=[])
    for number, (theirs, names, state, where, rows, tally, disputed, rests) in enumerate(plans, 1):
        for at in _titles(theirs, True):
            if state[at] == 3:
                tally["titles_with_a_colon"] += 1
                if _turn(theirs[at])[1].casefold() in speakers:
                    state[at] = 0  # a speaker of the filing has that label: for the reviewer
        places = [((name, at), word) for name in sorted(saved) for at, key in enumerate(saved[name])
                  if carriers[name][at] - {number} for word in _words(key)]
        reference = [word for _, word in places]
        account = [(at + 1, key) for at, key in enumerate(theirs) if state[at] == 4]
        own = [(at + 1, key) for at, key in enumerate(theirs)
               if state[at] == 1 and carriers[where[at][0]][where[at][1]] == {number}]
        measured = dict(second_account=spreads(account, reference), own_lines_no_other_export_carries=spreads(own, reference))
        weak, lowest, _ = _uncorroborated(account, reference)
        for first, last in weak:
            for at in range(first - 1, last):
                state[at] = 0 if state[at] == 4 else state[at]
        row = rows[names[0]]
        for field, mark in (("source_context", 3), ("second_account", 4)):
            spans = _spans([at + 1 for at in range(len(theirs)) if state[at] == mark])
            if spans:
                row[field] = spans
        todo = _spans([at + 1 for at in range(len(theirs)) if not state[at] and not _wordless(theirs[at])])
        alone, stretch = [], 0
        for at, key in enumerate(theirs):
            stretch += state[at] in (1, 5)
            alone += [(at + 1, word, stretch) for word in (_words(key) if state[at] == 4 else
                                                           _letters(" ".join(rests.get(at, ()))))]
        # Both readings of each dispute, by line number: the reviewer opens both. --readings prints them.
        lines_differ = [dict(source_line=at + 1, file=Path(name).name, saved_line=to + 1,
                             differ=_differs(theirs[at], saved[name][to], {}, _join(theirs[at-1], theirs[at]) if at else None),
                             **(dict(source_text=shown(theirs, at + 1, at + 1), saved_text=shown(saved[name], to + 1, to + 1))
                                if readings else {})) for at, name, to in disputed if open_pair(at, name, to, theirs)]
        agreed = _differences(alone, places)
        differ = [dict(source_lines=[a, b], source_words=size, file=first and Path(first[0]).name,
                       saved_lines=first and [first[1] + 1, last[1] + 1], saved_words=kept,
                       **(dict(source_text=shown(theirs, a, b), **({"saved_text": shown(saved[first[0]], first[1] + 1, last[1] + 1)}
                                                                    if first else {})) if readings else {}))
                  for a, b, size, first, last, kept in agreed[0]]
        voiced = [dict(source_line=line, file=Path(name).name, saved_line=to + 1,
                       **(dict(source_text=shown(theirs, line, line), saved_text=shown(saved[name], to + 1, to + 1))
                          if readings else {}))
                  for (line, (name, to)), size in sorted(agreed[1].items())
                  if _voices(_turn(theirs[line-1]), _turn(saved[name][to]), size, rows.get(name, {}).get("speaker_names", {}), labels)]
        report.append(dict(
            source=number, lines=len(theirs), carried=state.count(1), context=state.count(3), second_account=state.count(4),
            held_in_part=state.count(5), lines_that_differ=len(lines_differ), second_account_differences=len(differ),
            second_account_speakers=len(voiced),
            wordless=sum(not state[at] and _wordless(key) for at, key in enumerate(theirs)),
            to_review=sum(last - first + 1 for first, last in todo),
            numbered_speakers_named=len({label for item in rows.values() for label in item.get("speaker_names", ())}),
            most_names_for_one_numbered_speaker=max(
                [len(people) for item in rows.values() for people in item.get("speaker_names", {}).values()], default=0),
            lowest_shared_percent=lowest if account else None,
            differences=dict(sorted(tally.items())), shared_wording=measured))
        manifest_rows.append(dict(source=number, rows={Path(name).name: item for name, item in rows.items()}))
        review["sources"].append(dict(source=number, lines=todo, lines_that_differ=lines_differ, second_account_differences=differ,
                                      second_account_speakers=voiced))
    for index, name in enumerate(sorted(saved), 1):
        lines = saved[name]
        rest = [at for at in range(len(lines)) if not carriers[name][at] and not _wordless(lines[at])]
        context = [at for at in rest if _aside(lines[at], speakers) or _compared(lines[at], speakers, spoken, given)]
        todo = [at for at in rest if at not in context]
        if context:
            next(item["rows"][Path(name).name] for item in manifest_rows
                 if Path(name).name in item["rows"])["saved_context"] = _spans([at + 1 for at in context])
        report.append(dict(
            file=index, saved_lines=len(lines), carried=sum(map(bool, carriers[name])), context=len(context),
            wordless=sum(not carriers[name][at] and _wordless(key) for at, key in enumerate(lines)), to_review=len(todo),
            to_review_starting_with_a_time=sum(bool(_TIME_LINE.match(lines[at])) for at in todo),
            to_review_turns=sum(bool(_turn(lines[at])) for at in todo)))
        review["files"].append(dict(file=Path(name).name, lines=_spans([at + 1 for at in todo])))
    unrelated = []
    for control in controls:
        text = read_exact(Path(control)).decode("utf-8")
        lines = [(at + 1, _key(line)) for at, line in enumerate(_lines(redact_image_keys(text)))]
        everything = [word for name in sorted(saved) for at, key in enumerate(saved[name]) if carriers[name][at]
                      for word in _words(key)]
        unrelated.append(spreads(lines, everything))
    return dict(script_version=SCRIPT_VERSION, proposal_only=True, issues_authority_receipt=False,
                note="Nothing is verified. Check each boundary against the originals before copying a row into its "
                     "manifest. manifest_rows and review can hold names from the saved file. counts holds numbers only."
                     + (" With --readings, review also holds the meeting's own words: keep it on this machine." if readings else ""),
                counts=dict(sources=[row for row in report if "source" in row], files=[row for row in report if "file" in row],
                            another_meeting=unrelated, threshold=dict(
                                run=SECOND_ACCOUNT_RUN, words=SECOND_ACCOUNT_WORDS, percent=SECOND_ACCOUNT_PERCENT)),
                manifest_rows=manifest_rows, review=review)


def audit_dir(
    meetings_dir: Path, min_markers: int, min_speakers: int, no_skip: bool = False
) -> list[dict]:
    paths = sorted(meetings_dir.glob("*.md"))
    if not paths:
        return []
    return audit_files(paths, min_markers, min_speakers, no_skip, strict=False)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().split("\n\n", 1)[0])
    parser.add_argument(
        "meetings_dir",
        nargs="?",
        help="Path to transcripts/meetings/ dir (not required with --version)",
    )
    parser.add_argument(
        "--min-markers",
        type=int,
        default=5,
        help="Min timestamp markers required (default: 5)",
    )
    parser.add_argument(
        "--min-speakers",
        type=int,
        default=10,
        help="Min speaker-attribution lines required (default: 10)",
    )
    parser.add_argument(
        "--json", action="store_true", help="Output JSON instead of human-readable"
    )
    parser.add_argument(
        "--only-incomplete", action="store_true", help="Only list incomplete files"
    )
    parser.add_argument(
        "--no-skip",
        action="store_true",
        help="Audit ALL files including SKIP_PREFIXES + no-source markers (debug)",
    )
    parser.add_argument(
        "--version", action="store_true", help="Print the detector version and exit"
    )
    parser.add_argument(
        "--file",
        action="append",
        default=[],
        help="exact newly saved file (repeatable; no directory scan)",
    )
    parser.add_argument(
        "--saved-manifest",
        help="JSON list of exact absolute path and sha256 pairs from this save",
    )
    parser.add_argument("--source-transcript", help="match all spoken lines in the archived primary transcript exactly once")
    parser.add_argument("--also-source", nargs=2, action="append", default=[], metavar=("TRANSCRIPT", "MANIFEST"),
                        help="include another export and its manifest, checking every saved line too (repeatable). "
                             "For older named sections, list every exact ## speech heading in primary_sections in order "
                             "on each manifest row. Include source_sha256 of that export and explicit source_ranges "
                             "counting nonblank speech lines continuously across all sections. For introductory "
                             "recording context include introduction_sha256 of all saved bytes from the start of the "
                             "file up to but excluding the first ## speech heading, including original line endings. "
                             "A row can also record what a reviewer checked, by line number: source_context, "
                             "second_account, speaker_names, saved_context and split_turns (references/protocol-steps.md).")
    parser.add_argument("--propose", action="store_true",
                        help="with --source-transcript, --saved-manifest and any --also-source: print line numbers "
                             "for the reviewer to check and copy into the manifests. Verifies and records nothing")
    parser.add_argument("--readings", action="store_true",
                        help="with --propose: beside each place where an export and the saved file differ, print both "
                             "readings and the two lines either side of each. Those are the meeting's own words: keep "
                             "the output on this machine")
    parser.add_argument("--control-source", action="append", default=[], metavar="TRANSCRIPT",
                        help="with --propose: an export of another meeting, to measure how much wording unrelated "
                             "speech shares with this filing (repeatable)")
    args = parser.parse_args(argv)

    if args.version:
        print(SCRIPT_VERSION)
        return 0
    if args.propose:
        try:
            if args.file or args.meetings_dir or not (args.source_transcript and args.saved_manifest):
                raise ValueError("--propose requires --source-transcript and --saved-manifest")
            plan = propose([(args.source_transcript, args.saved_manifest), *args.also_source], args.control_source,
                           args.readings)
        except (OSError, ValueError, UnicodeError, KeyError, TypeError) as exc:
            print(f"ERROR: no proposal: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return int(any(row["to_review"] for kind in ("sources", "files") for row in plan["counts"][kind]))

    if not args.meetings_dir and not args.file and not args.saved_manifest:
        print(
            "ERROR: meetings_dir is required (unless using --version)", file=sys.stderr
        )
        return 2

    exact = bool(args.file or args.saved_manifest)
    meetings_dir = (
        Path(args.meetings_dir).expanduser().resolve() if args.meetings_dir else None
    )
    try:
        if args.also_source:
            if args.file or meetings_dir is not None or not (args.source_transcript and args.saved_manifest):
                raise ValueError("--also-source requires --source-transcript and --saved-manifest only")
            results = _audit_sources([(args.source_transcript, args.saved_manifest), *args.also_source])
        elif exact:
            if meetings_dir is not None or (args.file and args.saved_manifest):
                raise ValueError("choose a directory, exact files, or saved manifest")
            expected, ranges = None, {}
            paths = args.file
            if args.saved_manifest:
                expected, ranges = saved_file_hashes(args.saved_manifest)
                paths = list(expected)
            source = read_exact(Path(args.source_transcript)).decode("utf-8") if args.source_transcript else None
            results = audit_files(
                paths, args.min_markers, args.min_speakers, expected_hashes=expected,
                source_transcript=source, source_ranges=ranges
            )
        else:
            if args.source_transcript:
                raise ValueError("a source transcript requires exact saved files")
            if not meetings_dir.is_dir():
                raise ValueError(f"not a directory: {meetings_dir}")
            results = audit_dir(
                meetings_dir, args.min_markers, args.min_speakers, no_skip=args.no_skip
            )
    except (OSError, ValueError, UnicodeError, KeyError, TypeError) as exc:
        print(
            f"ERROR: exact saved-file verification unavailable: {exc}", file=sys.stderr
        )
        return 2
    if not results:
        print(f"ERROR: no .md files found in {meetings_dir}", file=sys.stderr)
        return 2

    # Counters describe the CORPUS; --only-incomplete narrows only the LISTING. Computing
    # them from the filtered list (the v0.5.2 behavior) made a clean corpus print
    # "Total: 0 files — 0 incomplete, 0 skipped, 0 no-source-transcript" — a clean bill of
    # health rendered byte-identical to "wrong path / nothing audited", and the daily ritual
    # invokes this script with exactly that flag. A control whose success output reads as a
    # broken invocation is one operators learn to distrust, which is the same failure mode
    # the v0.5.1 false-positive fix existed to prevent, arriving from the other direction.
    incomplete_count = sum(1 for r in results if r["status"] == "INCOMPLETE")
    keyed_files = [r["file"] for r in results if r.get("keyed_image_links")]
    skipped_count = sum(1 for r in results if r["status"] == "SKIPPED")
    no_source_count = sum(
        1 for r in results if r["status"] == "OK (no-source-transcript)"
    )

    listed = (
        [r for r in results if r["status"] == "INCOMPLETE"]
        if args.only_incomplete
        else results
    )
    counts = [r["accounting"] for r in results if "accounting" in r]
    remainder = UNVERIFIED_REMAINDER + [text for text, used in (
        (REVIEWED_REMAINDER[0], any(row["renamed_speakers"] for row in counts)),
        (REVIEWED_REMAINDER[1], any(source["second_account"] for row in counts for source in row["sources"])),
        (REVIEWED_REMAINDER[2], any(row["context"] or any(source["context"] for source in row["sources"]) for row in counts)),
        (SPLIT_REMAINDER, any(row["split_turns"] for row in counts) or any(r.get("split_turns") for r in results)),
        (MARK_REMAINDER, any(row["switch_marks"] for row in counts)),
    ) if used]

    if args.json:
        print(
            json.dumps(
                {
                    "script_version": SCRIPT_VERSION,
                    "control_class": CONTROL_CLASS,
                    "issues_authority_receipt": False,
                    "enforcement_outcome": (
                        "complete-corpus"
                        if incomplete_count == 0
                        else "incomplete-corpus"
                    ),
                    "unverified_remainder": remainder,
                    "dir": str(meetings_dir) if meetings_dir else None,
                    "scope": "exact-saved-files" if exact else "directory",
                    "source_count": int(bool(args.source_transcript)) + len(args.also_source),
                    "coverage": ("sources-and-saved-lines" if args.also_source else
                                 "selected-source" if args.source_transcript else "structure"),
                    "min_markers": args.min_markers,
                    "min_speakers": args.min_speakers,
                    "total_files": len(results),  # the corpus that was audited
                    "listed_count": len(listed),  # rows present in "results" below
                    "only_incomplete": args.only_incomplete,
                    "incomplete_count": incomplete_count,
                    "skipped_count": skipped_count,
                    "no_source_count": no_source_count,
                    "keyed_image_files": keyed_files,
                    "results": listed,
                },
                indent=2,
            )
        )
    else:
        print(f"=== Transcript completeness audit: {meetings_dir} ===")
        print(
            f"Detector version: {SCRIPT_VERSION} (must match SKILL.md frontmatter — if you expected a newer fix and don't see it, you're running a stale copy)"
        )
        print(f"Control class: {CONTROL_CLASS}; authority receipt: no")
        if args.also_source:
            print(f"Checking {len(args.also_source) + 1} sources and every saved verbatim line together.")
        elif args.source_transcript:
            print("Matching every nonblank source line against the saved verbatim sections.")
            print("For a combined meeting, include each other export and its manifest with --also-source.")
        else:
            print(f"Thresholds: ≥{args.min_markers} timestamps + ≥{args.min_speakers} speaker lines")
        print(
            f"Skip prefixes: {SKIP_PREFIXES} · No-source-transcript marker: {NO_SOURCE_TRANSCRIPT_MARKER}"
        )
        print()
        print(
            f"{'STATUS':<25} {'TSTAMPS':<8} {'SPKRS':<6} {'HEAD':<5} {'SIZE_KB':<9} FILE"
        )
        print("-" * 110)
        for r in listed:
            heading = "yes" if r["has_transcript_heading"] else "no"
            print(
                f"{r['status']:<25} {r['timestamps']:<8} {r['speakers']:<6} {heading:<5} {r['size_kb']:<9} {r['file']}"
            )
            if r.get("reason"):
                print(f"  {r['reason']}")
            if r.get("failed_sources"):
                print(f"  Check source numbers {r['failed_sources']} in command order.")
            if r.get("unmatched_saved_ranges"):
                print(f"  {r['unmatched_saved_lines']} unverified saved lines. First ranges {r['unmatched_saved_ranges']}")
            if r.get("uncorroborated_source_ranges"):
                print(f"  Second account lines to carry, by source number: {r['uncorroborated_source_ranges']}")
            if r.get("second_account_differences"):
                found = r["second_account_differences"]
                print(f"  {found['places']} place(s) where a second account and the file differ. --propose lists each. First, "
                      "as source number, source lines and saved lines: "
                      f"{[[place['source'], place['source_lines'], place['saved_lines']] for place in found['listed'][:5]]}")
            if r.get("second_account_speakers"):
                found = r["second_account_speakers"]
                print(f"  {found['places']} turn(s) of a second account whose words the file gives to another speaker. First, as "
                      "source number, source line and saved line: "
                      f"{[[place['source'], place['source_line'], place['saved_line']] for place in found['listed'][:5]]}")
            if r.get("second_account_labels_not_in_the_file"):
                print("  Speaker labels of a second account that no carried line has. First source line of each, by "
                      f"source number: {r['second_account_labels_not_in_the_file']}")
            if r.get("accounting"):
                a = r["accounting"]
                print(f"  Saved lines: {a['carried']} carried ({a['renamed_speakers']} with a reviewed speaker name, "
                      f"{a['joined_time_lines']} with the time from the line above), "
                      f"{a['context']} reviewed context, {a['wordless']} without a letter or digit, of {a['saved_lines']}."
                      + (f" {a['split_turns']} carried line(s) hold a turn in part" + (
                          f", {a['switch_marks']} with a mark where the recording changes" if a["switch_marks"] else "") + "."
                         if a["split_turns"] else "")
                      + (f" {a['comparison_rows']} context line(s) compare the exports." if a["comparison_rows"] else ""))
                for source in a["sources"]:
                    print(f"  Source {source['source']}: {source['carried']} carried, {source['context']} reviewed context, "
                          f"{source['second_account']} second account"
                          + (f" (lowest shared wording {source['lowest_shared_percent']}%)" if source["second_account"] else "")
                          + f", {source['wordless']} without a letter or digit, of {source['lines']}.")
        if not listed:
            print("(none — no audited file matches the active listing filter)")
        print()
        filter_note = (
            " (listing filtered to incomplete only)" if args.only_incomplete else ""
        )
        print(
            f"Total: {len(results)} files — {incomplete_count} incomplete, {skipped_count} skipped, {no_source_count} no-source-transcript.{filter_note}"
        )
        print(
            "Enforcement outcome: "
            + ("complete-corpus" if incomplete_count == 0 else "incomplete-corpus")
        )
        print("Unverified remainder:")
        for item in remainder:
            print(f"- {item}")
        if keyed_files:
            print()
            print(f"{len(keyed_files)} file(s) carry Docs image links with an access key: {', '.join(keyed_files)}.")
            print("Replace each key with REDACTED (verify_transcripts.redact_image_keys) before committing.")
        if incomplete_count:
            print()
            print("Check the archived primary export and the saved transcript before changing any file.")

    return 1 if incomplete_count or keyed_files else 0


if __name__ == "__main__":
    sys.exit(main())
