"""Source lint (R7.3, R7.4, R4.3): what must hold in the repository before anything ships.

The plugin manifests agree; the CHANGELOG names the version; skill names are unique and match
their folders; every `depends_on` resolves; every skill is in exactly one collection and depends
only on its own or the core; every skill carries an SPDX license and
`agents/openai.yaml`; Muse's manifest lists every skill; Codex's skill catalog fits its
budget; no personal path appears anywhere; the practices' and products' names are written as names, and
the listings show the one symbol; nothing needs PyYAML (one standard-library YAML
reader serves everything); and every config a skill documents as fail-closed ships an
example, because a guard that refuses to run without config blocks a new user.
"""

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from synthesis import doctor, dsh

ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(ROOT.glob("skills/*/SKILL.md"))
LICENSES = {"Apache-2.0", "CC0-1.0"}  # the repository ships LICENSE-APACHE and LICENSE-CC0
MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".muse-plugin/plugin.json", ".dsh-plugin/package.json",
             ".antigravity-plugin/plugin.json", ".opencode-plugin/package.json", "synthesis/adapters/opencode/guard/package.json")


def frontmatter(skill_md: Path) -> dict:
    """name, description, license and depends_on, from flow (`[a, b]`) or block (`- a`) lists."""
    match = re.match(r"---\n(.*?)\n---\n", skill_md.read_text(encoding="utf-8"), re.S)
    text, found = (match.group(1) if match else ""), {}
    for key in ("name", "description", "license"):
        value = re.search(rf"^{key}:\s*(.*)$", text, re.M)
        found[key] = value.group(1).strip().strip("\"'") if value else ""
    deps = re.search(r"^depends_on:\s*(\[.*?\])?\s*$((?:\n\s+- .*)*)", text, re.M)
    if deps and deps.group(1):
        found["depends_on"] = [d.strip().strip("\"'") for d in deps.group(1)[1:-1].split(",") if d.strip()]
    else:
        found["depends_on"] = re.findall(r"^\s+- \"?([\w.-]+)\"?\s*$", deps.group(2), re.M) if deps else []
    return found


FRONT = {p.parent.name: frontmatter(p) for p in SKILLS}


def manifest_version() -> str:
    versions = {name: json.loads((ROOT / name).read_text(encoding="utf-8")).get("version") for name in MANIFESTS}
    assert len(set(versions.values())) == 1, versions
    return next(iter(versions.values()))


def test_plugin_manifests_agree_on_one_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+", manifest_version())


def test_the_dsh_bundle_declares_its_patch_its_row_and_the_line_it_is_written_for():
    """C9: DeepSeek Harness installs an npm package as a bundle only when it declares `dsh.bundle`, and judges it by
    `engines.dsh`; the version is the plugin's (the manifests above agree)."""
    manifest = json.loads((ROOT / ".dsh-plugin" / "package.json").read_text(encoding="utf-8"))
    assert manifest["name"] == dsh.PACKAGE and manifest["type"] == "module" and manifest["main"] == "index.js"
    assert manifest["dsh"] == {
        "manifestVersion": 1,
        "bundle": {"patch": "./cordis.patch.yml"},
        "client": {
            "platform": "web",
            "inject": ["@deepseek-ai/dsh-api-session-controller", "@deepseek-ai/dsh-client-ui-commands",
                       "@deepseek-ai/dsh-client-ui-conversation"],
        },
    }
    assert manifest["exports"]["."] == "./index.js" and manifest["exports"]["./client"] == "./client.js"
    assert "client.js" in manifest["files"] and (ROOT / ".dsh-plugin/client.js").is_file()
    assert manifest["engines"] == {"dsh": dsh.ENGINES}
    assert not manifest.get("dependencies") and not manifest.get("peerDependencies")  # nothing pnpm would fetch
    patch = (ROOT / ".dsh-plugin" / "cordis.patch.yml").read_text(encoding="utf-8")
    assert re.search(rf"(?m)^- insert:\n    - id: {dsh.PACKAGE}\n      name: {dsh.PACKAGE}$", patch), patch
    assert "!!js" not in patch.split("- id: synthesis-skills-dsh-skills")[0]  # the adapter's row is literal
    assert json.loads((ROOT / ".dsh-plugin" / "locale" / "en.json").read_text(encoding="utf-8"))["meta"]["title"]


def test_changelog_newest_entry_is_the_manifest_version():
    newest = re.search(r"^## \[?(\d+\.\d+\.\d+)\]?", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    assert newest and newest.group(1) == manifest_version(), (
        f"CHANGELOG's newest entry is {newest.group(1) if newest else 'missing'}; add one for {manifest_version()}")


def test_the_runtime_carries_the_manifest_version():
    """From 5.0.16 to 5.1.17 the runtime still said 5.0.15: running sessions were never told what a release
    changed, and a session start never moved the runtime forward, since both compare this number."""
    from synthesis import __version__
    assert __version__ == manifest_version(), f"synthesis/__init__.py says {__version__}; set {manifest_version()}"


def test_every_skill_header_loads_as_one_mapping():
    """Duplicate metadata keys made a packaged skill disappear from the DeepSeek model catalog."""
    from synthesis.yamlish import load_mapping
    for skill in SKILLS:
        header = re.match(r"---\n(.*?)\n---\n", skill.read_text(encoding="utf-8"), re.S)
        assert header, skill
        parsed = load_mapping(header.group(1), str(skill.relative_to(ROOT)))
        assert parsed.get("name") == skill.parent.name, skill


def test_skill_names_are_unique_and_match_their_folders():
    assert {folder: f["name"] for folder, f in FRONT.items() if f["name"] != folder} == {}
    names = [f["name"] for f in FRONT.values()]
    assert len(names) == len(set(names))


def test_every_dependency_resolves_to_a_skill_here():
    dangling = {folder: [d for d in f["depends_on"] if d not in FRONT] for folder, f in FRONT.items()}
    assert {k: v for k, v in dangling.items() if v} == {}


def test_every_skill_has_an_spdx_license_and_codex_metadata():
    assert {folder: f["license"] for folder, f in FRONT.items() if f["license"] not in LICENSES} == {}
    assert [s.parent.name for s in SKILLS if not (s.parent / "agents" / "openai.yaml").is_file()] == []


def test_the_readme_counts_the_skills_and_each_license_as_the_skills_declare_them():
    """The README said 45 and 25 while the skills declared 46 and 26 (found 2026-11-14): nothing held the numbers."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    said = {"CC0-1.0": re.search(r"\*\*\[CC0 1\.0\]\(LICENSE-CC0\)\*\*[^:]*:\s*(\d+)\s+skills", readme),
            "Apache-2.0": re.search(r"\*\*\[Apache 2\.0\]\(LICENSE-APACHE\)\*\*:\s*(\d+)\s+skills", readme)}
    declared = {key: sum(f["license"] == key for f in FRONT.values()) for key in LICENSES}
    assert {key: int(found.group(1)) if found else None for key, found in said.items()} == declared
    assert re.search(r"\bIt carries (\d+) skills\b", readme).group(1) == str(len(FRONT))


def test_muse_manifest_lists_every_skill():
    muse = json.loads((ROOT / ".muse-plugin" / "plugin.json").read_text(encoding="utf-8"))
    listed = {s["path"] for s in muse["capabilities"]["skills"]}
    assert listed == {f"skills/{s.parent.name}/SKILL.md" for s in SKILLS}


def test_codex_catalog_fits_even_its_fallback_budget():
    """Every skill under its synthesis-skills: name; the cost against Codex's 8,000-character
    fallback, the smallest budget it can apply when the model's window is unknown."""
    skills = [{"name": f"synthesis-skills:{folder}", "description": f["description"],
               "path": str(ROOT / "skills" / folder / "SKILL.md")} for folder, f in FRONT.items()]
    assert all(re.fullmatch(r"synthesis-skills:[a-z0-9-]+", s["name"]) for s in skills)
    cost, budget = doctor.catalog_cost(skills, None)
    assert cost <= budget, f"Codex catalog {cost} tokens over its {budget}-token fallback budget"


# ---- no personal paths -----------------------------------------------------------

# Placeholders and generic sample names; anything else after workspaces/ or a home folder reads as a real one.
PLACEHOLDER = (r"(?![<*$({]|[a-z]/|[A-Z][A-Z_-]*/|example|demo/|personal/|work/|user/|you/|me/|acme/|someone/"
               r"|site/|project/|repo/|team/|org/|client/|foo/|bar/|my[\w-]*/")
HOME_PATH = re.compile("/(?:Us" + r"ers|home)/" + PLACEHOLDER + r"|name/|alice/|bob/|person/|operator/|other/|runner/|test/)[\w.-]+/")
WORKSPACE_PATH = re.compile(r"workspaces/" + PLACEHOLDER + r")[\w.-]+/")


def personal_paths(files) -> dict:
    hits = {}
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        found = {m.group(0) for pattern in (HOME_PATH, WORKSPACE_PATH) for m in pattern.finditer(text)}
        if found:
            hits[str(path.relative_to(ROOT))] = sorted(found)
    return hits


def test_no_personal_paths_anywhere_in_the_repository():
    listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard"],
                            capture_output=True, text=True)
    files = [ROOT / f for f in listed.stdout.splitlines()] if listed.returncode == 0 else list(ROOT.rglob("*"))
    files = [f for f in files if f.is_file() and f.name != Path(__file__).name and ".git" not in f.parts]
    assert personal_paths(files) == {}


def test_the_personal_path_rule_catches_real_paths_and_spares_placeholders(tmp_path):
    sample = tmp_path / "x.md"
    sample.write_text("see /Us" + "ers/jdoe/workspaces/acme-corp/repo and ~/workspaces/jdoe/notes\n")
    ok = tmp_path / "ok.md"
    ok.write_text("~/workspaces/<workspace>/ai-knowledge-<workspace>/ and /Us" + "ers/<name>/x and $HOME/workspaces/*/\n")
    global ROOT
    old, ROOT = ROOT, tmp_path
    try:
        assert personal_paths([sample]) == {"x.md": ["/Us" + "ers/jdoe/", "workspaces/acme-corp/", "workspaces/jdoe/"]}
        assert personal_paths([ok]) == {}
    finally:
        ROOT = old


# ---- the names of the practices and the products ----------------------------------

# Written as names, each word capitalized, in a sentence as in a title (synthesis-content-framing, rule 10; 2026-12-24).
NAMES = ("engineering", "coding", "writing", "project management", "product management", "design", "work", "console")
NAME = re.compile(r"\bsynthesis((?:\s|#|>)+)(" + "|".join(name.replace(" ", r"\s+") for name in NAMES) + r")\b(?!-)", re.I)
THEN = re.compile(r"^CHANGELOG\.md$|(?:^|/)tests/|/archive/|/references/(?:preserved[\w-]*|coverage-map)\.md$")  # as it was written then; samples
SAID = "someone may want only the synthesis writing skills."  # a person's own words, quoted in a comment


def names_in_lowercase(root: Path, files) -> list:
    """Each place that writes one of these names as ordinary words: `<file>: <the words>`."""
    archive = root / "skills/synthesis-content-quality/tests/fixtures/editorial-archive-moves.json"
    kept = {item["to"] for item in json.loads(archive.read_text(encoding="utf-8"))["files"]} if archive.is_file() else set()
    found = []
    for name in sorted(files):
        if THEN.search(name) or name in kept:
            continue
        try:
            text = (root / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for m in NAME.finditer(text):
            quoted = SAID in " ".join(text[max(0, m.start() - 40):m.end() + 20].lower().split())
            if not quoted and not all(word[0].isupper() for word in ["Synthesis" if m.group(0)[0] == "S" else "s", *m.group(2).split()]):
                found.append(f"{name}: {' '.join(m.group(0).split())}")
    return found


def test_the_names_of_the_practices_and_products_are_written_as_names():
    listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True)
    if listed.returncode:
        pytest.skip("not a git checkout: the files are the ones git lists")
    assert names_in_lowercase(ROOT, listed.stdout.splitlines()) == []


def test_every_title_an_app_shows_is_written_as_a_name():
    """Codex's plugin and skill lists show these: 5.78.0 left five collections, the starter package and three skills out."""
    titles = {str(p.relative_to(ROOT)): re.findall(r'(?m)^\s*"?display_?[nN]ame"?:\s*"?([^"\n]+)', p.read_text(encoding="utf-8")) for p in [
        *ROOT.glob("skills/*/agents/openai.yaml"), *ROOT.glob("skills/synthesis-skills-manager/assets/*.json"), ROOT / ".codex-plugin/plugin.json"]}
    assert len(titles) > 70 and all(titles.values())
    small = {"a", "and", "for", "of", "the", "to"}
    assert [(name, t) for name, found in titles.items() for t in found if not t.startswith("Synthesis") or any(
        w[0].islower() and w not in small for w in t.split())] == []


def test_the_names_rule_finds_each_lowercase_form_and_spares_ordinary_words(tmp_path):
    files = {"a.md": "What synthesis coding is. Synthesis engineering began\nlater, and synthesis\nproject management.\n",
             "b.sh": "# One command for the synthesis\n# work system\n",
             "ok.md": "Synthesis Coding, Synthesis\nProject Management, a synthesis project, the synthesis skills, `synthesis worktree`, "
                      "synthesis-writing-craft, synthesis project-management records, the engineering of a synthesis.\n",
             "CHANGELOG.md": "synthesis writing\n", "skills/a/references/preserved.md": "synthesis writing\n",
             "skills/a/tests/test_a.py": "# synthesis writing\n",
             "c.py": '# "Someone may want only the synthesis writing skills. However, core\n'}
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert names_in_lowercase(tmp_path, files) == ["a.md: synthesis coding", "a.md: Synthesis engineering",
                                                   "a.md: synthesis project management", "b.sh: synthesis # work"]


def test_the_listings_and_the_readme_show_the_one_skills_symbol():
    """Codex shows a plugin's logo and composer icon from its `./assets/`, and OpenAI's plugin directory the starter
    package's: the same drawing, in the color of its field. Beside the name in the README it says nothing the name does
    not, so its alternative text is empty."""
    drawing, manager = (ROOT / "assets/synthesis-skills.svg").read_bytes(), ROOT / "skills/synthesis-skills-manager/assets"
    whole = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))["interface"]
    starter = json.loads((manager / "directory-package.json").read_text(encoding="utf-8"))["manifest"]["interface"]
    for listing in (whole, starter):
        assert listing["logo"] == listing["composerIcon"] == "./assets/synthesis-skills.svg"
        assert f'fill="{listing["brandColor"]}"'.encode() in drawing
    assert (manager / "directory-package/synthesis-skills.svg").read_bytes() == drawing
    assert '<img src="assets/synthesis-skills.svg" alt="" ' in (ROOT / "README.md").read_text(encoding="utf-8")


# ---- one YAML reader -------------------------------------------------------------

PYYAML = re.compile(r"^\s*(?:import\s+yaml\b|from\s+yaml\s+import\b)|importorskip\(\s*['\"]yaml['\"]|-c\s+['\"]import\s+yaml\b",
                    re.M)
OPTIONAL_PYYAML = {"tests/test_yamlish.py"}  # compares its readings with PyYAML's only where PyYAML is installed


def pyyaml_users(root: Path) -> list:
    """Code that needs PyYAML. Apple's /usr/bin/python3 has none and CI installs none, and a test
    that skips without it leaves its script untested: every YAML read goes through synthesis/yamlish.py."""
    files = [p for d in ("synthesis", "hooks", "skills", "tests") for p in (root / d).rglob("*")
             if p.suffix in (".py", ".sh") and "__pycache__" not in p.parts and p.name != Path(__file__).name]
    return sorted(p.relative_to(root).as_posix() for p in files if p.relative_to(root).as_posix() not in OPTIONAL_PYYAML
                  and PYYAML.search(p.read_text(encoding="utf-8", errors="replace")))


def test_nothing_needs_pyyaml():
    assert pyyaml_users(ROOT) == []


def test_the_yaml_rule_finds_pyyaml_and_spares_the_plugin_reader(tmp_path):
    files = {"skills/a/scripts/x.py": "try:\n    import yaml\nexcept ImportError:\n    pass\n",
             "skills/b/tests/test_b.py": 'yaml = pytest.importorskip("yaml")\n',
             "skills/c/scripts/install.sh": "python3 -c 'import yaml' || echo missing\n",
             "synthesis/y.py": "from yaml import safe_load\n",
             "skills/d/scripts/ok.py": "from synthesis import yamlish\nCONFIG = 'rules.yaml'  # import yaml files\n",
             "tests/test_yamlish.py": "    import yaml\n"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    assert pyyaml_users(tmp_path) == ["skills/a/scripts/x.py", "skills/b/tests/test_b.py",
                                      "skills/c/scripts/install.sh", "synthesis/y.py"]


# ---- fail-closed configs ship an example ------------------------------------------

HARD_STOP = re.compile(r"config[^\n]{0,120}missing[^\n]{0,120}STOP|engine refuses to run without it", re.I)
USER_CONFIG = re.compile(r"~/\.synthesis/[\w./-]+\.(?:json|ya?ml|toml)")


def missing_examples(skill_dirs) -> list:
    missing = []
    for skill in skill_dirs:
        text = "\n".join(p.read_text(encoding="utf-8") for p in skill.rglob("*.md"))
        if HARD_STOP.search(text) and USER_CONFIG.search(text):
            examples = [p for p in skill.rglob("*") if "example" in p.name.lower()
                        and p.suffix in (".json", ".yaml", ".yml", ".toml")]
            if not examples:
                missing.append(skill.name)
    return missing


def test_every_fail_closed_config_has_a_shipped_example():
    assert missing_examples([s.parent for s in SKILLS]) == []


def test_the_example_rule_finds_a_hard_stop_without_an_example(tmp_path):
    skill = tmp_path / "demo"
    skill.mkdir()
    (skill / "SKILL.md").write_text("Read ~/.synthesis/demo/config.json. If the config is missing, STOP.\n")
    assert missing_examples([skill]) == ["demo"]
    (skill / "config.example.json").write_text("{}\n")
    assert missing_examples([skill]) == []


# ---- every skill test is collected by `pytest tests/ skills/` ------------------------

def uncollected_tests(root: Path) -> list:
    """test_*.py under skills/ that `python -m pytest -q tests/ skills/` would not run: inside a
    folder pytest does not enter, excluded by pytest.ini, or sharing a file name with another test
    module outside a package (the default import mode can import only one of them)."""
    from fnmatch import fnmatch
    ini = (root / "pytest.ini").read_text(encoding="utf-8") if (root / "pytest.ini").is_file() else ""
    setting = lambda key: (re.search(rf"^{key}\s*=\s*(.+)$", ini, re.M) or [None, ""])[1].split()  # noqa: E731
    norecurse = setting("norecursedirs") or ["*.egg", ".*", "_darcs", "build", "CVS", "dist", "node_modules",
                                             "venv", "{arch}"]
    patterns = setting("python_files") or ["test_*.py", "*_test.py"]
    ignored = [a.split("=", 1)[1] for a in setting("addopts") if a.startswith("--ignore=")]
    tests = sorted(p for p in (root / "skills").rglob("test_*.py") if "__pycache__" not in p.parts)
    problems, modules = [], {}
    for path in tests:
        rel = path.relative_to(root).as_posix()
        hidden = [d for d in path.relative_to(root).parts[:-1] if any(fnmatch(d, n) for n in norecurse)]
        if hidden:
            problems.append(f"{rel}: inside {hidden[0]}/, which pytest does not enter")
        elif not any(fnmatch(path.name, n) for n in patterns) or any(rel.startswith(i) for i in ignored):
            problems.append(f"{rel}: excluded by pytest.ini")
    for path in tests + sorted((root / "tests").rglob("test_*.py")):
        if not (path.parent / "__init__.py").exists():
            modules.setdefault(path.name, []).append(path.relative_to(root).as_posix())
    problems += [f"{', '.join(paths)}: same module name {name}; rename all but one"
                 for name, paths in sorted(modules.items()) if len(paths) > 1]
    return problems


def test_every_skill_test_is_collected_by_the_ci_command():
    assert uncollected_tests(ROOT) == []


def test_the_collection_rule_finds_hidden_folders_and_shared_names(tmp_path):
    for rel in ("skills/a/scripts/test_x.py", "skills/b/.cache/test_y.py", "skills/c/tests/test_x.py",
                "skills/d/pkg/__init__.py", "skills/d/pkg/test_x.py", "tests/test_z.py", "skills/e/test_z.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("")
    assert uncollected_tests(tmp_path) == [
        "skills/b/.cache/test_y.py: inside .cache/, which pytest does not enter",
        "skills/a/scripts/test_x.py, skills/c/tests/test_x.py: same module name test_x.py; rename all but one",
        "skills/e/test_z.py, tests/test_z.py: same module name test_z.py; rename all but one"]


def bytecode_writers(root: Path) -> list:
    """Scripts that import one of their own modules (a sibling, or the plugin's synthesis package) before
    turning bytecode off. Run from an installed plugin, that import writes __pycache__ into it, and Muse,
    which verifies its bundle against its lock record, then refuses the whole plugin (4.102.1)."""
    import ast
    found = []
    for path in sorted(root.glob("skills/*/**/*.py")):  # every folder: a skill-root or helper-folder script ships too
        if path.name.startswith("test_") or "tests" in path.relative_to(root).parts:
            continue
        local = {p.stem for p in path.parent.glob("*.py")} | {"synthesis", "setup"}
        for statement in ast.parse(path.read_text(encoding="utf-8")).body:
            text = ast.unparse(statement)
            if "sys.dont_write_bytecode = True" in text:
                break
            if any(isinstance(n, ast.Import) and any(a.name.split(".")[0] in local for a in n.names)
                   or isinstance(n, ast.ImportFrom) and not n.level and (n.module or "").split(".")[0] in local
                   for n in ast.walk(statement)):
                found.append(f"{path.relative_to(root)}:{statement.lineno}")
                break
    return found


def test_no_script_writes_bytecode_into_an_installed_plugin():
    assert bytecode_writers(ROOT) == []


def test_the_bytecode_rule_finds_a_late_guard_and_spares_an_early_one(tmp_path):
    folder = tmp_path / "skills" / "a" / "scripts"
    folder.mkdir(parents=True)
    (folder / "helper.py").write_text("X = 1\n")
    (folder / "early.py").write_text("import sys\nsys.dont_write_bytecode = True\nimport helper\n")
    (folder / "late.py").write_text("import sys\nimport helper\nif __name__ == '__main__':\n    sys.dont_write_bytecode = True\n")
    (folder / "lazy.py").write_text("def f():\n    from synthesis import board\n")
    # Until 2026-10-07 only scripts/ was checked, and three scripts in other folders imported before the guard.
    helper = tmp_path / "skills" / "b" / "optional-helper"
    helper.mkdir(parents=True)
    (helper / "client.py").write_text("X = 1\n")
    (helper / "fetch.py").write_text("import sys\nimport client\n")
    (tmp_path / "skills" / "b" / "tests").mkdir()
    (tmp_path / "skills" / "b" / "tests" / "conftest.py").write_text("from synthesis import board\n")
    assert bytecode_writers(tmp_path) == ["skills/a/scripts/late.py:2", "skills/a/scripts/lazy.py:1",
                                          "skills/b/optional-helper/fetch.py:2"]


# ---- CI runs the local command's two folders, each in a job of its own ---------------

def unrun_core_tests(root: Path, halves: list) -> list:
    """Test files under tests/ that the halves' patterns do not run exactly once. pytest collects `test_*.py` and
    `*_test.py` and enters folders; a job's shell pattern takes one kind of name in one folder."""
    from fnmatch import fnmatch
    found = []
    for path in sorted((root / "tests").rglob("*.py")):
        if not (fnmatch(path.name, "test_*.py") or fnmatch(path.name, "*_test.py")):
            continue
        name = path.relative_to(root).as_posix()
        runs = [half for half in halves if path.parent == root / "tests" and fnmatch(name, half)]
        if len(runs) != 1:
            found.append(f"{name}: run by {len(runs)} of the jobs")
    return found


def unrun_skill_tests(root: Path, parts: list) -> list:
    """Skill folders the skills' patterns do not run exactly once, and test files under skills/ outside every skill
    folder, which a pattern that names folders never runs."""
    from fnmatch import fnmatch
    found = [f"{p.relative_to(root).as_posix()}: run by 0 of the jobs" for p in sorted((root / "skills").glob("*.py"))
             if fnmatch(p.name, "test_*.py") or fnmatch(p.name, "*_test.py")]
    for path in sorted(p for p in (root / "skills").iterdir() if p.is_dir()):
        runs = [part for part in parts if fnmatch(path.relative_to(root).as_posix(), part)]
        if len(runs) != 1:
            found.append(f"{path.relative_to(root).as_posix()}: run by {len(runs)} of the jobs")
    return found


def test_ci_runs_the_local_command_in_jobs_that_together_run_each_test_once():
    """The suite is run in twelve jobs for each system and Python: the core's tests in eight parts by file name, and the
    skills' in four by the skill's name. On 2026-11-12 the whole suite took 526 seconds on a macOS runner and one job
    was cancelled at the ten-minute limit with no test failing; run as two jobs, the core's tests took 6 minutes on one
    macOS runner and over 10 on a slower one beside it. On 2026-11-17 the second of two halves of 5.24.0's core tests
    was cancelled at the limit on every macOS runner, and the skills' job once; on 2026-12-02 one of four parts was,
    on Apple's Python on GitHub's runner. Together the jobs run what `python3 -m pytest -q tests/ skills/` runs, each
    test file once. Where a self-hosted Mac takes the macOS groups, the tests that need a sandbox of their own run in
    a job of their own instead, the one job that names the whole of it and runs only them (the tests of the
    need-sandbox job, below)."""
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    parts = re.findall(r'"([^"]+)"', re.search(r"^\s+part: \[(.+)\]$", workflow, re.M).group(1))
    core, skills = [p for p in parts if p.startswith("tests/")], [p for p in parts if p.startswith("skills/")]
    assert core and skills and len(core) + len(skills) == len(parts) == len(set(parts))
    assert "run: python -m pytest -q ${{ matrix.part }}\n" in workflow
    # Named by the job that runs only the sandbox tests, once for each of its Pythons.
    assert workflow.count(f"run: {SANDBOX_RUN}\n") == len(sandbox_job_pythons()) == 2
    assert list((ROOT / "tests").glob("test_*.py")) and unrun_core_tests(ROOT, core) == []
    assert unrun_skill_tests(ROOT, skills) == []
    from fnmatch import fnmatchcase
    from string import ascii_lowercase
    for letter in ascii_lowercase:
        assert sum(fnmatchcase(f"skills/synthesis-{letter}-example", part) for part in skills) == 1, letter
    oses = re.findall(r"[\w.-]+", re.search(r"^\s+os: \[(.+)\]$", workflow, re.M).group(1))
    pythons = re.findall(r"[\w.]+", re.search(r"^\s+python: \[(.+)\]$", workflow, re.M).group(1))
    excluded = set(re.findall(r'- os: ([\w.-]+)\n\s+python: "?([\w.]+)"?', workflow))
    assert "include:" not in workflow  # an entry added to the matrix by hand runs only the parts it names
    assert {(o, p) for o in oses for p in pythons} - excluded == {  # A5 (2026-11-17): the newest Python on both systems,
        ("ubuntu-latest", "3.12"), ("ubuntu-latest", "3.15"), ("macos-latest", "3.15"), ("macos-latest", "apple")}  # 3.12 on Linux, Apple's 3.9 on macOS


def test_the_skills_split_rule_finds_a_folder_no_job_runs_one_two_run_and_a_loose_test_file(tmp_path):
    for rel in ("skills/synthesis-alpha/tests/test_a.py", "skills/synthesis-zeta/test_z.py", "skills/other/test_o.py",
                "skills/test_loose.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("")
    parts = ["skills/synthesis-[a-l]*", "skills/synthesis-[m-z]*"]
    unrun = ["skills/test_loose.py: run by 0 of the jobs", "skills/other: run by 0 of the jobs"]
    assert unrun_skill_tests(tmp_path, parts) == unrun
    assert unrun_skill_tests(tmp_path, parts + ["skills/synthesis-a*"]) == unrun + ["skills/synthesis-alpha: run by 2 of the jobs"]


def test_the_split_rule_finds_a_file_no_job_runs_and_one_that_two_run(tmp_path):
    """pytest collects `*_test.py` as well as `test_*.py`, and enters folders; a job's shell pattern does neither.
    A file of either kind ran when the suite was run whole and in no job of CI (a review of 5.8.1)."""
    for rel in ("tests/test_alpha.py", "tests/test_zeta.py", "tests/alpha_test.py", "tests/sub/test_beta.py",
                "tests/sub/gamma_test.py", "tests/helper.py", "tests/conftest.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("")
    halves = ["tests/test_[a-g]*.py", "tests/test_[h-z]*.py"]
    unrun = ["tests/alpha_test.py: run by 0 of the jobs", "tests/sub/gamma_test.py: run by 0 of the jobs",
             "tests/sub/test_beta.py: run by 0 of the jobs"]
    assert unrun_core_tests(tmp_path, halves) == unrun
    assert unrun_core_tests(tmp_path, halves + ["tests/test_a*.py"]) == unrun + ["tests/test_alpha.py: run by 2 of the jobs"]


# ---- A listed maintainer's own macOS jobs run on a self-hosted Mac; the file is routing, never a control --------------

CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
SELF_HOSTED_MAC = ["self-hosted", "macOS", "ARM64"]


def ci_workflow() -> dict:
    from synthesis.yamlish import load
    return load(CI_WORKFLOW.read_text(encoding="utf-8"), source=str(CI_WORKFLOW))


_GH_TOKEN = re.compile(r"\s*(?:('(?:[^']|'')*')|(==|!=|&&|\|\||[!(),])|([A-Za-z_][\w-]*(?:\.[A-Za-z_][\w-]*)*))")


def github_expression(text: str, contexts: dict):
    """The value GitHub gives `${{ ... }}`, for the part of its expression language the workflow's routing uses:
    'strings', true, false, null, property paths, ( ), !, ==, !=, && and ||, and the functions contains and fromJSON.
    Read as GitHub reads them: && and || give one of their operands, strings compare ignoring case, a missing property
    is null, values of different types compare as numbers, and an array equals only itself. Every operand is evaluated,
    so an expression that works only when GitHub skips one fails here. Anything else raises."""
    body = text.strip()
    assert body.startswith("${{") and body.endswith("}}"), body
    body, tokens, at = body[3:-2], [], 0
    while body[at:].strip():
        match = _GH_TOKEN.match(body, at)
        if not match:
            raise ValueError(f"no reading of {body[at:at + 40]!r}")
        string, operator, name = match.groups()
        tokens.append(("str", string[1:-1].replace("''", "'")) if string is not None
                      else ("op", operator) if operator is not None else ("name", name))
        at = match.end()
    tokens.append(("end", ""))
    pos = 0

    def take(kind: str, value: str = ""):
        nonlocal pos
        token = tokens[pos]
        if token[0] != kind or (value and token[1] != value):
            raise ValueError(f"expected {value or kind}, found {token[1]!r}")
        pos += 1
        return token[1]

    def truthy(value) -> bool:
        return value not in (None, False, "", 0)

    def number(value) -> float:
        if value is None or isinstance(value, (bool, int, float)):
            return float(value or 0)
        if isinstance(value, str):
            try:
                return float(value) if value.strip() else 0.0
            except ValueError:
                return float("nan")
        return float("nan")

    def equal(a, b) -> bool:
        if isinstance(a, str) and isinstance(b, str):
            return a.casefold() == b.casefold()
        if isinstance(a, (list, dict)) or isinstance(b, (list, dict)):
            return a is b
        return a == b if type(a) is type(b) else number(a) == number(b)

    def call(name: str, args: list):
        if name.lower() == "fromjson" and len(args) == 1 and isinstance(args[0], str):
            return json.loads(args[0])
        if name.lower() == "contains" and len(args) == 2:
            search, item = args
            if isinstance(search, list):
                return any(equal(element, item) for element in search)
            if isinstance(search, str) and isinstance(item, str):
                return item.casefold() in search.casefold()
        raise ValueError(f"no reading of {name}{tuple(args)!r}")

    def primary():
        kind, value = tokens[pos]
        if kind == "str":
            return take("str")
        if (kind, value) == ("op", "("):
            take("op", "(")
            inner = either()
            take("op", ")")
            return inner
        name = take("name")
        if tokens[pos] == ("op", "("):
            take("op", "(")
            args = [] if tokens[pos] == ("op", ")") else [either()]
            while tokens[pos] == ("op", ","):
                take("op", ",")
                args.append(either())
            take("op", ")")
            return call(name, args)
        if name in ("true", "false", "null"):
            return {"true": True, "false": False, "null": None}[name]
        found = contexts
        for part in name.split("."):
            found = found.get(part) if isinstance(found, dict) else None
        return found

    def unary():
        if tokens[pos] == ("op", "!"):
            take("op", "!")
            return not truthy(unary())
        return primary()

    def comparison():
        left = unary()
        if tokens[pos] in (("op", "=="), ("op", "!=")):
            operator = take("op")
            right = unary()
            return equal(left, right) == (operator == "==")
        return left

    def both():
        left = comparison()
        while tokens[pos] == ("op", "&&"):
            take("op", "&&")
            right = comparison()
            left = right if truthy(left) else left
        return left

    def either():
        left = both()
        while tokens[pos] == ("op", "||"):
            take("op", "||")
            right = both()
            left = left if truthy(left) else right
        return left

    value = either()
    take("end")
    return value


def test_the_expression_reader_reads_as_github_does():
    contexts = {"a": {"b": "Text", "list": ["x"]}, "vars": {}}
    assert github_expression("${{ a.b == 'text' }}", contexts) is True                 # strings ignore case
    assert github_expression("${{ a.missing.deeper }}", contexts) is None              # a missing property is null
    assert github_expression("${{ a.missing == 'owner/repo' }}", contexts) is False
    assert github_expression("${{ 'x' && a.b || 'other' }}", contexts) == "Text"       # an operand, not a boolean
    assert github_expression("${{ '' && a.b || 'other' }}", contexts) == "other"
    assert github_expression("${{ contains(a.list, 'X') && !contains(a.list, 'y') }}", contexts) is True
    assert github_expression("${{ fromJSON(vars.LIST || '[\"q\"]') }}", contexts) == ["q"]
    assert github_expression("${{ a.b == 'It''s' }}", contexts) is False
    for unread in ("${{ a.b > 1 }}", "${{ format('{0}', a.b) }}", "${{ a.b == }}"):
        with pytest.raises(ValueError):
            github_expression(unread, contexts)


def a_run(*, os: str = "macos-latest", event: str = "pull_request", head="org/repo", actor: str = "maintainer",
          again: str = "", listed='["maintainer"]', part: str = "skills/synthesis-[b-d]*") -> dict:
    """What GitHub tells a job of a run started by `actor`, this attempt of it by `again` (a re-run), from a pull
    request whose code is on `head` (None: GitHub sent no pull request payload) or from a push."""
    github = {"event_name": event, "actor": actor, "triggering_actor": again or actor, "repository": "org/repo",
              "event": {"pull_request": {"head": {"repo": {"full_name": head}}}} if event == "pull_request" and head else {}}
    variables = {} if listed is None else {"SELF_HOSTED_MAC_SKILL_ACTORS": listed}
    return {"matrix": {"os": os, "part": part}, "github": github, "vars": variables}


def route(**run):
    """Where the test job of that run runs."""
    return github_expression(ci_workflow()["jobs"]["test"]["runs-on"], a_run(**run))


def sandbox_job_runs(**run) -> bool:
    """Whether the need-sandbox job of that run runs. GitHub gives a job's `if` no matrix."""
    contexts = {name: value for name, value in a_run(**run).items() if name != "matrix"}
    return github_expression(ci_workflow()["jobs"]["need-sandbox"]["if"], contexts) not in (None, False, "", 0)


ROUTES = [
    ("a listed maintainer's push to main or v5", dict(event="push", head=None), SELF_HOSTED_MAC),
    ("a listed maintainer's pull request from a branch of this repository", {}, SELF_HOSTED_MAC),
    ("logins compare ignoring case, as GitHub's do", dict(actor="Maintainer"), SELF_HOSTED_MAC),
    ("a Linux job of that same run", dict(os="ubuntu-latest"), "ubuntu-latest"),
    ("the maintainer's own fork is still a fork", dict(head="maintainer/repo"), "macos-latest"),
    ("a fork's pull request, whose payload GitHub documents as empty", dict(head=None), "macos-latest"),
    ("a pull request by someone the list does not name", dict(actor="collaborator"), "macos-latest"),
    ("the maintainer re-running a run someone else started", dict(actor="collaborator", again="maintainer"), "macos-latest"),
    ("someone else re-running the maintainer's run", dict(again="collaborator"), "macos-latest"),
    ("no variable set", dict(event="push", head=None, listed=None), "macos-latest"),
    ("an empty variable", dict(event="push", head=None, listed=""), "macos-latest"),
    ("an empty list", dict(event="push", head=None, listed="[]"), "macos-latest"),
]


@pytest.mark.parametrize("why, run, runs_on", ROUTES)
def test_only_a_listed_maintainers_own_macos_jobs_are_routed_to_a_self_hosted_mac(why, run, runs_on):
    """Routing only, never a control: a pull request can rewrite the workflow, so what keeps other people's code off
    the Mac lives in the repository's settings and on the Mac. The routing keeps to the rule that what anyone else
    relies on runs on GitHub's machines: a job goes to the self-hosted Mac only when the repository variable
    SELF_HOSTED_MAC_SKILL_ACTORS names both the person who started the run and the person who started this attempt of it,
    and the code is this repository's own (a push, or a pull request from one of its branches)."""
    for part in ("skills/synthesis-[b-d]*", "tests/test_[a-c]*.py"):  # a skills' group and a core group alike
        assert route(**{**run, "part": part}) == runs_on, (why, part)


def test_every_macos_part_uses_the_headless_mac_and_no_linux_part_does():
    """Until 2026-12-22 only the skills' groups went to the Mac and the core's stayed on GitHub's: that day
    GitHub cancelled ten of fourteen hosted macOS jobs of one run that had waited 70 to 96 minutes for a machine, the
    third such loss in two days, with no test failing. The routing names no part, so a new one goes with the rest."""
    parts = ci_workflow()["jobs"]["test"]["strategy"]["matrix"]["part"]
    assert sum(part.startswith("tests/") for part in parts) == 8 and sum(part.startswith("skills/") for part in parts) == 4
    for part in [*parts, "tests/test_new_part*.py", "skills/new-part"]:
        assert route(part=part) == SELF_HOSTED_MAC, part
        assert route(part=part, os="ubuntu-latest") == "ubuntu-latest", part
    assert "matrix.part" not in ci_workflow()["jobs"]["test"]["runs-on"]


def test_a_malformed_list_of_maintainers_fails_the_run_instead_of_routing_it():
    with pytest.raises(ValueError):
        route(listed="maintainer")
    with pytest.raises(ValueError):
        sandbox_job_runs(listed="maintainer")


# ---- On a self-hosted Mac the runner is inside a sandbox: what cannot run there runs on GitHub's Mac in the same run ---

@pytest.mark.parametrize("why, run, runs_on", ROUTES)
def test_the_need_sandbox_job_runs_exactly_when_the_macos_groups_go_to_the_mac(why, run, runs_on):
    """The job's `if` and the groups' runs-on are two expressions, since GitHub gives a job's `if` no matrix. They agree
    for every run the routing is tested with and for every group, so the tests a job on the Mac leaves out
    always have a job that runs them in the same run, and no job runs them twice where the groups stay on GitHub's."""
    on_the_mac = route(**{**run, "os": "macos-latest"}) == SELF_HOSTED_MAC
    assert sandbox_job_runs(**run) == on_the_mac, why
    for part in ci_workflow()["jobs"]["test"]["strategy"]["matrix"]["part"]:
        assert (route(**{**run, "os": "macos-latest", "part": part}) == SELF_HOSTED_MAC) == on_the_mac, (why, part)


def sandbox_job_pythons() -> list:
    """The Pythons the need-sandbox job runs its tests on, in order, read from its steps: the one setup-python installs,
    and Apple's from the step that puts it first on PATH."""
    current, ran = None, []
    for step in ci_workflow()["jobs"]["need-sandbox"]["steps"]:
        if step.get("uses", "").startswith("actions/setup-python@"):
            current = step["with"]["python-version"]
        elif step.get("name", "").startswith("Apple's /usr/bin/python3"):
            current = "apple"
        elif "-m pytest" in step.get("run", ""):
            ran.append(current)
    return ran


# What that job runs, once for each of its Pythons: the files that name the fixture, and a skill that does whole.
SANDBOX_FILES = r"grep -rl --include='*.py' need_sandbox tests skills | sed -E 's|^(skills/[^/]+)/.*|\1|' | sort -u"
SANDBOX_RUN = f"python -m pytest -q $({SANDBOX_FILES})"


def test_the_sandbox_jobs_line_finds_each_file_that_names_the_fixture_and_a_skill_whole(tmp_path):
    """It loaded every test there is to run 71: over a third of its time on GitHub's Intel Mac, where one run then ended at
    the job's limit (2026-12-26). A skill is loaded whole, since its conftest.py can ask for its tests."""
    for name, text in {"tests/test_one.py": "def test_a(need_sandbox): pass", "tests/test_two.py": "def test_b(): pass",
                       "skills/x/tests/conftest.py": "def worker(need_sandbox): pass", "skills/x/tests/test_x.py": "def test_c(worker): pass",
                       "skills/y/test_y.py": "def test_d(): pass", "tests/notes.md": "need_sandbox"}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    found = subprocess.run(["/bin/sh", "-c", SANDBOX_FILES], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert found.stdout.split() == ["skills/x", "tests/test_one.py"], found


def test_each_test_runs_once_for_each_system_and_python_wherever_the_macos_groups_run():
    """A self-hosted Mac's runner is inside the operating system's sandbox, and the system starts no second sandbox
    inside a first (2026-12-20, the three groups run inside it: 46 tests that ask for `need_sandbox` could not start and
    four more skipped themselves). A job there leaves those tests out (SYNTHESIS_SANDBOX_TESTS=elsewhere) and the
    need-sandbox job runs only them (=only) on GitHub's Mac, on each Python the macOS groups run on. Counted here for
    every system, Python and part, with the groups on the Mac and on GitHub's machines: a test that needs a sandbox
    of its own runs once, as every other test does in its part's job. Since 2026-12-22 the core's groups go to the
    Mac with the skills', so the job looks in tests/ as well as skills/."""
    jobs = ci_workflow()["jobs"]
    matrix, extra = jobs["test"]["strategy"]["matrix"], jobs["need-sandbox"]
    left_out = {(entry["os"], entry["python"]) for entry in matrix["exclude"]}
    pairs = [(o, p) for o in matrix["os"] for p in matrix["python"] if (o, p) not in left_out]
    group, = [step for step in jobs["test"]["steps"] if "python -m pytest" in step.get("run", "")]
    said = {where: github_expression(group["env"]["SYNTHESIS_SANDBOX_TESTS"], {"runner": {"environment": where}})
            for where in ("self-hosted", "github-hosted")}
    assert said == {"self-hosted": "elsewhere", "github-hosted": ""}
    for only in (step for step in extra["steps"] if "-m pytest" in step.get("run", "")):
        assert only["run"] == SANDBOX_RUN
        assert only["env"] == {"SYNTHESIS_REQUIRE_SANDBOX": "1", "SYNTHESIS_SANDBOX_TESTS": "only"}
    assert all(part.startswith(("tests/", "skills/")) for part in matrix["part"])
    assert extra["runs-on"] == "macos-26-intel" and extra["timeout-minutes"] == 10  # never a Mac whose sandbox holds the run, nor a kind GitHub runs out of
    assert sum("SYNTHESIS_SANDBOX_TESTS" in str(step) for job in jobs.values() for step in job["steps"]) == 3
    for why, run in (("on the Mac", dict(event="push", head=None)), ("on GitHub's machines", dict(event="push", head=None, listed="[]"))):
        runs = sandbox_job_runs(**run)
        assert runs == (why == "on the Mac")
        for os_name, python in pairs:
            for part in matrix["part"]:
                in_its_part = route(os=os_name, part=part, **run) != SELF_HOSTED_MAC  # on the Mac the job says `elsewhere`
                in_the_job = sandbox_job_pythons().count(python) if runs and os_name == "macos-latest" else 0
                assert in_its_part + in_the_job == 1, (why, os_name, python, part)


def test_the_need_sandbox_job_sets_each_python_up_as_the_groups_jobs_do_and_fetches_nothing_else():
    """One job, so a run needs one of GitHub's Macs: as one job for each Python, 31 of 85 found none (2026-12-21 to 23)."""
    jobs = ci_workflow()["jobs"]
    mine, theirs = jobs["need-sandbox"]["steps"], jobs["test"]["steps"]

    def steps(of: list, mark: str) -> list:
        return [s for s in of if mark in s.get("uses", "") + s.get("name", "")]
    assert steps(mine, "actions/checkout@") == steps(theirs, "actions/checkout@")
    (setup,), (groups,) = steps(mine, "actions/setup-python@"), steps(theirs, "actions/setup-python@")
    assert setup["uses"] == groups["uses"] and "if" not in setup  # GitHub's machine always
    (apple,), (groups_apple,) = steps(mine, "Apple's /usr/bin/python3"), steps(theirs, "Apple's /usr/bin/python3")
    floor, = steps(theirs, "The test runner, with a floor")
    assert apple["run"] == groups_apple["run"]
    assert [s["run"] for s in steps(mine, "The test runner, with a floor")] == [floor["run"]] * 2
    assert len(mine) == 7  # no Chrome and no connector packages: no test it runs needs either
    matrix = jobs["test"]["strategy"]["matrix"]
    left_out = {(entry["os"], entry["python"]) for entry in matrix["exclude"]}
    assert "strategy" not in jobs["need-sandbox"]
    assert sandbox_job_pythons() == [p for p in matrix["python"] if ("macos-latest", p) not in left_out]


def test_the_sandbox_jobs_second_python_runs_whatever_became_of_the_first():
    """Both Pythons share a job, so a test that fails on the first must not hide what the second says; and what runs on
    Apple's Python runs only once that Python is the one first on PATH."""
    steps = ci_workflow()["jobs"]["need-sandbox"]["steps"]
    at = next(i for i, step in enumerate(steps) if step.get("id") == "apple")
    assert steps[at]["name"].startswith("Apple's /usr/bin/python3") and all("if" not in step for step in steps[:at])
    assert [step["if"] for step in steps[at:]] == ["${{ !cancelled() }}"] + ["${{ !cancelled() && steps.apple.outcome == 'success' }}"] * 2


@pytest.mark.parametrize("result, on_the_mac, passes", [
    ("success", True, True), ("skipped", False, True), ("skipped", True, False), ("failure", True, False),
    ("cancelled", True, False), ("failure", False, False),
    ("success", False, True),  # an attempt that sent the groups to the Mac ran them, and this one sends them to GitHub's
])
def test_the_gate_fails_an_attempt_that_sends_a_group_to_the_mac_with_no_job_running_the_sandbox_tests(result, on_the_mac, passes):
    """A re-run of the failed jobs alone leaves a skipped job skipped. After the variable changes, such a re-run can send
    a group to the Mac, which leaves the sandbox tests out, while the job that runs them stays skipped from the first
    attempt. The one required check then fails, and running every job again puts it right."""
    gate = ci_workflow()["jobs"]["ci"]
    assert gate["needs"] == ["test", "need-sandbox"] and gate["if"] == "always()"
    assert gate["steps"][0]["run"] == 'test "${{ needs.test.result }}" = success' and len(gate["steps"]) == 2
    expression = re.fullmatch(r'test "(\$\{\{.+\}\})" = true', gate["steps"][1]["run"], re.S).group(1)
    contexts = a_run(event="push", head=None, listed='["maintainer"]' if on_the_mac else "[]")
    contexts["needs"] = {"test": {"result": "success"}, "need-sandbox": {"result": result}}
    assert sandbox_job_runs(event="push", head=None, listed='["maintainer"]' if on_the_mac else "[]") is on_the_mac
    assert github_expression(expression, contexts) is passes


SPLIT_SUITE = '''import pytest


@pytest.fixture
def worker(need_sandbox):  # a skill's own fixture that asks for it, as local messaging's does
    return "confined"


def test_plain():
    pass


def test_asks_for_it(need_sandbox):
    pass


def test_through_a_fixture_of_its_own(worker):
    assert worker == "confined"


@pytest.mark.parametrize("case", ["one", "two"])
def test_each_case(need_sandbox, case):
    pass


def test_flags(headless_shell_flags):
    print("flags:", headless_shell_flags)
'''
KERNEL_SAYS = {True: "is inside a sandbox", False: "is in no sandbox"}


def split_suite(tmp_path, *more, prefix=(), **settings) -> tuple:
    """What pytest prints, and its exit code, for a small suite under a copy of the repository's conftest, run with the
    settings given and none of their kind from the shell: a plain test, the browser's flags, and four tests that ask
    for `need_sandbox`, one of them through a fixture of its own."""
    (tmp_path / "conftest.py").write_text((ROOT / "conftest.py").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "test_split.py").write_text(SPLIT_SUITE, encoding="utf-8")
    unset = ("SYNTHESIS_SANDBOX_TESTS", "SYNTHESIS_REQUIRE_SANDBOX", "RUNNER_ENVIRONMENT", "PYTEST_ADDOPTS")
    env = {**{name: value for name, value in os.environ.items() if name not in unset}, **settings, "PYTHONPATH": str(ROOT)}
    done = subprocess.run([*prefix, sys.executable, "-B", "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", *more, str(tmp_path)],
                          cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    return done.stdout + done.stderr, done.returncode


def test_the_two_settings_split_a_suite_so_that_each_test_runs_in_exactly_one_job(tmp_path):
    """`only` keeps the tests that ask for `need_sandbox`, through a fixture of their own too, and `elsewhere` keeps every
    other test: between them every test once. Unset, the local command runs them all, as it did."""
    def collected(**settings) -> set:
        said, code = split_suite(tmp_path, "--collect-only", **settings)
        assert code == 0, said
        return {line.split("::", 1)[1] for line in said.splitlines() if "::" in line}
    every, only, elsewhere = collected(), collected(SYNTHESIS_SANDBOX_TESTS="only"), collected(SYNTHESIS_SANDBOX_TESTS="elsewhere")
    assert only == {"test_asks_for_it", "test_through_a_fixture_of_its_own", "test_each_case[one]", "test_each_case[two]"}
    assert elsewhere == {"test_plain", "test_flags"}
    assert only | elsewhere == every and not only & elsewhere and len(every) == 6


def test_a_run_that_leaves_tests_to_another_job_says_how_many_and_what_the_kernel_answers(tmp_path):
    """The last lines of a job's log are the receipt: how many tests it left to the other job, or ran alone, and whether
    the kernel says the run is inside a sandbox. The local command, which sets nothing, prints as it did."""
    from synthesis import sandbox
    kernel = KERNEL_SAYS.get(sandbox.in_sandbox(), "cannot be asked about a sandbox")
    said, code = split_suite(tmp_path, SYNTHESIS_SANDBOX_TESTS="elsewhere")
    assert code == 0 and f"sandbox tests: 4 left to the job that runs only them; the kernel says this run {kernel}\n" in said, said
    assert "2 passed, 4 deselected" in said
    said, code = split_suite(tmp_path, SYNTHESIS_SANDBOX_TESTS="only")
    assert code == 0 and f"sandbox tests: only these 4 run here; the kernel says this run {kernel}\n" in said, said
    assert ("4 skipped, 2 deselected" if sandbox.in_sandbox() is True else "4 passed, 2 deselected") in said
    said, code = split_suite(tmp_path)
    assert code == 0 and "sandbox tests:" not in said and "deselected" not in said, said


def test_a_test_the_other_job_would_not_load_stops_the_run_that_would_leave_it_out(tmp_path):
    """That job finds its files by the fixture's name. A test that takes it through a fixture of another file would run in
    neither job, with nothing said. In a skill it is loaded: a skill that names the fixture is loaded whole."""
    borrows = "from test_split import worker  # noqa: F401\n\n\ndef test_borrowed(worker%s):\n    pass\n"
    (tmp_path / "test_borrows.py").write_text(borrows % "", encoding="utf-8")
    said, code = split_suite(tmp_path, SYNTHESIS_SANDBOX_TESTS="elsewhere")
    assert code == 4 and "no job would run test_borrows.py::test_borrowed" in said and "passed" not in said, said
    (tmp_path / "test_borrows.py").write_text(borrows % ", need_sandbox", encoding="utf-8")
    tests = tmp_path / "skills" / "example" / "tests"
    tests.mkdir(parents=True)
    (tests / "conftest.py").write_text("import pytest\n\n\n@pytest.fixture\ndef cell(need_sandbox):\n    pass\n", encoding="utf-8")
    (tests / "test_example.py").write_text("def test_in_a_cell(cell):\n    pass\n", encoding="utf-8")
    said, code = split_suite(tmp_path, SYNTHESIS_SANDBOX_TESTS="elsewhere")
    assert code == 0 and "sandbox tests: 6 left to the job that runs only them" in said and "2 passed, 6 deselected" in said, said


def test_a_setting_the_split_does_not_know_stops_the_run_before_any_test(tmp_path):
    said, code = split_suite(tmp_path, SYNTHESIS_SANDBOX_TESTS="some")
    assert code == 4 and "SYNTHESIS_SANDBOX_TESTS is 'some'" in said and "passed" not in said, said


@pytest.mark.skipif(sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists(), reason="macOS Seatbelt")
def test_inside_a_real_sandbox_the_kernels_answer_decides_the_skips_the_failures_and_the_browsers_flag(tmp_path, need_sandbox):
    """The same suite outside a sandbox and inside one this test starts. Outside, nothing changes. Inside, the tests that
    need a sandbox of their own skip, or fail where CI requires the sandbox, and never pass unrun; the browser is given
    --no-sandbox, except on one of GitHub's machines; and a job that leaves the sandbox tests elsewhere passes."""
    inside = ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)"]
    said, code = split_suite(tmp_path)
    assert code == 0 and "flags: []" in said and "6 passed" in said, said
    said, code = split_suite(tmp_path, prefix=inside)
    assert code == 0 and "flags: ['--no-sandbox']" in said and "2 passed, 4 skipped" in said, said
    said, code = split_suite(tmp_path, prefix=inside, SYNTHESIS_REQUIRE_SANDBOX="1")
    assert code == 1 and "2 passed, 4 errors" in said, said
    assert "SYNTHESIS_REQUIRE_SANDBOX=1 but this run is already inside a sandbox" in said
    said, code = split_suite(tmp_path, prefix=inside, RUNNER_ENVIRONMENT="github-hosted")
    assert code == 0 and "flags: []" in said and "flags: ['--no-sandbox']" not in said, said
    said, code = split_suite(tmp_path, prefix=inside, SYNTHESIS_SANDBOX_TESTS="elsewhere", SYNTHESIS_REQUIRE_SANDBOX="1")
    assert code == 0 and "2 passed, 4 deselected" in said, said
    assert "sandbox tests: 4 left to the job that runs only them; the kernel says this run is inside a sandbox\n" in said


def test_every_start_of_the_headless_shell_takes_the_flags_the_kernels_answer_decides():
    """Chrome's headless shell starts a sandbox of its own, which the system refuses inside another: on 2026-12-20 all 17
    browser tests failed inside a self-hosted runner's ('sandbox initialization failed: Operation not permitted'). The
    root conftest's `headless_shell_flags` gives --no-sandbox only where the kernel says the run is inside a sandbox, and
    never on one of GitHub's machines. Every test that starts the shell passes those flags, and none names the flag."""
    rule = '["--no-sandbox"] if in_a_sandbox() is True and os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted" else []'
    assert (ROOT / "conftest.py").read_text(encoding="utf-8").count("--no-sandbox") == 2 and rule in (ROOT / "conftest.py").read_text(encoding="utf-8")
    this, starts = Path(__file__).resolve(), []
    for path in sorted([*(ROOT / "tests").rglob("*.py"), *(ROOT / "skills").rglob("*.py")]):
        text = path.read_text(encoding="utf-8")
        if path.resolve() == this:
            continue
        assert "--no-sandbox" not in text, path
        if '"--headless"' in text:
            assert len(re.findall(r'"--headless", \*(?:flags|headless_shell_flags),', text)) == text.count('"--headless"'), path
            assert "headless_shell_flags" in text, path
            starts.append(path.relative_to(ROOT).as_posix())
    assert starts and all(Path(name).name.startswith("test_") for name in starts), starts


def test_no_test_reads_for_itself_that_the_system_refused_its_sandbox():
    """Six tests once skipped themselves on the system's refusal ("sandbox_apply: Operation not permitted"), whatever
    SYNTHESIS_REQUIRE_SANDBOX said: on a self-hosted Mac four of them were lost with no failure. They ask for
    `need_sandbox` now, the one name a job can leave to another, and a test that starts a sandbox without asking fails
    there instead of skipping."""
    this = Path(__file__).resolve()
    for path in sorted([*(ROOT / "tests").rglob("*.py"), *(ROOT / "skills").rglob("*.py")]):
        if path.resolve() != this and (path.name.startswith("test_") or path.name.endswith("_test.py") or path.name == "conftest.py"):
            assert "sandbox_apply" not in path.read_text(encoding="utf-8"), path


def test_ci_jobs_get_a_token_that_only_reads_no_secret_and_no_base_branch_trigger():
    """A job on a self-hosted Mac runs on someone's own machine. The token GitHub gives every job reads the repository
    and nothing more, no job asks for one of its own or for a secret, and checkout leaves no token in .git/config for a
    test or a later job there to find. No workflow starts on pull_request_target or workflow_run: those run with the
    base branch's rights, which a fork's code would then hold on whatever runner it reached."""
    workflow, text = ci_workflow(), CI_WORKFLOW.read_text(encoding="utf-8")
    assert workflow["permissions"] == {"contents": "read"}
    assert all("permissions" not in job for job in workflow["jobs"].values())
    assert set(workflow["on"]) == {"pull_request", "push"} and "secrets." not in text
    for path in sorted((ROOT / ".github" / "workflows").glob("*.y*ml")):
        assert not re.search(r"pull_request_target|workflow_run", path.read_text(encoding="utf-8")), path.name
    checkouts = [step for job in workflow["jobs"].values() for step in job.get("steps", [])
                 if str(step.get("uses", "")).startswith("actions/checkout@")]
    assert checkouts and all(step.get("with", {}).get("persist-credentials") is False for step in checkouts)
    assert workflow["jobs"]["ci"]["runs-on"] == "ubuntu-latest"


def test_the_release_candidate_push_checks_out_its_event_commit():
    workflow = ci_workflow()
    assert "hardening/public-release" in workflow["on"]["push"]["branches"]
    steps = workflow["jobs"]["test"]["steps"]
    checkout, = [step for step in steps if str(step.get("uses", "")).startswith("actions/checkout@")]
    assert "ref" not in checkout.get("with", {})


def test_a_new_push_to_a_pull_request_cancels_its_run_and_a_push_to_main_runs_whole():
    """A self-hosted Mac would otherwise work through every superseded run of a pull request before the newest."""
    concurrency = ci_workflow()["concurrency"]
    assert concurrency["cancel-in-progress"] is True
    group = concurrency["group"]
    assert "github.event_name == 'pull_request'" in group and "github.event.pull_request.number" in group
    assert group.rstrip("} ").endswith("|| github.run_id")  # each push to main or v5 is a group of its own


def self_hosted_step() -> dict:
    steps = [step for step in ci_workflow()["jobs"]["test"]["steps"] if step.get("if") == "runner.environment == 'self-hosted'"]
    assert len(steps) == 1
    return steps[0]


def test_on_a_self_hosted_mac_a_job_uses_the_macs_own_python_in_an_environment_home_and_path_of_its_own():
    """setup-python cannot serve a self-hosted Mac: its macOS builds install with `sudo installer` into
    /Library/Frameworks, and the runner there is no administrator. So the job uses the Mac's own Python: python.org's
    framework build, which is what setup-python installs on GitHub's macOS machines, and Apple's /usr/bin/python3, in a
    virtual environment in RUNNER_TEMP, which the runner empties after the job. HOME is a folder there too, and
    stand-ins for osascript, say, afplay and open come first on PATH, so no test speaks, posts a notification or opens
    an app on the Mac. All of it comes before anything installs a package. Never Homebrew's Python: its sys.base_prefix
    is a link (opt/python@3.13) to the Cellar the loader reads, so the local-messaging sandbox, which may read only
    under sys.base_prefix, cannot start it, and every sandbox test failed (2026-11-17, Homebrew's 3.13.16)."""
    steps = ci_workflow()["jobs"]["test"]["steps"]
    setup = next(step for step in steps if str(step.get("uses", "")).startswith("actions/setup-python@"))
    assert setup["if"] == "matrix.python != 'apple' && runner.environment == 'github-hosted'"
    own = self_hosted_step()
    assert own["env"] == {"PYTHON_VERSION": "${{ matrix.python }}"}
    for needed in ("/Library/Frameworks/Python.framework/Versions/$PYTHON_VERSION/bin/python$PYTHON_VERSION",
                   "/usr/bin/python3", '-m venv "$RUNNER_TEMP/venv"', 'echo "$RUNNER_TEMP/venv/bin" >> "$GITHUB_PATH"',
                   'echo "HOME=$RUNNER_TEMP/home" >> "$GITHUB_ENV"', "for name in osascript say afplay open"):
        assert needed in own["run"], needed
    assert "homebrew" not in own["run"].lower()
    installs = [i for i, step in enumerate(steps) if "pip install" in str(step.get("run", ""))]
    assert installs and steps.index(own) < min(installs)


def test_the_self_hosted_step_refuses_a_python_the_mac_lacks_and_puts_nothing_on_path(tmp_path):
    env = {"PATH": "/usr/bin:/bin", "PYTHON_VERSION": "0.0", "RUNNER_TEMP": str(tmp_path), "HOME": str(tmp_path),
           "GITHUB_PATH": str(tmp_path / "github-path"), "GITHUB_ENV": str(tmp_path / "github-env")}
    done = subprocess.run(["bash", "-e", "-c", self_hosted_step()["run"]], env=env, capture_output=True, text=True)
    assert done.returncode == 1 and "::error::This runner has no Python 0.0" in done.stdout
    assert not (tmp_path / "github-path").exists() and not (tmp_path / "venv").exists()


def test_ci_installs_the_connector_lock_only_where_its_packages_are_used():
    from fnmatch import fnmatchcase

    job = ci_workflow()["jobs"]["test"]
    step = next(step for step in job["steps"] if "--require-hashes --no-deps" in str(step.get("run", "")))
    consumers = ["skills/synthesis-kb-distribution", "skills/synthesis-inbox-cleanup", "tests/test_yamlish.py"]
    parts = job["strategy"]["matrix"]["part"]
    condition = "${{ " + step["if"] + " }}"
    for path in consumers:
        assert (ROOT / path).exists() and sum(fnmatchcase(path, part) for part in parts) == 1
    for python in job["strategy"]["matrix"]["python"]:
        for part in parts:
            needed = python != "apple" and any(fnmatchcase(path, part) for path in consumers)
            runs = github_expression(condition, {"matrix": {"python": python, "part": part}})
            assert runs == needed, (python, part)
    assert "SYNTHESIS_REQUIRE_FASTMCP=1" in step["run"]


def test_ci_runs_the_supported_deepseek_engine_in_one_hosted_job():
    from fnmatch import fnmatchcase
    from itertools import product

    job = ci_workflow()["jobs"]["test"]
    steps = job["steps"]
    node, = [step for step in steps if step.get("id") == "deepseek_node"]
    setup, = [step for step in steps if "SYNTHESIS_TEST_DSH_RUNTIME" in step.get("run", "")]
    run, = [step for step in steps if "python -m pytest" in step.get("run", "")]
    assert steps.index(node) < steps.index(setup) < steps.index(run)
    assert re.fullmatch(r"actions/setup-node@[a-f0-9]{40}", node["uses"])
    assert node["with"] == {"node-version": "24", "package-manager-cache": False}
    assert setup["if"] == "steps.deepseek_node.outcome == 'success'"
    matrix = job["strategy"]["matrix"]
    owner, = [part for part in matrix["part"] if fnmatchcase("tests/test_dsh_adapter.py", part)]
    selected = [(os_name, python, part) for os_name, python, part in product(matrix["os"], matrix["python"], matrix["part"])
                if github_expression("${{ " + node["if"] + " }}",
                                     {"matrix": {"os": os_name, "python": python, "part": part}})]
    assert selected == [("ubuntu-latest", "3.12", owner)]
    assert 'ci --ignore-scripts --engine-strict' in setup["run"] and '>> "$GITHUB_ENV"' in setup["run"]
    # where that Node was set up, the engine tests fail instead of skipping without the packages (tests/test_dsh_adapter.py)
    assert run["env"]["SYNTHESIS_REQUIRE_DSH_RUNTIME"] == "${{ steps.deepseek_node.outcome == 'success' && '1' || '' }}"

    fixture = ROOT / "tests" / "fixtures" / "deepseek-compaction"
    manifest = json.loads((fixture / "package.json").read_text(encoding="utf-8"))
    packages = json.loads((fixture / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    assert manifest["private"] is True and manifest["dependencies"] == packages[""]["dependencies"]
    assert manifest["dependencies"]["@deepseek-ai/dsh-agent-loop"] == dsh.FLOOR
    for path, package in packages.items():
        if path:
            assert package["resolved"].startswith("https://registry.npmjs.org/") and package["integrity"].startswith("sha512-"), path


def test_only_the_skills_parts_fetch_chrome_and_a_runner_that_provides_it_is_not_made_to():
    """The browser tests are all in skills' folders, so only those four parts fetch Chrome's headless shell (about 90 MB
    each time); a self-hosted runner that already provides one, in its own environment, is not made to fetch another."""
    chrome = next(step for step in ci_workflow()["jobs"]["test"]["steps"] if "@puppeteer/browsers" in str(step.get("run", "")))
    assert chrome["if"] == "startsWith(matrix.part, 'skills/')"
    assert chrome["run"].startswith('if [ -x "${SYNTHESIS_TEST_CHROMIUM:-}" ]; then')
    this = Path(__file__).resolve()
    core = [p.name for p in sorted((ROOT / "tests").rglob("*.py")) if p.resolve() != this
            and "SYNTHESIS_TEST_CHROMIUM" in p.read_text(encoding="utf-8")]
    assert core == []  # a core test that needs the browser would run in a part that never fetches it


def test_the_browser_installer_is_one_exact_version_in_ci_and_in_the_local_command():
    """npx runs the newest @puppeteer/browsers on every run unless the command names a version. On 2026-12-02 npm
    published 3.3.1 at 08:22:07 UTC, and three skills jobs that fetched it 88 seconds later failed on npm's 404 before
    its tarball was served; unnamed, CI also runs whatever was published last. The CI step and the local command in
    AGENTS.md name one exact version, the same in both."""
    exact = r"npx --yes @puppeteer/browsers@(\d+\.\d+\.\d+) install chrome-headless-shell@stable "
    chrome = next(step for step in ci_workflow()["jobs"]["test"]["steps"] if "@puppeteer/browsers" in str(step.get("run", "")))
    ci, local = re.findall(exact, chrome["run"]), re.findall(exact, (ROOT / "AGENTS.md").read_text(encoding="utf-8"))
    assert chrome["run"].count("@puppeteer/browsers") == len(ci) == 1 and local == ci


# ---- No call passes a limit or flags to re by position -----------------------------

def positional_re_limits(root: Path) -> list:
    """Calls such as `re.split(pattern, text, 1)`. Python 3.13 deprecates passing `maxsplit`, `count` or `flags` to
    `re.split`, `re.sub` and `re.subn` by position, and a later Python will refuse it. On 2026-11-12 the core held
    three such calls: silent under 3.12, where the suite is run by hand, and a warning at every use under 3.13.
    This reads the source, so it holds under every Python. It reads the repository's own code: the files at its
    root and under the four folders that hold code, not a virtual environment or a build folder beside them."""
    import ast
    most = {"split": 2, "sub": 3, "subn": 3}
    found = []
    own = [*root.glob("*.py"), *(path for folder in ("synthesis", "hooks", "skills", "tests")
                                 for path in (root / folder).rglob("*.py"))]
    for path in sorted(own):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "re" and len(node.args) > most.get(node.func.attr, len(node.args))):
                found.append(f"{path.relative_to(root).as_posix()}:{node.lineno}")
    return found


def test_no_call_passes_a_limit_or_flags_to_re_by_position():
    assert positional_re_limits(ROOT) == []


def test_the_re_rule_finds_a_positional_limit_and_spares_a_named_one(tmp_path):
    (tmp_path / "skills" / "a").mkdir(parents=True)
    (tmp_path / "skills" / "a" / "x.py").write_text(
        "import re\n"
        "re.split(r',', text, 1)\n"              # maxsplit by position
        "re.split(r',', text, maxsplit=1)\n"
        "re.sub(r'a', 'b', text, 1)\n"           # count by position
        "re.sub(r'a', 'b', text, count=1)\n"
        "re.subn(r'a', 'b', text, 0, re.I)\n"    # count and flags by position
        "re.split(r',', text)\n"
        "text.split(',', 1)\n"                   # a string's own split takes its limit by position
        "re.findall(r'a', text, re.I)\n")        # and flags are findall's third argument, by position, as before
    for other in (".venv/y.py", "venv/lib/python3.12/site-packages/pkg/z.py", "build/lib/w.py"):  # not the repository's own
        (tmp_path / other).parent.mkdir(parents=True)
        (tmp_path / other).write_text("import re\nre.split(r',', text, 1)\n")
    (tmp_path / "conftest.py").write_text("import re\nre.sub(r'a', 'b', text, 2)\n")  # a file at the root is
    assert positional_re_limits(tmp_path) == ["conftest.py:2", "skills/a/x.py:2", "skills/a/x.py:4", "skills/a/x.py:6"]


# ---- A deprecated call in the core fails its test on the Python that deprecates it --------

def test_a_deprecation_met_in_the_core_fails_the_test_and_one_met_elsewhere_does_not(request):
    """`pytest.ini` turns a DeprecationWarning raised for a line of the core into an error. The three positional
    limits above warned under Python 3.13 at every use, in a summary at the end of a run that nobody read."""
    import sys
    import warnings
    if request.config.getoption("pythonwarnings") or sys.warnoptions:
        pytest.skip("this run was told how to treat warnings (-W or PYTHONWARNINGS), which outranks or reshapes pytest.ini")
    with pytest.raises(DeprecationWarning):
        warnings.warn_explicit("refused by a later Python", DeprecationWarning, "synthesis/guards.py", 1, module="synthesis.guards")
    with warnings.catch_warnings(record=True) as seen:
        warnings.warn_explicit("another project's to fix", DeprecationWarning, "elsewhere.py", 1, module="elsewhere")
    assert [str(w.message) for w in seen] == ["another project's to fix"]


# A script that imports the runtime at its top says so in one line when the runtime is not there (2026-11-13: run from
# a copy with no `synthesis/` beside it, as a package of skills without the runtime would hold them, two rituals'
# scripts ended in a traceback, even for `--help`). The connector's `corpus.py` is one of them: it is imported, not run,
# and the start that imports it ends the same way, in one line and exit 2.


def bare_runtime_imports(root: Path = ROOT) -> list:
    import ast
    found = []
    for path in sorted(root.glob("skills/**/*.py")):
        name = path.relative_to(root).as_posix()
        if "/tests/" in name or path.name.startswith("test_"):
            continue
        text = path.read_text(encoding="utf-8")
        for node in ast.parse(text).body:  # top-level statements only: a function's own import fails where it is called
            for inner in node.body if isinstance(node, ast.Try) else [node]:
                names = [inner.module or ""] if isinstance(inner, ast.ImportFrom) else [a.name for a in inner.names] if isinstance(inner, ast.Import) else []
                said = "".join(ast.get_source_segment(text, handler) or "" for handler in getattr(node, "handlers", []))
                if any(n == "synthesis" or n.startswith("synthesis.") for n in names) and not ("the synthesis runtime" in said and "sys.exit(2)" in said):
                    found.append(f"{name}:{inner.lineno}")  # bare, or behind a guard that does not say so and exit 2
    return found


def test_no_script_imports_the_runtime_bare_at_its_top():
    assert bare_runtime_imports() == []


@pytest.mark.parametrize("script", ["skills/synthesis-daily-rituals/scripts/decay_sweep.py",
                                    "skills/synthesis-kb-distribution/scripts/build_plugin.py",
                                    "skills/synthesis-kb-distribution/scripts/connector/kb_connector/corpus.py"])
def test_a_script_that_needs_the_runtime_says_so_in_a_line_when_it_is_not_there(script, tmp_path):
    alone = tmp_path / script  # a copy with no `synthesis/` anywhere above it
    alone.parent.mkdir(parents=True)
    alone.write_text((ROOT / script).read_text(encoding="utf-8"), encoding="utf-8")
    import sys
    ran = subprocess.run([sys.executable, "-I", str(alone), "--help"], capture_output=True, text=True, cwd=tmp_path,
                         env={"PATH": "/usr/bin:/bin", "SYNTHESIS_HOME": str(tmp_path / "none"), "HOME": str(tmp_path)})
    assert ran.returncode == 2 and "Traceback" not in ran.stderr and len(ran.stderr.strip().splitlines()) == 1
    assert "needs the synthesis runtime, which cannot be imported" in ran.stderr and alone.name in ran.stderr
    assert "the installed synthesis-skills plugin or a checkout of it" in ran.stderr  # release.py and setup.py run from a checkout


def test_a_runtime_that_is_there_and_fails_as_it_loads_keeps_its_traceback(tmp_path):
    """A review, 2026-11-13: the guard caught every error, so a runtime broken in itself was reported as one that is
    not there, with advice that could not help and no traceback to find the fault by."""
    script = "skills/synthesis-daily-rituals/scripts/decay_sweep.py"
    alone = tmp_path / script
    alone.parent.mkdir(parents=True)
    alone.write_text((ROOT / script).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "synthesis").mkdir()
    (tmp_path / "synthesis" / "__init__.py").write_text("raise RuntimeError('broken in itself')\n", encoding="utf-8")
    (tmp_path / "synthesis" / "rituals.py").write_text("", encoding="utf-8")  # the module the script looks for to find its runtime
    import sys
    ran = subprocess.run([sys.executable, "-I", str(alone), "--help"], capture_output=True, text=True, cwd=tmp_path,
                         env={"PATH": "/usr/bin:/bin", "SYNTHESIS_HOME": str(tmp_path / "none"), "HOME": str(tmp_path)})
    assert ran.returncode == 1 and "Traceback" in ran.stderr and "RuntimeError: broken in itself" in ran.stderr


def test_the_rule_finds_an_import_at_the_top_and_spares_one_that_is_guarded_or_inside_a_function(tmp_path):
    scripts = tmp_path / "skills" / "probe" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "bare.py").write_text("import sys\nfrom synthesis import paths\n", encoding="utf-8")
    (scripts / "whole.py").write_text("import synthesis.paths\n", encoding="utf-8")
    (scripts / "guarded.py").write_text("import sys\ntry:\n    from synthesis import paths\nexcept ImportError as exc:\n"
                                        "    print(f'{__file__} needs the synthesis runtime ({exc})', file=sys.stderr)\n    sys.exit(2)\n", encoding="utf-8")
    (scripts / "silent.py").write_text("import sys\ntry:\n    from synthesis import paths\nexcept ImportError:\n    sys.exit(2)\n", encoding="utf-8")
    (scripts / "late.py").write_text("def run():\n    from synthesis import paths\n    return paths\n", encoding="utf-8")
    (scripts / "test_probe.py").write_text("from synthesis import paths\n", encoding="utf-8")
    assert bare_runtime_imports(tmp_path) == ["skills/probe/scripts/bare.py:2", "skills/probe/scripts/silent.py:3", "skills/probe/scripts/whole.py:1"]


def twice_bound(source: str, defs_only: bool = False) -> list:
    """The names a module binds more than once at its top: a function, a class or an assignment. With `defs_only`,
    a function or a class, at the top and in each class's body, where the stubs of an overload and a property's
    setter share a name by design."""
    import ast
    import collections
    names = collections.Counter()

    def by_design(node) -> bool:
        return any(ast.unparse(mark).split(".")[-1] in ("overload", "setter", "getter", "deleter") for mark in node.decorator_list)

    def read(body, within=""):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names[within + node.name] += not (defs_only and by_design(node))
                if defs_only and isinstance(node, ast.ClassDef):
                    read(node.body, f"{within}{node.name}.")
            elif not defs_only and isinstance(node, (ast.Assign, ast.AnnAssign)):
                for target in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                    names.update(leaf.id for leaf in ast.walk(target) if isinstance(leaf, ast.Name))
    read(ast.parse(source).body)
    return sorted(name for name, count in names.items() if count > 1)


def test_no_core_module_binds_a_name_twice_at_its_top():
    """2026-11-13: a helper was given the name of an older one further down the same file, twice in one day (a
    function, then a pattern). The later one won without a word, and each was found only because tests of something
    else failed: 48 of them the first time, 286 the second."""
    assert twice_bound("A = 1\n\n\ndef f():\n    A = 2\n\n\nA = 3\n") == ["A"]
    assert twice_bound("def f():\n    pass\n\n\nclass f:\n    pass\n") == ["f"]
    assert twice_bound("A, B = 1, 2\nC: int = 3\ntry:\n    import x\nexcept ImportError:\n    x = None\n") == []
    for path in sorted((ROOT / "synthesis").glob("*.py")):
        assert twice_bound(path.read_text(encoding="utf-8")) == [], path.name


def test_no_python_file_defines_a_function_or_a_class_twice_at_its_top():
    """2026-11-13, the same day: renaming a helper in a new test file gave two functions one name. A second
    definition replaces the first without a word, and a test function defined twice never runs. Every Python file is
    read for functions and classes; assigning a name again is ordinary in a script and a test (ten files do), so the
    whole rule stays the core's."""
    assert twice_bound("def test_a():\n    pass\n\n\ndef test_a():\n    pass\n", defs_only=True) == ["test_a"]
    assert twice_bound("SPEC = 1\nSPEC = 2\n\n\ndef f():\n    pass\n", defs_only=True) == []
    # a review, 2026-11-13: two methods of one name in a test class were missed, and an overload was taken for a copy
    assert twice_bound("class TestA:\n    def test_a(self):\n        pass\n\n    def test_a(self):\n        pass\n", defs_only=True) == ["TestA.test_a"]
    assert twice_bound("from typing import overload\n\n\n@overload\ndef f(a: int) -> int: ...\n@overload\ndef f(a: str) -> str: ...\ndef f(a):\n    return a\n", defs_only=True) == []
    assert twice_bound("class A:\n    @property\n    def x(self):\n        return 1\n\n    @x.setter\n    def x(self, value):\n        pass\n", defs_only=True) == []
    assert twice_bound("import typing\n\n\n@typing.overload\ndef f(a: int) -> int: ...\ndef f(a):\n    return a\n\n\ndef f(a):\n    return a\n", defs_only=True) == ["f"]
    files = [p for p in sorted(ROOT.rglob("*.py")) if not any(part.startswith(".") for part in p.relative_to(ROOT).parts)]
    assert len(files) > 200
    assert {str(p.relative_to(ROOT)): found for p in files if (found := twice_bound(p.read_text(encoding="utf-8"), defs_only=True))} == {}


# ---- every skill is in exactly one collection ------------------------------------------------

# A release publishes five collections beside the whole set (plan item 12.1, ruled 2026-11-14), the core carrying the
# whole set's guard (ruling C8, 2026-11-20). A skill names its own in its frontmatter, as `metadata.category`; the skills manager's collections file
# lists the collections, and names under `awaiting_room` the collection of a skill whose SKILL.md has no room for that
# line under 8,000 bytes. A skill depends only on its own collection or the core. The core is a plugin of its own,
# installed in a folder of its own, so a dependency that a skill's scripts load from beside it is in its own collection.
COLLECTIONS = ROOT / "skills" / "synthesis-skills-manager" / "assets" / "collections.json"


def categories(skill_md: Path) -> list:
    """Every collection the frontmatter's `metadata` names as `category`; a list, or the key twice, names several."""
    match = re.match(r"---\n(.*?)\n---\n", skill_md.read_text(encoding="utf-8"), re.S)
    meta = re.search(r"^metadata:[ \t]*\n((?:[ \t]+\S.*(?:\n|$))*)", match.group(1) if match else "", re.M)
    return [name.strip().strip("\"'") for value in re.findall(r"^[ \t]+category:(.*)$", meta.group(1) if meta else "", re.M)
            for name in value.strip().strip("[]").split(",") if name.strip()]


def collection_problems(root: Path, spec: dict) -> list:
    """Each skill under root that names no collection, more than one, or one the file does not list; and each
    dependency outside the skill's own collection and the core, or outside its own when its scripts load it."""
    skills, waiting = sorted(root.glob("skills/*/SKILL.md")), spec.get("awaiting_room", {})
    named = {s.parent.name: categories(s) + ([waiting[s.parent.name]] if s.parent.name in waiting else []) for s in skills}
    problems = [f"{name}: in {' and '.join(found) or 'no collection'}" for name, found in named.items()
                if len(found) != 1 or found[0] not in spec["collections"]]
    home = {name: found[0] for name, found in named.items() if len(found) == 1}
    for skill in skills:
        name = skill.parent.name
        code = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(skill.parent.rglob("*"))
                         if p.suffix in (".py", ".sh") and "tests" not in p.relative_to(skill.parent).parts
                         and not p.name.startswith("test_"))
        for need in frontmatter(skill)["depends_on"]:
            loaded = bool(re.search(rf"(?<![\w-]){re.escape(need)}(?![\w-])", code))
            if home.get(need) not in {home.get(name)} | (set() if loaded else {spec["core"]}):
                problems.append(f"{name} ({home.get(name)}) depends on {need} ({home.get(need)})"
                                + (", which its scripts load from beside it" if loaded else ""))
    return problems


def test_every_skill_is_in_exactly_one_collection_and_depends_only_on_its_own_or_the_core():
    assert collection_problems(ROOT, json.loads(COLLECTIONS.read_text(encoding="utf-8"))) == []


def test_a_skill_waits_for_room_only_while_its_skill_md_has_none():
    """Never trimmed to fit (docs/skill-format.md, rule 3): a SKILL.md that cannot take its line keeps its words, and
    the collections file names its collection until a reorganization makes room; then this fails, and the line moves."""
    waiting = json.loads(COLLECTIONS.read_text(encoding="utf-8")).get("awaiting_room", {})
    sizes = {name: len((ROOT / "skills" / name / "SKILL.md").read_bytes()) for name in waiting}
    assert {name: size for name, size in sizes.items() if size + len(f"  category: {waiting[name]}\n") <= 8000} == {}, (
        "these SKILL.md files have room for their category line now: write it in their metadata and take them off "
        "awaiting_room")


def test_the_collection_rules_find_none_two_unknown_and_a_dependency_out_of_bounds(tmp_path):
    spec = {"core": "core", "collections": {"core": {}, "writing": {}, "engineering": {}},
            "awaiting_room": {"waits": "writing", "doubled": "writing"}}

    def skill(name, meta="", depends="[]", script=""):
        folder = tmp_path / "skills" / name
        (folder / "scripts").mkdir(parents=True)
        (folder / "SKILL.md").write_text(f"---\nname: {name}\ndepends_on: {depends}\nmetadata:\n  format: v5\n{meta}---\n")
        (folder / "scripts" / "run.py").write_text(script)
    skill("base", "  category: core\n")
    skill("plain", "  category: writing\n", '["base"]')  # on the core: allowed
    skill("quoted", '  category: "writing"\n')
    skill("waits")  # its collection is in awaiting_room: allowed
    skill("none")
    skill("both", "  category: [writing, engineering]\n")
    skill("twice", "  category: writing\n  category: writing\n")
    skill("unknown", "  category: design\n")
    skill("doubled", "  category: writing\n")  # named in its metadata and in awaiting_room
    skill("crossing", "  category: engineering\n", '["plain"]')
    skill("loader", "  category: writing\n", '["base"]', 'ENGINE = Path(__file__).parents[2] / "base"\n')
    skill("tested", "  category: writing\n", '["base"]')
    (tmp_path / "skills" / "tested" / "scripts" / "test_run.py").write_text('import base  # a test loads nothing\n')
    assert collection_problems(tmp_path, spec) == [
        "both: in writing and engineering", "doubled: in writing and writing", "none: in no collection",
        "twice: in writing and writing", "unknown: in design", "crossing (engineering) depends on plain (writing)",
        "loader (writing) depends on base (core), which its scripts load from beside it"]


# ---- A guard module reads a Python file's text only as Python reads it (H17) -------------------------------------

# Python decodes a source file as its byte-order mark or coding declaration says, so a guard reader that read one as
# UTF-8 was shown something other than the code Python runs. `guards._python_text` reads a Python file's text as Python
# does. Every other way a guard module opens a file to read it is listed here, by the function that opens it, with what
# it opens. A new opening, or another count, fails until a Python file's text is read with _python_text, or the
# file is listed here with what it is.
GUARD_MODULES = ("guards", "sandbox", "hook", "paths", "worktree", "gitrun")  # gitrun: the one way the judging path runs git
OPENERS = frozenset({"_code_of", "_marked", "_regular", "open", "fdopen", "read_text", "read_bytes", "open_code", "FileIO", "getline",
                     "getlines", "mmap", "ZipFile"})
AS_PYTHON = frozenset({"guards._python_text", "guards._as_python"})  # the one reader of a Python file's text, and its decoding
NOT_PYTHON = {
    "guards._acts_outside": ({"_code_of": 3}, "a Lua file Hammerspoon runs; the program file of an interpreter other than Python; "
                                              "a program run by its path, for its #! line (a Python one's text is _python_text's)"),
    "guards._as_run": ({"_regular": 1}, "a program's first bytes, for its #! line"),
    "guards._blob_now": ({"_regular": 1}, "the exact bytes of a Git blob, including binary files, for its object ID"),
    "guards._calendar_reads": ({"open": 1}, "a session's transcript"),
    "guards._catalog_dates": ({"open": 1}, "a catalog's text (H1-F8's)"),
    "guards._checkout": ({"open": 2}, "a worktree's .git file and its commondir"),
    "guards._code_of": ({"_marked": 1}, "a script's bytes, as a shell reads them"),
    "guards._collected": ({"_code_of": 1}, "a doctest text document, before inspecting its Python examples"),
    "guards._compiled": ({"_regular": 1}, "a program's first four bytes, its magic number"),
    "guards._curl_config": ({"_code_of": 1}, "curl's config file"),
    "guards._docker_reads": ({"_regular": 1}, "docker's own configuration and the named context's, JSON"),
    "guards._follows": ({"_regular": 1}, "a workspace's YAML, JSON or TOML settings"),
    "guards._git_config": ({"_regular": 1}, "a git config file"),
    "guards._git_scopes": ({"_code_of": 2}, "a worktree's .git file and its commondir"),
    "guards._grant_release": ({"_regular": 1}, "the plugin's manifest"),
    "guards._guests_given": ({"read_text": 2}, "the guard's record of calendar writes"),
    "guards._harness_copy": ({"open": 1}, "a program's bytes, for their digest"),
    "guards._http_body": ({"_code_of": 2}, "a body curl or an HTTP client sends from a file"),
    "guards._installed": ({"_regular": 1}, "a launcher's first bytes"),
    "guards._launcher": ({"read_text": 1}, "a launcher the runtime wrote"),
    "guards._holds_work": ({"_regular": 1}, "a work copy's `.git` file, which names its repository"),
    "guards._make_text": ({"_code_of": 1, "_regular": 1}, "Makefiles, their includes and bounded file reads"),
    "guards._marked": ({"_regular": 1}, "the bytes _code_of and _python_text read, each as its kind of file is read"),
    "guards._mcp_calls": ({"_code_of": 2}, "a body an HTTP client reads on its input; the program file of an interpreter other "
                                           "than Python"),
    "guards._module_path_is_synthesis": ({"_regular": 2}, "a synthesis package's files, compared byte for byte with the guard's own"),
    "guards._named_files": ({"_regular": 1}, "each file a command names, for its digest"),
    "guards._osa_files": ({"_code_of": 1}, "an AppleScript or JavaScript file osascript runs"),
    "guards._osa_source": ({"_code_of": 1}, "an AppleScript or JavaScript file osascript runs"),
    "guards._over_read_limit": ({"_marked": 1}, "the original byte count of a regular file"),
    "guards._own_hold": ({"open": 1}, "the holds ledger's reader, the release's own, its bytes compiled as Python reads them"),
    "guards._piped": ({"_code_of": 1}, "what cat sends down a pipe to a program other than Python"),
    "guards._posted_bodies": ({"_code_of": 1}, "a body a program posts from a file"),
    "guards._proof_of": ({"read_bytes": 1}, "each of synthesis's own files, for its digest"),
    "guards._published_head": ({"read_text": 1}, "the guard's record of a deploy"),
    "guards._pytest_ini": ({"_code_of": 1}, "pytest configuration in INI format"),
    "guards._pytest_read": ({"_regular": 1, "_code_of": 1}, "pytest configuration and plain text doctest documents"),
    "guards._read_only_scripts": ({"open": 1}, "the release's own page readers, their bytes parsed as Python reads them"),
    "guards._recipe": ({"_code_of": 2}, "a makefile, and a package.json"),
    "guards._record_deploys": ({"read_bytes": 2}, "the guard's record of a deploy"),
    "guards._regular": ({"open": 1}, "the file every reader names, opened without waiting"),
    "guards._scanned_folders": ({"_code_of": 1}, "a workspace's repos.yaml"),
    "guards._script_file": ({"_regular": 2}, "a shell script, as the shell reads it"),
    "guards._self_grant": ({"_code_of": 1, "_regular": 2}, "a shell script it runs, marked as it stands; a script's #! line; "
                           "a shell script's first byte"),
    "guards._settings_given": ({"_regular": 1}, "a settings file Claude Code is handed"),
    "guards._settings_map": ({"_regular": 1}, "the home folder's .zshenv"),
    "guards._sha256": ({"open": 1}, "a file's bytes, for their digest"),
    "guards._shared_tabs": ({"open": 1}, "a session's transcript"),
    "guards._synthesis_own": ({"open": 1}, "synthesis's own module, its bytes parsed as Python reads them"),
    "guards._tail": ({"open": 1}, "a session's transcript"),
    "guards._toml_table": ({"_code_of": 1}, "a project or runner configuration in TOML format"),
    "guards._tox_config": ({"_code_of": 1}, "tox configuration in INI, CFG or TOML format"),
    "guards._unread": ({"_code_of": 1}, "the script of a program other than Python"),
    "guards._unread_answer": ({"_code_of": 2}, "the scripts a line runs, searched for the name of a sealed folder"),
    "guards._no_way_inside": ({"_code_of": 1}, "the scripts a line runs, searched for a program Claude Code's sandbox stops"),
    "guards._walk": ({"_code_of": 2}, "a script a shell sources; what a program other than Python reads on its input"),
    "guards.check_deploy": ({"read_text": 1}, "the guard's record of a deploy"),
    "guards.check_travel": ({"open": 2}, "the principal's preferences; the travel check's reader, the release's own, its bytes "
                                         "compiled as Python reads them"),
    "sandbox._commands": ({"read_bytes": 1}, "a launch agent's plist"),
    "sandbox._delete": ({"read_bytes": 1}, "a file the sandbox's broker deletes, kept to put back"),
    "sandbox._files": ({"read_bytes": 1}, "a folder's files, kept to compare"),
    "sandbox._outranked": ({"read_bytes": 1, "read_text": 1}, "a managed preferences plist, and a settings drop-in's JSON"),
    "sandbox._script": ({"fdopen": 1, "open": 1}, "a script a hook, an MCP server or a launch agent runs, as the shell reads it; "
                                                  "a Python one's text also through guards._as_python"),
    "sandbox.codex_config": ({"read_text": 1}, "Codex's config.toml"),
    "sandbox.judge": ({"read_text": 2}, "an administrator file and its staged copy"),
    "sandbox.managed_hooks_hold": ({"read_text": 1}, "Codex's managed requirements TOML"),
    "hook._upgrade_note": ({"read_text": 1}, "the upgrade log"),
    "paths._folder": ({"open": 1}, "a folder synthesis writes in, opened to write in it"),
    "paths._into": ({"open": 2}, "a folder in an open one, never through a link"),
    "paths.append": ({"open": 2}, "a log or a lock of synthesis's own, opened to add to it"),
    "paths.remove_tree": ({"open": 1}, "a folder synthesis takes away, opened to empty it"),
    "paths._policy_ledger": ({"open": 1}, "the YAML commit policy, read for the configured ledger path"),
    "paths.root_session": ({"open": 1}, "a Codex rollout's first line"),
    "paths.config": ({"read_text": 1}, "synthesis's config"),
    "paths.read_json": ({"read_text": 1}, "a JSON file"),
    "worktree._exclude_settings": ({"open": 1}, "Git's inherited sparse-checkout patterns, as bytes"),
}


def file_openings(source: str) -> dict:
    """{function: {opener: count}}: each reference a module's source makes to a way of opening a file to read it, by the
    top-level function or class it is in ('<module>' at its top). A reference, not only a call: `read = _code_of` opens
    a file too. An open or fdopen whose mode only writes ('w', 'a', 'x', with no 'r' or '+'), and os.open with
    O_WRONLY and no flag that reads, open nothing to read and are left out."""
    import ast
    tree = ast.parse(source)

    def only_writes(call) -> bool:
        func = call.func
        name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
        if name not in ("open", "fdopen"):
            return False
        at = 0 if isinstance(func, ast.Attribute) and not (isinstance(func.value, ast.Name) and func.value.id in ("os", "io", "codecs")) else 1
        mode = call.args[at] if len(call.args) > at else next((k.value for k in call.keywords if k.arg in ("mode", "flags")), None)
        if isinstance(mode, ast.Constant) and isinstance(mode.value, str):  # a Path's open takes its mode first
            return not set(mode.value) & set("r+")
        flags = {n.attr for n in ast.walk(mode) if isinstance(n, ast.Attribute)} if mode is not None else set()
        return "O_WRONLY" in flags and not flags & {"O_RDWR", "O_RDONLY"} and not any(isinstance(n, ast.Invert) for n in ast.walk(mode))
    left_out = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call) and only_writes(n)}
    left_out |= {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}  # the module a reader is taken from: `mmap` of mmap.mmap
    found: dict = {}

    def visit(node, owner: str) -> None:
        for child in ast.iter_child_nodes(node):
            here = child.name if owner == "<module>" and isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else owner
            name = child.id if isinstance(child, ast.Name) else child.attr if isinstance(child, ast.Attribute) else ""
            if name in OPENERS and isinstance(child.ctx, ast.Load) and id(child) not in left_out:
                found.setdefault(here, {})[name] = found.get(here, {}).get(name, 0) + 1
            visit(child, here)
    visit(tree, "<module>")
    return found


def test_no_guard_module_reads_a_python_file_but_as_python_reads_it():
    found = {f"{module}.{function}": counts for module in GUARD_MODULES
             for function, counts in file_openings((ROOT / "synthesis" / f"{module}.py").read_text(encoding="utf-8")).items()
             if f"{module}.{function}" not in AS_PYTHON}
    assert found == {name: counts for name, (counts, _) in NOT_PYTHON.items()}, (
        "a guard module opens a file this list does not name, or names it another number of times: read a Python "
        "file's text with guards._python_text; list any other file here with what it is")


def test_the_reading_rule_counts_each_way_to_open_a_file_and_spares_writes():
    source = ("import os\nfrom pathlib import Path\n\n\n"
              "def reads(p):\n    return _code_of(p) + open(p).read() + Path(p).read_text() + str(_regular(p, 1)) + str(_marked(p))\n\n\n"
              "def later(p):\n    read = _code_of\n    return read(p) + open(p, 'rb').read().decode() + os.fdopen(os.open(p, os.O_RDONLY)).read()\n\n\n"
              "def writes(p):\n    open(p, 'a').write('x')\n    os.close(os.open(p, os.O_WRONLY | os.O_CREAT))\n    Path(p).open('w')\n"
              "    os.fdopen(3, mode='wb')\n\n\n"
              "def python(p):\n    return _python_text(p)\n\n\n"
              "def others(p):\n    io.open_code(p)\n    io.FileIO(p)\n    linecache.getline(p, 1)\n    linecache.getlines(p)\n"
              "    mmap.mmap(3, 0)\n    zipfile.ZipFile(p)\n    os.open(p, os.O_RDWR & ~os.O_WRONLY)\n\n\n"  # review round 1 of H17, F3
              "READ = Path('x').read_bytes()\n")
    assert file_openings(source) == {"reads": {"_code_of": 1, "open": 1, "read_text": 1, "_regular": 1, "_marked": 1},
                                     "later": {"_code_of": 1, "open": 2, "fdopen": 1}, "<module>": {"read_bytes": 1},
                                     "others": {"open_code": 1, "FileIO": 1, "getline": 1, "getlines": 1, "mmap": 1, "ZipFile": 1, "open": 1}}


# ---- What the core writes in a place an agent's shell writes too goes by paths' functions (H1) ---------------------

# In the places of `paths.places` a sandboxed shell can put a link, and whoever writes there from outside that sandbox, the
# hook or a person's own command, would write, move or delete what the link names: the approvals, a harness's settings.
# `paths`' functions go down such a place folder by folder and follow no link (`test_sandbox_links.py`). Any other function
# of the core that writes, moves or takes away a file is named here with where that file lies, which is none of those
# places. A new one fails until it uses them, or is named here with a place no sandboxed shell writes.
ELSEWHERE = {
    "the approvals folder": "approvals._end_changed approvals._file_request approvals._ledger approvals._row approvals._spend approvals.alone "
                            "banner._kept guards._note_account guards._note_guests guards._record_deploys guards._swap hook.stop sends._note "
                            "sends.batch_spend sends.batch_unspend sends.close_window sends.filed sends.log sends.open_batch sends.ticket",
    "the state, in none of its places a shell writes": "judge._locked judge._log judge._subscription paths.note_wait update._change",
    "the state, or the board where this process has no more rights than the shell that writes there": "checkout._kept checkout._look checkout._own "
                                                                                                      "checkout._store",
    "the audio folder, whose one file a session writes is kept by paths.append": "audio._write audio.main audio.turn_on",
    "the installed releases, their launchers and install's own records": "install._install_lock install._install_locked install._merge "
                                                                         "install._spend_release install._stage install._unwritable install._write_exec "
                                                                         "install.install install.uninstall",
    "the archive of sessions and the repositories it is synced through": "sessions._Session sessions._commit_archive_files "
                                                                         "sessions._finish_archive_commit sessions._ritual_history "
                                                                         "sessions._sync_workspace sessions._write_synced sessions._writer sessions.lost",
    "a repository, or a temporary folder of the system's": "checkout.index_set commit_check._in_head commit_check.git_bytes "
                                                           "doctor._version_probe integrate._integrate integrate._without_files macs._asked "
                                                           "project._carry_out worktree._remove_unpopulated worktree._unregister_empty",
    "each place named, by the seal check's own probes": "sandbox._append sandbox._create sandbox._delete sandbox._hook sandbox._remove sandbox._rename "
                                                        "sandbox.probes",
    "no file: a table in memory, and an older release's file opened read-only": "tables._older tables.opened",
    "the functions that follow no link": "paths._folder paths._into paths.append paths.remove paths.remove_tree paths.touch paths.write_bytes",
}
WRITERS = frozenset("""write_text write_bytes unlink rmdir mkdir makedirs mkfifo mknod rename renames symlink symlink_to link link_to hardlink_to
                       rmtree copy2 copyfile copyfileobj copytree copymode copystat mkdtemp mkstemp NamedTemporaryFile TemporaryDirectory
                       TemporaryFile chmod lchmod chown lchown utime touch connect""".split())
BY_MODULE = {"os": {"replace", "remove", "removedirs", "truncate", "mkdir"}, "shutil": {"move", "copy", "chown"}}  # words that are not a file's alone
TO_WRITE = {"O_WRONLY", "O_RDWR", "O_CREAT", "O_APPEND", "O_TRUNC"}


def file_writers(source: str) -> set:
    """Each function or class at the top level of a module that names a way to write, move or take away a file, other than
    one of `paths`' and the board's own functions."""
    found = set()
    for top in ast.parse(source).body:
        for node in ast.walk(top):
            wrote = False
            if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
                owner = getattr(node.value, "id", "")
                wrote = owner not in ("paths", "board") and node.attr in WRITERS or node.attr in BY_MODULE.get(owner, ())
            elif isinstance(node, ast.ImportFrom):
                wrote = node.module in ("os", "shutil", "tempfile", "sqlite3")  # each is named with its module, so that this reads it
            elif isinstance(node, ast.Call):
                name, owner = getattr(node.func, "attr", getattr(node.func, "id", "")), getattr(getattr(node.func, "value", None), "id", "")
                given = [*node.args, *(k.value for k in node.keywords if k.arg in ("mode", "flags"))]
                if name in ("open", "fdopen"):
                    modes = [a.value for a in given if isinstance(a, ast.Constant) and isinstance(a.value, str) and re.fullmatch("[rwaxbt+]{1,4}", a.value)]
                    flags = {n.attr for a in given for n in ast.walk(a) if isinstance(n, ast.Attribute) and n.attr.startswith("O_")}
                    wrote = any(set(mode) & set("wax+") for mode in modes) or bool(flags & TO_WRITE) or (owner, name, flags) == ("os", "open", set())
                else:
                    wrote = name == "replace" and len(node.args) == 1 and not node.keywords  # a path's; a text's takes two words
            if wrote:
                found.add(getattr(top, "name", "<module>"))
    return found


def test_what_the_core_writes_where_a_sandboxed_shell_writes_goes_by_the_functions_that_follow_no_link():
    found = {f"{file.stem}.{name}" for file in (ROOT / "synthesis").glob("*.py") for name in file_writers(file.read_text(encoding="utf-8"))}
    named = [name for names in ELSEWHERE.values() for name in names.split()]
    assert sorted(found) == sorted(named), (
        "a function of the core writes, moves or takes away a file by a way of its own: use paths.write_json, write_bytes, append, touch, "
        "remove or remove_tree, or name it here with where that file lies, never in a place of paths.places")


def test_the_writing_rule_knows_each_way_to_write_a_file_and_spares_the_rest():
    writes = ["os.replace(a, b)", "a.replace(b)", "open(a, 'w')", "a.open('ab')", "open(a, mode='r+')", "os.open(a, os.O_RDONLY | os.O_CREAT)",
              "os.open(a, flags)", "a.unlink(missing_ok=True)", "take = os.unlink", "shutil.move(a, b)", "sqlite3.connect(a)", "os.fdopen(a, 'w')",
              "a.touch()", "tempfile.mkstemp()", "from shutil import rmtree", "os.link(a, b)", "Path(a).write_text(b)"]
    reads = ["'x'.replace('a', 'b')", "a.replace(tzinfo=b)", "open(a)", "open(a, encoding='utf-8')", "a.open('rb')", "os.open(a, os.O_RDONLY)",
             "held.remove(a)", "held.copy()", "paths.write_bytes(a, b)", "paths.touch(a)", "board.touch(a)", "touch(a)", "os.fdopen(a)", "a.read_bytes()"]
    source = "\n".join(f"def f{n}():\n    {line}" for n, line in enumerate(writes + reads))
    assert file_writers(source) == {f"f{n}" for n in range(len(writes))}
