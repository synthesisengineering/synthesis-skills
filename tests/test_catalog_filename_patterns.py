"""Plain project filenames selected by shell syntax, as read without running the command."""

from pathlib import Path
import time

import pytest

from synthesis import guards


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


def test_directory_limit_reports_an_unfinished_selection(reading_room, monkeypatch):
    monkeypatch.setattr(guards, "GLOB_ENTRIES", 1, raising=False)
    selected_files(reading_room, "cat journal-(apr|may).txt")
    assert guards._CALL["unmatched"]
