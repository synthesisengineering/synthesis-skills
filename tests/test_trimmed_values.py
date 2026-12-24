"""A variable shortened twice, or shortened from a command's output, read as the shell reads it. The guard trimmed the
spelling of the first expansion instead of what it stands for: `${rest%%:*}` with `rest=${h#*:}` became `${h#*`, a filename
pattern out of nowhere, and a line that only reads waited for a code (2026-12-23). The same wait met a variable shortened
once when its value was not known, for the `*` in `${name#*:}`."""
import time

import pytest

from synthesis import guards, paths

READS = (
    "h=a:b:c; rest=${h#*:}; head=${rest%%:*}; base=${rest#*:}; git diff --stat $base $head",
    "rest=a:b:c; head=${rest%%:*}; rest=${rest#*:}; git log --oneline $head $rest",
    "f=docs/notes.md; stem=${f##*/}; stem=${stem%.md}; ls docs/$stem.txt",
    "n=$(ls *.md | head -1); stem=${n%.*}; ls $stem.txt",
    "b=$(git branch --show-current); t=${b#feature/}; git log --oneline main..$t",
    "for f in docs/*.md; do b=${f##*/}; n=${b%.md}; wc -l $f; echo $n; done",
    "v=1.2.3; major=${v%%.*}; rest=${v#*.}; minor=${rest%%.*}; echo $major $minor",
    "p=$PWD/docs/a.md; d=${p%/*}; up=${d%/*}; ls $up",
    "u=$(git remote get-url origin); r=${u##*/}; r=${r%.git}; echo $r",
    "d=docs/; d=${d%/}; d=$d/notes; ls $d.md",
    "b=$(git rev-parse HEAD:docs/notes.md); t=${b%%:*}; git log --oneline $t",
    "b=`git rev-parse HEAD:docs`; t=${b#*:}; git log --oneline $t",
    "a=x1; a=${a%1}; a=${a}2; a=${a%2}; ls $a",
    "while read -r a b; do git log --oneline ${a#*:}; done < docs/list.txt",
    "while read -r a b; do t=${a#*:}; git log --oneline $t; done < docs/list.txt",
    "git tag | while IFS= read -r x; do n=${x##*/}; m=${n%%-*}; echo $m; done",
    "r=${1#*:}; git log --oneline ${r%%:*}",
    "echo ${#names[@]} ${names[0]} ${name^^} ${name//[^a-z]/_} ${!names[@]}",
)


@pytest.mark.parametrize("line", READS)
def test_a_line_that_shortens_a_shortened_value_and_only_reads_passes(line, tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "notes.md").write_text("one\n", encoding="utf-8")
    assert guards.check("Bash", {"command": line}, {}, str(tmp_path)) is None


@pytest.mark.parametrize("line", (
    'h=q:STATE/x:r; rest=${h#*:}; out=${rest%%:*}; echo hi > "$out"',
    'h=q:STATE/x:r; rest="${h#*:}"; out="${rest%%:*}"; echo hi > "$out"',
    'h=STATE/x.old.bak; one=${h%.*}; two=${one%.*}; echo hi > "$two"',
    'd=STATE/deep/x; up=${d%/*}; up=${up%/*}; echo hi > "$up/y"',
    'p=$(echo STATE/x:); echo hi > "${p%:}"',
    'p=$(echo STATE/x:y); echo hi > "${p%:*}"',
    'p=$(echo y:STATE/x); echo hi > "${p#*:}"',
    'p=$(echo STATE/x:y); q=${p%:*}; echo hi > $q',
    'p=${NOT_KNOWN_HERE:-y:STATE/x}; echo hi > "${p#*:}"',
    'a=${b#x}; b=${a#y}; echo hi > "STATE/$a"',
    'd=ABOVE; d=$d/NAMED; echo hi > "$d/x"',
    'd=ABOVE/; d=${d%/}; d="$d/NAMED"; echo hi > "$d/x"',
    'd=STATE/x; d=${d%/*}; echo hi > "$d/y"',
    'd=$(echo x:NAMED); rm -rf "ABOVE/${d#*:}"',
    'd=(STATE/x y); cp n.txt ${d[0]}',
    'rm -rf STATE/${NOT_KNOWN_HERE#*:}',
))
def test_a_write_to_the_protected_folder_is_still_refused_through_shortened_values(line, tmp_path):
    state = paths.state()
    state.mkdir(parents=True, exist_ok=True)
    line = line.replace("STATE", str(state)).replace("ABOVE", str(state.parent)).replace("NAMED", state.name)
    assert guards.check("Bash", {"command": line}, {}, str(tmp_path))


def test_variables_that_name_each_other_are_read_in_a_bounded_time(tmp_path):
    names = [f"v{n}" for n in range(16)]
    line = "; ".join(f"{a}=${{{b}#x}}" for a, b in zip(names, names[1:] + names[:1])) + "; ls ${v0%y}"
    began = time.perf_counter()
    guards.check("Bash", {"command": line}, {}, str(tmp_path))
    assert time.perf_counter() - began < 1
