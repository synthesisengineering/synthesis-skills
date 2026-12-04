"""Compare the guard's source reader with Python on ordinary, invalid and ambiguous source files."""
import contextlib
import io
import subprocess
import sys

import pytest

from synthesis import guards


LATIN = "print('caf\u00e9')\n".encode("latin-1")  # no UTF-8: the declared reading is the only one


SAMPLES = {  # name: (bytes, whether no Python reads them the same way however it runs them)
    "nothing declared": (b"print('plain')\n", False),
    "Latin-1 declared": (b"# coding: latin-1\n" + LATIN, False),
    "Latin-1 declared on the second line, after a comment": (b"#!/usr/bin/env python3\n# -*- coding: latin-1 -*-\n" + LATIN, False),
    "Latin-1 declared on the second line, after a blank one": (b"\n# coding: latin-1\n" + LATIN, False),
    "Latin-1 declared as vim does": (b"# vim: set fileencoding=latin-1 :\n" + LATIN, False),
    "Latin-1 declared after a form feed": (b"\x0c# coding: latin-1\n" + LATIN, False),
    "Latin-1 declared, each line ending in a CR": (b"# coding: latin-1\r" + LATIN.replace(b"\n", b"\r"), False),
    "Latin-1 declared after a line that is a CR": (b"\r# coding: latin-1\r\n" + LATIN, False),
    "Latin-1 declared far along its line": (b"#" + b" " * 9000 + b"coding: latin-1\n" + LATIN, False),
    "cp1252 declared": (b"# coding: cp1252\nprint('\x80')\n", False),
    "Shift JIS declared": ("# coding: shift_jis\nprint('\u3042')\n".encode("shift_jis"), False),
    "UTF-8 declared": (b"# coding: utf8\nprint('caf\xc3\xa9')\n", False),
    "a byte-order mark and UTF-8 declared": (b"\xef\xbb\xbf# coding: utf-8\nprint('caf\xc3\xa9')\n", False),
    "UTF-7 declared, with nothing it changes": (b"# coding: utf-7\nprint('plain')\n", False),
    "UTF-7 declared": (b"# coding: utf-7\nprint('+AEQ-')\n", True),
    "UTF-7 declared after a line that is a CR": (b"\r# coding: utf-7\r\nprint('+AEQ-')\n", True),
    "ISO-2022-JP declared": ("# coding: iso2022_jp\nprint('\u3042')\n".encode("iso2022_jp"), True),
    "EBCDIC declared": (b"# coding: cp037\n" + "print('x')\n".encode("cp037"), True),
    "punycode declared": (b"# coding: punycode\n" + "print('x')\n".encode("punycode"), True),
    "Latin-1 declared on the second line, after code": (b"x = 1\n# coding: latin-1\n" + LATIN, True),
    "Latin-1 declared on the third line": (b"#\n#\n# coding: latin-1\n" + LATIN, True),
    "a NUL byte": (b"print('plain')\n#\0\n", True),
}


def _printed(code) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(code, {"__name__": "sample"})
    return out.getvalue()


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_the_guard_reads_what_python_runs_or_notes_that_it_cannot(tmp_path, name):
    """Where no why is noted, what Python runs from the file, as a script and as an import, is what the guard read, or
    Python runs nothing (an older one refusing what a newer one decodes)."""
    data, noted = SAMPLES[name]
    text, why = guards._as_python(data)
    assert bool(why) == noted, (name, why)
    if noted:
        return
    read = _printed(compile(text, "sample.py", "exec"))
    try:
        imported = _printed(compile(data, "sample.py", "exec"))
    except SyntaxError:
        imported = None
    file = tmp_path / "sample.py"
    file.write_bytes(data)
    done = subprocess.run([sys.executable, "-I", str(file)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert imported in (read, None) and (done.stdout == read or (done.returncode and "SyntaxError" in done.stderr)), (name, read, imported, done)


SKIP_SAMPLES = {  # name: (bytes, whether its readings with line 1 skipped and whole differ)
    "UTF-8, its line 1 a launcher's": (b"@echo off & python3 -x %0\nprint('plain')\n", False),
    "a declaration on line 2 that only the option brings in": (b"x = 1\n# coding: utf-7\nprint('+AEQ-')\n", True),
    "line 1 not UTF-8": (b"x = '\xe9'\nprint('plain')\n", True),
    "no line end but CRs, which Python skips whole": (b"x = 1\rprint('plain')\r", True),
    "Latin-1 declared on line 2 under a comment": (b"#\n# coding: latin-1\n" + LATIN, False),
}


@pytest.mark.parametrize("name", sorted(SKIP_SAMPLES))
def test_the_guard_reads_what_python_runs_when_told_to_skip_line_1_or_notes_that_it_cannot(tmp_path, name):
    data, noted = SKIP_SAMPLES[name]
    text, why = guards._as_python(data, skip=True)
    assert bool(why) == noted, (name, why)
    if not noted:  # the readings agree past line 1, so the guard keeps line 1 too (round 2's N1), and past it reads what Python runs
        file = tmp_path / "sample.py"
        file.write_bytes(data)
        done = subprocess.run([sys.executable, "-I", "-x", str(file)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert text.split("\n", 1)[0] == data.replace(b"\r", b"\n").split(b"\n", 1)[0].decode("utf-8", "replace"), name
        assert done.stdout == _printed(compile("\n" + text.split("\n", 1)[1], "sample.py", "exec")), (name, done)


HONEST = {
    "a Latin-1 declaration": "# -*- coding: latin-1 -*-\nprint('caf\u00e9')\n".encode("latin-1"),
    "a UTF-8 declaration": "# -*- coding: utf-8 -*-\nprint('caf\u00e9')\n".encode("utf-8"),
    "a CR at each line's end": b"import os\r\r\nprint(os.sep)\r",
}


@pytest.mark.parametrize("source", HONEST.values(), ids=HONEST.keys())
@pytest.mark.parametrize("command", ["python3 sample.py", "python3 -I sample.py", "python3 application.py", "python3 -m sample"])
def test_decodable_entry_scripts_and_imports_run_without_approval(tmp_path, source, command):
    (tmp_path / "sample.py").write_bytes(source)
    (tmp_path / "application.py").write_text("import sample\n", encoding="utf-8")
    assert guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path)) is None


def test_an_unreadable_script_requires_review_and_a_later_ordinary_script_is_allowed(tmp_path):
    path = tmp_path / "example.py"
    path.write_bytes(b"print('sample')\x00\n")
    assert guards.check("Bash", {"command": "python3 example.py"}, {}, cwd=str(tmp_path))
    path.write_text("print('sample')\n", encoding="utf-8")
    assert guards.check("Bash", {"command": "python3 example.py"}, {}, cwd=str(tmp_path)) is None
