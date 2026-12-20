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
SCRIPT_VERSION = "1.9.0"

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


# Older filings label the same sections differently. Allow a source annotation after
# a recognized heading. Never look for a matching sentence anywhere in the notes.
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


def _match_source(content, primary, covered, ranges, matched=None, selection=None):
    """Check this file's part of a filing. Only verbatim lines can discharge source lines."""
    # An appendix can reproduce the complete original even if the filed conversation is empty.
    body = APPENDIX.split(content, maxsplit=1)[0]
    if not primary:
        return False
    if selection:
        if matched is None or not ranges:
            return False
        passage = _reviewed_passage(body, *selection)
    else:
        speech = SPEECH_HEADING.search(body)
        if not speech or SPEECH_HEADING.search(body, speech.end()):
            return False
        passage = _verbatim_passage(body, speech)
    saved = _lines(passage)
    if not saved:
        return False
    if matched is not None and not matched:
        matched.extend(bytearray(len(saved)))
    if ranges is None:
        # A single, unambiguous contiguous portion needs no manual line numbers.
        text = "\n" + "\n".join(primary) + "\n"
        piece = "\n" + "\n".join(saved) + "\n"
        # Only the joint check proves coverage of the rest of a longer saved conversation.
        inside = matched is not None and len(primary) < len(saved)
        if inside:
            text, piece = piece, text
        pos = text.find(piece)
        if pos < 0 or pos != text.rfind(piece):
            return False
        start = text.count("\n", 0, pos) + 1
        ranges = [[1, len(primary), start]] if inside else [[start, start + len(saved) - 1, 1]]
    if not isinstance(ranges, list) or not ranges or len(ranges) > len(saved):
        return False
    last_source = last_saved = 0
    for span in ranges:
        if not isinstance(span, list) or len(span) != 3 or not all(type(n) is int for n in span):
            return False
        first, last, at = span
        end = at + last - first
        if not (last_source < first <= last <= len(primary) and last_saved < at <= end <= len(saved)):
            return False
        if any(covered[first-1:last]) or primary[first-1:last] != saved[at-1:end]:
            return False
        covered[first-1:last] = b"\x01" * (last - first + 1)
        if matched is not None:
            matched[at-1:end] = covered[first-1:last]
        last_source, last_saved = last, end
    return bool(count_timestamps(passage) and count_speaker_lines(passage)
                or count_standalone_timestamp_lines(passage) >= DENSE_STANDALONE_TS_LINES)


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


def saved_file_hashes(manifest, *, sections=None, source_sha256=None):
    """Read the unique, absolute paths and digests recorded at filing."""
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
        if "primary_sections" in row:
            if (sections is None or not source_sha256 or row.get("source_sha256") != source_sha256
                    or not row.get("source_ranges") or not isinstance(names, list) or not 2 <= len(names) <= 32
                    or not all(isinstance(s, str) and re.fullmatch(r"## [^\r\n]+", s) for s in names)
                    or len(set(names)) != len(names)):
                raise ValueError("primary_sections needs a joint check, exact source digest, ranges and distinct ## headings")
        intro = row.get("introduction_sha256")
        if "introduction_sha256" in row and (not names or not isinstance(intro, str) or not re.fullmatch(r"[0-9a-f]{64}", intro)):
            raise ValueError("introduction_sha256 requires reviewed sections and an exact digest")
        if sections is not None:
            selection = (names, intro) if names else None
            previous, exports = sections.setdefault(path, (selection, set()))
            if previous != selection:
                raise ValueError("source manifests disagree on the reviewed primary sections")
            if names:
                exports.add(source_sha256)
        if "source_ranges" in row:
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
    covered = bytearray(len(primary or []))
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
        if primary is None:
            ok = content_complete(content, min_markers, min_speakers)
        else:
            spans = (ranges[str(path)] or []) if str(path) in ranges else None
            matched = saved_coverage.setdefault(path, bytearray()) if saved_coverage is not None else None
            ok = (NO_SOURCE_TRANSCRIPT_MARKER not in content and
                  (expected_hashes is not None or len(normalized) == 1) and
                  _match_source(content, primary, covered, spans, matched, sections[str(path)][0] if sections else None))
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
            results[-1]["reason"] = ("below the structural thresholds. Check the exact file with --source-transcript"
                                     if primary is None else "check the verbatim section, speaker labels, times and ranges")
    if primary is not None and (not covered or not all(covered)):
        for result in results:
            result.update(status="INCOMPLETE", reason="saved set does not cover the full source transcript")
    return results


def _audit_sources(pairs):
    """A source line belongs to one saved interval. Several recordings can support one saved line."""
    if not 2 <= len(pairs) <= 32:
        raise ValueError("a combined check requires two to 32 source transcripts")
    seen = set()
    hashes, coverage, results, sections = {}, {}, {}, {}
    failed = {}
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
        rows = audit_files(paths, expected_hashes=expected, source_ranges=ranges,
                           source_transcript=export.decode("utf-8"), saved_coverage=coverage, sections=sections)
        for saved, row in zip(paths, rows):
            if row["status"] == "INCOMPLETE":
                failed.setdefault(saved, []).append(number)
            if saved not in results or row["status"] == "INCOMPLETE":
                results[saved] = row
    for saved, row in results.items():
        selection, exports = sections[str(saved)]
        if selection:
            if len(exports) < 2:
                raise ValueError("reviewed sections need at least two distinct contributing exports")
            row["reviewed_sections"] = len(selection[0])
        if saved in failed:
            row["failed_sources"] = failed[saved]
        missing = coverage[saved].count(0)
        if missing:
            from itertools import islice
            gaps = re.finditer(b"\x00+", coverage[saved])
            row.update(status="INCOMPLETE", unmatched_saved_lines=missing,
                       unmatched_saved_ranges=[[m.start() + 1, m.end()] for m in islice(gaps, 10)])
            row.setdefault("reason", f"{missing} saved verbatim line(s) unmatched across the supplied sources")
    return [results[path] for path in sorted(results)]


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
                             "file up to but excluding the first ## speech heading, including original line endings.")
    args = parser.parse_args(argv)

    if args.version:
        print(SCRIPT_VERSION)
        return 0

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
                    "unverified_remainder": UNVERIFIED_REMAINDER,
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
        for item in UNVERIFIED_REMAINDER:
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
