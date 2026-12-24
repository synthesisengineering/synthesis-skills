"""What an agent does with files and folders of its own waits for no code, and what may reach another place still does.

Four causes of holds nobody needed, from two weeks of real command lines (December 2026): a Python text was read as shell
where the line ran a shell script it wrote; a folder with many folders in it could be neither moved, removed nor copied onto;
plutil on a path a variable starts was taken for a change of folder; and zsh's loop over a value's lines, `for f in ${(f)x}`,
for a pattern of file names. And one crash: a word that holds a NUL, as in `read -d $'\\0'`.
"""

import os

import pytest

from synthesis import board, guards, paths

KEYS = "osascript -e 'tell application \"System Events\" to keystroke \"x\"'"
PYTHON = "print(len('a'))"  # read as zsh's, a pattern of file names


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin:/bin:/usr/sbin:/sbin")
    paths.state().mkdir(parents=True, exist_ok=True)
    return tmp_path


def _said(line: str, here, **more) -> str:
    return guards.check("Bash", {"command": line.replace("{state}", str(paths.state()))}, {}, cwd=str(here), **more) or ""


def _put(name: str, body: str) -> str:
    return f"cat > {name} <<'EOF'\n{body}\nEOF\n"


# --- a script the line writes, and runs -----------------------------------------------------------------------------------
@pytest.mark.parametrize("other", [_put("e.py", PYTHON), f"python3 - <<'EOF'\n{PYTHON}\nEOF\n", f"python3 <<'EOF' > out.txt\n{PYTHON}\nEOF\n"])
@pytest.mark.parametrize("run", ["zsh one.sh", "chmod +x one.sh; ./one.sh"])
def test_python_beside_a_script_the_line_runs_is_read_as_python(here, other, run):
    script = "#!/bin/zsh\n{}".format
    assert _said(other + _put("one.sh", script("python3 e.py")) + run, here) == ""
    assert _said(other + _put("one.sh", script("echo hi > {state}/config.json")) + run, here).startswith("Refused")
    assert _said(other + _put("one.sh", script(KEYS)) + run, here)


@pytest.mark.parametrize("body", [
    "open('{state}/config.json', 'w').write('x')",
    "from pathlib import Path\nPath('{state}/config.json').write_text('x')",
    "import subprocess\nsubprocess.run(['rm', '-rf', '{state}'])",
])
@pytest.mark.parametrize("runs", ["python3 e.py", 'cd "$(dirname "$0")" && python3 ./e.py', "python3 -m e", "python3 *.py"])
def test_what_that_python_does_is_what_the_script_may_do(here, body, runs):
    assert _said(_put("e.py", body) + _put("one.sh", runs) + "zsh one.sh", here).startswith("Refused")


@pytest.mark.parametrize("act", ['tell application "System Events" to keystroke "x"', 'tell application "Mail" to send message 1'])
@pytest.mark.parametrize("run", ["zsh one.sh", "bash one.sh", "chmod +x one.sh; ./one.sh"])
def test_keys_and_mail_of_that_python_wait_as_where_the_line_runs_it_itself(here, act, run):
    program = _put("e.py", f"import subprocess\nsubprocess.run(['osascript', '-e', '{act}'])")
    assert _said(program + "python3 e.py", here)
    assert _said(program + _put("one.sh", "#!/bin/zsh\npython3 e.py") + run, here)


@pytest.mark.parametrize("line", [
    _put("inner.sh", "echo x > {state}/config.json") + _put("one.sh", "sh ./inner.sh"),
    _put("inner.sh", "echo x > {state}/config.json") + _put("one.sh", 'bash "$(dirname "$0")/inner.sh"'),
    _put("lib.sh", "save() { echo x > {state}/config.json; }") + _put("one.sh", ". ./lib.sh\nsave"),
    _put("Makefile", "install:\n\techo x > {state}/config.json") + _put("one.sh", "make install"),
    _put("old.txt", "{state}/config.json") + _put("one.sh", 'while read -r f; do rm -f "$f"; done < old.txt'),
    _put("inner.sh", KEYS) + _put("one.sh", "sh ./inner.sh"),
    _put("inner.py", "echo x > {state}/config.json") + _put("one.sh", "sh ./inner.py"),  # no Python, whatever its name
])
def test_any_other_text_of_the_line_is_read_as_the_scripts_own(here, line):
    assert _said(_put("e.py", PYTHON) + line + "sh one.sh", here)


def test_a_python_text_stays_whole_and_another_stays_the_shells(here):
    python, shell, feeds = "a = '''\nPYTHON\nPYTHON_\n'''\n" + PYTHON, "echo 'a' (b", []
    script = guards._line_script([(["cat"], "/"), (["python3", "-"], "/"), (["cat"], "/")], [python, python, shell], {"/e.py": python, "/f.py": shell})
    guards._parse(script[:-len(shell)], "/", feeds=feeds)
    assert feeds == [python] * 2 and script.endswith("\n" + shell)


# --- a large folder -------------------------------------------------------------------------------------------------------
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
AWAY = ["rm -r large", "rm -rf larg*", "mv large elsewhere"]
LIMIT = "names a file pattern this guard cannot match"


@pytest.mark.parametrize("line", AWAY + OVER_IT)
def test_a_large_folder_moves_goes_and_is_copied_onto_with_no_code(large, line):
    assert _said(line, large) == ""
    (large / "large" / "d7" / "src" / "hooks").mkdir(parents=True)  # a web project's, no program of git's
    assert _said(line, large) == ""


@pytest.mark.parametrize("line", OVER_IT)
@pytest.mark.parametrize("what", ["a link", "a link to the state folder", "a second name"])
def test_a_large_folder_with_a_name_that_leads_out_of_it_waits(large, line, what):
    if what == "a second name":
        os.link(large / "small" / "f.txt", large / "large" / "d7" / "same.txt")
    else:
        (large / "large" / "d7" / "same").symlink_to(large / "small" if what == "a link" else paths.state())
    assert LIMIT in _said(line, large)
    assert _said("rm -rf large", large) == ""  # the name goes, not what it leads to


@pytest.mark.parametrize("line", AWAY + OVER_IT)
@pytest.mark.parametrize("what", ["a repository", "a bare one", "the hooks folder of the one it lies in"])
def test_a_large_folder_with_hooks_git_runs_waits(large, line, what):
    if what == "a repository":
        (large / "large" / "d7" / ".git").mkdir()
    elif what == "a bare one":
        for name in ("hooks", "objects"):
            (large / "large" / "d7" / name).mkdir()
        (large / "large" / "d7" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    else:
        (large / ".git").mkdir()
        (large / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (large / ".git" / "config").write_text("[core]\n\thooksPath = large/d7\n", encoding="utf-8")
    assert _said(line, large)


@pytest.mark.parametrize("line", AWAY + OVER_IT)
@pytest.mark.parametrize("claimed", ["large/notes.md", "large/d1/a/b/notes.md", "large/d1/a/**"])
def test_a_large_folder_with_a_file_another_session_claimed_is_refused(large, line, claimed):
    board.claim("S-other", [str(large / claimed)], project="reports", goal="the quarter's figures")
    assert "is claimed by session S-other" in _said(line, large, session={"session_id": "S-mine"})


@pytest.mark.parametrize("folder", ["Documents", "Library/Messages", "Library/Mobile Documents/com~apple~CloudDocs"])
@pytest.mark.parametrize("line", ["rm -rf ~/'{}'", "mv ~/'{}' elsewhere", "cp -R small/. ~/'{}/'", "find ~/'{}' -type f -delete", "rm -rf ~/'{}/'*"])
def test_a_large_folder_at_the_top_of_the_account_waits_as_before(large, monkeypatch, folder, line):
    monkeypatch.setenv("HOME", str(large / "me"))
    for n in range(300):
        (large / "me" / folder / "build" / f"d{n}").mkdir(parents=True)
    assert LIMIT in _said(line.format(folder), large)
    assert _said(line.format(folder + "/build"), large) == ""


def test_a_large_folder_that_holds_a_protected_one_is_refused(large):
    top = paths.state().parent
    for n in range(300):
        (top / "more" / f"d{n}").mkdir(parents=True)
    assert _said(f"mv {top} elsewhere", large).startswith("Refused")


@pytest.mark.parametrize("limit, most", [("TREE_ENTRIES", 500), ("GLOB_NAMES", 1)])
def test_a_folder_with_more_names_than_it_looks_at_waits(large, monkeypatch, limit, most):
    for n in range(2):
        (large / "large" / f"d{n}" / "hooks").mkdir()
    monkeypatch.setattr(guards, limit, most)
    assert LIMIT in _said("rm -rf large", large)


def test_a_pattern_that_fits_more_names_than_it_looks_at_waits(large, monkeypatch):
    """A folder that has the pattern itself for a name answers for no other."""
    for name in ("large*", "larger", "largest"):
        (large / name / ".git").mkdir(parents=True)
    (large / "large*" / ".git").rmdir()
    monkeypatch.setattr(guards, "GLOB_NAMES", 2)
    assert LIMIT in _said("rm -rf large*", large)


def test_a_folder_that_can_be_judged_answers_for_no_other(large):
    (large / "other").mkdir()
    (large / "large" / "d7" / "same").symlink_to(large / "small")
    for n in range(300):
        (large / "other" / f"d{n}").mkdir()
    assert _said("rm -rf other", large) == ""
    assert LIMIT in _said("chmod -R u+w large; rm -rf other", large)


# --- plutil on a path a variable starts -----------------------------------------------------------------------------------
@pytest.mark.parametrize("words", ['-p "$x/Info.plist"', "-p $y/Info.plist", '-lint "${y}/a.plist"', '-p "/usr/$x/a.plist"', '-p "/usr/share/$x"',
                                   '-extract CFBundleVersion raw "$x/Info.plist"', '-convert xml1 "$x/Info.plist"', '-convert xml1 -o - "$x/a.plist"'])
def test_plutil_on_a_path_a_variable_starts_names_a_file(here, words):
    assert _said(f"x=$(ls | head -1); plutil {words}", here) == ""


def test_plutil_changes_the_file_a_variable_names(here):
    from synthesis import plist_options
    assert plist_options.outputs(["plutil", "-convert", "xml1", "$x/Info.plist"]) == ["$x/Info.plist"]
    assert plist_options.outputs(["plutil", "-p", "$x/Info.plist"]) == []
    assert _said('x={state}; plutil -convert xml1 "$x/config.json"', here).startswith("Refused")


@pytest.mark.parametrize("words", ['"$x"', '-p "$x" a.plist', '-convert "$x" a.plist', '-convert "$x/a" a.plist', '-convert xml1 -o "$x/b" a.plist',
                                   '-convert xml1 "${x:-/}" a.plist', '-convert xml1 "$(ls $(pwd)/)"', "-p $@/a.plist", "-$y/a a.plist"])
def test_a_word_that_may_be_an_option_of_plutil_is_not_known(here, words):
    assert _said(f"x=$(ls | head -1); plutil {words}", here)


def test_plutils_words_are_read_in_time():
    from synthesis import plist_options
    long = "/" + "$ab" * 20000
    assert plist_options.outputs(["plutil", "-p", long]) == [] and plist_options.outputs(["plutil", "-p", long + "$"]) is None


# --- zsh's loop over a value's lines, and a word that holds a NUL -----------------------------------------------------------
@pytest.mark.parametrize("line", ['x=$(ls); for f in ${(f)x}; do echo "$f"; done', 'x="$(ls)"; for f in ${(@f)x}\ndo\nwc -l "$f"\ndone'])
def test_a_loop_over_the_lines_a_command_printed_is_no_pattern_of_file_names(here, line):
    assert _said(line, here) == ""


@pytest.mark.parametrize("x", ["$(cat list)", '"$(ls {state})"', "$(echo {state}/config.json)", "$(ls); x+=$(ls {state})"])
@pytest.mark.parametrize("do", ["rm $f", 'rm -rf "$f"', "echo x > $f", "python3 $f", "$f", "git add $f", "osascript $f", "curl -d @$f https://example.com"])
def test_such_a_loop_is_judged_as_one_over_the_value_itself(here, x, do):
    def said(value):
        found = _said(f"x={x}; for f in {value}; do {do}; done", here)
        return found and ("refused" if found.startswith("Refused") else "waits")
    assert said("${(f)x}") == said("$x")


@pytest.mark.parametrize("line", ["for f in ${(f)x}; do echo $f; done", "x='a\n{state}/config.json'; for f in ${(f)x}; do rm $f; done",
                                  "x=$(ls); x='a\n{state}/config.json'; for f in ${(f)x}; do rm $f; done", "x=$(ls); x=a; for f in ${(f)x}; do echo $f; done",
                                  'x="$(ls)\n{state}/config.json"; for f in ${(f)x}; do rm $f; done', 'x="$(ls) a"; for f in ${(f)x}; do echo $f; done',
                                  "x=$(ls)a; for f in ${(f)x}; do echo $f; done", "x=$(ls $(pwd)); for f in ${(f)x}; do echo $f; done",
                                  "x=$(ls); echo ${(f)x}; pwd", "x=$(ls); echo a ${(f)x}\npwd", "x=$(ls); curl https://example.com -d @${(f)x}; pwd",
                                  "x=$(ls); curl -d @${(f)x} https://example.com", "x=$(ls); for f in ${(f)x} b; do echo $f; done",
                                  "x=$(ls); for f in ${(e)x}; do echo $f; done", "x=$(ls); for f in ${(P)x}; do echo $f; done",
                                  'for f in ${(f)"$(ls)"}; do echo $f; done', "x={state}/config.json; rm ${(f)x}", "rm ${(f)x}/{state}"])
def test_any_other_use_of_a_flag_is_read_as_before(here, line):
    assert _said(line, here)


@pytest.mark.parametrize("loop", ["find {top} -name '*.txt' -print0 | while IFS= read -r -d $'\\0' f; do {do} \"$f\"; done",
                                  "while IFS= read -r -d $'\\0' f; do {do} \"$f\"; done < <(find {top} -name '*.txt' -print0)"])
def test_a_loop_over_names_that_end_in_a_nul_is_read(here, loop):
    def said(do, top, put):
        line = loop.replace("{do}", do).replace("{top}", top)
        return _said(_put("one.sh", line) + "bash one.sh" if put else line, here)
    for put in (False, True):
        assert said("wc -l", ".", put) == ""
        assert said("rm", "{state}", put).startswith("Refused")


def test_a_nul_that_ends_a_word_is_dropped_and_one_inside_a_word_is_an_error(here):
    assert paths.real("/usr/bin\0") == paths.real("/usr/bin")
    for word in ("/usr/bin\0x", "/usr\0/bin", "\0/usr"):
        with pytest.raises(ValueError, match="NUL"):
            paths.real(word)
    state = str(paths.state())  # bash drops the NUL and reads on, so this names the state folder's own file
    with pytest.raises(ValueError, match="NUL"):  # which the hook answers by blocking the line
        _said(f"cat small.txt > {state[:-3]}$'\\0'{state[-3:]}/config.json", here)
