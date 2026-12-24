"""Plain project filenames selected by shell syntax, as read without running the command."""

from pathlib import Path
import time

import pytest

from synthesis import guards, shell_patterns


@pytest.fixture
def reading_room(tmp_path, monkeypatch):
    files = (
        "journal-apr.txt", "journal-may.txt", "journal-jun.txt", "stock-2.csv", "stock-04.csv",
        "stock-8.csv", "stock-11.csv", "image-1.png", "image-a.png", "image-b.png", "image-_.png",
        "chapter[3].md", "chapter3.md", "book(blue).md", "bookblue.md", "spring notes.md",
        "travel/fall/cards.tsv", "travel/spring/cards.tsv", "shelf[1]/card-01.md", "shelf1/card-02.md",
    )
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Catalog entry\n", encoding="utf-8")
    monkeypatch.setitem(guards._CALL, "until", time.monotonic() + 4)
    monkeypatch.setitem(guards._CALL, "unmatched", "")
    return tmp_path


def selected_files(root, command):
    selected = set()
    for reading in guards._resolved(command):
        commands = guards._parse(reading, str(root))[0]
        for words, folder in commands:
            if words and words[0] == "cat":
                for spelling in words[1:]:
                    path = Path(folder) / spelling
                    if path.is_file():
                        selected.add(path.relative_to(root).as_posix())
    return selected


@pytest.mark.parametrize(("pattern", "expected"), [
    ("journal-(apr|may).txt", {"journal-apr.txt", "journal-may.txt"}),
    ("journal-((apr|may)|jun).txt", {"journal-apr.txt", "journal-may.txt", "journal-jun.txt"}),
    ("stock-<2-8>.csv", {"stock-2.csv", "stock-04.csv", "stock-8.csv"}),
    ("image-[[:digit:]].png", {"image-1.png"}),
    ("image-[[:alpha:]].png", {"image-a.png", "image-b.png"}),
    ("image-[!ab].png", {"image-1.png", "image-_.png"}),
    ("image-@(a|b).png", {"image-a.png", "image-b.png"}),
    ("travel/(fall|spring)/cards.tsv", {"travel/fall/cards.tsv", "travel/spring/cards.tsv"}),
    ("'chapter[3].md'", {"chapter[3].md"}),
    (r"book\(blue\).md", {"book(blue).md"}),
    ('"spring notes.md"', {"spring notes.md"}),
    ("'shelf[1]'/card-*.md", {"shelf[1]/card-01.md"}),
    ("{journal,stock}-[8a]*", {"journal-apr.txt", "stock-8.csv"}),
    ("stock-{[28],1[01]}.csv", {"stock-2.csv", "stock-8.csv", "stock-11.csv"}),
    ("{travel/{fall,spring},shelf1}/ca@(rd|rds)*", {"travel/fall/cards.tsv", "travel/spring/cards.tsv", "shelf1/card-02.md"}),
    ("image-[!{1,_}].png", {"image-1.png", "image-a.png", "image-b.png", "image-_.png"}),
    ("'{journal,stock}'-[8a]*", set()),
    ("stock-1^2^csv", {"stock-11.csv"}),
])
def test_reads_catalog_names_in_the_working_directory(reading_room, pattern, expected):
    assert selected_files(reading_room, "cat " + pattern) == expected
    assert not guards._CALL["unmatched"]


def test_an_inner_shell_reads_its_own_project_folder(reading_room):
    command = """cd travel && zsh -c 'cat (fall|spring)/cards.tsv'"""
    assert selected_files(reading_room, command) == {"travel/fall/cards.tsv", "travel/spring/cards.tsv"}


def test_a_quoted_new_output_name_keeps_its_brackets(reading_room):
    (reading_room / "invoice4.tsv").write_text("Four\n", encoding="utf-8")
    expected = reading_room / "invoice[4].tsv"
    names = guards._shell_writes("printf page > 'invoice[4].tsv'", str(reading_room))
    assert set(map(str, names)) == {str(expected)}
    assert not expected.exists()


@pytest.mark.parametrize("line", (
    "git rev-parse HEAD^{commit}", "git cat-file -p v1.0~2^{tree}", "git log --oneline v1.0^{commit}..stash@{0}^{}", "git diff HEAD^^ HEAD",
    "ls travel/{fall,2026-12-1[5-9]}*", "wc -l {journal,stock}-*(N)",
))
def test_a_line_that_only_reads_passes_with_braces_beside_a_pattern_character(reading_room, line):
    assert guards.check("Bash", {"command": line}, {}, str(reading_room)) is None


@pytest.mark.parametrize("word", ("{1..3}/card[s]*", "stock-{2,8[.]csv", "stock-}[2]", "{" * 30 + "}" * 30 + "[a]", ",".join("{a,b}" * 7) + "[a]"))
def test_braces_no_reading_can_tell_are_reported(reading_room, word):
    selected_files(reading_room, "cat " + word)
    assert guards._CALL["unmatched"]


def test_one_output_to_a_list_of_names_is_reported(reading_room):
    guards._shell_writes("printf page > {journal,stock}-[8a].txt", str(reading_room))
    assert guards._CALL["unmatched"] == "{journal,stock}-[8a].txt"


def test_a_long_word_of_braces_is_read_in_a_bounded_time():
    began = time.process_time()
    for word in ("{}" * 2000 + "[a]", "{" * 2000 + "}" * 2000 + "[a]", ("{" * 20 + "}" * 20) * 100 + "[a]", "{a,b}" * 6 + "x" * 3900 + "[a]"):
        assert shell_patterns.scan(word, 0, True, guards._close)
    assert time.process_time() - began < 1


def test_directory_limit_reports_an_unfinished_selection(reading_room, monkeypatch):
    monkeypatch.setattr(guards, "GLOB_ENTRIES", 1, raising=False)
    selected_files(reading_room, "cat journal-(apr|may).txt")
    assert guards._CALL["unmatched"]
