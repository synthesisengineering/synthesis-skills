"""Guard decisions and source reads for ordinary test and task runner projects."""
import hashlib
import json
import time
from pathlib import Path

import pytest

from synthesis import guards


def decision(folder, command):
    return guards.check("Bash", {"command": command}, {}, cwd=str(folder))


# The package files tell each task runner to run the same small Python program.
TASKS = [
    ("make check", "Makefile", "check:\n\t@python3 totals.py\n"),
    ("npm run check", "package.json", json.dumps({"scripts": {"check": "python3 totals.py"}})),
    ("tox -e py", "tox.ini", "[testenv:py]\ncommands = python3 totals.py\n"),
    ("nox -s totals", "noxfile.py", "import nox\n@nox.session\ndef totals(session):\n    session.run('python3', 'totals.py')\n"),
    ("invoke totals", "tasks.py", "from invoke import task\n@task\ndef totals(context):\n    context.run('python3 totals.py')\n"),
]


@pytest.mark.parametrize(("command", "filename", "settings"), TASKS, ids=[row[0] for row in TASKS])
def test_task_runner_checks_the_selected_program(tmp_path, command, filename, settings):
    (tmp_path / filename).write_text(settings, encoding="utf-8")
    program = tmp_path / "totals.py"
    program.write_text("print(sum([2, 3]))\n", encoding="utf-8")
    assert decision(tmp_path, command) is None
    program.write_bytes(b"print(5)\x00\n")
    reason = decision(tmp_path, command)
    assert reason and program.name in reason


COLLECTORS = [
    "pytest test_total.py",
    "python3 -m unittest test_total.py",
    "python3 -m doctest test_total.py",
    "nose2 test_total",
    "green test_total.py",
    "ward test --path test_total.py",
]


@pytest.mark.parametrize("command", COLLECTORS)
def test_runner_inspects_decoded_source_and_original_bytes(tmp_path, monkeypatch, command):
    # Latin-1 and UTF-8 represent this input differently. Python assigns the identifier
    # U+00B5 (micro sign) the spelling U+03BC (Greek mu), while the string keeps its bytes' meaning.
    source = "# coding: latin-1\nµ = 'café'\ndef test_total():\n    assert µ == 'café'\n"
    data = source.encode("latin-1")
    file = tmp_path / "test_total.py"
    file.write_bytes(data)
    seen = []
    read_python = guards._python_text

    def record_read(path, held=None, skip=False):
        text = read_python(path, held, skip)
        if held is None and Path(path).resolve() == file.resolve():
            seen.append((text, guards._CALL["ran"][str(file.resolve())]))
        return text

    monkeypatch.setattr(guards, "_python_text", record_read)
    assert decision(tmp_path, command) is None
    assert seen
    digest = hashlib.sha256(data).hexdigest()
    assert all(text == source.replace("µ", "μ") and mark.endswith(":" + digest) for text, mark in seen)


@pytest.mark.parametrize("command", COLLECTORS)
def test_runner_waits_for_undecodable_test_then_accepts_repaired_file(tmp_path, command):
    file = tmp_path / "test_total.py"
    file.write_bytes(b"# coding: ascii\nlabel = 'caf\xe9'\n")
    reason = decision(tmp_path, command)
    assert reason and file.name in reason
    file.write_text("def test_total():\n    assert 2 + 3 == 5\n", encoding="utf-8")
    assert decision(tmp_path, command) is None


@pytest.mark.parametrize("command", ["python3 -m unittest test_total.py", "pytest test_total.py"])
def test_runner_uses_file_bytes_for_the_source_limit_after_decoding(tmp_path, monkeypatch, command):
    source = ("# coding: latin-1\n# " + "é" * 128 + "\ndef test_total():\n    assert 2 + 3 == 5\n").encode("latin-1")
    file = tmp_path / "test_total.py"
    file.write_bytes(source)
    monkeypatch.setattr(guards, "TEXT_LIMIT", len(source))
    assert decision(tmp_path, command) is None
    file.write_bytes(source + b"\n")
    reason = decision(tmp_path, command)
    assert reason and file.name in reason and "larger" in reason


@pytest.mark.parametrize("command", ["pytest test_total.py", "python3 -m unittest test_total.py"])
def test_runner_checks_the_local_module_a_test_imports(tmp_path, command):
    (tmp_path / "test_total.py").write_text(
        "from arithmetic import total\n\ndef test_total():\n    assert total == 5\n", encoding="utf-8",
    )
    helper = tmp_path / "arithmetic.py"
    helper.write_text("total = 2 + 3\n", encoding="utf-8")
    assert decision(tmp_path, command) is None
    helper.write_bytes(b"total = 2 + 3\x00\n")
    reason = decision(tmp_path, command)
    assert reason and helper.name in reason


def test_doctest_discovers_examples_in_an_ordinary_text_file(tmp_path, monkeypatch):
    file = tmp_path / "totals.txt"
    file.write_text("Addition\n\n>>> sum([2, 3])\n5\n", encoding="utf-8")
    observed = []
    examples = guards._examples

    def record_examples(text):
        code = examples(text)
        if "Addition" in text:
            observed.append(code)
        return code

    monkeypatch.setattr(guards, "_examples", record_examples)
    assert decision(tmp_path, "python3 -m doctest totals.txt") is None
    assert any("sum([2, 3])" in code for code in observed)


@pytest.mark.parametrize("content, over", [(b"abcd", False), ("café".encode(), True), (b"abcdef", True)])
def test_runner_source_bound_is_measured_in_bytes(tmp_path, monkeypatch, content, over):
    monkeypatch.setattr(guards, "TEXT_LIMIT", 4)
    file = tmp_path / "sample.txt"
    file.write_bytes(content)
    assert guards._over_read_limit(str(file)) is over


def test_runner_config_is_checked_before_reading_its_sections(tmp_path, monkeypatch):
    monkeypatch.setattr(guards, "TEXT_LIMIT", 64)
    config = tmp_path / "pyproject.toml"
    config.write_text("# Café settings for the example project.\n" * 5, encoding="utf-8")
    with pytest.raises(guards.Unreadable, match="pyproject"):
        guards._pytest_ini([], str(tmp_path))
    selected, sections = guards._tox_config("", str(tmp_path), {})
    assert (selected, sections) == (str(config), {})


def test_make_reads_selected_inputs_in_order_and_caches_each_selection(tmp_path, monkeypatch):
    monkeypatch.setitem(guards._CALL, "until", time.monotonic() + guards.CALL_SECONDS)
    monkeypatch.setitem(guards._CALL, "looks", {})
    (tmp_path / "base.mk").write_text("NAME = base\nall:\n\t@echo $(NAME)\n", encoding="utf-8")
    (tmp_path / "blue.mk").write_text("NAME = blue\n", encoding="utf-8")
    (tmp_path / "green.mk").write_text("NAME = green\n", encoding="utf-8")
    for suffix, label in [("blue.mk", "blue"), ("green.mk", "green"), ("blue.mk", "blue")]:
        text, _, _ = guards._make_text(["-f", "base.mk", "--file", suffix, "all"], str(tmp_path), {})
        assert text == "echo " + label
    (tmp_path / "alternate.mk").write_text("all:\n\t@echo alternate\n", encoding="utf-8")
    replaced, _, _ = guards._make_text(["-f", "base.mk", "-f", "alternate.mk", "all"], str(tmp_path), {})
    assert replaced == "echo alternate"
    reversed_text, _, _ = guards._make_text(["-f", "blue.mk", "-f", "base.mk", "all"], str(tmp_path), {})
    assert reversed_text == "echo base"


@pytest.mark.parametrize("levels, complete", [(8, True), (70, False)])
def test_make_reports_whether_it_read_the_include_chain(tmp_path, levels, complete):
    for number in range(levels):
        (tmp_path / f"rules{number}.mk").write_text(f"include rules{number + 1}.mk\n", encoding="utf-8")
    (tmp_path / f"rules{levels}.mk").write_text("all:\n\t@echo example\n", encoding="utf-8")
    text, source, _ = guards._make_text(["-f", "rules0.mk", "all"], str(tmp_path), {})
    if complete:
        assert text == "echo example"
    else:
        assert text is None
        assert Path(source).parent == tmp_path


@pytest.mark.parametrize("explicit", [False, True])
def test_npm_restart_reports_its_ordered_lifecycle(tmp_path, explicit):
    stages = ["prerestart", "prestop", "stop", "poststop", "prestart", "start", "poststart", "postrestart"]
    scripts = {stage: "echo " + stage for stage in stages}
    if explicit:
        scripts["restart"] = "echo restart"
        stages = ["prerestart", "restart", "postrestart"]
    (tmp_path / "package.json").write_text(json.dumps({"scripts": scripts}), encoding="utf-8")
    assert guards._recipe(["npm", "restart"], str(tmp_path)).splitlines() == ["echo " + stage for stage in stages]



def test_doctest_reads_identifiers_in_examples_separately_from_the_document(tmp_path, monkeypatch):
    path = tmp_path / "amount.txt"
    path.write_text("A label keeps its spelling, K.\n\n>>> K = 'K'\n>>> K\n'K'\n", encoding="utf-8")
    sources = []
    inspect = guards._example_source

    def observe(name, document):
        result = inspect(name, document)
        if Path(name) == path:
            sources.append((document, result))
        return result

    monkeypatch.setattr(guards, "_example_source", observe)
    assert decision(tmp_path, "python3 -m doctest amount.txt") is None
    assert sources and all("spelling, K." in doc and code == "K = 'K'\nK" for doc, code in sources)


@pytest.mark.parametrize(("first_line", "ambiguous"), [(b"# launcher comment", False), (b"launcher text", True)])
def test_runner_wrapper_respects_the_interpreters_first_line_option(tmp_path, monkeypatch, first_line, ambiguous):
    script = tmp_path / "run_tests.py"
    script.write_bytes(first_line + b"\n# coding: latin-1\nimport unittest\ncaption = 'caf\xe9'\n"
                       b"unittest.main(module='test_amount')\n")
    test = tmp_path / "test_amount.py"
    test.write_text("def test_amount():\n    assert 2 + 3 == 5\n", encoding="utf-8")
    read = guards._python_text
    observed = []

    def observe(path, held=None, skip=False):
        result = read(path, held, skip)
        if Path(path) == script and skip:
            observed.append(result)
        return result

    monkeypatch.setattr(guards, "_python_text", observe)
    reason = decision(tmp_path, "python3 -x run_tests.py")
    assert observed
    if ambiguous:
        assert reason and "skip its first line" in reason
    else:
        assert reason is None
        assert all("café" in source for source in observed)
