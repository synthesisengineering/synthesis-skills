"""Joins between recordings (1.12.0): what a saved file assembled from several recordings may hold at a join.

A reviewer compared real filings with their exports by hand and named the patterns. Only the patterns were
reported. Each has an invented example here: a title with a colon, a turn that one recording stops inside,
a question two recordings share, linked notes with a time, a comparison table, a second recorder that hears
a name or one word differently. A difference in words, speaker or time stays in front of the reviewer, by
line number. A join passes only when the words on both sides of it are an export's own. Speech left out at
a join, or written twice at one, fails.

1.13.0 adds three shapes the same review reported: a mark where the recording changes, times to the millisecond,
and a turn an export holds whole on a saved line that another recording completes, checked with that export alone.
Each still fails where a word is missing, changed, repeated or out of order, or where a time loses a digit or an end."""
import contextlib
import hashlib
import importlib.util
import io
import json
import pathlib

_spec = importlib.util.spec_from_file_location(
    "verify_transcripts_joins", pathlib.Path(__file__).resolve().parents[1] / "verify_transcripts.py")
v = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v)

ADA, BEN, CY = "Ada Quill", "Ben Orrin", "Cy Marlow"
NUMBER = {ADA: 1, BEN: 2, CY: 3}
PRIVATE = ("Quill", "Orrin", "Marlow", "quokka", "marzipan", "obelisk", "lantern", "Nell")
TURNS = [
    (ADA, "Thanks for joining. We have three items today, and the first is the harbor lantern festival."),
    (BEN, "The permit for the quay is signed, and the marzipan stall keeps its corner by the old obelisk."),
    (CY, "I walked the route on Tuesday. The lanterns need forty more hooks along the north wall."),
    (ADA, "Can we order the hooks this week, or does the supplier need a longer notice?"),
    (BEN, "They need five working days. If we order on Monday the hooks will arrive before the rehearsal."),
    (CY, "Then Monday it is. I will send the order and copy both of you."),
    (ADA, "Second item. The quokka mascot costume came back from the tailor with a torn sleeve."),
    (BEN, "The tailor will mend it for free if we bring it back before Thursday noon."),
    (CY, "Right."),
    (ADA, "Sure."),
    (CY, "I can drop it off on my way home tomorrow, so that is settled."),
    (ADA, "Third item is the volunteer rota. We still need two people for the late shift on Saturday."),
    (BEN, "My cousin Nell offered to help, and she would bring a friend if we cover the bus fare."),
    (CY, "We can cover the fare from the petty cash. Please ask her to confirm by Wednesday."),
    (ADA, "Good. That closes the list. Does anyone have anything else before we stop?"),
    (BEN, "Only that the ferry timetable changes next month, so check it before you travel."),
    (CY, "Noted. Thank you both, and see you at the rehearsal."),
]
AFTER = [(ADA, "One more thing after the call. The spare keys are at the front desk."), (BEN, "Got them, thanks.")]
HEAD, TAIL = "Second item. The quokka mascot costume", "came back from the tailor with a torn sleeve."
CLOSING = ["Meeting ended after 00:21:40", "*This editable transcript was computer generated and might contain errors.*"]
TOP = ["# Desk sync", "", "## Verbatim transcript", ""]
END = ["", "## Notes", "- none"]


def meet(turns, title="# Desk sync - Transcript"):
    """A meeting transcript as its provider's Markdown gives it: a title, a date, a time every five turns."""
    out = [title, "Dec 3, 2026"]
    for n, (who, words) in enumerate(turns):
        out += [f"### 00:{n:02d}:00"] * (n % 5 == 0) + [f"**{who}: **{words}"]
    return out + CLOSING


def recorder(turns, start=0, names=False):
    """A recorder's export: one line a turn, its time in front, its speakers numbered."""
    return [f"**[{(start + 23 * n) // 60:02d}:{(start + 23 * n) % 60:02d}] {who if names else f'Speaker {NUMBER[who]}'}:** {words}"
            for n, (who, words) in enumerate(turns)]


def two_line(turns, start=0):
    """A recorder that writes each turn's time on the line above it."""
    out = []
    for n, (who, words) in enumerate(turns):
        t = start + n * 17
        out += [f"00:{t // 60:02d}:{t % 60:02d} - 00:{(t + 15) // 60:02d}:{(t + 15) % 60:02d}", f"**Speaker {NUMBER[who]}:** {words}"]
    return out


def filed(lines):
    """A meeting transcript's lines as the filer writes them."""
    return [line.replace(": **", ":** ") for line in lines]


def at(lines, text, nth=1):
    """The number the check gives the nth line that holds `text`: blank lines are not counted."""
    found = [n for n, line in enumerate([line for line in lines if line.strip()], 1) if text in line]
    return found[nth - 1]


def changed(lines, old, new):
    assert sum(old in line for line in lines) == 1, old
    return [line.replace(old, new) for line in lines]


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


class Filing:
    """One saved meeting, its exports and one manifest row for each export."""

    def __init__(self, folder, saved, exports, rows=None):
        folder.mkdir(parents=True, exist_ok=True)
        self.folder, self.saved, self.body, self.exports = folder, folder / "meeting.md", saved[4:], exports
        write(self.saved, saved)
        self.sources = [write(folder / f"export{n}.txt", lines) for n, lines in enumerate(exports, 1)]
        self.rows = rows or [{} for _ in exports]

    def options(self, rows=None):
        args = []
        for n, row in enumerate(self.rows if rows is None else rows):
            manifest = self.folder / f"manifest{n + 1}.json"
            manifest.write_text(json.dumps([dict(path=str(self.saved), sha256=digest(self.saved), **row)]))
            args += (["--also-source", self.sources[n], str(manifest)] if n else
                     ["--source-transcript", self.sources[n], "--saved-manifest", str(manifest)])
        return args

    def check(self, rows=None):
        code, out, err = run(*self.options(rows), "--json")
        return code, (json.loads(out)["results"][0] if out else err), out

    def text(self):
        return run(*self.options())[1]

    def propose(self, *more):
        code, out, err = run("--propose", *self.options([{}] * len(self.sources)), *more)
        return code, (json.loads(out) if out else err)

    def proposed(self):
        code, plan = self.propose()
        return code, [item["rows"]["meeting.md"] for item in plan["manifest_rows"]]

    def with_saved(self, folder, old, new):
        """The same filing with one saved line changed, and the same rows."""
        return Filing(folder, TOP + changed(self.body, old, new), self.exports, self.rows)


# ---- (V1) A title that has a colon -------------------------------------------------------------------------

TITLE = "# Desk sync: harbor festival - Transcript"


def titled(folder, title=TITLE, top=()):
    """A meeting transcript whose title has a colon, and a recorder that hears the last turns and runs on.

    `top` holds lines the recorder's export has above its first turn."""
    transcript = meet(TURNS, title)
    later = list(top) + recorder(TURNS[11:] + AFTER, 900)
    saved = TOP + ["- Sources: the meeting transcript, then a recorder."] + filed(transcript[2:-2]) + ["### Recorder"] + later[-2:] + END
    size = len(transcript)
    return Filing(folder, saved, [transcript, later], [
        {"source_ranges": [[3, size - 2, 2]], "source_context": [[1, 2], [size - 1, size]], "saved_context": [[1, 1], [size - 2, size - 2]]},
        {"source_ranges": [[len(later) - 1, len(later), size - 1]], "second_account": [[len(top) + 1, len(later) - 2]],
         **({"source_context": [[1, len(top)]]} if top else {})}])


def test_a_title_with_a_colon_is_context_and_not_a_turn(tmp_path):
    filing = titled(tmp_path)
    assert v._turn(v._key(TITLE))[1] == "Desk sync"  # the colon makes the title read as a turn
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK", row
    assert row["accounting"]["sources"][0]["context"] == 4 and not any(word in raw for word in PRIVATE)
    code, rows = filing.proposed()
    assert code == 0 and rows[0]["source_context"] == [[1, 2], [len(filing.exports[0]) - 1, len(filing.exports[0])]]
    assert filing.propose()[1]["counts"]["sources"][0]["differences"]["titles_with_a_colon"] == 1
    # One export and its saved copy: the same title is context there too.
    one = Filing(tmp_path / "one", TOP + filed(filing.exports[0][2:-2]) + END, [filing.exports[0]],
                 [{"source_ranges": [[3, len(filing.exports[0]) - 2, 1]], "source_context": filing.rows[0]["source_context"]}])
    assert one.check()[0] == 0


def test_speech_with_a_colon_is_never_a_title(tmp_path):
    # A label no other line of the recorder's export has, above its first turn. It speaks in the other export.
    assert titled(tmp_path / "plain", top=["Desk recorder: the east room"]).check()[0] == 0
    hello = titled(tmp_path / "hello", top=["Ada Quill: Can you hear me?"])
    code, row, raw = hello.check()
    assert code == 1 and row["reason"] == "source 2: source_context lists a turn or a time from source line 1 to 1", row
    assert not any(word in raw for word in PRIVATE)
    code, plan = hello.propose()
    assert code == 1 and plan["review"]["sources"][1]["lines"] == [[1, 1]]
    # Two exports can open with one title. When one of them fails for another reason, the other's title is no turn.
    same = titled(tmp_path / "same", top=[TITLE])
    assert same.check()[0] == 0
    code, row, _ = same.check([same.rows[0], dict(same.rows[1], source_ranges=[[len(same.exports[1]) - 1, len(same.exports[1]), 3]])])
    assert code == 1 and row["failed_sources"] == [2], row
    # Below the first time every line is speech, and a label used once is still a speaker's.
    guest = meet(TURNS)
    guest.insert(5, "**Guest: **One thing: the gate is locked.")
    assert not v._titles([v._key(line) for line in guest]) and v._titles([v._key(TITLE), "Dec 3, 2026"]) == {0}
    assert v._titles([v._key(line) for line in ["Desk: one", "Desk: two"]]) == set()  # a label two lines share is a speaker's
    later = recorder(TURNS[11:] + AFTER, 900)
    filing = Filing(tmp_path / "guest", TOP + filed(guest[2:5] + guest[6:-2]) + later[-2:] + END, [guest, later], [
        {"source_ranges": [[3, 5, 1], [7, len(guest) - 2, 4]], "source_context": [[1, 2], [6, 6], [len(guest) - 1, len(guest)]]},
        {"source_ranges": [[len(later) - 1, len(later), len(guest) - 4]], "second_account": [[1, len(later) - 2]]}])
    code, row, _ = filing.check()
    assert code == 1 and "source_context lists a turn or a time from source line 6 to 6" in row["reason"]
    # An export with no time anywhere: nothing shows that its first line is no turn. The proposal leaves it
    # to the reviewer, who may record it as a title.
    plain = ["Side recorder: harbor festival"] + [f"{who}: {words}" for who, words in TURNS[11:] + AFTER]
    timed = titled(tmp_path / "untimed")
    untimed = Filing(tmp_path / "untimed" / "file", TOP + timed.body[:-5] + plain[-2:] + END, [timed.exports[0], plain])
    code, plan = untimed.propose()
    assert code == 1 and [source["lines"] for source in plan["review"]["sources"]] == [[], [[1, 1]]]
    assert "titles_with_a_colon" not in plan["counts"]["sources"][1]["differences"]
    rows = [item["rows"]["meeting.md"] for item in plan["manifest_rows"]]
    assert untimed.check(rows)[0] == 1 and untimed.check([rows[0], dict(rows[1], source_context=[[1, 1]])])[0] == 0


# ---- (a) A turn split where the second recorder starts -------------------------------------------------------

def split(folder, head=HEAD, first=TAIL, heard=(), whole=False):
    """The meeting transcript is carried up to the middle of a turn, where a second recorder starts.

    The transcript goes on to the end of the meeting. From the cut on, its lines are a second account of
    what the file carries from the recorder. With `whole` the recorder holds all of the cut turn, and the
    file carries the end of it."""
    transcript = meet(TURNS, TITLE)
    later = [TURNS[6] if whole else (ADA, first)] + TURNS[7:] + AFTER
    for old, new in heard:
        later = [(who, words.replace(old, new)) for who, words in later]
    second = recorder(later, 362)
    cut = at(transcript, HEAD)
    saved = (TOP + ["- Sources: the meeting transcript, then a second recorder."] + filed(transcript[2:cut - 1])
             + [f"**{ADA}:** {head}", "### Second recorder", second[0].replace(TURNS[6][1], first)] + second[1:] + END)
    return Filing(folder, saved, [transcript, second], [
        {"source_ranges": [[3, cut - 1, 2]], "split_turns": [[cut, cut - 1]], "second_account": [[cut + 1, len(transcript) - 2]],
         "source_context": [[1, 2], [len(transcript) - 1, len(transcript)]], "saved_context": [[1, 1], [cut, cut]]},
        {"split_turns": [[1, cut + 1]], "source_ranges": [[2, len(second), cut + 2]]} if whole else {"source_ranges": [[1, len(second), cut + 1]]}])


def test_a_turn_split_where_the_second_recorder_starts(tmp_path):
    filing = split(tmp_path, heard=[("will mend", "can mend"), ("from the petty", "from petty")])
    cut = at(filing.exports[0], HEAD)
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK", row
    counts = row["accounting"]
    assert counts["split_turns"] == 1 and counts["sources"][0]["held_in_part"] == 1 and counts["carried"] == cut - 2 + len(filing.exports[1])
    # The tail goes on in other words. Each place is listed, by line number and size, and nothing fails for it.
    will, the = at(filing.exports[0], "will mend"), at(filing.exports[0], "petty cash")
    assert row["second_account_differences"] == {"places": 2, "listed": [
        {"source": 1, "source_lines": [will, will], "source_words": 1, "saved_lines": [at(filing.body, "can mend")] * 2, "saved_words": 1},
        {"source": 1, "source_lines": [the, the], "source_words": 1, "saved_lines": [at(filing.body, "petty cash")] * 2, "saved_words": 0}]}
    assert json.loads(raw)["unverified_remainder"][-1] == v.SPLIT_REMAINDER and not any(word in raw for word in PRIVATE)
    text = filing.text()
    assert "1 carried line(s) hold a turn in part" in text and "2 place(s) where a second account and the file differ" in text
    assert not any(word in text for word in PRIVATE)
    # The proposal finds the same rows.
    code, rows = filing.proposed()
    assert code == 0 and rows == filing.rows
    # The recorder holds the whole turn: the file carries its end, and the two saved lines hold the turn once.
    both = split(tmp_path / "both", whole=True)
    code, row, _ = both.check()
    assert code == 0 and row["accounting"]["split_turns"] == 2, row
    assert [source.get("held_in_part") for source in row["accounting"]["sources"]] == [1, 1]
    code, rows = both.proposed()
    assert code == 0 and rows == both.rows


def test_a_split_needs_the_words_on_both_sides_of_the_cut(tmp_path):
    cut = at(meet(TURNS, TITLE), HEAD)
    # A word of the turn that neither side of the cut carries.
    code, row, raw = split(tmp_path / "early", head=HEAD.replace(" costume", "")).check()
    assert code == 1 and row["failed_sources"] == [1], row
    assert row["reason"] == f"source 1: source line {cut} holds 1 word(s) after saved line {cut - 1} that the file does not carry there"
    assert not any(word in raw for word in PRIVATE)
    # The same words on both sides of the cut.
    code, row, _ = split(tmp_path / "late", head=HEAD + " came back").check()
    assert code == 1 and row["reason"] == (f"source 1: the file holds 2 word(s) after saved line {cut - 1} that repeat the words "
                                          f"across the cut, and source line {cut} does not hold them there")
    # The recorder starts a turn later: the end of the cut turn is in no line of the file.
    late = split(tmp_path / "gone")
    late = Filing(tmp_path / "gone" / "file", TOP + [line for line in late.body if TAIL not in line], [late.exports[0], late.exports[1][1:]],
                  [late.rows[0], {"source_ranges": [[1, len(late.exports[1]) - 1, cut + 1]]}])
    code, row, _ = late.check()
    assert code == 1 and row["reason"] == f"source 1: source line {cut} holds 9 word(s) after saved line {cut - 1} that the file does not carry there"
    # Both recordings hold the whole turn: each shows what the other side of the cut leaves out, or repeats.
    code, row, _ = split(tmp_path / "left", first=TAIL.replace("came ", ""), whole=True).check()
    assert code == 1 and row["reason"] == (
        f"source 1: source line {cut} holds 1 word(s) after saved line {cut - 1} that the file does not carry there. "
        f"source 2: source line 1 holds 1 word(s) before saved line {cut + 1} that the file does not carry there")
    code, row, _ = split(tmp_path / "again", head=HEAD + " came back", whole=True).check()
    assert code == 1 and row["failed_sources"] == [1, 2] and row["reason"].endswith(
        f"source 2: the file holds 2 word(s) before saved line {cut + 1} that repeat the words across the cut, and source line 1 "
        "does not hold them there")
    # A saved line that is no part of the turn, another speaker's line, a line with another time.
    whole = split(tmp_path / "whole")
    for old, new, why in ((HEAD, "Second item. The quokka mascot outfit", "differ in the words"), (f"**{ADA}:** {HEAD}", f"**{BEN}:** {HEAD}", "differ in the speaker label"),
                          (f"**{ADA}:** {HEAD}", f"**[00:09] {ADA}:** {HEAD}", "differ in the time"),
                          (HEAD, HEAD + " " + TAIL, "hold the same words")):
        code, row, _ = whole.with_saved(tmp_path / "whole" / why.replace(" ", "-"), old, new).check()
        assert code == 1 and f"split_turns lists source line {cut} and saved line {cut - 1}, which {why}" in row["reason"], row["reason"]
    # One export alone cannot show where the rest of a cut turn is, and a pair is two whole numbers.
    alone = whole.options([{"source_ranges": [[3, cut - 1, 2]], "split_turns": [[cut, cut - 1]]}, {}])[:4]
    code, out, _ = run(*alone, "--json")
    assert code == 1 and json.loads(out)["results"][0]["reason"] == (
        f"split_turns lists source line {cut}, and 9 word(s) of it are on no saved line it lists: they need the joint check "
        "with --also-source")
    code, problem, _ = whole.check([dict(whole.rows[0], split_turns=[[cut, cut - 1, 1]]), whole.rows[1]])
    assert code == 2 and "split_turns needs [source line, saved line] pairs" in problem


def test_a_recording_that_stops_inside_a_turn_leaves_no_word_out(tmp_path):
    def stopped(folder, head, starts):
        first, second = recorder(TURNS[:7]), recorder([(ADA, starts)] + TURNS[7:], 140)
        saved = TOP + first[:6] + [first[6].replace(TURNS[6][1], head)] + second + END
        return Filing(folder, saved, [first, second], [{"source_ranges": [[1, 6, 1]], "split_turns": [[7, 7]]},
                                                       {"source_ranges": [[1, len(second), 8]]}])

    code, row, _ = stopped(tmp_path / "nine", HEAD, TAIL).check()
    assert code == 0 and "second_account_differences" not in row, row
    # Two words are left of the turn: fewer than a run of three, and still they are the file's next words.
    most = HEAD + " came back from the tailor with a"
    two = stopped(tmp_path / "two", most, "torn sleeve.")
    code, row, _ = two.check()
    assert code == 0 and "second_account_differences" not in row, row
    code, plan = two.propose()
    assert code == 0 and plan["review"]["sources"][0]["second_account_differences"] == []
    assert [item["rows"]["meeting.md"] for item in plan["manifest_rows"]] == two.rows
    code, row, _ = stopped(tmp_path / "gone", most, "sleeve.").check()
    assert code == 1 and row["reason"] == "source 1: source line 7 holds 2 word(s) after saved line 7 that the file does not carry there"
    # Nothing follows the cut in the file at all.
    alone = stopped(tmp_path / "end", HEAD, TAIL)
    code, row, _ = Filing(tmp_path / "end" / "file", TOP + alone.exports[1] + alone.body[:7] + END, alone.exports, [
        {"source_ranges": [[1, 6, len(alone.exports[1]) + 1]], "split_turns": [[7, len(alone.exports[1]) + 7]]},
        {"source_ranges": [[1, len(alone.exports[1]), 1]]}]).check()
    assert code == 1 and "source 1: source line 7 holds 9 word(s) after saved line" in row["reason"]


# ---- (c) A question two recordings share ---------------------------------------------------------------------

QUESTION = "Can we order the hooks this week, or does the supplier need a longer notice?"
STOPS, STARTS = "Can we order the hooks this week, or does the supplier need", "or does the supplier need a longer notice?"


def shared(folder, question=QUESTION, stops=STOPS, starts=STARTS, merged=True):
    """The first recorder stops inside a question. The second starts five words earlier and completes it."""
    first = ["Desk sync: harbor festival"] + recorder(TURNS[:3] + [(ADA, stops)])
    second = recorder([(ADA, starts)] + TURNS[4:], 80)
    joined = [first[-1].replace(stops, question)] if merged else [first[-1], second[0]]
    saved = TOP + ["- Sources: two recorders. The second starts inside the fourth turn."] + first[1:-1] + joined + second[1:] + END
    return Filing(folder, saved, [first, second], [
        {"source_ranges": [[2, 4, 2]], "split_turns": [[5, 5]], "source_context": [[1, 1]], "saved_context": [[1, 1]]} if merged else
        {"source_ranges": [[2, 5, 2]], "source_context": [[1, 1]], "saved_context": [[1, 1]]},
        {"split_turns": [[1, 5]], "source_ranges": [[2, len(second), 6]]} if merged else {"source_ranges": [[1, len(second), 6]]}])


def test_a_question_two_recordings_share_is_saved_once(tmp_path):
    filing = shared(tmp_path)
    assert len(STARTS.split()) - 3 == 5 and STOPS.split()[-5:] == STARTS.split()[:5]  # five words both recorders hold
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK", row
    counts = row["accounting"]
    assert counts["split_turns"] == 1 and [source.get("held_in_part") for source in counts["sources"]] == [1, 1]
    assert counts["carried"] == counts["saved_lines"] - 1 and not any(word in raw for word in PRIVATE)
    code, rows = filing.proposed()
    assert code == 0 and rows == filing.rows
    # Each recorder's own line, whole, is its export's line: the file may hold both.
    assert shared(tmp_path / "lines", merged=False).check()[0] == 0


def test_a_shared_question_saved_twice_or_in_part_fails(tmp_path):
    twice = QUESTION.replace("need a longer", "need or does the supplier need a longer")
    code, row, raw = shared(tmp_path / "twice", twice).check()
    assert code == 1 and row["reason"] == "source 2: saved line 5 joins two recordings on fewer than 3 words that both hold", row
    assert row["unmatched_saved_ranges"] == [[5, 5]] and not any(word in raw for word in PRIVATE)
    # A word of the second recorder's part is gone, or a word of the first's.
    for name, question, source in (("end", QUESTION.replace("a longer notice", "a notice"), 2), ("start", QUESTION.replace("the hooks ", ""), 1)):
        code, row, _ = shared(tmp_path / name, question).check()
        assert code == 1 and f"source {source}: split_turns lists source line {5 if source == 1 else 1} and saved line 5, which differ in the words" in row["reason"]
    # Two recordings that share no word cannot be written as one line: nothing shows the line is one stretch.
    code, row, _ = shared(tmp_path / "apart", stops="Can we order the hooks this week,", starts="or does the supplier need a longer notice?").check()
    assert code == 1 and "saved line 5 joins two recordings on fewer than 3 words that both hold" in row["reason"]
    # Words in the middle of the line that neither recorder holds.
    code, row, _ = shared(tmp_path / "more", stops="Can we order the hooks", starts="need a longer notice?").check()
    assert code == 1 and "saved line 5 holds 6 word(s) that no export carries" in row["reason"]


# ---- (d) Linked notes with a time, and a name spelled two ways -----------------------------------------------

NOTES = ["**[00:21:40] Source 2: [second recorder](exports/recorder.txt), from here to the end**",
         "> 00:21:40 — the [second recorder](exports/recorder.txt) runs on", "> [Recorder two](exports/recorder.txt)"]


def noted(folder, notes=NOTES, heard=(), names=True, label=CY):
    """A meeting transcript, then a second source that hears all of it and runs on. Notes link each source."""
    transcript = meet(TURNS)
    turns = [(label if who == CY else who, words) for who, words in TURNS]
    for old, new in heard:
        turns = [(who, words.replace(old, new)) for who, words in turns]
    second = recorder(turns + AFTER, names=names)
    saved = TOP + ["> [Meeting transcript](exports/meeting.md)"] + filed(transcript[2:-2]) + list(notes) + second[-2:] + END
    size = len(transcript)
    return Filing(folder, saved, [transcript, second], [
        {"source_ranges": [[3, size - 2, 2]], "source_context": [[1, 2], [size - 1, size]],
         "saved_context": [[1, 1], [size - 2, size - 3 + len(notes)]]},
        {"source_ranges": [[len(second) - 1, len(second), size - 2 + len(notes)]], "second_account": [[1, len(second) - 2]]}])


def test_linked_notes_that_carry_a_time_are_context(tmp_path):
    filing = noted(tmp_path)
    code, row, raw = filing.check()
    assert code == 0 and row["accounting"]["context"] == 4, row
    assert "second_account_differences" not in row and "second_account_speakers" not in row
    code, rows = filing.proposed()
    assert code == 0 and rows == filing.rows
    # A time that introduces no source is speech: with words, with a speaker, or alone.
    for line in ("00:21:40 the desk closes at noon", f"[00:21:40] {BEN}: Fine.", "00:21:40", "> 00:21:40 — the second recorder runs on"):
        code, row, _ = noted(tmp_path / str(len(line)), NOTES[:2] + [line]).check()
        assert code == 1 and "saved_context lists a time, or a turn of a speaker in this filing, from saved line" in row["reason"], line
    assert v._aside(v._key(NOTES[0])) and v._aside(v._key(NOTES[1])) and not v._aside("00:21:40 Speaker 2: Fine.")
    # An export can open with such a line too.
    intro = "00:00:00 Source: [the desk recorder](exports/recorder.txt)"
    opened = Filing(tmp_path / "export", TOP + filing.body, [filing.exports[0], [intro] + filing.exports[1]], [
        filing.rows[0], {"source_ranges": [[len(filing.exports[1]), len(filing.exports[1]) + 1, filing.rows[1]["source_ranges"][0][2]]],
                         "source_context": [[1, 1]], "second_account": [[2, len(filing.exports[1]) - 1]]}])
    assert opened.check()[0] == 0


def test_a_name_spelled_two_ways_stays_in_front_of_the_reviewer(tmp_path):
    filing = noted(tmp_path, NOTES[2:], heard=[("cousin Nell", "cousin Nel")], label="Cy Marlowe")
    code, row, raw = filing.check()
    nell = at(filing.exports[1], "cousin Nel")
    assert code == 0 and row["second_account_labels_not_in_the_file"] == {"2": [at(filing.exports[1], "Cy Marlowe:")]}, row
    assert row["second_account_differences"] == {"places": 1, "listed": [
        {"source": 2, "source_lines": [nell, nell], "source_words": 1, "saved_lines": [at(filing.body, "cousin Nell")] * 2, "saved_words": 1}]}
    assert not any(word in raw for word in PRIVATE)
    text = filing.text()
    assert "Speaker labels of a second account that no carried line has" in text and not any(word in text for word in PRIVATE)
    # On a line the file carries, the other spelling is a difference in the speaker label.
    last = filing.exports[1][-1]
    code, row, _ = filing.with_saved(tmp_path / "label", last, last.replace(BEN, "Ben Orin")).check()
    assert code == 1 and "differ in the speaker label" in row["reason"]


def test_a_turn_a_second_account_gives_to_another_speaker_is_listed(tmp_path):
    # The second source names its speakers. It gives one interjection and one long turn to someone else.
    filing = noted(tmp_path, NOTES[2:])
    right, nell = at(filing.exports[1], "Right."), at(filing.exports[1], "cousin Nell")
    second = changed(changed(filing.exports[1], f"{CY}:** Right.", f"{BEN}:** Right."), f"{BEN}:** My cousin", f"{ADA}:** My cousin")
    other = Filing(tmp_path / "other", TOP + filing.body, [filing.exports[0], second], filing.rows)
    code, row, raw = other.check()
    assert code == 0 and row["second_account_speakers"] == {"places": 2, "listed": [
        {"source": 2, "source_line": right, "saved_line": at(other.body, "Right.")},
        {"source": 2, "source_line": nell, "saved_line": at(other.body, "cousin Nell")}]}, row
    assert "second_account_differences" not in row and not any(word in raw for word in PRIVATE)
    text = other.text()
    assert "2 turn(s) of a second account whose words the file gives to another speaker" in text
    assert not any(word in text for word in PRIVATE)
    code, plan = other.propose("--readings")
    places = plan["review"]["sources"][1]["second_account_speakers"]
    assert code == 0 and [(place["source_line"], place["saved_line"]) for place in places] == [
        (right, at(other.body, "Right.")), (nell, at(other.body, "cousin Nell"))]
    assert plan["counts"]["sources"][1]["second_account_speakers"] == 2
    assert f"{nell}: [04:36] {ADA}: My cousin" in places[1]["source_text"][2] and f"{BEN}: My cousin" in places[1]["saved_text"][2]
    assert not any("source_text" in place for place in other.propose()[1]["review"]["sources"][1]["second_account_speakers"])
    # A numbered speaker says who spoke once a reviewer has named it, and not before.
    mapped = stitched(tmp_path / "mapped")
    exports = [changed(mapped.exports[0], "Speaker 2:** The tailor", "Speaker 3:** The tailor"), mapped.exports[1]]
    names = {f"Speaker {number}": [who] for who, number in NUMBER.items()}
    body = [line.replace(line[10:19], names[line[10:19]][0]) for line in mapped.body[:7]] + mapped.body[7:]
    code, row, _ = Filing(tmp_path / "named", TOP + body, exports, [dict(mapped.rows[0], speaker_names=names), mapped.rows[1]]).check()
    assert code == 0 and row["second_account_speakers"] == {"places": 1, "listed": [
        {"source": 1, "source_line": 8, "saved_line": at(body, "The tailor will mend")}]}, row
    code, row, _ = Filing(tmp_path / "numbered", TOP + mapped.body, exports, mapped.rows).check()
    assert code == 0 and "second_account_speakers" not in row


# ---- (b) A title, a masked dial-in label and a room label ----------------------------------------------------

PHONE, ROOM = "\\+1 \\*\\*\\*-\\*\\*\\*-\\*\\*42", "Harbor Room (East Wing)"


def test_masked_and_room_labels_are_turns_like_any_other(tmp_path):
    turns = [({BEN: PHONE, CY: ROOM}.get(who, who), words) for who, words in TURNS]
    transcript = meet(turns, TITLE)
    later = recorder(TURNS[11:] + AFTER, 900)
    # The saved copy keeps a masked label as its provider wrote it.
    body = [line if PHONE in line else line.replace(": **", ":** ") for line in transcript[2:-2]]
    size = len(transcript)
    filing = Filing(tmp_path, TOP + body + later[-2:] + END, [transcript, later], [
        {"source_ranges": [[3, size - 2, 1]], "source_context": [[1, 2], [size - 1, size]]},
        {"source_ranges": [[len(later) - 1, len(later), size - 3]], "second_account": [[1, len(later) - 2]]}])
    code, row, raw = filing.check()
    assert code == 0 and row["accounting"]["carried"] == len(TURNS) + 4 + 2 and row["accounting"]["context"] == 0, row
    assert v._turn(v._key(f"**{ROOM}: **Fine."))[1:3] == ("Harbor Room", "(East Wing)")
    assert v._turn(v._key(f"**{PHONE}: **Fine."))  # a turn, its marks kept: the label holds asterisks
    # The structural count of speaker lines reads neither label. It is a diagnostic and decides nothing here.
    assert row["speakers"] == sum(who == ADA for who, _ in TURNS) + 2
    # Another room, or the same label with its marks moved, is a difference the check reports.
    code, row, _ = filing.with_saved(tmp_path / "room", f"{ROOM}:** Right.", "Harbor Room (West Wing):** Right.").check()
    assert code == 1 and "differ in the speaker label" in row["reason"]
    line = next(line for line in body if PHONE in line)
    code, row, _ = filing.with_saved(tmp_path / "marks", line, line.replace(": **", ":** ")).check()
    assert code == 1 and "differ in the line" in row["reason"]


# ---- (e) Times joined, one split turn, a comparison table ----------------------------------------------------

TABLE = ["### Comparison", "| Time | Meeting transcript | Recorder | Note |", "|---|---|---|---|",
         f"| 00:00:00 | {BEN}: The tailor will mend it for free if we bring it back before Thursday noon. "
         "| Speaker 2: The tailor will mend it for free if we bring it back before Thursday noon. | the same words |",
         "| 00:00:00 - 00:05:00 | still need two people for the late shift on Saturday. My cousin Nell offered to help | not recorded | runs into the next time block |"]


def opening(folder, table=TABLE, pair=False, head=HEAD):
    """A recorder with each time on the line above carries the opening. The meeting transcript starts inside a turn."""
    first = two_line(TURNS[:12])
    transcript = meet([(ADA, TAIL)] + TURNS[7:])
    times, turns = first[0:14:2], first[1:14:2]
    joined = [f"**[{time}] {turn[2:]}" for time, turn in zip(times[:6], turns[:6])]
    cut = [times[6], turns[6].replace(TURNS[6][1], head)] if pair else [f"**[{times[6]}] {turns[6][2:]}".replace(TURNS[6][1], head)]
    saved = (TOP + ["- Sources: a recorder for the opening, then the meeting transcript."] + joined + cut + ["### Meeting transcript"]
             + filed(transcript[2:-2]) + list(table) + END)
    size, to = len(transcript), 8 + pair
    return Filing(folder, saved, [transcript, first], [
        {"source_ranges": [[3, size - 2, to + 2]], "source_context": [[1, 2], [size - 1, size]],
         "saved_context": [[1, 1], [to + 1, to + 1], [to + size - 2, to + size - 1]] + ([[to + size + 1, to + size + len(table) - 3]] if len(table) > 3 else [])},
        {"source_ranges": [[1, 12 + pair, 2]], "split_turns": [[14, to]], "second_account": [[15, 24]]}])


def test_joined_times_then_a_split_turn_and_a_comparison_table(tmp_path):
    filing = opening(tmp_path)
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK", row
    counts = row["accounting"]
    assert (counts["joined_time_lines"], counts["split_turns"], counts["comparison_rows"]) == (7, 1, 2)
    assert counts["sources"][1] == {"source": 2, "lines": 24, "carried": 12, "context": 0, "second_account": 10, "wordless": 0,
                                    "lowest_shared_percent": 100, "held_in_part": 2}
    assert not any(word in raw for word in PRIVATE) and "2 context line(s) compare the exports" in filing.text()
    code, rows = filing.proposed()
    assert code == 0 and rows == filing.rows
    # The cut turn's time on a line of its own, as the recorder wrote it.
    pair = opening(tmp_path / "pair", pair=True)
    code, row, _ = pair.check()
    assert code == 0 and (row["accounting"]["joined_time_lines"], row["accounting"]["split_turns"]) == (6, 1), row
    # A cut that leaves a word out fails here as anywhere, and so does another time on the cut turn.
    code, row, _ = opening(tmp_path / "early", head=HEAD.replace(" costume", "")).check()
    assert code == 1 and "source 2: source line 14 holds 1 word(s) after saved line 8 that the file does not carry there" == row["reason"]
    code, row, _ = filing.with_saved(tmp_path / "time", "[00:01:42 - 00:01:57]", "[00:01:43 - 00:01:57]").check()
    assert code == 1 and "split_turns lists source line 14 and saved line 8, which differ in the time" in row["reason"]


def test_a_comparison_row_quotes_an_export_or_is_no_context(tmp_path):
    # Words that run from one time block of the transcript into the next are a quotation of it.
    words = [word for key in map(v._key, meet([(ADA, TAIL)] + TURNS[7:])) for word in v._words(key)]
    assert " ".join(v._words("still need two people for the late shift on Saturday. My cousin Nell offered to help")) in " ".join(words)
    for cell, passes in ((f"{BEN}: I never agreed to that.", False), ("00:07:00 the desk closes at noon", False),
                         ("Speaker 3: Right.", True), ("00:07:00 Right.", True), ("the desk closes at noon", False)):
        row = f"| 00:07:00 | {cell} | checked |"
        code, result, _ = opening(tmp_path / str(len(cell)), TABLE[:3] + [row]).check()
        assert (code == 0) is passes, (cell, result)
        if not passes:
            assert "saved_context lists a time, or a turn of a speaker in this filing, from saved line" in result["reason"]
    spoken = [" the tailor will mend it "]
    assert v._compared("| 00:07 | will mend it | a note |", {"ben orrin"}, spoken)
    assert not v._compared("| 00:07 | a note |", {"ben orrin"}, spoken)  # a time and a note quote nothing
    assert not v._compared("00:07 will mend it", {"ben orrin"}, spoken)  # no table row


# ---- (f) Short turns that match nothing, (g) a changed name and one changed word ------------------------------

def test_short_turns_and_single_words_a_second_recorder_hears_differently_are_listed(tmp_path):
    turns = [(who, words.replace("cousin Nell", "cousin Neil").replace("she would bring", "she will bring")) for who, words in TURNS]
    turns[8], turns[9] = turns[9], turns[8]  # two interjections the other way round
    turns[5:5] = [(CY, "Ben, yes.")]
    turns[3:3] = [(ADA, "Okay.")]
    transcript, second = meet(TURNS), recorder(turns + AFTER)
    size = len(transcript)
    filing = Filing(tmp_path, TOP + filed(transcript[2:-2]) + second[-2:] + END, [transcript, second], [
        {"source_ranges": [[3, size - 2, 1]], "source_context": [[1, 2], [size - 1, size]]},
        {"source_ranges": [[len(second) - 1, len(second), size - 3]], "second_account": [[1, len(second) - 2]]}])
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK", row
    mine, theirs = lambda text: at(filing.exports[1], text), lambda text: at(filing.body, text)
    assert row["second_account_differences"] == {"places": 5, "listed": [
        {"source": 2, "source_lines": [mine("Okay."), mine("Okay.")], "source_words": 1, "saved_lines": [theirs("I walked"), theirs("Can we order")], "saved_words": 0},
        {"source": 2, "source_lines": [mine("Ben, yes."), mine("Ben, yes.")], "source_words": 2, "saved_lines": [theirs("They need"), theirs("Then Monday")], "saved_words": 0},
        {"source": 2, "source_lines": [mine("Sure."), mine("Right.")], "source_words": 2, "saved_lines": [theirs("Right."), theirs("Sure.")], "saved_words": 2},
        {"source": 2, "source_lines": [mine("cousin Neil")] * 2, "source_words": 1, "saved_lines": [theirs("cousin Nell")] * 2, "saved_words": 1},
        {"source": 2, "source_lines": [mine("she will bring")] * 2, "source_words": 1, "saved_lines": [theirs("she would bring")] * 2, "saved_words": 1}]}
    assert v.REVIEWED_REMAINDER[1] in json.loads(raw)["unverified_remainder"] and not any(word in raw for word in PRIVATE)
    assert "5 place(s) where a second account and the file differ" in filing.text()
    # The proposal lists the same places. With --readings it prints both readings and the lines around each.
    code, plan = filing.propose()
    places = plan["review"]["sources"][1]["second_account_differences"]
    assert code == 0 and [place["source_lines"] for place in places] == [place["source_lines"] for place in row["second_account_differences"]["listed"]]
    assert plan["counts"]["sources"][1]["second_account_differences"] == 5 and not any("source_text" in place for place in places)
    assert not any(word in json.dumps(plan["counts"]) + json.dumps(plan["review"]) for word in PRIVATE)
    code, plan = filing.propose("--readings")
    last = plan["review"]["sources"][1]["second_account_differences"][-1]
    assert code == 0 and "keep it on this machine" in plan["note"]
    assert any("she will bring" in line for line in last["source_text"]) and any("she would bring" in line for line in last["saved_text"])
    assert len(last["source_text"]) == 5 and last["source_text"][2].startswith(f"{mine('she will bring')}: ")  # two lines either side
    short = plan["review"]["sources"][1]["second_account_differences"][0]
    assert any("Okay." in line for line in short["source_text"]) and len(short["saved_text"]) == 6


def test_one_changed_word_on_a_carried_line_fails_and_the_proposal_pairs_both_readings(tmp_path):
    filing = noted(tmp_path, NOTES[2:])
    assert filing.check()[0] == 0
    source = at(filing.exports[0], "cousin Nell")
    for old, new, part in (("she would bring", "she will bring", "the words"), ("cousin Nell", "cousin Neil", "the words"),
                           (f"{BEN}:** My cousin", f"{CY}:** My cousin", "the speaker label")):
        other = filing.with_saved(tmp_path / part[4:] / new[-4:], old, new)
        code, row, raw = other.check()
        assert code == 1 and f"source 1: source line {source} and saved line {source - 1} differ in {part}" in row["reason"], row["reason"]
        assert not any(word in raw for word in PRIVATE)
        code, plan = other.propose()
        assert code == 1 and plan["review"]["sources"][0]["lines_that_differ"] == [
            {"source_line": source, "file": "meeting.md", "saved_line": source - 1, "differ": part}]
        code, plan = other.propose("--readings")
        pair = plan["review"]["sources"][0]["lines_that_differ"][0]
        assert len(pair["source_text"]) == 5 and len(pair["saved_text"]) == 5  # each reading, and two lines either side of it
        assert pair["source_text"][2].startswith(f"{source}: ") and old.replace(":**", ":") in pair["source_text"][2]
        assert pair["saved_text"][2].startswith(f"{source - 1}: ") and new.replace(":**", ":") in pair["saved_text"][2]
    # A time that differs on a carried line.
    stamp = filing.exports[1][-1][2:9]
    other = filing.with_saved(tmp_path / "time", stamp + " Ben", "[06:59] Ben")
    code, row, _ = other.check()
    assert code == 1 and "differ in the time" in row["reason"]
    code, plan = other.propose()
    assert plan["review"]["sources"][1]["lines_that_differ"][0]["differ"] == "the time"


# ---- Speech missing at a join, and speech written twice at one ------------------------------------------------

def stitched(folder, carried=7, start=7):
    """A recorder carries the opening and stops after thirteen turns. The meeting transcript starts at the eighth."""
    first, transcript = recorder(TURNS[:13]), meet(TURNS[start:])
    saved = TOP + first[:carried] + ["### Meeting transcript"] + filed(transcript[2:-2]) + END
    size = len(transcript)
    return Filing(folder, saved, [first, transcript], [
        {"source_ranges": [[1, carried, 1]], "second_account": [[carried + 1, len(first)]], "saved_context": [[carried + 1, carried + 1]]},
        {"source_ranges": [[3, size - 2, carried + 2]], "source_context": [[1, 2], [size - 1, size]]}])


def test_a_turn_left_out_where_two_recordings_join_fails(tmp_path):
    assert stitched(tmp_path / "whole").check()[0] == 0
    # The seventh turn is in the recorder alone. Listed as a second account, it is in no line of the file.
    code, row, raw = stitched(tmp_path / "dropped", 6).check()
    assert code == 1 and row["failed_sources"] == [1], row
    assert row["reason"] == "source 1: source line 7 holds 15 word(s) after saved line 6 that the file does not carry there"
    assert not any(word in raw for word in PRIVATE)
    # The proposal does not offer that row: the turn is the reviewer's to place.
    code, rows = stitched(tmp_path / "dropped").proposed()
    assert code == 0 and rows[0]["source_ranges"] == [[1, 7, 1]]


def halves(folder, second=TAIL):
    """The file writes one turn of the meeting transcript on two lines, with a pointer to a second recorder between."""
    transcript, other = meet(TURNS), recorder(TURNS[6:] + AFTER, 140)
    cut, size = at(transcript, HEAD), len(transcript)
    saved = (TOP + filed(transcript[2:cut - 1]) + [f"**{ADA}:** {HEAD}", "> [The second recorder starts here](exports/recorder.txt)",
                                                   f"**{ADA}:** {second}"] + filed(transcript[cut:-2]) + other[-2:] + END)
    return Filing(folder, saved, [transcript, other], [
        {"source_ranges": [[3, cut - 1, 1], [cut + 1, size - 2, cut + 1]], "split_turns": [[cut, cut - 2], [cut, cut]],
         "source_context": [[1, 2], [size - 1, size]], "saved_context": [[cut - 1, cut - 1]]},
        {"source_ranges": [[len(other) - 1, len(other), size - 1]], "second_account": [[1, len(other) - 2]]}]), cut


def test_one_turn_on_two_saved_lines_is_held_once(tmp_path):
    filing, cut = halves(tmp_path / "once")
    code, row, raw = filing.check()
    assert code == 0 and row["accounting"]["split_turns"] == 2 and row["accounting"]["sources"][0]["held_in_part"] == 1, row
    assert "2 carried line(s) hold a turn in part" in filing.text()
    code, rows = filing.proposed()
    assert code == 0 and rows == filing.rows
    for second, why in (("costume " + TAIL, "hold 1 word(s) of it twice"), (TAIL.replace("came ", ""), "leave out 1 word(s) of it")):
        code, row, _ = halves(tmp_path / why[:5].strip(), second)[0].check()
        assert code == 1 and row["reason"] == f"source 1: split_turns lists source line {cut} twice, and its two saved lines {why}", row


def test_a_line_saved_twice_needs_an_export_for_each_copy(tmp_path):
    filing = stitched(tmp_path / "copy")
    line = filing.body[2]
    body = filing.body[:3] + [line] + filing.body[3:]
    rows = [{"source_ranges": [[1, 3, 1], [4, 7, 5]], "second_account": [[8, 13]], "saved_context": [[9, 9]]},
            dict(filing.rows[1], source_ranges=[[3, len(filing.exports[1]) - 2, 10]])]
    code, row, _ = Filing(tmp_path / "copied", TOP + body + END, filing.exports, rows).check()
    assert code == 1 and row["unmatched_saved_ranges"] == [[4, 4]]
    # Two exports that both hold a turn each have their own line. The file may carry both: each is its export's, whole.
    both = stitched(tmp_path / "both", start=6)
    code, row, _ = both.check()
    assert code == 0 and v._words(v._key(both.body[6])) == v._words(v._key(both.body[9])), row


# ---- Transitions (1.13.0): a mark where the recording changes, times to the millisecond, a split read alone -----

SWITCH = "[switch to the recorder]"


def alone(filing, number):
    """The check of one export by itself, with its own manifest: its exit code and its result."""
    options = filing.options()
    pair = options[1:4:2] if number == 1 else options[3 * number - 1:3 * number + 1]
    code, out, _ = run("--source-transcript", pair[0], "--saved-manifest", pair[1], "--json")
    return code, json.loads(out)


def switched(folder, words=SWITCH + " " + TAIL):
    """The meeting transcript stops inside a turn. The recorder holds all of the turn, and the file carries its end
    from the recorder, behind a mark where the recording changes."""
    transcript, second = meet(TURNS[:6] + [(ADA, HEAD)]), recorder(TURNS[6:] + AFTER, 362, names=True)
    size = len(transcript)
    saved = TOP + filed(transcript[2:-2]) + [second[0].replace(TURNS[6][1], words)] + second[1:] + END
    return Filing(folder, saved, [transcript, second], [
        {"source_ranges": [[3, size - 2, 1]], "source_context": [[1, 2], [size - 1, size]]},
        {"split_turns": [[1, size - 3]], "source_ranges": [[2, len(second), size - 2]]}])


def test_a_mark_where_the_recording_changes_stands_at_the_cut(tmp_path):
    filing = switched(tmp_path / "mark")
    line = at(filing.body, TAIL)
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK", row
    counts = row["accounting"]
    assert (counts["split_turns"], counts["switch_marks"], counts["carried"]) == (1, 1, counts["saved_lines"])
    assert v.MARK_REMAINDER in json.loads(raw)["unverified_remainder"] and not any(word in raw for word in PRIVATE)
    assert "1 carried line(s) hold a turn in part, 1 with a mark where the recording changes." in filing.text()
    code, rows = filing.proposed()
    assert code == 0 and rows == filing.rows
    # Other marks: a word with no letter or digit, a note in parentheses or in an HTML comment, in italics.
    for mark in ("→", "(recorder from here)", "<!-- Source 2 -->", "*[the recorder continues]*"):
        code, row, _ = switched(tmp_path / str(len(mark)), f"{mark} {TAIL}").check()
        assert code == 0 and row["accounting"]["switch_marks"] == 1, (mark, row)
    # Without a mark the line is the turn's end, as in 1.12.0.
    code, row, raw = switched(tmp_path / "plain", TAIL).check()
    assert code == 0 and row["accounting"]["switch_marks"] == 0 and v.MARK_REMAINDER not in json.loads(raw)["unverified_remainder"]
    # The mark sits at the start of a saved line that holds the end of a turn, or at the end of one that holds its
    # beginning: here the meeting transcript holds the whole turn and the file carries its head, then the mark.
    head = split(tmp_path / "head", head=f"{HEAD} {SWITCH}")
    code, row, _ = head.check()
    assert code == 0 and row["accounting"]["switch_marks"] == 1, row


def test_a_mark_hides_no_word_and_no_turn(tmp_path):
    line = at(switched(tmp_path / "count").body, TAIL)
    # A word left out beside the mark, or changed after it, fails as it does without a mark.
    code, row, _ = switched(tmp_path / "left", f"{SWITCH} {TAIL.replace('came ', '')}").check()
    assert code == 1 and row["reason"] == f"source 2: source line 1 holds 1 word(s) before saved line {line} that the file does not carry there"
    code, row, _ = switched(tmp_path / "again", f"{SWITCH} costume {TAIL}").check()
    assert code == 1 and row["reason"] == (f"source 2: the file holds 1 word(s) before saved line {line} that repeat the words across "
                                          "the cut, and source line 1 does not hold them there")
    refused = f"source 2: split_turns lists source line 1 and saved line {line}, which differ in the words"
    for words in (f"{SWITCH} {TAIL.replace('torn', 'ripped')}",
                  f"{TAIL} {SWITCH}",  # at the far end from the cut
                  f"{SWITCH} → {TAIL}", f"[recorder] {SWITCH} {TAIL}",  # two marks
                  f"[{BEN}: agreed] {TAIL}",  # a turn of a speaker
                  f"[recorder from 06:02] {TAIL}",  # a time
                  f"[{'a ' * 60}] {TAIL}"):  # a note longer than a mark
        code, row, _ = switched(tmp_path / str(abs(hash(words))), words).check()
        assert code == 1 and row["reason"] == refused, (words, row["reason"])
    # A mark on a line carried whole is part of the line: the line differs from its export.
    filing = switched(tmp_path / "whole")
    carried = filing.body[line]
    code, row, _ = filing.with_saved(tmp_path / "whole" / "marked", carried, carried.replace(":** ", f":** {SWITCH} ")).check()
    assert code == 1 and f"saved line {line + 1} differ in the words" in row["reason"]
    # A marked line is the one recording's: a third export that holds the line as written makes the mark its words.
    third = Filing(tmp_path / "third", TOP + filing.body, filing.exports + [[filing.body[line - 1]]],
                   filing.rows + [{"source_ranges": [[1, 1, line]]}])
    code, row, _ = third.check()
    assert code == 1 and row["reason"] == f"source 2: saved line {line} has a mark where the recording changes, and another export holds it", row
    # One export alone cannot place the words the mark stands after.
    code, result = alone(filing, 2)
    assert code == 1 and result["results"][0]["reason"] == (
        "split_turns lists source line 1, and 6 word(s) of it are on no saved line it lists: they need the joint check with --also-source")


def milli(turns, start):
    """A recorder that writes each turn's start and end, to the millisecond, on the line above it."""
    stamp = lambda ms: f"00:{ms // 60000:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"  # noqa: E731
    return [line for n, (who, words) in enumerate(turns) for line in (
        f"{stamp(start + 17250 * n)} - {stamp(start + 17250 * n + 15480)}", f"**Speaker {NUMBER[who]}:** {words}")]


def timed(folder, change=lambda lines: lines, cell=None):
    """The meeting transcript carries the opening, and a recorder with times to the millisecond the rest. The file
    writes each of the recorder's times on its turn and compares the two in a table."""
    transcript, second = meet(TURNS[:7]), milli(TURNS[7:] + AFTER, 300250)
    size, turns = len(transcript), [f"**[{time}] {turn[2:]}" for time, turn in zip(second[::2], second[1::2])]
    table = ["### Comparison", "| Recorder | Meeting transcript |", "|---|---|",
             cell or f"| [{second[0]}] Speaker 2: The tailor will mend it for free | not recorded |"]
    saved = TOP + filed(transcript[2:-2]) + change(turns) + table + END
    first = size - 4 + len(turns) + 1
    return Filing(folder, saved, [transcript, second], [
        {"source_ranges": [[3, size - 2, 1]], "source_context": [[1, 2], [size - 1, size]],
         "saved_context": [[first, first + 1], [first + 3, first + 3]]},
        {"source_ranges": [[1, len(second), size - 3]]}])


def test_times_to_the_millisecond_are_times(tmp_path):
    filing = timed(tmp_path / "ms")
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK", row
    counts = row["accounting"]
    assert (counts["joined_time_lines"], counts["comparison_rows"]) == (len(TURNS) - 7 + len(AFTER), 1)
    assert not any(word in raw for word in PRIVATE)
    assert v._turn(v._key("**[00:05:00,250 - 00:05:15,730] Speaker 2:** Hello."))[0] == ("00:05:00,250", "00:05:15,730")
    assert v.count_speaker_lines("**[00:05:00.250] Speaker 2:** Hello.\n[05:00.250 - 05:15.730] Ada Quill: Yes.\n") == 2
    code, rows = filing.proposed()
    assert code == 0 and rows == filing.rows
    # A recorder that writes the time on the turn's own line.
    second = [f"**[{time}] {turn[2:]}" for time, turn in zip(filing.exports[1][::2], filing.exports[1][1::2])]
    code, row, _ = Filing(tmp_path / "one", TOP + filing.body, [filing.exports[0], second], [
        filing.rows[0], dict(filing.rows[1], source_ranges=[[1, len(second), filing.rows[1]["source_ranges"][0][2]]])]).check()
    assert code == 0, row


def test_a_time_to_the_millisecond_keeps_every_digit_and_both_ends(tmp_path):
    first = at(timed(tmp_path / "count").body, "The tailor will mend")
    # The start alone loses the end of the recorder's time. The result says so.
    code, row, _ = timed(tmp_path / "start", lambda turns: [turns[0].replace(" - 00:05:15.730", "")] + turns[1:]).check()
    assert code == 1 and row["reason"] == f"source 2: source line 1 and saved line {first} differ in the time (the saved line gives the start alone)"
    # One millisecond, or a comma for the point, is another time.
    for old, new in (("00:05:00.250", "00:05:00.251"), ("00:05:00.250", "00:05:00,250"), ("00:05:15.730", "00:05:15")):
        code, row, _ = timed(tmp_path / new, lambda turns: [turns[0].replace(old, new)] + turns[1:]).check()
        assert code == 1 and row["reason"] == f"source 2: source line 1 and saved line {first} differ in the time", (new, row["reason"])
    # A comparison cell with such a time quotes an export, or the row is no context.
    for cell in ("| [00:05:00.250] Speaker 2: The tailor will mend it at once | not recorded |",
                 "| [00:05:00.250 - 00:05:15.730] the desk closes at noon | not recorded |"):
        code, row, _ = timed(tmp_path / str(len(cell)), cell=cell).check()
        assert code == 1 and "saved_context lists a time, or a turn of a speaker in this filing, from saved line" in row["reason"], row


def test_an_export_alone_checks_a_turn_it_holds_whole_on_a_shared_line(tmp_path):
    filing = shared(tmp_path / "shared")
    # The first recording, alone: its part of the shared question begins the saved line, word for word, with its time.
    code, result = alone(filing, 1)
    assert code == 0 and result["results"][0]["status"] == "OK" and result["results"][0]["split_turns"] == 1, result
    assert v.SPLIT_REMAINDER in result["unverified_remainder"] and result["coverage"] == "selected-source"
    # The second ends the line under the first one's time: its own time is in no line it lists, so it needs the joint check.
    code, result = alone(filing, 2)
    assert code == 1 and result["results"][0]["reason"] == (
        "split_turns lists source line 1, and no saved line it lists gives its time: that needs the joint check with --also-source")
    # A turn the file writes on two lines, read alone: the two lines hold it once.
    whole, cut = halves(tmp_path / "halves")
    code, out, _ = run(*whole.options()[:4], "--json")
    assert code == 0 and json.loads(out)["results"][0]["split_turns"] == 2
    for second in ("costume " + TAIL, TAIL.replace("came ", "")):
        code, out, _ = run(*halves(tmp_path / second[:5], second)[0].options()[:4], "--json")
        assert code == 1 and "split_turns lists source line" in json.loads(out)["results"][0]["reason"]
    # A changed word in the part fails alone as it does in the joint check.
    code, out, _ = run(*shared(tmp_path / "word", QUESTION.replace("the hooks", "the nails")).options()[:4], "--json")
    assert code == 1 and json.loads(out)["results"][0]["reason"] == "split_turns lists source line 5 and saved line 5, which differ in the words"


def test_a_turn_held_in_part_stands_in_its_export_s_order(tmp_path):
    filing = shared(tmp_path / "shared")
    # The shared question moved below the second recorder's lines: every word is there, out of order.
    body = filing.body
    q = at(body, "longer notice")
    moved = body[:q - 1] + body[q:-3] + [body[q - 1]] + body[-3:]
    to = at(moved, "longer notice")
    late = Filing(tmp_path / "moved", TOP + moved, filing.exports, [
        dict(filing.rows[0], split_turns=[[5, to]]), {"split_turns": [[1, to]], "source_ranges": [[2, len(filing.exports[1]), 5]]}])
    code, row, raw = late.check()
    assert code == 1 and row["reason"].startswith(
        f"source 2: source lines 1 and 2 stand at saved lines {to} and 5, out of the export's order. "), row
    assert not any(word in raw for word in PRIVATE)
    # Moved above the first recorder's opening, the question is out of that export's order, in either check.
    early = Filing(tmp_path / "early", TOP + body[:1] + [body[q - 1]] + body[1:q - 1] + body[q:], filing.exports, [
        dict(filing.rows[0], source_ranges=[[2, 4, 3]], split_turns=[[5, 2]]), dict(filing.rows[1], split_turns=[[1, 2]])])
    out_of_order = "source lines 4 and 5 stand at saved lines 5 and 2, out of the export's order"
    code, row, _ = early.check()
    assert code == 1 and row["reason"].startswith(f"source 1: {out_of_order}"), row
    code, result = alone(early, 1)
    assert code == 1 and result["results"][0]["reason"] == out_of_order
    # In order, the same lines pass.
    assert filing.check()[0] == 0 and alone(filing, 1)[0] == 0


# ---- The same shapes in the forms the filings' owner reported, and a table of paired times (1.13.0) ---------------

def cutoff(folder, mark="[…]", head=HEAD, first="has returned from the tailor with a torn sleeve."):
    """A recorder carries the opening and the beginning of a turn, then a mark. The meeting transcript starts on the
    next saved line, inside that turn, and hears the first two words after the cut differently."""
    rec, transcript = recorder(TURNS[:13], names=True), meet([(ADA, first)] + TURNS[7:])
    size = len(transcript)
    saved = (TOP + rec[:6] + [rec[6].replace(TURNS[6][1], f"{head} {mark}"), "### Meeting transcript"]
             + filed(transcript[2:-2]) + END)
    return Filing(folder, saved, [transcript, rec], [
        {"source_ranges": [[3, size - 2, 9]], "source_context": [[1, 2], [size - 1, size]], "saved_context": [[8, 8]]},
        {"source_ranges": [[1, 6, 1]], "split_turns": [[7, 7]], "second_account": [[8, 13]]}])


def test_a_mark_ends_the_beginning_of_a_turn_that_the_next_recording_hears_differently(tmp_path):
    filing = cutoff(tmp_path / "cut")
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK", row
    assert (row["accounting"]["split_turns"], row["accounting"]["switch_marks"]) == (1, 1)
    # The two words the recorder alone holds after the cut are listed as a place where the accounts differ.
    assert row["second_account_differences"] == {"places": 1, "listed": [
        {"source": 2, "source_lines": [7, 7], "source_words": 2, "saved_lines": [10, 10], "saved_words": 0}]}
    assert not any(word in raw for word in PRIVATE)
    code, rows = filing.proposed()
    assert code == 0 and rows == filing.rows
    assert cutoff(tmp_path / "bare", "…").check()[1]["accounting"]["switch_marks"] == 1  # an ellipsis with no brackets
    # A word left out before the mark is still missing: the recorder holds it and no saved line does.
    code, row, _ = cutoff(tmp_path / "short", head=HEAD.replace(" costume", "")).check()
    assert code == 1 and row["reason"] == "source 2: source line 7 holds 1 word(s) after saved line 7 that the file does not carry there"


def ranged(turns, start=250):
    """A recorder that writes each turn's start and end to the millisecond on the line above it, in brackets, with an
    en dash and no spaces."""
    stamp = lambda ms: f"00:{ms // 60000:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"  # noqa: E731
    return [line for n, (who, words) in enumerate(turns) for line in (
        f"[{stamp(start + 17250 * n)}–{stamp(start + 17250 * n + 15480)}]", f"**Speaker {NUMBER[who]}:** {words}")]


def paired(folder, ends=True, rows=None):
    """Such a recorder carries the opening, each time on its turn, and the last opening turn stops at a mark. The
    meeting transcript carries the rest. A table pairs the recorder's starts with the transcript's times."""
    first, transcript = ranged(TURNS[:12]), meet([(ADA, TAIL)] + TURNS[7:])
    times = [time if ends else time.split("–")[0] + "]" for time in first[0:14:2]]
    joined = [f"**{time} {turn[2:]}" for time, turn in zip(times, first[1:14:2])]
    joined[6] = joined[6].replace(TURNS[6][1], f"{HEAD} …")
    if rows is None:
        rows = [f"| {first[2 * n][1:13]} | 00:{5 * (n % 3):02d}:00 | the recorder runs a little ahead here |" for n in range(6)]
    table = ["### Comparison", "| Recorder | Meeting transcript | Note |", "|---|---|---|"] + list(rows)
    saved = (TOP + ["- Sources: a recorder for the opening, then the meeting transcript."] + joined + ["### Meeting transcript"]
             + filed(transcript[2:-2]) + table + END)
    size = len(transcript)
    return Filing(folder, saved, [transcript, first], [
        {"source_ranges": [[3, size - 2, 10]], "source_context": [[1, 2], [size - 1, size]],
         "saved_context": [[1, 1], [9, 9], [size + 6, size + 7], [size + 9, size + 8 + len(rows)]]},
        {"source_ranges": [[1, 12, 2]], "split_turns": [[14, 8]], "second_account": [[15, 24]]}])


def test_a_row_that_pairs_two_exports_times_compares_their_clocks(tmp_path):
    filing = paired(tmp_path / "paired")
    code, row, raw = filing.check()
    assert code == 0 and row["status"] == "OK", row
    counts = row["accounting"]
    assert (counts["joined_time_lines"], counts["split_turns"], counts["switch_marks"], counts["comparison_rows"]) == (7, 1, 1, 6)
    assert not any(word in raw for word in PRIVATE) and "6 context line(s) compare the exports" in filing.text()
    code, rows = filing.proposed()
    assert code == 0 and rows == filing.rows
    # The start alone, in this recorder's form, drops the end of its time.
    code, row, _ = paired(tmp_path / "starts", ends=False).check()
    assert code == 1 and row["reason"] == "source 2: source line 1 and saved line 2 differ in the time (the saved line gives the start alone)"
    start, later = filing.exports[1][0][1:13], filing.exports[1][2][1:13]
    refused = "source 1: saved_context lists a time, or a turn of a speaker in this filing, from saved line"
    for n, cells in enumerate((
            f"| {start[:-1]}1 | 00:05:00 | a note |",  # a time the recorder does not give
            f"| {start} | 00:05:01 | a note |",  # a time the meeting transcript does not give
            f"| {start} | {later} | a note |",  # two times of one export
            f"| {start} | a note |",  # one time and a note
            f"| {start} | 00:05:00 | {BEN}: I never agreed to that. |",  # a turn of a speaker in the filing
            f"| {start} | 00:05:00 the desk closes at noon | a note |")):  # words after a time that no export holds
        code, row, _ = paired(tmp_path / str(n), rows=[cells]).check()
        assert code == 1 and row["reason"].startswith(refused), (cells, row)
    assert v._compared("| 00:07 | 07:02 | a note |", set(), [], [{"00:07"}, {"07:02"}])
    assert not v._compared("| 00:07 | 07:02 | a note |", set(), [], [{"00:07", "07:02"}, set()])  # both are one export's
    assert not v._compared("| 00:07 | 07:02 | a note |", set(), [], [{"00:07"}, {"07:03"}])  # one is no export's
    assert v._given(["00:05:00", "[00:05:00.250–00:05:15.730]", "[05:23] Speaker 2: At 10:30 we stop.", "Ada: Yes."]) == {
        "00:05:00", "00:05:00.250", "00:05:15.730", "05:23"}  # a time someone says is no time the export gives


def stopped(folder, said=None):
    """A meeting transcript with a time above every fifth turn ends on a turn of thirteen words. A recorder starts five
    words before the end of it and adds one word. The saved line holds the fourteen, with no time of its own."""
    words = "Can we order the hooks this week, or does that supplier need longer notice?".split()
    transcript = meet(TURNS[:3] + [(ADA, " ".join(words[:-1]))])
    second = recorder([(ADA, " ".join(words[-6:]))] + TURNS[4:], 80, names=True)
    size = len(transcript)
    saved = TOP + filed(transcript[2:-3]) + [f"**{ADA}:** {said or ' '.join(words)}"] + second[1:] + END
    return Filing(folder, saved, [transcript, second], [
        {"source_ranges": [[3, size - 3, 1]], "split_turns": [[size - 2, size - 4]], "source_context": [[1, 2], [size - 1, size]]},
        {"split_turns": [[1, size - 4]], "source_ranges": [[2, len(second), size - 3]]}])


def test_a_document_alone_checks_its_last_turn_where_a_recorder_adds_one_word(tmp_path):
    filing = stopped(tmp_path / "stopped")
    code, row, _ = filing.check()
    assert code == 0 and row["accounting"]["split_turns"] == 1, row
    # Neither the document's turn nor the saved line has a time of its own: the time above the block is carried as a line.
    code, result = alone(filing, 1)
    assert code == 0 and result["results"][0]["status"] == "OK" and result["results"][0]["split_turns"] == 1, result
    # One of the document's thirteen words changed in the saved line, or left out of it, fails alone.
    for n, said in enumerate(("Can we order the nails this week, or does that supplier need longer notice?",
                              "Can we order the hooks this week, or does supplier need longer notice?")):
        code, result = alone(stopped(tmp_path / str(n), said), 1)
        assert code == 1 and result["results"][0]["reason"] == "split_turns lists source line 7 and saved line 5, which differ in the words"
