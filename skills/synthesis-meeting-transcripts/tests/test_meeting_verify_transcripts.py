"""Regression tests for verify_transcripts.py speaker/timestamp detection.

The completeness gate exists to make it impossible to save a meeting SUMMARY in
place of the verbatim transcript. That gate is only as good as its detectors, and
both directions of failure are costly:

  - False NEGATIVE (a summary passes) — the primary record is silently lost.
  - False POSITIVE (a real transcript fails) — the gate cries wolf, and an agent
    under time pressure learns to route around it. This is how fail-closed
    controls get disabled in practice.

Both live Plaud transcripts on 2026-08-04 were flagged INCOMPLETE despite carrying
98 and 163 timestamps of real diarized dialogue: v0.5.0 added Plaud support but
matched only the UNSPACED range form `[00:00-00:08]`, while Plaud actually emits
`**[00:00 - 00:08] Name:**` with spaces. These tests pin every real-world shape.

v0.5.2 (2026-08-06): a stale, orphaned plugin-cache copy (v4.9.0, predating v0.5.0
entirely) was run in place of the actually-installed v4.14.1 and produced 26
false-positive INCOMPLETE flags across a production corpus the current detector
reads as 0 incomplete. Individually re-verifying all 26 files during that incident
surfaced a SEPARATE, real undercounting bug: our agents annotate Plaud's numbered
speakers with an inferred-name parenthetical BEFORE the colon —
`**[10:10] Jordan Lee (Plaud Speaker 4, mapped):**` — which v0.5.1 did not handle
(it matched the timestamp + name, then required a colon immediately after the
name). Confirmed against a production corpus: dozens of undercounted lines in each
of several affected files. Every affected file still passed only because it had
enough OTHER unannotated lines to clear the threshold regardless — a file with a
different mix would have been a genuine false positive. These tests pin the
annotation format, AND pin that markdown field
headers sharing the "Word (parenthetical):" shape (e.g. "**Attendees (Invited):**")
do NOT start matching — the fix is scoped to the timestamp-led branch only,
specifically to avoid eroding precision on summary-only files.

v0.5.3 (2026-08-11) adds a THIRD failure direction, in the reporting layer rather
than the detector: `--only-incomplete` filtered the results list before the summary
counters were computed, so a clean corpus printed "Total: 0 files — 0 incomplete,
0 skipped, 0 no-source-transcript" — a clean bill of health rendered byte-identical
to "wrong path / no .md files found." Observed against a 282-file corpus that was
actually 0-incomplete, 2 skipped, 19 no-source-transcript; only reading the source
told the two apart. The daily ritual invokes the script with exactly that flag, so
the success case was the one that looked broken — the same way a control gets
distrusted, arriving from the opposite side of the false positives above. The
end-to-end checks below pin the split: counters and total describe the CORPUS, the
listing alone is filtered.

Run: python3 test_verify_transcripts.py
"""

import contextlib
import importlib.util
import io
import json
import pathlib
import re
import sys
import tempfile

_spec = importlib.util.spec_from_file_location(
    "verify_transcripts", pathlib.Path(__file__).resolve().parents[1] / "verify_transcripts.py"
)
v = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v)


# (label, line, should_match)
SPEAKER_CASES = [
    # --- Plaud: timestamp BEFORE the name, bold-wrapped ---
    ("plaud spaced hyphen range", "**[00:00 - 00:08] Sam Rivera:** Oh okay great", True),
    ("plaud unspaced range", "**[00:00-00:08] Sam Rivera:** Oh okay", True),
    ("plaud en-dash range", "**[00:00 – 00:08] Sam Rivera:** Oh okay", True),
    ("plaud em-dash range", "**[00:00 — 00:08] Sam Rivera:** Oh okay", True),
    ("plaud single timestamp", "**[00:00] Sam Rivera:** Oh okay", True),
    ("plaud undiarized Speaker N", "**[00:16 - 00:26] Speaker 2:** Yeah.", True),
    ("plaud hour-length range", "**[1:02:03 - 1:02:44] Morgan Blake Ellis:** Hi", True),
    ("plaud inner padding", "**[ 00:00 - 00:08 ] Sam Rivera:** Hi", True),
    ("plaud without bold", "[00:00 - 00:08] Sam Rivera: Hi", True),
    # --- Plaud: timestamp-led, inferred-speaker parenthetical annotation (v0.5.2) ---
    ("plaud inferred speaker, short annotation",
     "**[10:10] Jordan Lee (Plaud Speaker 4, mapped):** So I think", True),
    ("plaud inferred speaker, long annotation w/ embedded colon",
     "**[0:00] Sam Rivera (Plaud Speaker 1 — inferred, high confidence: project lead, "
     "referenced the client deliverable; a colleague confirms the detail):** Hey", True),
    ("plaud inferred speaker, short confidence tag",
     "**[46:30] Casey Park (likely, unconfirmed):** We have no idea", True),
    # --- Gemini: bare name, no timestamp prefix ---
    ("gemini plain name", "Sam Rivera: So AI knowledge", True),
    ("gemini bold name", "**Taylor Nguyen:** thanks Devon", True),
    ("gemini three-part name", "Morgan Blake Ellis: Good morning", True),
    # --- Negative controls: a SUMMARY must never look like dialogue ---
    ("summary bullet w/ inline ts", "The team discussed the roadmap (00:05:12).", False),
    ("summary sentence", "* Sam Rivera discussed integrating the tool (00:01:02).", False),
    ("bare url", "https://example.com/doc: see here", False),
    # --- Negative controls: markdown field headers must NOT gain a match via the
    # --- v0.5.2 annotation extension — it is scoped to the timestamp-led branch only.
    ("markdown field header w/ parenthetical (no timestamp)", "**Attendees (Invited):** Sam, Jordan", False),
    ("markdown field header w/ nested-quote parenthetical", '**Decision (Gemini "Aligned"):** Ship it', False),
]

STANDALONE_TS_CASES = [
    ("bare ts line", "00:01:31", True),
    ("bracketed ts line", "[00:01:31]", True),
    ("bold ts line", "**00:01:31**", True),
    ("indented ts line", "   00:01:31   ", True),
    ("inline ts in prose", "discussed X (00:05:12) and moved on", False),
]

# What a healthy corpus looks like on the summary line. SKIPPED and
# no-source-transcript are the two statuses that are legitimately not INCOMPLETE, and
# they are what the buggy summary erased: a corpus that reports non-zero counts for
# them is visibly a corpus, while one reporting all-zeros is indistinguishable from an
# empty directory. Both are therefore present in the fixture, deliberately.
CLEAN_CORPUS_SUMMARY = "Total: 6 files — 0 incomplete, 2 skipped, 1 no-source-transcript."


def write_clean_corpus(root: pathlib.Path) -> None:
    """3 complete diarized transcripts, 1 explicitly no-source-transcript, 2 skipped
    by filename prefix, 0 incomplete."""
    for n in (1, 2, 3):
        dialogue = "\n".join(
            f"**[{m:02d}:00 - {m:02d}:30] {'Taylor Nguyen' if m % 2 else 'Speaker 2'}:** line {m}"
            for m in range(1, 16)
        )
        (root / f"complete-{n}.md").write_text(
            f"# Meeting {n}\n\n## 📖 Verbatim transcript\n\n{dialogue}\n", encoding="utf-8"
        )
    (root / "no-source-1.md").write_text(
        f"# Casual 1:1\n\n{v.NO_SOURCE_TRANSCRIPT_MARKER}\n"
        "Recorded without transcription enabled — notes are the only source record.\n",
        encoding="utf-8",
    )
    (root / "_BACKFILL_TODO.md").write_text("# Backfill TODO\n", encoding="utf-8")
    (root / "gdoc-strategy.md").write_text("# Imported Google Doc\n", encoding="utf-8")


def write_summary_only(path: pathlib.Path) -> None:
    """A Details-summary wearing a transcript heading: inline timestamps, no dialogue.
    The one file shape the verifier must flag INCOMPLETE."""
    bullets = "\n".join(
        f"* Topic {m} was discussed at length by the group (00:{m:02d}:12)." for m in range(1, 16)
    )
    path.write_text(f"# Standup\n\n## Verbatim transcript\n\n{bullets}\n", encoding="utf-8")


def run_cli(argv: list[str]) -> tuple[int, str]:
    """Invoke main() end-to-end with the given arguments, capturing stdout.
    The reporting bug lived entirely in main(), below every unit-testable helper —
    only a real invocation can catch it."""
    buffer = io.StringIO()
    saved_argv = sys.argv
    sys.argv = ["verify_transcripts.py", *argv]
    try:
        with contextlib.redirect_stdout(buffer):
            code = v.main()
    finally:
        sys.argv = saved_argv
    return code, buffer.getvalue()


def reporting_cases(corpus: pathlib.Path) -> list[tuple[str, bool, str]]:
    """(label, passed, detail) for the listing-vs-corpus contract. Every check runs
    against the SAME clean corpus the ritual would see on a good day."""
    cases: list[tuple[str, bool, str]] = []

    code, out = run_cli([str(corpus)])
    cases.append(("clean corpus exits 0", code == 0, f"expected exit 0, got {code}"))
    cases.append((
        "unfiltered summary counts the corpus",
        CLEAN_CORPUS_SUMMARY in out,
        f"expected {CLEAN_CORPUS_SUMMARY!r} in:\n{out}",
    ))
    cases.append((
        "human success names control class",
        "Control class: diagnostic" in out,
        f"success output omitted its control class:\n{out}",
    ))
    cases.append((
        "human success names unverified remainder",
        "Unverified remainder:" in out,
        f"success output omitted its unverified remainder:\n{out}",
    ))

    code, out = run_cli([str(corpus), "--only-incomplete"])
    cases.append(("clean corpus exits 0 under --only-incomplete", code == 0, f"got exit {code}"))
    cases.append((
        "--only-incomplete never prints 'Total: 0 files' on a non-empty corpus",
        "Total: 0 files" not in out,
        "a clean 6-file corpus reported 'Total: 0 files' — indistinguishable from a "
        f"wrong path or an empty directory:\n{out}",
    ))
    cases.append((
        "--only-incomplete keeps the corpus counters",
        CLEAN_CORPUS_SUMMARY in out,
        f"expected {CLEAN_CORPUS_SUMMARY!r} in:\n{out}",
    ))
    cases.append((
        "--only-incomplete says the listing is filtered",
        "(listing filtered to incomplete only)" in out,
        f"summary did not disclose the active filter:\n{out}",
    ))

    code, out = run_cli([str(corpus), "--only-incomplete", "--json"])
    payload = json.loads(out)
    # .get(), not [] — a stale copy predating a key must report a failed check, not
    # crash the runner. Diagnosing a stale install is the exact case these tests serve.
    for label, key, want in (
        ("total_files is the corpus", "total_files", 6),
        ("listed_count is the filtered rows", "listed_count", 0),
        ("rows match listed_count", "results", []),
        ("incomplete_count", "incomplete_count", 0),
        ("skipped_count survives filtering", "skipped_count", 2),
        ("no_source_count survives filtering", "no_source_count", 1),
        ("control class", "control_class", "diagnostic"),
        ("authority receipt", "issues_authority_receipt", False),
        ("enforcement outcome", "enforcement_outcome", "complete-corpus"),
    ):
        cases.append((
            f"--json {label}",
            payload.get(key, "<missing>") == want,
            f"{key}={payload.get(key, '<missing>')!r}, want {want!r} — full payload: {payload}",
        ))
    cases.append((
        "--json names unverified remainder",
        bool(payload.get("unverified_remainder")),
        f"unverified_remainder missing or empty — full payload: {payload}",
    ))

    # The other direction: filtering must still filter, and a real failure must still fail.
    write_summary_only(corpus / "summary-only.md")
    code, out = run_cli([str(corpus), "--only-incomplete"])
    cases.append(("an incomplete file exits 1", code == 1, f"expected exit 1, got {code}"))
    cases.append((
        "the listing still shows only incomplete rows",
        "summary-only.md" in out and "complete-1.md" not in out,
        f"listing was not filtered to incomplete:\n{out}",
    ))
    cases.append((
        "totals grow with the corpus, not with the listing",
        "Total: 7 files — 1 incomplete, 2 skipped, 1 no-source-transcript." in out,
        f"summary did not describe the 7-file corpus:\n{out}",
    ))

    return cases


def main() -> int:
    failures = []

    skill_text = (pathlib.Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    skill_version_match = re.search(r'^  version: "([^"]+)"$', skill_text, re.MULTILINE)
    if not skill_version_match or skill_version_match.group(1) != v.SCRIPT_VERSION:
        failures.append(
            "VERSION detector version must match SKILL.md metadata version — "
            f"detector={v.SCRIPT_VERSION!r}, skill="
            f"{skill_version_match.group(1) if skill_version_match else '<missing>'!r}"
        )

    for label, line, want in SPEAKER_CASES:
        got = bool(v.SPEAKER_RE.search(line))
        if got != want:
            failures.append(f"SPEAKER_RE {label!r}: expected {want}, got {got} — {line!r}")

    for label, line, want in STANDALONE_TS_CASES:
        got = bool(v.STANDALONE_TS_RE.search(line))
        if got != want:
            failures.append(f"STANDALONE_TS_RE {label!r}: expected {want}, got {got} — {line!r}")

    # End-to-end: a realistic Plaud transcript body must clear the default thresholds.
    plaud_body = "\n".join(
        f"**[{m:02d}:00 - {m:02d}:30] {'Sam Rivera' if m % 2 else 'Speaker 2'}:** line {m}"
        for m in range(1, 16)
    )
    if v.count_speaker_lines(plaud_body) < 10:
        failures.append(
            f"realistic Plaud body counted {v.count_speaker_lines(plaud_body)} speaker lines, need >=10"
        )

    # End-to-end: a summary-shaped body must NOT clear them.
    summary_body = "\n".join(
        f"* Topic {m} was discussed at length by the group (00:{m:02d}:12)." for m in range(1, 16)
    )
    if v.count_speaker_lines(summary_body) >= 10:
        failures.append(
            f"summary body counted {v.count_speaker_lines(summary_body)} speaker lines, must stay <10"
        )

    # Reporting layer: --only-incomplete filters the listing, never the counters.
    with tempfile.TemporaryDirectory() as tmp:
        corpus = pathlib.Path(tmp)
        write_clean_corpus(corpus)
        reporting = reporting_cases(corpus)

    for label, passed, detail in reporting:
        if not passed:
            failures.append(f"REPORTING {label!r}: {detail}")

    total = len(SPEAKER_CASES) + len(STANDALONE_TS_CASES) + 3 + len(reporting)
    if failures:
        print(f"FAILED — {len(failures)} of {total} checks:")
        for f in failures:
            print("  -", f)
        return 1
    print(
        f"OK — {total} checks passed (Plaud spaced/unspaced/en-dash, Gemini, "
        "negative controls, listing-vs-corpus reporting)"
    )
    return 0



def test_detector_version_patterns_and_reporting_cases():
    """The script-style checks above, run by pytest (the release checks used to run main())."""
    assert main() == 0


def _write(folder, name, text):
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


DIALOGUE = "".join(f"00:{m:02d}:00\n**Ana Ruiz:** point {m}.\n**Ben Ode:** reply {m}.\n" for m in range(12))


def test_e15_a_summary_only_save_fails_unless_it_carries_the_no_source_marker(tmp_path):
    summary = _write(tmp_path, "standup-2026-10-05.md", "# Standup\n\n## Summary\nWe discussed the release.\n")
    assert v.audit_files([summary])[0]["status"] == "INCOMPLETE"
    assert v.main(["--file", str(summary), "--json"]) == 1
    marked = _write(tmp_path, "one-on-one-2026-10-05.md",
                    "# 1:1\n\n<!-- VERIFIER: no-source-transcript --> recorded without transcription\n\nNotes.\n")
    assert v.audit_files([marked])[0]["status"] == "OK (no-source-transcript)"
    full = _write(tmp_path, "planning-2026-10-05.md", "## Verbatim transcript\n\n" + DIALOGUE)
    assert v.audit_files([full])[0]["status"] == "OK"


def test_e16_inline_timestamps_and_a_transcript_heading_without_dialogue_are_incomplete(tmp_path):
    body = "## Verbatim transcript\n\n" + "\n".join(f"* Topic {m} came up at 00:{m:02d}:12 and was discussed." for m in range(20))
    assert v.audit_files([_write(tmp_path, "review-2026-10-05.md", body)])[0]["status"] == "INCOMPLETE"


def test_e17_plaud_single_speaker_and_undiarized_transcripts_pass(tmp_path):
    single = "\n".join(f"**[{m:02d}:00 - {m:02d}:30] Sam Rivera:** line {m}" for m in range(1, 16))
    assert v.audit_files([_write(tmp_path, "plaud-2026-10-05.md", single)])[0]["status"] == "OK"
    undiarized = "\n".join(f"{m:02d}:{s:02d}\nwords spoken at this point" for m in range(3) for s in range(0, 60, 5))
    assert v.audit_files([_write(tmp_path, "walk-2026-10-05.md", undiarized)])[0]["status"] == "OK"


def test_e18_only_incomplete_keeps_the_corpus_total_and_a_wrong_path_exits_two(tmp_path, capsys):
    _write(tmp_path, "planning-2026-10-05.md", "## Verbatim transcript\n\n" + DIALOGUE)
    _write(tmp_path, "standup-2026-10-05.md", "## Verbatim transcript\n\n" + DIALOGUE)
    assert v.main([str(tmp_path), "--only-incomplete"]) == 0
    assert "Total: 2 files — 0 incomplete" in capsys.readouterr().out
    assert v.main([str(tmp_path / "missing")]) == 2
    empty = tmp_path / "empty"
    empty.mkdir()
    assert v.main([str(empty)]) == 2


def test_e19_meta_gdoc_and_email_files_are_skipped_and_named(tmp_path, capsys):
    for name in ("_BACKFILL_TODO.md", "gdoc-roadmap.md", "email-thread-1.md"):
        _write(tmp_path, name, "not a meeting")
    _write(tmp_path, "standup-2026-10-05.md", "## Verbatim transcript\n\n" + DIALOGUE)
    assert v.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert out.count("SKIPPED") == 3 and "gdoc-roadmap.md" in out and "3 skipped" in out


def test_exact_files_refuse_a_symlink_alias_and_a_digest_mismatch(tmp_path):
    target = _write(tmp_path, "standup-2026-10-05.md", "## Verbatim transcript\n\n" + DIALOGUE)
    alias = tmp_path / "alias.md"
    alias.symlink_to(target)
    assert v.main(["--file", str(alias)]) == 2
    import hashlib
    import json as _json
    manifest = _write(tmp_path, "manifest.json", _json.dumps([{"path": str(target), "sha256": "0" * 64}]))
    assert v.main(["--saved-manifest", str(manifest)]) == 2
    good = _write(tmp_path, "good.json", _json.dumps([{"path": str(target),
                                                       "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}]))
    assert v.main(["--saved-manifest", str(good)]) == 0


def test_a_short_saved_meeting_can_be_checked_against_its_primary_source(tmp_path):
    words = "00:08:15\n**Ada:** Use the east gate.\n**Bo:** I have the key."
    source = _write(tmp_path, "primary.txt", words)
    record = _write(tmp_path, "brief.md", "## Verbatim transcript\n" + words + "\n## Generated notes\nA recap.")
    assert v.main(["--file", str(record)]) == 1
    args = ["--file", str(record), "--source-transcript", str(source)]
    assert v.main(args) == 0
    source.write_text(words + "\n**Ada:** One last thing.")
    assert v.main(args) == 1
    source.write_text(words)
    for bad in (words.replace("east", "west"), words.replace("Ada", "Bo"), "I have the key.", "00:08:15"):
        record.write_text("## Verbatim transcript\n" + bad)
        assert v.main(args) == 1
    record.write_text("## Generated notes\n" + words)
    assert v.main(args) == 1
    assert v.main([str(tmp_path), "--source-transcript", str(source)]) == 2


def test_three_turn_archive_checks_the_speech_with_earlier_headings(tmp_path, capsys):
    words = "00:04:00\nAda: What time?\nRay: At noon.\nAda: See you then."
    source = _write(tmp_path, "primary.txt", words)
    record = tmp_path / "saved.md"
    args = ["--file", str(record), "--source-transcript", str(source), "--json"]
    for heading, notes in (("## 📖 Verbatim transcript", "## Generated notes"),
                           ("## Transcript (verbatim)", "## Gemini notes — summary"),
                           ("### Verbatim transcript — primary source", "### AI-generated notes"),
                           ("## Full transcript", "## Notes (generated)")):
        def saved(passage):
            return f"# Review\n{heading}\n{passage}\n{notes}\n{words}\n"
        record.write_text(saved(words))
        before = record.read_bytes()
        assert v.main(args[:2] + ["--json"]) == 1
        assert "--source-transcript" in json.loads(capsys.readouterr().out)["results"][0]["reason"]
        assert v.main(args) == 0 and record.read_bytes() == before
        for edit in (words.replace("noon", "midnight"), words.rsplit("\n", 1)[0], "",
                     words + "\n" + heading + "\n" + words, words.replace("Ray:", "Sam:")):
            record.write_text(saved(edit))
            assert v.main(args) == 1
        capsys.readouterr()
    for label in ("Transcript summary", "Generated notes", "Notes on the transcript"):
        record.write_text(f"## {label}\n{words}\n")
        assert v.main(args) == 1


def test_archived_primary_stops_before_notes_and_never_uses_an_appendix(tmp_path):
    words = "00:04:00\nAda: How many?\nRay: Seven.\nAda: Good."
    source = _write(tmp_path, "primary.txt", words)
    record = tmp_path / "saved.md"
    args = ["--file", str(record), "--source-transcript", str(source), "--json"]
    for label, tail in (("# Transcript", "# Appendix · Gemini notes"),
                        ("## Transcript as returned", "## Gemini notes"),
                        ("## Conversation from Google Meet", "## Source notes and recordings"),
                        ("## Transcript from Google Meet", "## Appendix A")):
        appendix = f"{tail}\n## Full transcript\n{words}\n"
        for text, expected in ((words, 0), ("", 1), (words.replace("Seven", "Eight"), 1),
                               (words + "\n" + words, 1), (words + "\n" + label + "\n" + words, 1)):
            record.write_text("# Review\n" + label + "\n" + text + "\n" + appendix)
            before = record.read_bytes()
            assert v.main(args) == expected and record.read_bytes() == before
        for lead in ("", "## Generated notes\n", "## Recorder notes\n"):
            record.write_text("# Review\n" + lead + appendix)
            assert v.main(args) == 1
    exported = "# Review\n## Tool notes — lossy derivative\nAn estimate.\n## Verbatim transcript\n" + words
    record.write_text(exported)
    assert v.main(args) == 0
    record.write_text(exported.replace("## Verbatim", "### Verbatim"))
    assert v.main(args) == 1
    for title in ("## Conversation with the editor", "# Transcript summary", "## Transcript as summarized"):
        record.write_text(title + "\n" + words)
        assert v.main(args) == 1


def test_primary_check_covers_all_speech_even_when_the_counts_already_pass(tmp_path):
    import hashlib
    import json
    words = "".join(f"00:{i:02d}:00\n**Ada:** Use door {i}.\n**Bo:** Confirmed.\n" for i in range(6))
    short = "00:15:00\n**Pia:** Water the plants.\n**Ash:** I will."
    primary = _write(tmp_path, "primary.txt", words + short)
    first = _write(tmp_path, "z.md", "## Verbatim transcript\n" + words)
    last = _write(tmp_path, "a.md", "## Verbatim transcript\n" + short)
    def check(*files):
        rows = [{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
        manifest = _write(tmp_path, "set.json", json.dumps(rows))
        return v.main(["--saved-manifest", str(manifest), "--source-transcript", str(primary), "--json"])
    assert check(first, last) == 0  # chronological order differs from filename order
    assert check(first) == 1
    assert v.main(["--file", str(first), "--source-transcript", str(primary)]) == 1
    for edited in (words.replace("door", "gate", 1), words + short, words + words, words + v.NO_SOURCE_TRANSCRIPT_MARKER):
        first.write_text("## Verbatim transcript\n" + edited)
        assert check(first, last) == 1
    first.write_text("## Verbatim transcript\n" + words + short)
    assert check(first) == 0
    primary.write_text("")
    assert check(first) == 1


def test_a_meeting_that_resumes_after_a_second_conversation_needs_exact_source_ranges(tmp_path):
    import hashlib
    import json
    start = "00:00:00\n**Ada:** Check the first chart."
    middle = "00:01:00\n**Tom:** Has the bus arrived?\n**Sue:** It is here."
    resumed = "00:12:00\n**Bo:** Check the second chart."
    extra = "00:00:30\n**Ada:** I have the printout."
    source = _write(tmp_path, "primary.txt", "\r\n\r\n".join([start, middle, resumed]))
    first = _write(tmp_path, "charts.md", "## Verbatim transcript\n" + "\n".join([start, extra, resumed]))
    second = _write(tmp_path, "bus.md", "## Verbatim transcript\n" + middle)
    rows = [{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in [first, second]]
    def check(ranges):
        rows[0]["source_ranges"] = ranges
        manifest = _write(tmp_path, "set.json", json.dumps(rows))
        return v.main(["--saved-manifest", str(manifest), "--source-transcript", str(source)])
    assert check([[1, 2, 1], [6, 7, 5]]) == 0
    assert check([[6, 7, 5], [1, 2, 1]]) == 1
    assert check([[1, 2, 1], [6, 7, 3]]) == 1
    assert check([[1, 2, 1]]) == 1
    assert check(None) == 1


def _paired_exports(folder, extra=""):
    import hashlib

    start = "00:00:00\n**Ada:** Where is the chart?"
    shared = "00:00:20\n**Bo:** Below the heading."
    finish = "00:00:30\n**Ada:** I see it."
    other = "00:10:00\n**Cy:** Water the plants.\n**Dee:** Done."
    first = _write(folder, "first.txt", "\r\n".join((start, shared, other)))
    second = _write(folder, "second.txt", shared + "\n" + finish)
    chart = _write(folder, "chart.md", "## Verbatim transcript\n" + start + "\n\n" + shared + extra +
                   "\n" + finish + "\n## Generated notes\nThe chart is ready.\n")
    plants = _write(folder, "plants.md", "## Transcript\n" + other)

    def row(path, **ranges):
        return dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), **ranges)
    a = _write(folder, "first.json", json.dumps([row(plants), row(chart, source_ranges=[[1, 4, 1]])]))
    spans = [[1, 2, 3], [3, 4, 6]] if extra else [[1, 4, 3]]
    b = _write(folder, "second.json", json.dumps([row(chart, source_ranges=spans)]))
    return [str(first), str(a)], [str(second), str(b)]


def _paired_check(first, second, *options):
    return v.main(["--source-transcript", first[0], "--saved-manifest", first[1],
                   "--also-source", *second, "--json", *options])


def _named_meetings(folder, three):
    import hashlib

    names = (["## Morning session", "## Second call", "## Afternoon continuation"] if three else
             ["## Opening recorded by Plaud", "## Remaining conversation"])
    words = ["00:00:01\nAda: Which route?", "00:00:12\nBea: East.", "00:00:22\nAda: Thank you."][:len(names)]
    saved = folder / "record.md"
    head = "# Review\n> Sources: two recordings\n**Date:** 2026-12-12\n"
    speech = [name + "\n" + text + "\n" for name, text in zip(names, words)]
    tail = "## Notes\n## Follow-up\n" + "\n".join(words) + "\n## Other notes\n"
    record = head + "".join(speech) + tail
    first = _write(folder, "one.txt", "\r\n".join(words[::2]))
    second = _write(folder, "two.txt", words[1])

    def digest(file):
        return hashlib.sha256(file.read_bytes()).hexdigest()

    def prepare(body=record, labels=names, intro_digest=None):
        saved.write_text(body)
        row = dict(path=str(saved), sha256=digest(saved), primary_sections=labels)
        if intro_digest is not None:
            row["introduction_sha256"] = intro_digest
        left = dict(row, source_sha256=digest(first), source_ranges=[[1, 2, 1], [3, 4, 5]] if three else [[1, 2, 1]])
        right = dict(row, source_sha256=digest(second), source_ranges=[[1, 2, 3]])
        a = _write(folder, "one.json", json.dumps([left]))
        b = _write(folder, "two.json", json.dumps([right]))
        return [str(first), str(a)], [str(second), str(b)]

    return saved, prepare, names, speech, record


def test_reviewed_sections_match_only_in_a_joint_source_check(tmp_path, capsys):
    for three in (False, True):
        saved, prepare, names, _, _ = _named_meetings(tmp_path, three)
        one, two = prepare()
        before = {f: f.read_bytes() for f in tmp_path.iterdir()}
        assert v.main(["--source-transcript", one[0], "--file", str(saved), "--json"]) == 1
        assert v.main(["--source-transcript", one[0], "--saved-manifest", one[1], "--json"]) == 2
        capsys.readouterr()
        for a, b in ((one, two), (two, one)):
            assert _paired_check(a, b) == 0
            raw = capsys.readouterr().out
            report = json.loads(raw)
            assert report["source_count"] == 2 and report["issues_authority_receipt"] is False
            assert report["results"][0]["reviewed_sections"] == len(names)
            assert all(name not in raw for name in names) and "Which route?" not in raw
        assert before == {f: f.read_bytes() for f in tmp_path.iterdir()}


def test_reviewed_recording_context_requires_an_exact_independent_digest_and_cannot_hide_speech(tmp_path, capsys):
    import hashlib

    for three in (False, True):
        saved, prepare, names, _, record = _named_meetings(tmp_path, three)
        body = record[record.index(names[0]):]
        intro = "# Review\n> Sources: two recordings\n> **Date:** 2026-12-12\n\n"
        if three:
            intro += ("The operator started the recorder at 09:30 local time.\n\n"
                      "The second device captured the call between sessions.\n\n"
                      "The same two speakers returned for the continuation.\n\n")
        else:
            intro += ("The first recorder captured the opening.\n\n"
                      "The [source list](https://example.invalid/archive) identifies both speakers.\n\n")
            heading = "## Remainder captured by Device Name"
            body = body.replace(names[1], heading)
            names = [names[0], heading]

        def digest(prefix):
            return hashlib.sha256(prefix.encode("utf-8")).hexdigest()

        assert _paired_check(*prepare(intro + body, names)) == 1
        assert _paired_check(*prepare(intro + body, names, "0" * 64)) == 1
        assert _paired_check(*prepare(intro + body, names, digest(intro))) == 0
        if not three:
            for subject, expected in (("Discussion", 0), ("Summary", 1), ("Notes", 1)):
                alternative = heading.replace("Remainder", subject)
                assert _paired_check(*prepare(intro + body.replace(heading, alternative),
                                              [names[0], alternative], digest(intro))) == expected
        assert _paired_check(*prepare(intro + "\n" + body, names, digest(intro))) == 1
        crlf = intro.replace("\n", "\r\n")
        assert _paired_check(*prepare(crlf + body, names, digest(intro))) == 1
        assert _paired_check(*prepare(crlf + body, names, digest(crlf))) == 0
        assert saved.read_bytes() == (crlf + body).encode()
        for hidden in ("00:00:00", "Ada: A missing turn.", "**Bo:** A turn.", "> [00:01] Ada: A turn.",
                       "## Unlisted call\n00:01:00\nAda: A line.", "## Notes\nA summary.", "Summary: A decision.",
                       "## Appendix\n## Earlier conversation", "00:09:15 Speaker 1: A turn."):
            prefix = intro + hidden + "\n\n"
            assert _paired_check(*prepare(prefix + body, names, digest(prefix))) == 1
        assert _paired_check(*prepare(intro + body.replace("East.", "West.", 1), names, digest(intro))) == 1
        a, b = prepare(intro + body, names, digest(intro))
        other = pathlib.Path(b[1])
        data = json.loads(other.read_bytes())
        del data[0]["introduction_sha256"]
        other.write_text(json.dumps(data))
        assert _paired_check(a, b) == 2
        capsys.readouterr()


def test_reviewed_sections_cannot_skip_speech_or_take_notes_or_an_appendix(tmp_path, capsys):
    for three in (False, True):
        saved, prepare, names, speech, record = _named_meetings(tmp_path, three)
        for broken in (record.replace(speech[1], "", 1), record.replace(speech[1], "## Appendix\n" + speech[1], 1),
                       record.replace(speech[1], "## Generated notes\n" + speech[1], 1),
                       record.replace("East.", "West.", 1), record.replace("Bea:", "Ada:", 1),
                       record.replace("00:00:12", "00:00:13", 1), record.replace(speech[0], speech[0] * 2, 1),
                       record.replace(names[0], names[0].lower()), record.replace(names[0], "#" + names[0]),
                       record.replace(names[1], "## Extra conversation\n" + names[1]),
                       record.replace(names[1], "Bea: Another line.\n" + names[1]),
                       record.replace(names[0], "00:00:00\nAda: A missing line.\n" + names[0]),
                       record.replace(names[0], "```\n" + names[0]) + "```\n"):
            assert _paired_check(*prepare(broken)) == 1
            capsys.readouterr()
        for fake in ("## Notes for the call", "## Morning session summary", "## Appendix · conversation",
                     "## Action items from the session", "## Discussion"):
            assert _paired_check(*prepare(record.replace(names[0], fake), [fake, *names[1:]])) == 1
        assert _paired_check(*prepare(labels=names[::-1])) == 1
        if three:
            assert _paired_check(*prepare(labels=names[::2])) == 1
        capsys.readouterr()


def test_reviewed_sections_bind_the_selection_to_both_exports_ranges_and_filing(tmp_path, capsys):
    saved, prepare, names, _, record = _named_meetings(tmp_path, True)
    for key, value in (("source_sha256", "0" * 64), ("source_sha256", None), ("source_ranges", None),
                       ("primary_sections", None), ("primary_sections", [names[0], names[0]]),
                       ("primary_sections", names[::-1]), ("primary_sections", names[::2])):
        a, b = prepare()
        right = pathlib.Path(b[1])
        row, = json.loads(right.read_bytes())
        if value is None:
            del row[key]
        else:
            row[key] = value
        right.write_text(json.dumps([row]))
        assert _paired_check(a, b) == 2
    a, b = prepare()
    assert _paired_check([a[0], b[1]], [b[0], a[1]]) == 2
    saved.write_text(record + "\n")
    assert _paired_check(a, b) == 2
    a, b = prepare()
    manifest = pathlib.Path(a[1])
    row, = json.loads(manifest.read_bytes())
    row["source_ranges"] = [[1, 2, 1]]
    manifest.write_text(json.dumps([row]))
    capsys.readouterr()
    assert _paired_check(a, b) == 1
    result, = json.loads(capsys.readouterr().out)["results"]
    assert result["failed_sources"] == [1] and result["unmatched_saved_ranges"] == [[5, 6]]
    pathlib.Path(b[0]).write_text("00:00:12\nBea: West.")
    assert _paired_check(*prepare()) == 1


def test_recorder_sections_count_toward_the_joint_check_in_file_order(tmp_path):
    import hashlib

    start = "00:00:00\nAda: Where?"
    middle = "00:01:10\nBo: Here."
    finish = "00:02:20\nAda: I see it."
    record = tmp_path / "meeting.md"
    first = _write(tmp_path, "recorder.txt", start + "\n" + finish)
    second = _write(tmp_path, "meet.txt", middle)

    def check(filed):
        record.write_text(filed)
        row = dict(path=str(record), sha256=hashlib.sha256(record.read_bytes()).hexdigest())
        a = _write(tmp_path, "recorder.json", json.dumps([dict(row, source_ranges=[[1, 2, 1], [3, 4, 5]])]))
        b = _write(tmp_path, "meet.json", json.dumps([dict(row, source_ranges=[[1, 2, 3]])]))
        return _paired_check([str(first), str(a)], [str(second), str(b)])

    opening = "## Opening captured by Plaud\n" + start
    center = "## Transcript from Google Meet\n" + middle
    end = "## Continuation captured by Plaud\n" + finish
    full = "\n".join([opening, center, end, "## Recorder notes", start, middle, finish])
    for source in ("captured by", "recorded by", "from"):
        assert check(full.replace("Opening captured by", "Opening " + source)) == 0
    for part in (opening, center, end):
        assert check(full.replace(part, "", 1)) == 1
        assert check(full.replace(part, part + "\n" + part, 1)) == 1
    for old, new in (("Where?", "When?"), ("Bo:", "Jo:"), ("00:02:20", "00:02:21"),
                     ("## Opening", "### Opening"), ("## Continuation", "## Opening")):
        assert check(full.replace(old, new, 1)) == 1
    assert check(center + "\n" + end) == 1


def test_combined_coverage_detects_a_duplicate_at_the_join_even_with_fresh_hashes(tmp_path, capsys):
    first, second = _paired_exports(tmp_path, "\n**Bo:** Below the heading.")
    for source, manifest in (first, second):
        assert v.main(["--source-transcript", source, "--saved-manifest", manifest, "--json"]) == 0
        assert not json.loads(capsys.readouterr().out)["incomplete_count"]
    assert _paired_check(first, second, "--only-incomplete") == 1
    raw = capsys.readouterr().out
    assert "Below the heading" not in raw and "I see it" not in raw
    report = json.loads(raw)
    assert report["total_files"] == 2 and report["incomplete_count"] == 1
    problem, = report["results"]
    assert problem["file"] == "chart.md" and problem["unmatched_saved_lines"] == 1

    # A third distinct recording with that exact passage can account for the gap.
    third = _write(tmp_path, "third.txt", "**Bo:** Below the heading.")
    row, = json.loads(pathlib.Path(second[1]).read_text())
    row["source_ranges"] = [[1, 1, 5]]
    manifest = _write(tmp_path, "third.json", json.dumps([row]))
    assert _paired_check(first, second, "--also-source", str(third), str(manifest)) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["source_count"] == 3 and report["incomplete_count"] == 0


def test_joint_check_accepts_overlap_and_split_but_cannot_hide_a_missing_primary_line(tmp_path, capsys):
    first, second = _paired_exports(tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    for a, b in ((first, second), (second, first)):
        assert _paired_check(a, b) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["total_files"] == report["source_count"] == 2
        assert report["issues_authority_receipt"] is False
        assert {row["file"] for row in report["results"]} == {"chart.md", "plants.md"}
    assert before == {p: p.read_bytes() for p in tmp_path.iterdir()}
    pathlib.Path(second[0]).write_text("00:00:20\n**Bo:** Below the heading.\n00:00:30\n**Ada:** I see it.\n**Bo:** A footnote.")
    for a, b in ((first, second), (second, first)):
        assert _paired_check(a, b) == 1
        assert json.loads(capsys.readouterr().out)["incomplete_count"] == 1


def test_whole_exports_can_overlap_in_a_longer_filing_without_hand_counted_ranges(tmp_path, capsys):
    import hashlib

    opening = "00:00:00\nAda: The report is here."
    middle = "00:00:12\nBen: Where is it?"
    ending = "00:00:25\nAda: In the folder."
    record = tmp_path / "filed.md"
    saved = tmp_path / "saved.json"
    first = [str(_write(tmp_path, "one.txt", opening + "\n" + middle)), str(saved)]
    second = [str(_write(tmp_path, "two.txt", middle + "\n" + ending)), str(saved)]

    def review(*passages):
        record.write_text("## Transcript\n" + "\n\n".join(passages) + "\n## Notes\n" + ending)
        saved.write_text(json.dumps([dict(path=str(record), sha256=hashlib.sha256(record.read_bytes()).hexdigest())]))

    review(opening, middle, ending)
    for a, b in ((first, second), (second, first)):
        assert _paired_check(a, b) == 0
        assert not json.loads(capsys.readouterr().out)["issues_authority_receipt"]
    assert v.main(["--source-transcript", first[0], "--saved-manifest", first[1]]) == 1
    capsys.readouterr()
    for changed in ("them", "folder!", "Folder."):
        review(opening, middle, ending.replace("folder.", changed))
        assert _paired_check(first, second) == 1
        raw = capsys.readouterr().out
        assert "folder" not in raw.lower() and "Ada" not in raw
        row, = json.loads(raw)["results"]
        assert row["failed_sources"] == [2] and row["unmatched_saved_ranges"] == [[5, 6]]
        assert row["reason"].startswith("source 2: no single placement of this export in the saved conversation")
    review(opening, middle, ending.replace("folder.", "folder. "))  # a space at the end is no word, time or speaker
    assert _paired_check(first, second) == 0
    capsys.readouterr()
    review(opening, middle, opening, middle, ending)
    assert _paired_check(first, second) == 1
    assert json.loads(capsys.readouterr().out)["results"][0]["failed_sources"] == [1]
    review(opening, middle, ending, "Ben: One more question.")
    assert _paired_check(first, second) == 1
    row, = json.loads(capsys.readouterr().out)["results"]
    assert row["unmatched_saved_lines"] == 1 and row["unmatched_saved_ranges"] == [[7, 7]]


def test_failed_exports_remain_identifiable_if_another_source_covers_every_line(tmp_path, capsys):
    first, second = _paired_exports(tmp_path)
    pathlib.Path(second[0]).write_text("00:01:00\nBen: Different.")
    assert _paired_check(first, second) == 1
    row = next(x for x in json.loads(capsys.readouterr().out)["results"] if x["file"] == "chart.md")
    assert row["failed_sources"] == [2] and row["unmatched_saved_ranges"] == [[5, 6]]
    chart = tmp_path / "chart.md"
    extra = _write(tmp_path, "complete.txt", chart.read_text().split("\n## Generated")[0].split("\n", 1)[1])
    reviewed, = json.loads(pathlib.Path(second[1]).read_text())
    del reviewed["source_ranges"]
    manifest = _write(tmp_path, "complete.json", json.dumps([reviewed]))
    assert _paired_check(first, second, "--also-source", str(extra), str(manifest)) == 1
    row = next(x for x in json.loads(capsys.readouterr().out)["results"] if x["file"] == "chart.md")
    assert row["failed_sources"] == [2] and "unmatched_saved_lines" not in row


def test_joint_check_needs_distinct_exports_and_one_reviewed_snapshot_per_file(tmp_path):
    first, second = _paired_exports(tmp_path)
    assert _paired_check(first, first) == 2
    assert v.main([str(tmp_path), "--also-source", *second]) == 2
    assert v.main(["--file", str(tmp_path / "chart.md"), "--source-transcript", first[0],
                   "--also-source", *second]) == 2
    assert v.main(["--saved-manifest", first[1], "--also-source", *second]) == 2
    manifest = pathlib.Path(second[1])
    rows = json.loads(manifest.read_text())
    rows[0]["sha256"] = "0" * 64
    manifest.write_text(json.dumps(rows))
    assert _paired_check(first, second) == 2
    manifest.unlink()
    assert _paired_check(first, second) == 2


def test_the_remainder_points_only_at_files_this_skill_ships(tmp_path, capsys):
    """It told readers to run transcript_primary.py, which v5 cut (references/preserved.md: the need is a
    reading rule). Every script or reference the run names must exist in this skill, in both output modes."""
    skill = pathlib.Path(v.__file__).resolve().parent
    _write(tmp_path, "standup-2026-10-05.md", "## Verbatim transcript\n\n" + DIALOGUE)
    assert v.main([str(tmp_path)]) == 0 and v.main([str(tmp_path), "--json"]) == 0
    named = re.findall(r"[\w/.-]+\.(?:py|md)\b", "\n".join(v.UNVERIFIED_REMAINDER))
    assert named and [n for n in named if not (skill / n).is_file()] == []
    out = capsys.readouterr().out
    assert all(item in out for item in v.UNVERIFIED_REMAINDER) and "transcript_primary" not in out
    assert "### Step 4.6: Resolve attribution from the verbatim transcript" in (
        skill / "references" / "protocol-steps.md").read_text(encoding="utf-8")


def test_runs_under_apple_python(tmp_path):
    import subprocess
    if not pathlib.Path("/usr/bin/python3").exists():
        import pytest
        pytest.skip("/usr/bin/python3 is not on this host")
    _write(tmp_path, "standup-2026-10-05.md", "## Verbatim transcript\n\n" + DIALOGUE)
    done = subprocess.run(["/usr/bin/python3", str(pathlib.Path(v.__file__)), str(tmp_path)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


if __name__ == "__main__":
    sys.exit(main())


def test_a_docs_image_key_is_redacted_and_a_saved_one_fails_the_audit(tmp_path, capsys):
    """An operations session, 2026-10-13: Gemini notes exported to markdown link screenshots on
    googleusercontent.com with an access key, and 94 keys had reached saved transcripts unnoticed."""
    keyed = "![](https://lh7-rt.googleusercontent.com/docsz/AD_4nXfixture?key=k3yV4lue&w=640)"
    redacted = "![](https://lh7-rt.googleusercontent.com/docsz/AD_4nXfixture?key=REDACTED&w=640)"
    assert v.redact_image_keys(keyed) == redacted and v.redact_image_keys(redacted) == redacted
    assert v.redact_image_keys("https://example.com/a?key=keep") == "https://example.com/a?key=keep"
    saved = _write(tmp_path, "planning-2026-10-05.md", "## Verbatim transcript\n\n" + DIALOGUE + "\n" + keyed + "\n")
    assert v.audit_files([saved])[0]["keyed_image_links"] == 1
    assert v.main([str(tmp_path)]) == 1 and "planning-2026-10-05.md" in capsys.readouterr().out
    saved.write_text(v.redact_image_keys(saved.read_text(encoding="utf-8")), encoding="utf-8")
    assert v.main([str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["keyed_image_files"] == []


def test_a_docs_images_rt_key_is_redacted_and_audited_like_the_first_host(tmp_path):
    """An operations session, 2026-10-20: Gemini notes also link docs.google.com/docs-images-rt/ with an
    access key, and 14 were committed because this check knew only googleusercontent.com."""
    keyed = "![image](https://docs.google.com/docs-images-rt/AD_4nXfixture=s2048?key=k3yV4lue)"
    redacted = "![image](https://docs.google.com/docs-images-rt/AD_4nXfixture=s2048?key=REDACTED)"
    assert v.redact_image_keys(keyed) == redacted and v.redact_image_keys(redacted) == redacted
    bracketed = redacted.replace("REDACTED", "[REDACTED]")  # a hand redaction is not a live key
    assert v.redact_image_keys(bracketed) == bracketed
    saved = _write(tmp_path, "review-2026-10-20.md", "## Verbatim transcript\n\n" + DIALOGUE + "\n" + keyed + "\n")
    assert v.audit_files([saved])[0]["keyed_image_links"] == 1
    saved.write_text(bracketed + "\n" + DIALOGUE, encoding="utf-8")
    assert v.audit_files([saved])[0].get("keyed_image_links", 0) == 0
