"""Recordings that overlap (1.10.0): what a reviewer may set aside, and what the check still refuses.

Real filings could not pass the joint check of 1.9.0, which wanted every line of every export in the
saved file, letter for letter. Only counts of those filings were reported. These invented
meetings have their shapes: a Meet transcript with a title, a date and closing lines, written
`**Name: **words`; a second recorder that hears the same speech in other words, numbers its speakers,
and can put a turn's time on the line above it; a saved file with the filer's own list or table."""
import contextlib
import hashlib
import importlib.util
import io
import json
import pathlib

import pytest

_spec = importlib.util.spec_from_file_location(
    "verify_transcripts_overlap", pathlib.Path(__file__).resolve().parents[1] / "verify_transcripts.py")
v = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v)

WORDS = ("the report budget review launch plan team we need to move this next week because vendor contract number "
         "draft agree think should finish before friday morning design queue ticket release server test result "
         "customer notice legal copy editor story photo desk print deadline schedule shift update share send read "
         "open close file folder meeting notes action owner date change cost risk question answer maybe later today "
         "tomorrow first second third good great fine okay right sure thanks sorry wait listen look here there again "
         "still already almost never always quokka marzipan obelisk").split()
PEOPLE = ["Ada Quill", "Ben Orrin", "Cy Marlow"]
NUMBER = {who: n for n, who in enumerate(PEOPLE, 1)}
NAMES = {f"Speaker {n}": [who] for who, n in NUMBER.items()}
PRIVATE = ("Quill", "Orrin", "Marlow", "quokka", "marzipan", "obelisk")


class Dice:
    """The same numbers on every Python, so each invented meeting is the same everywhere."""

    def __init__(self, seed):
        self.state = seed

    def below(self, limit):
        self.state = (self.state * 1103515245 + 12345) % 2147483648
        return (self.state >> 8) % limit


def speech(seed, turns):
    dice = Dice(seed)
    return [(PEOPLE[dice.below(3)], [WORDS[dice.below(len(WORDS))] for _ in range(6 + dice.below(22))]) for _ in range(turns)]


def say(words):
    return " ".join(words).capitalize() + "."


def meet(turns):
    """A Meet transcript as Google's Markdown gives it."""
    out = ["# Desk sync - Transcript", "Dec 3, 2026"]
    for n, (who, words) in enumerate(turns):
        if n % 5 == 0:
            out.append(f"### 00:{n:02d}:00")
        out.append(f"**{who}: **{say(words)}")
    return out + ["Meeting ended after 00:45:12", "*This editable transcript was computer generated and might contain errors.*"]


def other_ear(turns, seed):
    """The same speech as a second recorder hears it: a word in twenty differs and the turns break elsewhere."""
    dice = Dice(seed)
    heard = [(who, WORDS[dice.below(len(WORDS))] if dice.below(20) == 0 else word) for who, words in turns for word in words]
    out = []
    while heard:
        size = 5 + dice.below(25)
        out.append((heard[0][0], [word for _, word in heard[:size]]))
        heard = heard[size:]
    return out


def one_line(turns, start=0):
    return [f"**[{(start + n * 17) // 60:02d}:{(start + n * 17) % 60:02d}] Speaker {NUMBER[who]}:** {say(words)}"
            for n, (who, words) in enumerate(turns)]


def two_line(turns, start=0):
    out = []
    for n, (who, words) in enumerate(turns):
        t = start + n * 17
        out += [f"00:{t // 60:02d}:{t % 60:02d} - 00:{(t + 15) // 60:02d}:{(t + 15) % 60:02d}",
                f"**Speaker {NUMBER[who]}:** {say(words)}"]
    return out


def named(lines):
    for label, people in NAMES.items():
        lines = [line.replace(f"**{label}:**", f"**{people[0]}:**") for line in lines]
    return lines


def write(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def digest(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = v.main(list(args))
    return code, out.getvalue(), err.getvalue()


def options(sources, maps):
    args = ["--source-transcript", sources[0], "--saved-manifest", maps[0]]
    for source, manifest in zip(sources[1:], maps[1:]):
        args += ["--also-source", source, manifest]
    return args


class Filing:
    """One saved meeting, its exports and one manifest row per export."""

    def __init__(self, folder, saved, exports, shared=None):
        self.folder, self.saved = folder, folder / "meeting.md"
        write(self.saved, saved)
        self.sources = [write(folder / f"export{n}.txt", lines) for n, lines in enumerate(exports, 1)]
        self.shared = [dict(shared or {}, **({"source_sha256": digest(source)} if shared else {})) for source in self.sources]
        self.rows = [{} for _ in exports]

    def maps(self, rows=None):
        paths = []
        for n, row in enumerate(self.rows if rows is None else rows):
            paths.append(self.folder / f"manifest{n + 1}.json")
            paths[-1].write_text(json.dumps([dict(path=str(self.saved), sha256=digest(self.saved), **self.shared[n], **row)]))
        return [str(path) for path in paths]

    def propose(self, *more):
        code, out, err = run("--propose", *options(self.sources, self.maps([{}] * len(self.sources))), *more)
        return code, (json.loads(out) if out else None), err

    def review(self):
        """Take the proposal's rows, as a reviewer does after checking each boundary."""
        code, plan, err = self.propose()
        assert code == 0 and not err, (code, err, plan and plan["review"])
        self.rows = [item["rows"][self.saved.name] for item in plan["manifest_rows"]]
        return plan

    def check(self, rows=None):
        code, out, err = run(*options(self.sources, self.maps(rows)), "--json")
        report = json.loads(out) if out else None
        return code, (report["results"][0] if report else err), out

    def changed(self, number, **fields):
        return [dict(row, **fields) if at == number - 1 else row for at, row in enumerate(self.rows)]


def overlap(folder):
    """A Meet transcript, then a second recorder that covers its last two thirds and runs on."""
    first, later = speech(1, 60), speech(2, 12)
    tail = [line.replace(f"Speaker {n}:", f"{who} (Plaud Speaker {n}, mapped):") for line in one_line(later, 2400)
            for who, n in NUMBER.items() if f"Speaker {n}:" in line]
    transcript = meet(first)
    saved = (["# Desk sync", "", "## Verbatim transcript", "", "- Sources: the Meet transcript, then a second recorder.",
              "- The second recorder runs on after the Meet transcript ends."]
             + [line.replace(": **", ":** ") for line in transcript[2:-2]] + ["### Second recorder"] + tail + ["", "## Notes", "- none"])
    return Filing(folder, saved, [transcript, one_line(other_ear(first[20:], 5)) + one_line(later, 2400)])


def test_marks_are_set_aside_and_every_name_time_and_word_is_kept():
    for same in (["**Ada Quill: **We agree.", "**Ada Quill:** We agree.", "Ada Quill: We agree.", "**Ada Quill**: We agree.",
                  "  Ada Quill:   We agree. ", "_Ada Quill: We agree._", "Ada\u200b Quill: We agree."],
                 ["### 00:05:00", "**00:05:00**", "00:05:00", "#  00:05:00 "],
                 ["It costs 5\\. No\\-one \\_knows\\_ \\*why\\*.", "It costs 5. No-one _knows_ *why*."],
                 ["**[00:05 - 00:09] Speaker 2:** Fine.", "[00:05 - 00:09] Speaker 2: Fine."]):
        assert len({v._key(line) for line in same}) == 1, same
    told_apart = ["Ada Quill: We agree.", "Ada Quill: We agree!", "Ada Quill: we agree.", "Ada Quil: We agree.",
                  "Ada Quill: We agree. Yes.", "Ada Quill: We, agree.", "Ben Orrin: We agree.", "[00:05] Ada Quill: We agree.",
                  "[00:06] Ada Quill: We agree.", "Ada Quill: We don't agree.", "Ada Quill: We don\u2019t agree.",
                  "Ada Quill: We agree - now.", "Ada Quill: We agree \u2014 now.", "Ada Quill: Weagree."]
    assert len({v._key(line) for line in told_apart}) == len(told_apart)
    for one, other in zip(told_apart, told_apart[1:]):
        assert not v._same(v._key(one), v._key(other), {}), (one, other)
    # A time range is its two times, however the dash between them is written.
    assert v._same("[00:05 - 00:09] Ada Quill: Fine.", "[00:05\u201300:09] Ada Quill: Fine.", {}) == 1
    assert v._wordless("\ufffc") and v._wordless("|---|---|") and not v._wordless("| a |")


def test_a_second_account_and_reviewed_context_leave_every_line_accounted_for(tmp_path):
    filing = overlap(tmp_path)
    plan = filing.review()
    meet_row, recorder_row = filing.rows
    assert meet_row["source_context"] == [[1, 2], [75, 76]] and meet_row["saved_context"] == [[1, 2], [75, 75]]
    assert recorder_row["source_ranges"] == [[len(filing_lines(filing, 2)) - 11, len(filing_lines(filing, 2)), 76]]
    assert "speaker_names" not in recorder_row  # each saved label already names the numbered speaker it stands for
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK" and "reason" not in row
    counts = row["accounting"]
    assert (counts["saved_lines"], counts["carried"], counts["context"], counts["renamed_speakers"]) == (87, 84, 3, 12)
    meeting, recorder = counts["sources"]
    assert (meeting["carried"], meeting["context"], meeting["second_account"]) == (72, 4, 0)
    assert recorder["carried"] == 12 and recorder["second_account"] == recorder["lines"] - 12
    assert recorder["lowest_shared_percent"] >= 60 and meeting["lowest_shared_percent"] is None
    remainder = json.loads(raw)["unverified_remainder"]
    assert remainder[-3:] == v.REVIEWED_REMAINDER and not any(word in raw for word in PRIVATE)
    assert not any(word in json.dumps(plan["counts"]) for word in PRIVATE + ("meeting.md",))
    # The same review as a person reads it.
    code, text, _ = run(*options(filing.sources, filing.maps()))
    assert code == 0 and "84 carried (12 with a reviewed speaker name, 0 with the time from the line above)" in text
    assert "second account (lowest shared wording" in text and not any(word in text for word in PRIVATE)


def filing_lines(filing, number):
    return v._lines(pathlib.Path(filing.sources[number - 1]).read_text(encoding="utf-8"))


def test_what_the_reviewer_leaves_out_still_fails(tmp_path):
    filing = overlap(tmp_path)
    filing.review()
    recorder = len(filing_lines(filing, 2))
    # The second account is not declared: its lines are in no saved passage.
    code, row, raw = filing.check(filing.changed(2, second_account=[]))
    assert code == 1 and row["failed_sources"] == [2]
    assert row["reason"] == f"source 2: {recorder - 12} source line(s) unaccounted for. The saved set does not cover the full source transcript"
    # A provider's lines are not declared either.
    code, row, _ = filing.check(filing.changed(1, source_context=[[1, 2]]))
    assert code == 1 and row["reason"].startswith("source 1: 2 source line(s) unaccounted for")
    # The filer's own lines in the saved passage must be declared too.
    code, row, _ = filing.check(filing.changed(1, saved_context=[[1, 2]]))
    assert code == 1 and row["unmatched_saved_ranges"] == [[75, 75]] and "failed_sources" not in row
    # One changed word in a carried line.
    text = filing.saved.read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if line.startswith("**Ben Orrin:**"))
    filing.saved.write_text(text.replace(line, line.replace(" ", " not ", 3).replace(" not ", " ", 2), 1), encoding="utf-8")
    code, row, raw = filing.check()
    assert code == 1 and row["failed_sources"] == [1]
    assert " differ in the words" in row["reason"] and not any(word in raw for word in PRIVATE)
    # A single export cannot hold a second account: nothing else carries the speech.
    code, _, _ = run("--source-transcript", filing.sources[1], "--saved-manifest", filing.maps()[1], "--json")
    assert code == 1


def test_a_second_account_must_share_wording_with_what_the_other_exports_carry(tmp_path):
    first, later = speech(1, 40), speech(2, 14)
    transcript = meet(first)
    saved = (["# Desk sync", "", "## Verbatim transcript", ""] + transcript[2:-2] + one_line(later, 2400) + ["", "## Notes"])
    declared = lambda lines: [{"source_ranges": [[3, len(transcript) - 2, 1]], "source_context": [[1, 2], [len(transcript) - 1, len(transcript)]]},
                              {"source_ranges": [[len(lines) + 1, len(lines) + 14, len(transcript) - 3]], "second_account": [[1, len(lines)]]}]
    # Another meeting's speech is no second account of this one.
    other = one_line(speech(9, 30))
    filing = Filing(tmp_path / "a", saved, [transcript, other + one_line(later, 2400)]) if (tmp_path / "a").mkdir() is None else None
    code, row, _ = filing.check(declared(other))
    assert code == 1 and row["failed_sources"] == [2] and row["accounting"]["sources"][1]["lowest_shared_percent"] < 10
    stretches = row["uncorroborated_source_ranges"]["2"]
    assert stretches == [[1, len(other)]] and "the second account shares too little wording" in row["reason"]
    code, plan, _ = filing.propose()
    assert code == 1 and plan["review"]["sources"][1]["lines"] == [[1, len(other)]]
    assert "second_account" not in plan["manifest_rows"][1]["rows"]["meeting.md"]
    # The recorder's own carried lines cannot stand for its second account: only another export's can.
    again = one_line(other_ear(later, 7), 3000)
    (tmp_path / "b").mkdir()
    filing = Filing(tmp_path / "b", saved, [transcript, again + one_line(later, 2400)])
    code, row, _ = filing.check(declared(again))
    assert code == 1 and row["failed_sources"] == [2] and "uncorroborated_source_ranges" in row
    # The same lines as a second account of the meeting transcript's own speech do pass.
    echo = one_line(other_ear(first, 7), 3000)
    (tmp_path / "c").mkdir()
    filing = Filing(tmp_path / "c", saved, [transcript, echo + one_line(later, 2400)])
    code, row, _ = filing.check(declared(echo))
    assert code == 0 and row["accounting"]["sources"][1]["second_account"] == len(echo)
    # Times alone say nothing.
    (tmp_path / "d").mkdir()
    filing = Filing(tmp_path / "d", saved, [transcript, ["00:00:01", "00:00:05"] + one_line(later, 2400)])
    code, row, _ = filing.check(declared(["00:00:01", "00:00:05"]))
    assert code == 1 and "the second account has 0 word(s), too few to compare" in row["reason"]
    assert row["uncorroborated_source_ranges"]["2"] == [[1, 2]]


def test_shared_wording_is_measured_in_every_stretch():
    lines = [(n, f"Ada Quill: {say(words)}") for n, (_, words) in enumerate(speech(3, 12), 1)]
    words = [word for _, key in lines for word in v._words(key)]
    size = v.SECOND_ACCOUNT_WORDS
    assert len(words) > 2 * size and len(v._shared(lines, words)) == len(words) - size + 1  # a stretch starts at each word
    assert {row[2] for row in v._shared(lines, words)} == {100} and v._weak(v._shared(lines, words)) == []
    backwards = v._shared(lines, list(reversed(words)))
    assert max(row[2] for row in backwards) < 10 and v._weak(backwards) == [[1, 12]]
    assert v._shared([], words) == [] and v._shared([(1, "00:00:05"), (2, "\ufffc")], words) == []
    short = v._shared([(4, "Ben Orrin: The report."), (9, "Ben Orrin: The budget.")], ["the", "report", "the", "budget"])
    assert short == [[4, 9, 100]]  # fewer words than a stretch: one stretch, and the lines it runs from and to
    assert v._shared([(4, "Ben Orrin: Fine.")], ["fine"]) == [[4, 4, 100]] and v._shared([(4, "Ben Orrin: Fine.")], []) == [[4, 4, 0]]
    low = v.SECOND_ACCOUNT_PERCENT - 1
    assert v._weak([[1, 3, 10], [2, 4, 90], [5, 6, 0], [9, 9, low], [9, 12, low + 1]]) == [[1, 3], [5, 6], [9, 9]]
    assert v._weak([[1, 3, 10], [2, 4, 90], [4, 6, 0]]) == [[1, 6]]


def test_a_passage_no_other_export_carries_fails_wherever_it_sits(tmp_path):
    """A stretch starts at every word, so a passage of one stretch's length cannot straddle a boundary."""
    first = speech(1, 40)
    transcript = meet(first)
    saved = ["# Desk sync", "", "## Verbatim transcript", ""] + transcript[2:-2] + ["", "## Notes"]
    heard = other_ear(first, 5)
    words, turns = 0, 0
    while words < v.SECOND_ACCOUNT_WORDS:  # one stretch of speech the meeting transcript never had
        words, turns = words + len(speech(8, 30)[turns][1]), turns + 1
    for at in (0, 7, len(heard) // 2, len(heard) - 3, len(heard)):
        recorder = one_line(heard[:at] + speech(8, 30)[:turns] + heard[at:])
        folder = tmp_path / str(at)
        folder.mkdir()
        filing = Filing(folder, saved, [transcript, recorder])
        code, row, raw = filing.check([{"source_ranges": [[3, len(transcript) - 2, 1]], "source_context": [[1, 2], [len(transcript) - 1, len(transcript)]]},
                                       {"source_ranges": [], "second_account": [[1, len(recorder)]]}])
        assert code == 1 and row["failed_sources"] == [2], at
        low, high = row["uncorroborated_source_ranges"]["2"][0]
        assert low <= at + 1 and high >= at + turns and not any(word in raw for word in PRIVATE), (at, low, high)
        assert row["reason"] == ("source 2: the second account shares too little wording with what the other exports carry "
                                 "in 1 place(s). Carry those lines into the file")
        # The proposal leaves those lines for the reviewer.
        code, plan, _ = filing.propose()
        assert code == 1 and plan["review"]["sources"][1]["lines"] == [[low, high]]
        # Carried into the file, as the result asks, they are checked word for word and the rest is a second account.
        filing = Filing(folder, saved[:-2] + recorder[low - 1:high] + saved[-2:], [transcript, recorder])
        rest = [pair for pair in ([1, low - 1], [high + 1, len(recorder)]) if pair[0] <= pair[1]]
        rows = [{"source_ranges": [[3, len(transcript) - 2, 1]], "source_context": [[1, 2], [len(transcript) - 1, len(transcript)]]},
                {"source_ranges": [[low, high, len(transcript) - 3]], "second_account": rest}]
        code, row, _ = filing.check(rows)
        assert code == 0 and row["accounting"]["sources"][1]["carried"] == high - low + 1, (at, row)
    # Without the passage the same recorder is a second account.
    (tmp_path / "whole").mkdir()
    filing = Filing(tmp_path / "whole", saved, [transcript, one_line(heard)])
    filing.review()
    assert filing.check()[0] == 0


def test_a_second_account_too_short_to_compare_is_carried(tmp_path):
    """A recorder whose lines are all carried but one, of six words the meeting transcript also has."""
    first, opening = speech(1, 30), speech(2, 8)
    transcript, before = meet(first), one_line(opening)
    echo = f"**[02:20] Speaker {NUMBER[first[0][0]]}:** {say(first[0][1][:6])}"
    assert len(v._words(v._key(echo))) == 6
    head = ["# Desk sync", "", "## Verbatim transcript", ""]
    meeting = lambda at: {"source_ranges": [[3, len(transcript) - 2, at]],
                          "source_context": [[1, 2], [len(transcript) - 1, len(transcript)]]}
    filing = Filing(tmp_path, head + before + transcript[2:-2] + ["", "## Notes"], [transcript, before + [echo]])
    code, row, raw = filing.check([meeting(9), {"source_ranges": [[1, 8, 1]], "second_account": [[9, 9]]}])
    assert code == 1 and row["failed_sources"] == [2] and row["uncorroborated_source_ranges"] == {"2": [[9, 9]]}
    assert row["reason"] == (f"source 2: the second account has 6 word(s), too few to compare with the other exports "
                             f"(it takes {v.SECOND_ACCOUNT_WORDS}). Carry those lines into the file")
    assert row["accounting"]["sources"][1]["lowest_shared_percent"] == 100 and not any(word in raw for word in PRIVATE)
    # Every run of its words is in the transcript, and so would a few words of any meeting be.
    code, plan, _ = filing.propose()
    assert code == 1 and plan["review"]["sources"][1]["lines"] == [[9, 9]]
    assert "second_account" not in plan["manifest_rows"][1]["rows"]["meeting.md"]
    # Carried, the line is checked word for word like any other.
    (tmp_path / "carried").mkdir()
    filing = Filing(tmp_path / "carried", head + before + [echo] + transcript[2:-2] + ["", "## Notes"], [transcript, before + [echo]])
    code, row, _ = filing.check([meeting(10), {"source_ranges": [[1, 9, 1]]}])
    assert code == 0 and row["accounting"]["sources"][1] == {
        "source": 2, "lines": 9, "carried": 9, "context": 0, "second_account": 0, "wordless": 0, "lowest_shared_percent": None}


def test_the_shortest_passage_the_measure_finds():
    """What the documents say the measure finds, and the passage short enough to pass among shared words."""
    size, run, percent = v.SECOND_ACCOUNT_WORDS, v.SECOND_ACCOUNT_RUN, v.SECOND_ACCOUNT_PERCENT
    letters = "abcdefghijklmnopqrstuvwxyz"
    shared = [f"s{a}{b}" for a in letters for b in letters][:300]
    new = [f"n{a}{b}" for a in letters for b in letters]
    runs = size - run + 1
    most = max(hits for hits in range(runs + 1) if 100 * hits // runs < percent)  # the most shared runs a weak stretch has
    found = runs - most  # words no other export has that leave a stretch that few, even at either end of the account
    assert (size, run, percent, found) == (40, 3, 30, 27)
    account = lambda passage, at: [(n, word) for n, word in enumerate(shared[:at] + new[:passage] + shared[at:], 1)]
    for at in (0, 1, 2, 13, 150, 298, 299, 300):
        assert v._weak(v._shared(account(found, at), shared)), at
        assert v._weak(v._shared(account(size, at), shared)), at
    # In the middle, among words every one of which the other export has, a shorter passage passes.
    assert not v._weak(v._shared(account(found - 3, 150), shared)) and v._weak(v._shared(account(found - 2, 150), shared))
    told = lambda name: " ".join((pathlib.Path(v.__file__).parent / "references" / name).read_text(encoding="utf-8").split())
    steps = told("protocol-steps.md")
    assert f"In every stretch of {size} words" in steps and f"at least {percent} percent" in steps
    assert f"fewer than {size} words" in steps and "a passage of about 30 words" in steps
    notes = told("release-notes.md")
    assert f"Each stretch of {size} words" in notes and f"at least {percent} percent" in notes


def test_context_is_never_a_turn_or_a_time(tmp_path):
    filing = overlap(tmp_path)
    filing.review()
    for span, reason in (([[1, 3]], "source 1: source_context lists a turn or a time from source line 1 to 3"),
                         ([[1, 2], [4, 4]], "source 1: source_context lists a turn or a time from source line 4 to 4"),
                         ([[2, 1]], "source 1: source_context needs ascending [first, last] line numbers inside the text"),
                         ([[1, 2], [75, 77]], "source 1: source_context needs ascending [first, last] line numbers inside the text")):
        code, row, _ = filing.check(filing.changed(1, source_context=span, source_ranges=[[5, 74, 5]]))
        assert code == 1 and row["reason"].startswith(reason), row["reason"]
    for span, reason in (([[1, 3]], "saved_context lists a carried line from saved line 1 to 3"),
                         ([[1, 2], [75, 76]], "saved_context lists a carried line from saved line 75 to 76"),
                         ([[0, 2]], "saved_context needs ascending [first, last] line numbers inside the text")):
        code, row, _ = filing.check(filing.changed(1, saved_context=span))
        assert code == 1 and row["reason"] == "source 1: " + reason, row["reason"]
    # A summary line under a speaker's name, or a time of the filer's own, is no context. Nor is it carried.
    text = filing.saved.read_text(encoding="utf-8")
    for extra in ("Ben Orrin: Agreed with the plan.", "- **Ada Quill:** Agreed with the plan.", "00:59:00",
                  "| 00:59 | the desk closes |", "ada quill: agreed"):
        filing.saved.write_text(text.replace("### Second recorder", extra), encoding="utf-8")
        code, row, _ = filing.check()
        assert code == 1 and row["unmatched_saved_ranges"] == [[75, 75]], extra
        assert row["reason"] == ("source 1: saved_context lists a time, or a turn of a speaker in this filing, "
                                 "from saved line 75 to 75"), extra
    for extra in ("Second recorder: from the desk", "| Recorder label | Person |", "> The recorder was on the desk."):
        filing.saved.write_text(text.replace("### Second recorder", extra), encoding="utf-8")
        assert filing.check()[0] == 0, extra
    # A provider's nine lines are more than a title, a date and a closing.
    long = meet(speech(1, 60))
    long[2:2] = [f"Attendee {n} joined" for n in range(5)]
    (tmp_path / "long").mkdir()
    other = Filing(tmp_path / "long", ["# Desk sync", "", "## Transcript", ""] + long[7:-2], [long, one_line(other_ear(speech(1, 60), 5))])
    code, row, _ = other.check([{"source_ranges": [[8, len(long) - 2, 1]], "source_context": [[1, 7], [len(long) - 1, len(long)]]},
                                {"source_ranges": [], "second_account": [[1, len(filing_lines(other, 2))]]}])
    assert code == 1 and row["reason"] == "source 1: source_context lists more than 8 lines"


def three_recordings(folder, empty=("\ufffc", "Untitled  recording", "Dec 3, 2026", "Recording ended after 00:00:04")):
    """Three recordings with the time above each turn and numbered speakers, and a Meet export with no speech."""
    exports = [two_line(part) for part in (speech(21, 30), speech(22, 8), speech(23, 40))]
    heads = ["## Opening session", "## Second session", "## Closing session"]
    saved = ["# Planning day", "", "**Date:** 2026-12-03", "Three recordings captured this meeting.", ""]
    for head, lines in zip(heads, exports):
        saved += [head, ""] + named(lines) + [""]
    filing = Filing(folder, saved + ["## Notes", "- none"], [list(empty)] + exports, shared={"primary_sections": heads})
    text = filing.saved.read_text(encoding="utf-8")
    intro = hashlib.sha256(text[:text.index(heads[0])].encode("utf-8")).hexdigest()
    filing.shared = [dict(row, introduction_sha256=intro) for row in filing.shared]
    return filing


def test_a_numbered_speaker_takes_a_reviewed_name_and_a_given_name_stays(tmp_path):
    filing = three_recordings(tmp_path)
    filing.review()
    assert filing.rows[0] == {"source_ranges": [], "source_context": [[2, 4]]}
    assert filing.rows[1]["source_ranges"] == [[1, 60, 1]] and {k: sorted(n) for k, n in filing.rows[1]["speaker_names"].items()} == NAMES
    code, row, raw = filing.check()
    assert code == 0 and row["reviewed_sections"] == 3 and row["accounting"]["renamed_speakers"] == 78
    assert row["accounting"]["sources"][0] == {"source": 1, "lines": 4, "carried": 0, "context": 3, "second_account": 0,
                                               "wordless": 1, "lowest_shared_percent": None}
    assert json.loads(raw)["unverified_remainder"][-2:] == [v.REVIEWED_REMAINDER[0], v.REVIEWED_REMAINDER[2]]
    # No reviewed name, another speaker's name, or a name for another numbered speaker: the label differs.
    for names in ({}, {"Speaker 1": ["Ben Orrin"], "Speaker 2": ["Ben Orrin"], "Speaker 3": ["Cy Marlow"]},
                  {"Speaker 11": ["Ada Quill"], "Speaker 2": ["Ben Orrin"], "Speaker 3": ["Cy Marlow"]}):
        code, row, raw = filing.check(filing.changed(2, speaker_names=names))
        assert code == 1 and row["failed_sources"] == [2] and " differ in the speaker label" in row["reason"]
        assert not any(word in raw for word in PRIVATE)
    # A reviewed name changes the label only. The words and the time stay as recorded.
    text = filing.saved.read_text(encoding="utf-8")
    turn = next(line for line in text.splitlines() if line.startswith("**Ada Quill:**"))
    for old, new, part in ((turn, turn[:-1] + ", yes.", "the words"), ("00:00:17 - 00:00:32", "00:00:18 - 00:00:32", "the time")):
        filing.saved.write_text(text.replace(old, new, 1), encoding="utf-8")
        filing.shared = [dict(row, introduction_sha256=filing.shared[0]["introduction_sha256"]) for row in filing.shared]
        code, row, _ = filing.check()
        assert code == 1 and f" differ in {part}" in row["reason"], row["reason"]
    filing.saved.write_text(text, encoding="utf-8")
    # Only a numbered speaker can take a name. A name the recorder gave stays as given.
    for names in ({"Ada Quill": ["Ben Orrin"]}, {"Speaker 2": []}, {"Speaker 2": "Ben Orrin"}, {"Speaker 2": [" Ben Orrin"]}):
        code, _, raw = filing.check(filing.changed(2, speaker_names=names))
        assert code == 2 and not raw
    assert not v._same("Ada Quill: Fine.", "Ben Orrin: Fine.", {"Ada Quill": ["Ben Orrin"]})
    assert not v._same("Speaker 2 (remote): Fine.", "Ben Orrin: Fine.", {"Speaker 2": ["Ben Orrin"]})
    assert v._same("Speaker 2: Fine.", "Ben Orrin (Plaud Speaker 2, mapped): Fine.", {}) == 2
    assert not v._same("Speaker 2: Fine.", "Ben Orrin (Plaud Speaker 21, mapped): Fine.", {})


def test_an_export_with_no_speech_is_context_and_no_second_recording(tmp_path, capsys):
    filing = three_recordings(tmp_path)
    filing.review()
    for row, wrong in (({"source_ranges": []}, "source_ranges, or for an export with no speech an empty list beside source_context"),
                       ({"source_context": [[2, 4]]}, "source_ranges, or for an export with no speech an empty list beside source_context")):
        assert v.main(options(filing.sources, filing.maps([row] + filing.rows[1:])) + ["--json"]) == 2
        assert f"primary_sections needs {wrong}" in capsys.readouterr().err
    filing.shared[2] = dict(filing.shared[2], source_sha256="0" * 64)
    assert v.main(options(filing.sources, filing.maps()) + ["--json"]) == 2
    assert "primary_sections needs source_sha256 equal to the SHA-256 of this row's export" in capsys.readouterr().err
    # A line of speech in that export is no context.
    (tmp_path / "spoken").mkdir()
    spoken = three_recordings(tmp_path / "spoken", empty=("\ufffc", "Dec 3, 2026", "Ada Quill: Can you hear me?"))
    code, plan, _ = spoken.propose()
    assert code == 1 and plan["review"]["sources"][0]["lines"] == [[3, 3]]
    code, row, _ = spoken.check([{"source_ranges": [], "source_context": [[2, 3]]}] + filing.rows[1:])
    assert code == 1 and row["reason"].startswith("source 1: source_context lists a turn or a time from source line 2 to 3")
    # With one recording that carries speech, the reviewed sections have no second recording to be checked against.
    (tmp_path / "one").mkdir()
    lines = two_line(speech(21, 30))
    heads = ["## Opening session", "## Closing session"]
    saved = ["# Planning day", "", heads[0], ""] + named(lines[:30]) + ["", heads[1], ""] + named(lines[30:]) + ["", "## Notes"]
    one = Filing(tmp_path / "one", saved, [["\ufffc", "Dec 3, 2026"], lines], shared={"primary_sections": heads})
    assert v.main(options(one.sources, one.maps([{"source_ranges": [], "source_context": [[2, 2]]},
                                                 {"source_ranges": [[1, 60, 1]], "speaker_names": NAMES}])) + ["--json"]) == 2
    assert "reviewed sections need at least two distinct exports that carry speech" in capsys.readouterr().err


def joined_times(folder):
    """The recorder writes each turn's time on the line above it. The saved file carries the time on the turn."""
    first, later = speech(31, 45), speech(32, 9)
    transcript, tail = meet(first), two_line(later, 1800)
    joined = [f"**[{above}] {NAMES[turn[2:turn.index(':**')]][0]} (Plaud {turn[2:turn.index(':**')]}, mapped):**{turn[turn.index(':**') + 3:]}"
              for above, turn in zip(tail[::2], tail[1::2])]
    saved = (["# Desk", "", "## Verbatim transcript", "", "| Recorder label | Person |", "|---|---|", "| Speaker 1 | Ada Quill |"]
             + [line.replace(": **", ":** ") for line in transcript[2:-2]] + joined + ["", "## Notes"])
    return Filing(folder, saved, [transcript, two_line(other_ear(first[10:], 33)) + tail])


def test_a_time_on_the_line_above_can_sit_on_the_saved_turn(tmp_path):
    filing = joined_times(tmp_path)
    plan = filing.review()
    assert plan["counts"]["sources"][1]["differences"] == {"joined_time_lines": 9, "renamed": 9}
    code, row, _ = filing.check()
    counts = row["accounting"]
    assert code == 0 and (counts["joined_time_lines"], counts["renamed_speakers"], counts["wordless"], counts["context"]) == (9, 9, 1, 2)
    assert counts["sources"][1]["carried"] == 18  # nine times and nine turns
    text = filing.saved.read_text(encoding="utf-8")
    stamp = "[00:30:00 - 00:30:15]"
    assert stamp in text
    turn = next(line for line in text.splitlines() if stamp in line)
    number = turn[turn.index("(Plaud Speaker ") + 15]
    for changed, part in ((turn.replace(stamp, "[00:30:01 - 00:30:15]"), "the time"),
                          (turn.replace(stamp, "[00:30:00]"), "the time (the saved line gives the start alone)"),
                          (turn.replace(f"Plaud Speaker {number},", "Plaud Speaker 7,"), "the speaker label"),
                          (turn[:-1] + " indeed.", "the words"), (turn.replace(stamp, "[00:31:00]")[:-1] + "?", "the time and the words")):
        filing.saved.write_text(text.replace(turn, changed, 1), encoding="utf-8")
        code, row, _ = filing.check()
        assert code == 1 and row["failed_sources"] == [2] and row["reason"].endswith(f" differ in {part}"), (changed, row["reason"])
        assert filing.propose()[0] == 1
    # The name beside a cited numbered speaker is the reviewer's. The count of such lines is reported.
    filing.saved.write_text(text.replace(turn, turn.replace("] ", "] Dr. ", 1), 1), encoding="utf-8")
    code, row, _ = filing.check()
    assert code == 0 and row["accounting"]["renamed_speakers"] == 9
    # The proposal says how the added time differs, in numbers.
    filing.saved.write_text(text.replace(stamp, "[00:30:00]", 1), encoding="utf-8")
    differences = filing.propose()[1]["counts"]["sources"][1]["differences"]
    assert differences["time_added"] == 1 and differences["time_added_is_the_start_of_the_time_above"] == 1


def test_the_proposal_records_nothing_and_keeps_names_out_of_its_counts(tmp_path):
    filing = overlap(tmp_path)
    before = {path: digest(path) for path in sorted(tmp_path.iterdir())}
    control = write(tmp_path.parent / "another-meeting.txt", one_line(speech(77, 30)))
    code, plan, err = filing.propose("--control-source", control)
    filing.maps([{}] * 2)
    assert {path: digest(path) for path in sorted(tmp_path.iterdir()) if path in before} == before
    assert code == 0 and plan["proposal_only"] is True and plan["issues_authority_receipt"] is False
    counts = json.dumps(plan["counts"])
    assert not any(word in counts for word in PRIVATE + ("meeting.md", str(tmp_path)))
    measure = f"runs_of_{v.SECOND_ACCOUNT_RUN}_words_in_stretches_of_{v.SECOND_ACCOUNT_WORDS}"
    recorder = plan["counts"]["sources"][1]["shared_wording"]
    assert recorder["second_account"][measure]["lowest"] >= 60 > 10 > recorder["own_lines_no_other_export_carries"][measure]["highest"]
    assert plan["counts"]["another_meeting"][0][measure]["highest"] < 10
    assert plan["counts"]["threshold"] == {"run": 3, "words": 40, "percent": 30}
    assert plan["counts"]["files"] == [{"file": 1, "saved_lines": 87, "carried": 84, "context": 3, "wordless": 0, "to_review": 0,
                                        "to_review_starting_with_a_time": 0, "to_review_turns": 0}]
    # It needs the exports and their manifests, and no other mode.
    for args in (["--propose"], ["--propose", "--file", str(filing.saved)], ["--propose", str(tmp_path)]):
        assert run(*args)[0] == 2
    code, _, err = run("--propose", "--source-transcript", filing.sources[0], "--saved-manifest", str(tmp_path / "absent.json"))
    assert code == 2 and err.startswith("ERROR: no proposal:")


def test_a_numbered_speaker_on_a_lone_untimed_line_is_left_for_review(tmp_path):
    first = speech(51, 20)
    transcript = ["# Desk sync - Transcript", "Dec 3, 2026"] + [f"{who}: {say(words)}" for who, words in first] + ["00:10:00", "Ben Orrin: Okay."]
    recorder = two_line(other_ear(first, 52))
    recorder[11:11] = ["**Speaker 2:** Okay."]  # a line of its own, far from the saved turn with the same word
    filing = Filing(tmp_path, ["# Desk sync", "", "## Transcript", ""] + transcript[2:], [transcript, recorder])
    code, plan, _ = filing.propose()
    row = plan["manifest_rows"][1]["rows"]["meeting.md"]
    assert row["source_ranges"] == [] and "speaker_names" not in row
    assert plan["counts"]["sources"][1]["differences"]["numbered_speaker_on_a_lone_untimed_line"] == 1


def test_a_plain_copy_matches_the_markdown_of_the_same_document(tmp_path):
    """The saved file came from the plain export. The importer reads the same document as Markdown."""
    turns = speech(61, 26)
    plain = ["\ufffc", "Desk call - Transcript"]
    for n, (who, words) in enumerate(turns):
        plain += ([f"00:{n:02d}:00"] if n % 13 == 0 else []) + [f"{who}: {say(words)}"]
    plain.append("Meeting ended after 00:21:40")
    markdown = ["Dec 3, 2026", "# Desk call - Transcript"] + [
        f"### {line}" if line[:2] == "00" else "**" + line.replace(": ", ": **", 1) for line in plain[2:-1]] + [plain[-1]]
    saved = tmp_path / "meeting.md"
    write(saved, ["# Short call", "", "## Transcript", ""] + plain + ["", "## Notes"])
    row = dict(path=str(saved), sha256=digest(saved))
    manifest = tmp_path / "saved.json"
    manifest.write_text(json.dumps([row]))
    exact, rendered = write(tmp_path / "plain.txt", plain), write(tmp_path / "rendered.md", markdown)
    assert run("--source-transcript", exact, "--saved-manifest", str(manifest), "--json")[0] == 0
    code, out, _ = run("--source-transcript", rendered, "--saved-manifest", str(manifest), "--json")
    assert code == 1 and "no single placement of this export" in json.loads(out)["results"][0]["reason"]
    code, out, _ = run("--propose", "--source-transcript", rendered, "--saved-manifest", str(manifest))
    proposed = json.loads(out)["manifest_rows"][0]["rows"]["meeting.md"]
    assert code == 0 and proposed == {"source_ranges": [[2, len(plain), 2]], "source_context": [[1, 1]]}
    manifest.write_text(json.dumps([dict(row, **proposed)]))
    assert run("--source-transcript", rendered, "--saved-manifest", str(manifest), "--json")[0] == 0
    manifest.write_text(json.dumps([dict(row, source_ranges=proposed["source_ranges"])]))
    code, out, _ = run("--source-transcript", rendered, "--saved-manifest", str(manifest), "--json")
    assert code == 1 and json.loads(out)["results"][0]["reason"].startswith("1 source line(s) unaccounted for")


@pytest.mark.parametrize("field, value", [("source_context", [[1]]), ("second_account", [[1, "2"]]), ("saved_context", "1-2"),
                                          ("source_context", [[1, 2, 3]]), ("saved_context", [[True, 2]])])
def test_a_reviewed_field_of_the_wrong_shape_stops_the_check(tmp_path, field, value):
    filing = overlap(tmp_path)
    filing.review()
    code, row, raw = filing.check(filing.changed(1, **{field: value}))
    assert code == 2 and not raw and f"{field} needs [first, last] line-number pairs" in row
