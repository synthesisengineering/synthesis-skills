"""Runner discovery and limits on generated, local example projects."""
import ast
import os
import time
from pathlib import Path

import pytest

from synthesis import guards


def decision(project, command):
    return guards.check("Bash", {"command": command}, {}, cwd=str(project))


def write_source(path, source):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")


@pytest.fixture
def source_reads(monkeypatch):
    """Successful file reads from the actual invocation, including each runner's dependencies."""
    seen = set()
    marked = guards._marked

    def observe(path):
        data = marked(path)
        if data is not None:
            seen.add(os.path.normpath(path))
        return data

    monkeypatch.setattr(guards, "_marked", observe)
    return seen


def fastest(operation):
    times = []
    for _ in range(3):
        start = time.monotonic()
        operation()
        times.append(time.monotonic() - start)
    return min(times)


def test_make_reuses_a_shared_prerequisite_list(tmp_path, pace):
    count = 400
    prefix = "entry"
    inputs = [f"{prefix}{i:03}" for i in range(count)]
    targets = [f"stage{i:03}" for i in range(count)]
    for name in inputs:
        (tmp_path / name).touch()
    definitions = [
        f"PREFIX = {prefix}",
        "INPUTS = " + " ".join(f"$(PREFIX){i:03}" for i in range(count)),
        "TARGETS = " + " ".join(targets),
        "all: $(TARGETS)",
        "\t@echo complete",
    ]
    for target in targets:
        definitions.extend([f"{target}: $(INPUTS)", "\t@echo $@"])
    write_source(tmp_path / "Makefile", "\n".join(definitions) + "\n")

    def inspect():
        assert decision(tmp_path, "make all") is None

    assert fastest(inspect) < 0.4 * pace
    text, _, _ = guards._make_text(["all"], str(tmp_path), {})
    assert text.splitlines() == [f"echo {target}" for target in targets] + ["echo complete"]


@pytest.mark.parametrize("command", ["make", "make -j8 bundle", "make summary"])
def test_make_reads_generated_project_settings(tmp_path, command, pace):
    definitions = [f"LABEL_{i:04} = {'neutral-stage-' * 6}{i:04}" for i in range(2400)]
    stages = [f"phase{i:03}" for i in range(400)]
    definitions.extend(["all: bundle", "bundle: " + " ".join(stages), "\t@echo bundle", "summary:", "\t@echo $(LABEL_2399)"])
    for i, stage in enumerate(stages):
        definitions.extend([f"{stage}:", f"\t@echo $(LABEL_{i:04})"])
    source = "\n".join(definitions) + "\n"
    assert len(source.encode()) > 200_000
    write_source(tmp_path / "Makefile", source)

    def inspect():
        assert decision(tmp_path, command) is None

    assert fastest(inspect) < 1.5 * pace
    selected, _, _ = guards._make_text(["summary"], str(tmp_path), {})
    assert selected == "echo " + "neutral-stage-" * 6 + "2399"


@pytest.mark.parametrize(("copies", "fits"), [(2, True), (9, False)])
def test_make_bounds_expanded_values_in_a_small_project(tmp_path, monkeypatch, pace, copies, fits):
    limit = 256
    label = "sample-stage-" * 4
    value = " ".join(["$(LABEL)"] * copies)
    source = f"LABEL := {label}\nSUMMARY := {value}\ncheck:\n\t@echo $(SUMMARY)\n"
    assert len(source.encode()) < limit
    assert (len(" ".join([label] * copies)) <= limit) is fits
    monkeypatch.setattr(guards, "TEXT_LIMIT", limit)
    write_source(tmp_path / "Makefile", source)

    def inspect():
        reason = decision(tmp_path, "make check")
        if fits:
            assert reason is None
        else:
            assert reason and "larger" in reason

    assert fastest(inspect) < 0.5 * pace


def test_pytest_reads_only_the_selected_test_and_its_large_module_tree(tmp_path, source_reads):
    """Compare a selection with parsing the same 2,500 modules on the same machine."""
    package = tmp_path / "sample_parts"
    write_source(package / "__init__.py", "")
    functions = "".join(
        f"\n\ndef subtotal_{i}(items):\n    total = 0\n    for value in items:\n        total += value * {i}\n    return total\n"
        for i in range(12)
    )
    modules = []
    for i in range(2500):
        file = package / f"part{i:04}.py"
        children = [f"part{j:04}" for j in (2 * i + 1, 2 * i + 2) if j < 2500]
        imports = "from sample_parts import " + ", ".join(children) + "\n" if children else ""
        write_source(file, imports + functions)
        modules.append(file)
    selected = tmp_path / "tests/test_selected.py"
    other = tmp_path / "tests/test_unselected.py"
    write_source(selected, "from sample_parts import part0000\n\ndef test_total():\n    assert part0000.subtotal_1([2, 3]) == 5\n")
    write_source(other, "def test_other():\n    assert 3 + 4 == 7\n")

    def inspect():
        assert decision(tmp_path, "python3 -m pytest -q tests/test_selected.py") is None

    def parse_modules():
        for file in modules:
            ast.parse(file.read_text(encoding="utf-8"))

    assert fastest(inspect) < 2 * fastest(parse_modules)
    seen = {Path(name).resolve() for name in source_reads}
    assert selected.resolve() in seen
    assert other.resolve() not in seen
    assert {file.resolve() for file in modules} <= seen


def test_pytest_reads_150_tests_sharing_30_modules(tmp_path, source_reads, pace):
    suite = tmp_path / "tests"
    package = suite / "sample_tables"
    write_source(package / "__init__.py", "")
    files = []
    for i in range(30):
        path = package / f"table{i:02}.py"
        write_source(path, f"from sample_tables import table{(i + 1) % 30:02}\n\ndef value_{i}():\n    return {i} + 1\n")
        files.append(path)
    imports = "".join(f"from sample_tables.table{i:02} import value_{i}\n" for i in range(30))
    for i in range(150):
        path = suite / f"test_sample{i:03}.py"
        write_source(path, imports + f"\ndef test_value():\n    assert value_{i % 30}() == {i % 30 + 1}\n")
        files.append(path)

    def inspect():
        assert decision(tmp_path, "python3 -m pytest -q tests") is None

    assert fastest(inspect) < 1.5 * pace
    seen = {Path(name).resolve() for name in source_reads}
    assert {file.resolve() for file in files} <= seen


def test_nested_tasks_reach_the_selected_unit_test(tmp_path, source_reads):
    write_source(tmp_path / "Makefile", "check:\n\t@tox -e py\n")
    write_source(tmp_path / "tox.ini", "[testenv:py]\ncommands = python3 -m unittest discover -s samples\n")
    test = tmp_path / "samples/test_amount.py"
    write_source(test, "import unittest\n\nclass Amount(unittest.TestCase):\n    def test_sum(self):\n        self.assertEqual(2 + 3, 5)\n")
    assert decision(tmp_path, "make check") is None
    seen = {Path(name).resolve() for name in source_reads}
    assert {test.resolve(), (tmp_path / "Makefile").resolve(), (tmp_path / "tox.ini").resolve()} <= seen


@pytest.mark.parametrize("how", ["pytest config", "ordinary Python source"])
def test_runner_follows_the_selected_module_search_folder(tmp_path, source_reads, how):
    helper = tmp_path / "samples/lib/amount_table.py"
    decoy = tmp_path / "other/amount_table.py"
    test = tmp_path / "samples/test_amount.py"
    write_source(helper, "total = 2 + 3\n")
    write_source(decoy, "total = 2 + 4\n")
    setup = ""
    if how == "pytest config":
        write_source(tmp_path / "pytest.ini", "[pytest]\npythonpath = samples/lib\n")
    else:
        setup = "import os\nimport sys\nsys.path.insert(0, os.path.join(os.path.dirname(__file__), 'lib'))\n"
    write_source(test, setup + "from amount_table import total\n\ndef test_total():\n    assert total == 5\n")
    assert decision(tmp_path, "python3 -m pytest samples/test_amount.py") is None
    seen = {Path(name).resolve() for name in source_reads}
    assert helper.resolve() in seen
    assert decoy.resolve() not in seen


@pytest.mark.parametrize(("options", "selected", "skipped"), [
    ("", "case_example.py", "test_example.py"),
    ("-o 'python_files=test_*.py'", "test_example.py", "case_example.py"),
])
def test_pytest_uses_the_selected_configuration_and_command_override(tmp_path, source_reads, options, selected, skipped):
    write_source(tmp_path / "project.ini", "[pytest]\npython_files = case_*.py\n")
    suite = tmp_path / "samples"
    source = "def test_sum():\n    assert sum([2, 3]) == 5\n"
    for name in (selected, skipped):
        write_source(suite / name, source)
    outside = tmp_path / "other" / selected
    write_source(outside, source)
    assert decision(tmp_path, f"pytest -q -c project.ini {options} samples") is None
    seen = {Path(name).resolve() for name in source_reads}
    assert (suite / selected).resolve() in seen
    assert (suite / skipped).resolve() not in seen
    assert outside.resolve() not in seen
