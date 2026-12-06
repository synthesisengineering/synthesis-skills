"""Property-list outputs and directory words, analyzed entirely as input data."""
import shlex
import sys
from pathlib import Path

import pytest

from synthesis import guards, plist_options


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    root = tmp_path / "catalog"
    (root / "chapters").mkdir(parents=True)
    (root / "chapters" / "index.plist").write_text("<plist><dict/></plist>")
    monkeypatch.setenv("HOME", str(root))
    for key in ("OLDPWD", "CDPATH", "CATALOG_FORMAT", "CATALOG_PATH"):
        monkeypatch.delenv(key, raising=False)
    # Only the syntax and its designated directory are under test.
    monkeypatch.setattr(guards, "_looked", lambda *args: False)
    monkeypatch.setattr(guards, "_CALL", dict(guards._CALL, real={}, looks={}, unplaced=False))
    return root


def outputs(line, catalog):
    unknown = []
    files = guards._shell_writes(line, str(catalog), unread=unknown)
    return {Path(item) for item in files}, bool(unknown)


@pytest.mark.parametrize(("name", "arguments"), [("plutil", ["-p", "index.plist"]), ("defaults", ["read", "Catalog"])])
def test_utility_names_under_the_catalog_have_unknown_semantics(catalog, name, arguments):
    local = catalog / name
    local.write_text("Library inventory\n", encoding="utf-8")
    assert not guards._plist_reads([str(local), *arguments])


def test_output_discovery_keeps_a_local_program_unknown(catalog):
    assert outputs("cd chapters && ../plutil -p index.plist", catalog) == (set(), True)


@pytest.mark.skipif(sys.platform != "darwin", reason="Apple's installed command-line tools")
@pytest.mark.parametrize(("name", "arguments"), [("plutil", ["-p", "index.plist"]), ("defaults", ["read", "Catalog"])])
def test_the_system_property_list_readers_keep_their_native_semantics(catalog, name, arguments):
    assert guards._plist_reads([str(Path("/usr/bin") / name), *arguments])


@pytest.mark.parametrize(("args", "expected"), [
    ("-p -- index.plist", ()),
    ("-lint index.plist", ()),
    ("-type title index.plist", ()),
    ("-extract title raw index.plist", ()),
    ("-convert xml1 -o - index.plist", ()),
    ("-extract title json -o - index.plist", ()),
    ("-type title -o summary.txt index.plist", ("summary.txt",)),
    ("-convert xml1 -o summary.plist -- index.plist", ("summary.plist",)),
    ("-extract title json -o summary.json index.plist", ("summary.json",)),
    ("-convert xml1 index.plist appendix.plist", ("index.plist", "appendix.plist")),
    ("-extract title json index.plist", ("index.plist",)),
    ("-replace title -string Draft index.plist", ("index.plist",)),
    ("-remove title index.plist", ("index.plist",)),
    ("-create xml1 new.plist", ("new.plist",)),
])
def test_outputs_use_the_command_directory(catalog, args, expected):
    line = "cd chapters && plutil " + args
    assert outputs(line, catalog) == ({catalog / "chapters" / item for item in expected}, False)


def test_wrapper_changes_the_program_directory(catalog):
    line = "env -C chapters plutil -convert xml1 -o report.plist index.plist"
    assert outputs(line, catalog) == ({catalog / "chapters" / "report.plist"}, False)


def test_ordinary_output_list(catalog):
    line = ('for chapter in spring.plist "autumn notes.plist"; do '
            'plutil -convert xml1 -o "$chapter" index.plist; done')
    assert outputs(line, catalog) == ({catalog / "spring.plist", catalog / "autumn notes.plist"}, False)


@pytest.mark.parametrize("word", ["$CATALOG_PATH", "${CATALOG_PATH:-${CATALOG_FORMAT}}"])
def test_unresolved_output_is_explicit(catalog, word):
    files, unknown = outputs('plutil -convert xml1 -o "' + word + '" index.plist', catalog)
    assert unknown and not files


def test_explicit_working_directory_and_previous_directory(catalog):
    line = 'cd chapters && plutil -convert xml1 -o "$OLDPWD/summary.plist" "$PWD/index.plist"'
    assert outputs(line, catalog) == ({catalog / "summary.plist"}, False)


@pytest.mark.parametrize("word", ["~+", "~-"])
def test_directory_words_after_a_successful_directory_change(catalog, word):
    base = catalog / "chapters" if word == "~+" else catalog
    line = "cd chapters && plutil -convert xml1 -o " + word + "/summary.plist index.plist"
    assert outputs(line, catalog) == ({base / "summary.plist"}, False)


@pytest.mark.parametrize("word", ["~-", "$OLDPWD", "~catalog_shelf"])
def test_missing_directory_does_not_invent_a_filename(catalog, word):
    assert outputs("plutil -convert xml1 -o " + word + "/summary.plist index.plist", catalog) == (set(), True)


def test_named_directory_supplied_before_use(catalog):
    folder = shlex.quote(str(catalog / "chapters"))
    line = f"hash -d catalog_shelf={folder} && plutil -convert xml1 -o ~catalog_shelf/summary.plist index.plist"
    assert outputs(line, catalog) == ({catalog / "chapters" / "summary.plist"}, False)


def test_a_later_named_directory_does_not_supply_an_earlier_word(catalog):
    folder = shlex.quote(str(catalog / "chapters"))
    line = f"plutil -convert xml1 -o ~catalog_shelf/summary.plist index.plist; hash -d catalog_shelf={folder}"
    assert outputs(line, catalog) == (set(), True)


def test_a_quoted_tilde_is_a_literal_directory_name(catalog):
    line = "plutil -convert xml1 -o '~catalog_shelf/summary.plist' index.plist"
    assert outputs(line, catalog) == ({catalog / "~catalog_shelf" / "summary.plist"}, False)


def test_reading_a_plist_and_ordinary_sort_remain_distinct(catalog):
    assert guards._plist_reads(["defaults", "read", "Catalog", "title"])
    assert not guards._plist_reads(["defaults", "write", "Catalog", "title", "Draft"])
    assert outputs("cd chapters && sort -o sorted.txt titles.txt", catalog) == (
        {catalog / "chapters" / "sorted.txt"}, False)


@pytest.mark.parametrize("word", ["$(printf %s format)", "${CATALOG_FORMAT:-$(printf %s format)}"])
def test_nested_unknown_cannot_classify_the_option_as_a_read(catalog, word):
    assert not guards._plist_reads(["plutil", word, "index.plist"])
    assert outputs('plutil "' + word + '" index.plist', catalog) == (set(), True)


def test_reading_verbs_in_a_finite_shell_list(catalog):
    assert outputs('for mode in -p -lint; do plutil "$mode" index.plist; done', catalog) == (set(), False)


def test_an_unknown_list_item_does_not_drop_a_known_destination(catalog):
    line = ('for chapter in first.plist "$CATALOG_PATH"; do '
            'plutil -convert xml1 -o "$chapter" index.plist; done')
    assert outputs(line, catalog) == ({catalog / "first.plist"}, True)


def test_value_set_for_the_previous_directory_in_this_shell(catalog):
    folder = shlex.quote(str(catalog / "chapters"))
    line = f"OLDPWD={folder}; plutil -convert xml1 -o ~-/printed.plist index.plist"
    assert outputs(line, catalog) == ({catalog / "chapters" / "printed.plist"}, False)


def test_current_directory_does_not_depend_on_the_guards_environment(catalog, monkeypatch):
    monkeypatch.setenv("PWD", str(catalog / "chapters"))
    assert outputs('plutil -convert xml1 -o ~+/printed.plist index.plist', catalog) == (
        {catalog / "printed.plist"}, False)


@pytest.mark.parametrize("command", [
    "plutil -convert xml1 -o output.plist input.plist",
    "plutil -extract title json -o output.json input.plist",
])
def test_known_plist_roles_leave_no_generic_file_arguments(catalog, command):
    words = shlex.split(command)
    assert guards._named(words) == []


def test_an_earlier_working_directory_assignment_is_used_by_cd_back(catalog):
    folder = shlex.quote(str(catalog / "chapters"))
    line = f"OLDPWD={folder}; cd - && plutil -convert xml1 -o summary.plist index.plist"
    assert outputs(line, catalog) == ({catalog / "chapters" / "summary.plist"}, False)


def test_a_later_previous_directory_does_not_place_an_earlier_cd(catalog):
    folder = shlex.quote(str(catalog / "chapters"))
    line = f"cd - && plutil -convert xml1 -o summary.plist index.plist; OLDPWD={folder}"
    assert outputs(line, catalog) == (set(), True)


def test_a_conditional_directory_definition_is_uncertain_after_the_branch(catalog):
    folder = shlex.quote(str(catalog / "chapters"))
    line = (f"if test -d chapters; then :; hash -d catalog_shelf={folder}; fi; "
            "plutil -convert xml1 -o ~catalog_shelf/summary.plist index.plist")
    assert outputs(line, catalog) == (set(), True)


def test_an_inner_named_directory_does_not_rename_the_outer_one(catalog):
    outer, inner = map(shlex.quote, map(str, (catalog, catalog / "chapters")))
    line = (f"hash -d catalog_shelf={outer}; (hash -d catalog_shelf={inner}; "
            "plutil -convert xml1 -o ~catalog_shelf/inside.plist index.plist); "
            "plutil -convert xml1 -o ~catalog_shelf/outside.plist index.plist")
    assert outputs(line, catalog) == ({catalog / "chapters" / "inside.plist", catalog / "outside.plist"}, False)


def test_a_large_shell_list_leaves_an_explicit_unknown(catalog):
    series = " ".join(f"chapter-{i}.plist" for i in range(guards.READINGS + 1))
    line = f'for chapter in {series}; do plutil -convert xml1 -o "$chapter" index.plist; done'
    assert outputs(line, catalog) == (set(), True)


def test_literal_nested_option_default(catalog):
    line = ('plutil -extract title "${CATALOG_FORMAT:-${CATALOG_PATH:-raw}}" index.plist')
    assert outputs(line, catalog) == (set(), False)


def test_a_quoted_bracketed_plist_output_remains_one_literal_name(catalog):
    (catalog / "book1.plist").write_text("<plist/>")
    assert outputs("plutil -convert xml1 -o 'book[1].plist' index.plist", catalog) == (
        {catalog / "book[1].plist"}, False)


def test_plist_command_inside_a_substitution_retains_its_real_directory(catalog):
    line = 'cd chapters && printf "%s" "$(plutil -convert xml1 -o copy.plist index.plist)"'
    assert outputs(line, catalog) == ({catalog / "chapters" / "copy.plist"}, False)


def test_shell_loop_over_unresolved_command_output_has_unknown_names(catalog):
    line = 'for chapter in $(cat titles.txt); do plutil -convert xml1 "$chapter"; done'
    assert outputs(line, catalog) == (set(), True)


@pytest.mark.parametrize("parameter", ["PWD", "OLDPWD"])
def test_read_replaces_the_previous_known_directory_with_an_unknown(catalog, parameter):
    line = f'cd chapters && read {parameter}; plutil -convert xml1 -o "${parameter}/copy.plist" index.plist'
    assert outputs(line, catalog) == (set(), True)


def test_a_named_directory_with_an_unresolved_assignment_stays_unknown(catalog):
    line = 'hash -d catalog_shelf="$CATALOG_PATH"; plutil -convert xml1 -o ~catalog_shelf/copy.plist index.plist'
    assert outputs(line, catalog) == (set(), True)


def test_reserved_working_directories_survive_a_full_named_directory_table(catalog):
    bindings = tuple((f"~shelf_{i}", str(catalog)) for i in range(64))
    for parameter in ("PWD", "OLDPWD"):
        changed = guards._directory_bindings(["read", parameter], bindings, False, [])
        assert dict(changed)["$" + parameter] == "$" + parameter


@pytest.mark.parametrize("action", [
    "-insert author -string Editor", "-replace title -string Draft", "-remove title",
])
@pytest.mark.parametrize("destination", ["copy.plist", "-"])
def test_plist_edits_use_the_selected_output(catalog, action, destination):
    line = f"cd chapters && plutil {action} -o {destination} index.plist"
    expected = set() if destination == "-" else {catalog / "chapters" / destination}
    assert outputs(line, catalog) == (expected, False)


def test_an_empty_plist_can_be_created_on_stdout(catalog):
    assert outputs("plutil -create xml1 -", catalog) == (set(), False)


def test_compound_plist_extension_names_only_the_converted_catalog():
    args = ["plutil", "-convert", "xml1", "-e", "formatted.plist", "catalog.plist"]
    assert plist_options.outputs(args) == ["catalog.formatted.plist"]


def test_directory_assignment_in_a_successful_chain_is_uncertain_after_the_join():
    chain, following = 0, 3
    state = guards._directory_step(["PWD=/catalog"], ((), (), None), chain, "", False, ())
    state = guards._directory_step(["PWD=/catalog/chapters"], state, chain, "&&", False, ())
    state = guards._directory_step(["OLDPWD=/catalog"], state, chain, "&&", False, ())
    assert dict(guards._directory_values(state, chain)) == {"$PWD": "/catalog/chapters", "$OLDPWD": "/catalog"}
    assert dict(guards._directory_values(state, following)) == {"$PWD": "$PWD", "$OLDPWD": "$OLDPWD"}
