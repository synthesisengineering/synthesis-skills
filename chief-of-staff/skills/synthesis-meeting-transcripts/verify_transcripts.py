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
SCRIPT_VERSION = "1.11.0"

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
_TS = r"\d{1,2}:\d{2}(?::\d{2})?"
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
    "the exact wording of a second account the file does not carry, and any passage of under about 30 words "
    "that only it holds; keep its original export",
    "whether a line set aside as context belongs to the meeting",
]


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
# A provider's title, date, closing line and notice. Never a stretch of speech.
CONTEXT_LINES = 8
# A second account of speech the file already carries shares its wording: of each stretch of 40 words,
# at least this share of its three-word runs. Set from counts on real filings (release notes, 1.10.0): two
# recordings of one meeting shared half or more in 99 of 100 stretches, different meetings 31 percent or less.
SECOND_ACCOUNT_RUN, SECOND_ACCOUNT_WORDS, SECOND_ACCOUNT_PERCENT = 3, 40, 30
REVIEWED = ("source_context", "second_account", "saved_context", "speaker_names")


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
    return " and ".join(part for part, same in (("the time", theirs[0] == mine[0]), ("the speaker label", _label(theirs, mine, names)),
                                                 ("the words", theirs[3] == mine[3])) if not same) or "the line"


def _aside(key, speakers=None):
    """Whether a reviewer may set this line aside as context. It never starts with a time.

    In an export it is no turn, apart from a provider's own label such as Date. In the saved file, where
    `speakers` holds every speaker the filing knows, it is no turn of one of them."""
    for cell in key.split("|"):
        text = _key(re.sub(r"^(?:\s*(?:[>+*-]|\d+[.)])[ \t]+)+", "", cell))
        turn = _turn(text)
        if _TIME_LINE.match(text) or turn and (turn[0] or (
                not _META.fullmatch(turn[1]) if speakers is None else turn[1].casefold() in speakers)):
            return False
    return True


def _pairs(spans, size, name):
    """Reviewed line numbers: ascending inclusive [first, last] pairs inside the text."""
    last = 0
    for first, end in spans:
        if not last < first <= end <= size:
            return f"{name} needs ascending [first, last] line numbers inside the text"
        last = end
    return ""


def _words(key):
    turn = _turn(key)
    return re.findall(r"[^\W\d_]+", (turn[3] if turn else key).casefold())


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
    carried = []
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
            renamed, joined, line, to = renamed + (kind == 2), joined + (step == 2), line + step, to + 1
        covered[first-1:last] = b"\x01" * (last - first + 1)
        if matched is not None:
            matched[at-1:to-1] = b"\x01" * (to - at)
        carried.append([at - 1, to - 1])
        last_source, last_saved = last, to - 1
    for name, mark in (("source_context", 3), ("second_account", 4)):
        spans = review.get(name) or []
        problem = _pairs(spans, len(theirs), name)
        if problem:
            return problem
        for first, last in spans:
            if any(covered[first-1:last]):
                return f"{name} lists a source line from {first} to {last} that is already accounted for"
            if mark == 3 and not all(_wordless(key) or _aside(key) for key in theirs[first-1:last]):
                return f"source_context lists a turn or a time from source line {first} to {last}"
            covered[first-1:last] = bytes([mark]) * (last - first + 1)
    if found is not None:
        found.update(carried=carried, renamed=renamed, joined=joined)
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
        for key in REVIEWED[:3]:
            if key in row and not (isinstance(row[key], list) and len(row[key]) <= 10000 and all(
                    isinstance(span, list) and len(span) == 2 and all(type(n) is int for n in span) for span in row[key])):
                raise ValueError(f"{key} needs [first, last] line-number pairs")
        given = row.get("speaker_names", {})
        if not isinstance(given, dict) or len(given) > 100 or not all(
                isinstance(label, str) and _PLACEHOLDER.fullmatch(label) and isinstance(people, list) and 0 < len(people) <= 8
                and all(isinstance(name, str) and name.strip() == name != "" for name in people) for label, people in given.items()):
            raise ValueError("speaker_names lists the reviewed names of each numbered speaker, such as Speaker 2")
        if "primary_sections" in row:
            wrong = ("the joint check with --also-source" if sections is None or not source_sha256 else
                     "source_sha256 equal to the SHA-256 of this row's export" if row.get("source_sha256") != source_sha256 else
                     "source_ranges, or for an export with no speech an empty list beside source_context or second_account"
                     if not (draft or isinstance(row.get("source_ranges"), list)
                             and (row["source_ranges"] or row.get("source_context") or row.get("second_account"))) else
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
            if names and (draft or row["source_ranges"]):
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

    unplaced = {saved: set(numbers) for saved, numbers in failed.items()}
    files = [(number, saved, info) for number, detail in enumerate(details, 1)
             for saved, info in detail.items() if saved is not None and "saved" in info]
    # Every speaker the filing knows: in an export, in a reviewed name, on a carried line.
    speakers = {turn[1].casefold() for detail in details for key in detail[None]["keys"] for turn in [_turn(key)] if turn}
    for _, _, info in files:
        speakers.update(name.casefold() for people in info["names"].values() for name in people)
        speakers.update(turn[1].casefold() for begin, stop in info.get("carried", ())
                        for key in info["saved"][begin:stop] for turn in [_turn(key)] if turn)
    for number, saved, info in files:
        marks, spans = coverage[saved], info["context"]
        problem = _pairs(spans, len(marks), "saved_context")
        for first, last in () if problem else spans:
            if 1 in marks[first-1:last]:
                problem = f"saved_context lists a carried line from saved line {first} to {last}"
            elif not all(_wordless(key) or _aside(key, speakers) for key in info["saved"][first-1:last]):
                problem = f"saved_context lists a time, or a turn of a speaker in this filing, from saved line {first} to {last}"
            else:
                marks[first-1:last] = b"\x03" * (last - first + 1)
        if problem:
            fail(saved, number, problem)
    shared = {}
    for number, detail in enumerate(details, 1):
        source = detail[None]
        account = [(at + 1, key) for at, key in enumerate(source["keys"]) if source["covered"][at] == 4]
        if not account or any(unplaced.get(saved, set()) - {number} for saved in detail if saved is not None):
            continue  # compared once the other exports are placed: the lines they carry are the reference
        # Only a line another export carries can stand for this one. Its own lines cannot.
        reference = [word for other, saved, info in files if other != number
                     for begin, stop in info.get("carried", ()) for key in info["saved"][begin:stop] for word in _words(key)]
        weak, shared[number], text = _uncorroborated(account, reference)
        for saved in [name for name in detail if name is not None] if text else ():
            fail(saved, number, text)
            results[saved].setdefault("uncorroborated_source_ranges", {})[str(number)] = weak[:10]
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
            sources=[dict(source=number, lines=len(detail[None]["covered"]), carried=detail[None]["covered"].count(1),
                          context=detail[None]["covered"].count(3), second_account=detail[None]["covered"].count(4),
                          wordless=detail[None]["covered"].count(2), lowest_shared_percent=shared.get(number))
                     for number, detail in enumerate(details, 1) if saved in detail])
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


def propose(pairs, controls=()):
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
        state, where, rows, tally = bytearray(len(theirs)), {}, {}, Counter()
        for name in names:
            mine, ranges, ends, people = saved[name], [], [], {}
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
                for at, to in zip(range(i1, i2), range(j1, j2)) if tag == "replace" and i2 - i1 == j2 - j1 else ():
                    a, b = _turn(theirs[at]), _turn(mine[to])
                    if a and b and a[:3] == b[:3] and not state[at]:
                        close = SequenceMatcher(None, a[3], b[3], autojunk=False).ratio() >= 0.8
                        tally["words_differ_slightly" if close else "words_differ"] += 1
            rows[name] = dict(source_ranges=ranges, **({"speaker_names": people} if people else {}))
        rest = [at for at in range(len(theirs)) if not state[at] and not _wordless(theirs[at])]
        context = [at for at in rest if _aside(theirs[at])]
        for at in rest:
            state[at] = 3 if at in context and len(context) <= CONTEXT_LINES else 4 if len(sources) > 1 else 0
        plans.append((theirs, names, state, where, rows, tally))

    def spreads(account, reference):
        return {f"runs_of_{run}_words_in_stretches_of_{size}": _spread([row[2] for row in _shared(account, reference, run, size)])
                for run in (2, 3) for size in (20, 30, 40, 60)}

    speakers = {turn[1].casefold() for theirs, *_ in plans for key in theirs for turn in [_turn(key)] if turn}
    speakers.update(turn[1].casefold() for name, lines in saved.items() for at, key in enumerate(lines)
                    if carriers[name][at] for turn in [_turn(key)] if turn)
    report, manifest_rows, review = [], [], dict(sources=[], files=[])
    for number, (theirs, names, state, where, rows, tally) in enumerate(plans, 1):
        reference = [word for name in sorted(saved) for at, key in enumerate(saved[name])
                     if carriers[name][at] - {number} for word in _words(key)]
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
        report.append(dict(
            source=number, lines=len(theirs), carried=state.count(1), context=state.count(3), second_account=state.count(4),
            wordless=sum(not state[at] and _wordless(key) for at, key in enumerate(theirs)),
            to_review=sum(last - first + 1 for first, last in todo),
            numbered_speakers_named=len({label for item in rows.values() for label in item.get("speaker_names", ())}),
            most_names_for_one_numbered_speaker=max(
                [len(people) for item in rows.values() for people in item.get("speaker_names", {}).values()], default=0),
            lowest_shared_percent=lowest if account else None,
            differences=dict(sorted(tally.items())), shared_wording=measured))
        manifest_rows.append(dict(source=number, rows={Path(name).name: item for name, item in rows.items()}))
        review["sources"].append(dict(source=number, lines=todo))
    for index, name in enumerate(sorted(saved), 1):
        lines = saved[name]
        rest = [at for at in range(len(lines)) if not carriers[name][at] and not _wordless(lines[at])]
        context = [at for at in rest if _aside(lines[at], speakers)]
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
                     "manifest. manifest_rows and review can hold names from the saved file. counts holds numbers only.",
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
                             "second_account, speaker_names and saved_context (references/protocol-steps.md).")
    parser.add_argument("--propose", action="store_true",
                        help="with --source-transcript, --saved-manifest and any --also-source: print line numbers "
                             "for the reviewer to check and copy into the manifests. Verifies and records nothing")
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
            plan = propose([(args.source_transcript, args.saved_manifest), *args.also_source], args.control_source)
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
            if r.get("accounting"):
                a = r["accounting"]
                print(f"  Saved lines: {a['carried']} carried ({a['renamed_speakers']} with a reviewed speaker name, "
                      f"{a['joined_time_lines']} with the time from the line above), "
                      f"{a['context']} reviewed context, {a['wordless']} without a letter or digit, of {a['saved_lines']}.")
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
