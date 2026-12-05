"""Python identifier spelling in ordinary source and in the guard's source readers."""
import ast
import hashlib
import shlex

import pytest

from synthesis import guards, sandbox


def inspection(text):
    return guards._python_text("unicode-example.py", text)


@pytest.mark.parametrize(("spelling", "name"), [
    ("ｓｃｏｒｅ", "score"), ("ﬁnish", "finish"), ("cafe\u0301", "café"), ("𝑥", "x"),
])
def test_only_identifiers_change(spelling, name):
    source = f'{spelling} = "{spelling}.txt"  # {spelling}\nprint({spelling})\n'
    expected = f'{name} = "{spelling}.txt"  # {spelling}\nprint({name})\n'
    assert inspection(source) == expected
    assert ast.dump(ast.parse(expected)) == ast.dump(ast.parse(source))


def test_dotted_names_import_aliases_and_call_keywords():
    source = "from math import ｃｏｓ as ａｎｇｌｅ\nresult = chart.ｐｏｉｎｔ(ｖａｌｕｅ=ａｎｇｌｅ(0))"
    assert inspection(source) == "from math import cos as angle\nresult = chart.point(value=angle(0))"


@pytest.mark.parametrize("source", [
    'name = "ｓｃｏｒｅ"  # ｓｃｏｒｅ',
    'print(f"ｓｃｏｒｅ = {score}")',
    'über = "Nørrebro"\nprint(über)',
])
def test_ordinary_spelling_and_literal_only_unicode_are_unchanged(source):
    assert inspection(source) == source


@pytest.mark.parametrize("source", [
    'print(f"ｖａｌｕｅ: {ｓｃｏｒｅ!r}")',
    'print(f"{ｓｃｏｒｅ=}")',
    'print(f"{1:{ｗｉｄｔｈ}}")',
])
def test_formatted_fields_use_the_parsers_name_and_keep_every_literal(source):
    view = inspection(source)
    assert ast.dump(ast.parse(view)) == ast.dump(ast.parse(source))
    assert view != source
    assert any(name in view for name in ("score", "width"))


def test_file_and_inline_readers_agree_while_hashes_bind_the_original_bytes(tmp_path):
    path = tmp_path / "scores.py"
    data = 'ｓｃｏｒｅ = "ｓｃｏｒｅ.dat"\n'.encode()
    path.write_bytes(data)
    expected = 'score = "ｓｃｏｒｅ.dat"\n'
    assert guards._python_text(str(path)) == expected
    assert guards._python_source(["python3", "-c", data.decode()], "")[0] == expected
    assert guards._CALL["ran"][str(path.resolve())].endswith(hashlib.sha256(data).hexdigest())
    assert guards._code_of(str(path)) == data.decode()
    output, why = sandbox._script(str(path), True)
    assert not why and expected.rstrip() in output
    assert path.read_bytes() == data


def test_decomposed_name_in_formatted_field_uses_the_parsers_spelling():
    source = 'f"{cafe\u0301!r}"'
    view = inspection(source)
    assert "café" in view
    assert ast.dump(ast.parse(view)) == ast.dump(ast.parse(source))


@pytest.mark.skipif(not hasattr(ast, "TemplateStr"), reason="requires Python template strings")
def test_template_data_keys_remain_exact_and_need_no_second_reading():
    source = '''t"{prices['café']}"'''
    view, why = guards._inspected_python(source.encode())
    assert (view, why) == (source, "")


@pytest.mark.skipif(not hasattr(ast, "TemplateStr"), reason="requires Python template strings")
def test_template_exposes_the_original_spelling_of_an_expression():
    source = '''t"{ｓｃｏｒｅ}"'''
    view, why = guards._inspected_python(source.encode())
    assert view is None and why


@pytest.mark.parametrize("entry", ["file", "inline"])
@pytest.mark.parametrize(("source", "needs_review"), [
    ('ｓｃｏｒｅ = 2\nprint(f"{ｓｃｏｒｅ!r}")', False),
    pytest.param('ｓｃｏｒｅ = 2\nprint(t"{ｓｃｏｒｅ}")', True,
                 marks=pytest.mark.skipif(not hasattr(ast, "TemplateStr"), reason="requires Python template strings")),
])
def test_shell_decision_for_ordinary_formatted_values(tmp_path, entry, source, needs_review):
    if entry == "file":
        path = tmp_path / "scores.py"
        path.write_text(source, encoding="utf-8")
        command = "python3 scores.py"
    else:
        command = shlex.join(["python3", "-c", source])
    reason = guards.check("Bash", {"command": command}, {}, cwd=str(tmp_path))
    if needs_review:
        assert reason and "Python names" in reason
    else:
        assert reason is None
