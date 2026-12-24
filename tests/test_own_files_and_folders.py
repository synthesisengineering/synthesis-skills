"""What an agent does with files and folders of its own waits for no code, and what may reach another place still does.

Four causes of holds nobody needed, from two weeks of real command lines (December 2026): a script the line writes was read
as every text on the line; a folder with many names in it could be neither moved, removed nor copied onto; plutil on a path a
variable starts was taken for a change of folder; and zsh's `${(f)x}`, a value's lines, for a pattern of file names.
"""

import os
import re

import pytest

from synthesis import guards, paths

KEYS = "osascript -e 'tell application \"System Events\" to keystroke \"x\"'"
PYTHON = "cat > e.py <<'EOF'\n'\n'\ne(e)\nEOF\n"  # a Python file's text: read as a shell's, `e(e)` is a pattern of file names


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")
    paths.state().mkdir(parents=True, exist_ok=True)
    return tmp_path


def _said(line: str, here) -> str:
    return guards.check("Bash", {"command": line.replace("{state}", str(paths.state()))}, {}, cwd=str(here)) or ""


def _script(name: str, body: str, how: str = ">") -> str:
    return f"cat {how} {name} <<'EOF'\n{body}\nEOF\n"


# --- a script the line writes, and runs -----------------------------------------------------------------------------------
@pytest.mark.parametrize("run", ["zsh one.sh", "sh ./one.sh", "chmod +x one.sh; ./one.sh"])
def test_a_script_a_line_writes_is_read_as_that_files_text_alone(here, run):
    assert _said(PYTHON + _script("one.sh", "echo hi") + run, here) == ""
    assert _said(PYTHON + _script("one.sh", "echo hi > {state}/config.json") + run, here).startswith("Refused")
    assert _said(PYTHON + _script("one.sh", KEYS) + run, here)


def test_a_file_the_line_writes_and_does_not_run_is_no_part_of_the_script(here):
    presses = _script("later.py", "import subprocess\nsubprocess.run(['osascript', '-e', 'tell application \"System Events\" to keystroke \"x\"'])")
    assert _said(presses + _script("one.sh", "echo hi") + "sh one.sh", here) == ""
    assert _said(presses + _script("one.sh", "echo hi") + "sh one.sh; python3 later.py", here)


@pytest.mark.parametrize("line", [
    _script("one.sh", "echo hi", ">>") + "sh one.sh",  # added to
    PYTHON + _script("one.sh", "echo hi", ">>") + "sh one.sh",
    PYTHON + "sed -i '' s/hi/ho/ one.sh; sh one.sh",  # edited where it stands
    PYTHON + "cp one.sh two.sh; sh two.sh",  # copied
    PYTHON + "mv one.sh two.sh && sed -i '' s/hi/ho/ two.sh && sh two.sh",
    _script("Makefile", "\t@echo hi", ">>") + "make",
])
def test_what_a_file_held_counts_where_the_line_adds_to_it_edits_it_or_copies_it(here, line):
    (here / "one.sh").write_text("echo a\n", encoding="utf-8")
    (here / "Makefile").write_text("all:\n\t@echo a\n", encoding="utf-8")
    assert _said(line, here) == ""
    (here / "one.sh").write_text(f"echo a > {paths.state()}/config.json\n", encoding="utf-8")
    (here / "Makefile").write_text(f"all:\n\t@echo a > {paths.state()}/config.json\n", encoding="utf-8")
    assert _said(line, here).startswith("Refused")


def test_a_file_the_line_writes_anew_holds_nothing_of_what_it_held(here):
    (here / "one.sh").write_text(f"echo a > {paths.state()}/config.json\n", encoding="utf-8")
    assert _said(PYTHON + _script("one.sh", "echo hi") + "sh one.sh", here) == ""


@pytest.mark.parametrize("line", [
    "tee one.sh <<'EOF'\n{bad}\nEOF\nsh one.sh",  # written by a program other than cat: any text on the line may be what it holds
    "python3 - > one.sh <<'EOF'\n{bad}\nEOF\nsed -i '' s/hi/ho/ one.sh; sh one.sh",
    "if test -e a; then\ncat > one.sh <<'A'\n{bad}\nA\nelse\ncat > one.sh <<'B'\necho hi\nB\nfi\nsh one.sh",  # by either branch
    "cat > one.sh <<'A'\n{bad}\nA\ncat >> one.sh <<'B'\necho hi\nB\nsh one.sh",
    "cat > one.sh <<'A'\n{bad}\nA\ncp one.sh two.sh; sh two.sh",
])
def test_a_text_the_script_may_hold_is_judged_as_the_scripts(here, line):
    assert _said(line.replace("{bad}", "echo a > {state}/config.json"), here).startswith("Refused")


@pytest.mark.parametrize("line", [
    "sh one.sh; " + _script("one.sh", "echo hi"),  # ran before the line writes it anew
    "cp -n two.sh one.sh; sh one.sh",  # keeps the file that is there
    "ln two.sh one.sh; sh one.sh",  # fails where the name is taken
    "cp one.sh a.sh; mv a.sh b.sh; ln -s b.sh c.sh; sh c.sh",
    "mkdir d; cp two.sh one.sh d/; sh d/one.sh",
    "S=one.sh; " + _script('"$S"', "echo hi", ">>") + 'sh "$S"',
])
def test_a_script_is_judged_by_all_it_may_hold_when_it_runs(here, line):
    (here / "one.sh").write_text(f"echo a > {paths.state()}/config.json\n", encoding="utf-8")
    (here / "two.sh").write_text("echo hi\n", encoding="utf-8")
    assert _said(line, here).startswith("Refused")


def test_a_copy_of_a_script_too_large_to_read_waits(here):
    (here / "one.sh").write_text("echo hi\n" * (guards.SCRIPT_LIMIT // 8 + 1), encoding="utf-8")
    assert "a script the guard cannot read" in _said("cp one.sh two.sh; sh two.sh", here)


@pytest.mark.parametrize("line", [
    "cp tool.sh copy.sh && sh copy.sh {state}/config.json",
    "mv tool.sh copy.sh && sed -i '' s/hi/ho/ copy.sh && sh copy.sh {state}/config.json",
    _script("tool.sh", "echo hi", ">>") + "sh tool.sh {state}/config.json",
])
def test_a_code_binds_the_text_the_script_took_from_a_file(here, line):
    codes = []
    for text in ("one-program", "another-program"):
        (here / "tool.sh").write_text(f'{text} "$1"\n', encoding="utf-8")
        codes.append(re.search(r"\bcode ([a-z0-9]{6})\b", _said(line, here))[1])
    assert codes[0] != codes[1]  # typed for one text, it runs no other


# --- a large folder of the agent's own ------------------------------------------------------------------------------------
@pytest.fixture
def large(here):
    """A folder with more folders in it than a pattern of file names may walk."""
    assert guards.GLOB_FOLDERS < 300
    for n in range(300):
        (here / "large" / f"d{n}").mkdir(parents=True)
        (here / "large" / f"d{n}" / "f.txt").write_text("x", encoding="utf-8")
    (here / "small").mkdir()
    (here / "small" / "f.txt").write_text("x", encoding="utf-8")
    return here


OVER_IT = ["cp -R small/. large/", "rsync -a small/ large/", "chmod -R u+w large", "find large -name '*.txt' -delete"]
AWAY = ["rm -r large", "rm -rf large", "rm -rf larg*", "mv large elsewhere"]


@pytest.mark.parametrize("line", AWAY + OVER_IT)
def test_a_large_folder_moves_and_goes_with_no_code(large, line):
    assert _said(line, large) == ""


@pytest.mark.parametrize("line", OVER_IT)
def test_a_link_in_a_large_folder_leads_where_it_leads(large, line):
    (large / "large" / "d7" / "state").symlink_to(paths.state())
    assert _said(line, large).startswith("Refused")


@pytest.mark.parametrize("line", AWAY)
def test_a_link_in_a_large_folder_goes_with_it_and_nothing_it_leads_to(large, line):
    (large / "large" / "d7" / "state").symlink_to(paths.state())
    assert _said(line, large) == ""


def test_a_file_with_a_second_name_in_a_protected_folder_is_that_file(large):
    (paths.state() / "config.json").write_text("{}", encoding="utf-8")
    os.link(paths.state() / "config.json", large / "large" / "d7" / "same.json")
    assert "hard link" in _said("cp -R small/. large/", large)
    assert _said("rm -rf large", large) == ""


@pytest.mark.parametrize("line", AWAY + OVER_IT)
@pytest.mark.parametrize("what", ["a repository", "a bare one", "the hooks folder of the one it lies in"])
def test_a_large_folder_with_hooks_git_runs_waits(large, line, what):
    if what == "a repository":
        (large / "large" / "d7" / ".git" / "hooks").mkdir(parents=True)
    elif what == "a bare one":
        for name in ("hooks", "objects"):
            (large / "large" / "d7" / name).mkdir()
        (large / "large" / "d7" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    else:
        (large / ".git").mkdir()
        (large / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (large / ".git" / "config").write_text("[core]\n\thooksPath = large/d7\n", encoding="utf-8")
    assert _said(line, large)


def test_a_large_folder_that_holds_a_protected_one_is_refused(large):
    top = paths.state().parent
    for n in range(300):
        (top / "more" / f"d{n}").mkdir(parents=True)
    assert _said(f"mv {top} elsewhere", large).startswith("Refused")


def test_a_folder_with_more_names_than_it_looks_at_waits(large, monkeypatch):
    monkeypatch.setattr(guards, "TREE_ENTRIES", 500)
    assert "names a file pattern this guard cannot match" in _said("rm -rf large", large)


# --- plutil on a path a variable starts -----------------------------------------------------------------------------------
@pytest.mark.parametrize("words", ['-p "$x/Info.plist"', "-p $x/Info.plist", '-p "$x"', '-lint "$x"', '-lint "$(ls | head -1)/a.plist"',
                                   '-extract CFBundleVersion raw "$x/Info.plist"', '-convert xml1 "$x/Info.plist"'])
def test_plutil_on_a_path_a_variable_starts_names_a_file(here, words):
    assert _said(f"x=$(ls | head -1); plutil {words}", here) == ""


def test_plutil_changes_the_file_a_variable_names(here):
    from synthesis import plist_options
    assert plist_options.outputs(["plutil", "-convert", "xml1", "$x/Info.plist"]) == ["$x/Info.plist"]
    assert plist_options.outputs(["plutil", "-p", "$x/Info.plist"]) == []
    assert _said('x={state}; plutil -convert xml1 "$x/config.json"', here).startswith("Refused")


@pytest.mark.parametrize("words", ['"$x"', '-p "$x" a.plist', '-convert "$x" a.plist', '-convert xml1 -o "$x" a.plist', '-convert xml1 "${x:-/}" a.plist'])
def test_a_word_that_may_be_an_option_of_plutil_is_not_known(here, words):
    assert _said(f"x=$(ls | head -1); plutil {words}", here)


# --- zsh's list of a value's lines ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("line", ['for f in ${(f)x}; do echo "$f"; done', "echo ${(@f)x}", "ls ${(u)x}"])
def test_a_values_lines_are_no_pattern_of_file_names(here, line):
    assert _said(f"x=$(ls); {line}", here) == ""


@pytest.mark.parametrize("line", ["x=$(ls); echo ${(e)x}", "x=$(ls); echo ${(P)x}", "x={state}/config.json; rm ${(f)x}", "rm ${(f)x}/{state}"])
def test_a_value_the_shell_runs_or_a_protected_place_it_names_still_waits(here, line):
    assert _said(line, here)
