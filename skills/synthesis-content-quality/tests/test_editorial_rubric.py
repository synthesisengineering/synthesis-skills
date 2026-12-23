"""Exercise the prompt a reviewer receives and verify custody of the catalog."""
import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUALITY = HERE.parent
ROOT = QUALITY.parents[1]
STYLE = ROOT / "skills/synthesis-model-writing-patterns"
RUBRIC = QUALITY / "assets/editorial-rubric-v1.json"
# When this rubric is replaced, copy it and its .sha256 file to assets/archive/<version>/, link both from
# tools/slop-detection/manifest.md with the digest, and add the version and digest to `kept` below.
SHA256 = "6f9e38aa2d160d1a776d03df3ebfb9f954aca51a6a03fc31a49a0e51bb68857c"
CASE = {
    "draft": "The west landing will reopen on June 18. Until then, walk to the east landing.",
    "assignment": "Tell ferry passengers which landing to use.",
    "genre": "Service notice",
    "source": {"name": "Harbor office", "text": "June 18 is an inspection. A signed reopening order is still required."},
}


def reviewer_input(example):
    result = subprocess.run(
        [sys.executable, str(QUALITY / "scripts/editorial_prompt.py")],
        input=json.dumps(example), text=True, capture_output=True, check=True,
    )
    return result.stdout


class EditorialRubricTests(unittest.TestCase):
    def test_only_reader_relevant_inputs_reach_the_editor(self):
        ordinary = reviewer_input(CASE)
        for label in ("human drafted", "model drafted", "AI-written", "human-written", "AI assisted", "unknown", "AI-authored"):
            labeled = copy.deepcopy(CASE)
            labeled.update(author=label, provenance={"issuer": "hidden operator", "signal": "found"},
                           model="hidden writer", expected="hidden answer", detectorScore=99)
            labeled["assignment"] += "\nAuthorship: " + label
            with self.subTest(label=label):
                self.assertEqual(ordinary, reviewer_input(labeled))
        doc = json.loads(ordinary)
        self.assertEqual(doc["article"], CASE)
        self.assertEqual(doc["rubric"], json.loads(RUBRIC.read_text()))
        self.assertEqual(doc["rubricSha256"], SHA256)
        declared_in_the_story = dict(CASE, draft="The gallery displayed a sign reading “AI-written.”")
        self.assertEqual(json.loads(reviewer_input(declared_in_the_story))["article"]["draft"],
                         declared_in_the_story["draft"])
        self.assertNotIn("B2-COMBO", ordinary)

    def test_changed_source_changes_the_judging_material_with_everything_else_fixed(self):
        alternative = copy.deepcopy(CASE)
        alternative["source"]["text"] = "The signed order opens the west landing to passengers on June 18."
        original = json.loads(reviewer_input(CASE))
        supported = json.loads(reviewer_input(alternative))
        self.assertNotEqual(original["article"]["source"]["text"], supported["article"]["source"]["text"])
        original["article"]["source"] = supported["article"]["source"]
        self.assertEqual(original, supported)
        self.assertIn("evidence.fact-check", {rule["id"] for rule in original["rubric"]["evidenceRules"]})

    def test_rubric_identity_bands_and_locations_are_frozen(self):
        self.assertEqual(hashlib.sha256(RUBRIC.read_bytes()).hexdigest(), SHA256)
        self.assertEqual((RUBRIC.with_suffix(".sha256")).read_text().split(), [SHA256, RUBRIC.name])
        data = json.loads(RUBRIC.read_text())
        self.assertEqual((data["schema"], data["version"]), ("synthesis-editorial-rubric/1", "1.1.0"))
        self.assertEqual([a["id"] for a in data["axes"]],
                         ["reader-value", "contribution", "specificity", "clarity", "engagement"])
        self.assertEqual([(a["label"], a["min"], a["max"]) for a in data["levels"]],
                         [("Limited", 0, 39), ("Developing", 40, 59), ("Mixed", 60, 74),
                          ("Strong", 75, 89), ("Standout", 90, 100)])
        self.assertIsNone(data["aggregation"]["missing"])
        self.assertEqual(data["unassessed"], ["Not applicable", "Insufficient evidence"])
        names = [rule["id"] for rule in data["evidenceRules"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(a["question"].strip() for a in data["axes"]))

    def test_superseded_rubric_versions_stay_available_for_replay(self):
        kept = {"1.0.0": "c20cdb5df7947c1a27c5e78a2fdb9ca7916eb20574a633b292d2888dcd279ed1"}
        current = json.loads(RUBRIC.read_text())
        self.assertNotIn(current["version"], kept)
        self.assertEqual(sorted(p.name for p in (RUBRIC.parent / "archive").iterdir() if p.is_dir()), sorted(kept))
        manifest_path = ROOT / "tools/slop-detection/manifest.md"
        manifest = manifest_path.read_text()
        links = {(manifest_path.parent / link).resolve() for link in re.findall(r"\]\(([^)#]+)\)", manifest)}
        for version, digest in kept.items():
            with self.subTest(version=version):
                copy_ = RUBRIC.parent / "archive" / version / RUBRIC.name
                digest_file = copy_.with_suffix(".sha256")
                self.assertEqual(sorted(p.name for p in copy_.parent.iterdir() if not p.name.startswith(".")), sorted([copy_.name, digest_file.name]))
                self.assertEqual(hashlib.sha256(copy_.read_bytes()).hexdigest(), digest)
                self.assertEqual(digest_file.read_bytes(), f"{digest}  {RUBRIC.name}\n".encode())
                data = json.loads(copy_.read_text())
                self.assertEqual((data["schema"], data["version"]), ("synthesis-editorial-rubric/1", version))
                self.assertNotEqual(digest, SHA256)
                self.assertLessEqual({copy_.resolve(), digest_file.resolve()}, links)
                self.assertIn(digest, manifest)

    def test_packaged_command_explains_input_without_a_draft(self):
        result = subprocess.run([sys.executable, str(QUALITY / "scripts/editorial_prompt.py"), "--help"],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
        self.assertIn("standard input", result.stdout)
        self.assertIn("draft", result.stdout)

    def test_a_changed_bundle_cannot_silently_keep_the_old_identity(self):
        path = QUALITY / "scripts/editorial_prompt.py"
        spec = importlib.util.spec_from_file_location("editorial_prompt", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as private:
            changed = Path(private) / RUBRIC.name
            changed.write_bytes(RUBRIC.read_bytes() + b" ")
            changed.with_suffix(".sha256").write_bytes(RUBRIC.with_suffix(".sha256").read_bytes())
            with patch.object(module, "ASSET", changed), self.assertRaisesRegex(ValueError, "digest"):
                module.build_prompt(CASE)

    def test_source_archive_preserves_the_exact_bytes_and_ids_at_their_new_locations(self):
        plan = json.loads((HERE / "fixtures/editorial-archive-moves.json").read_text())
        self.assertEqual(plan["sourceRevision"], "96b962964fa2e991d22b31224aaed5ffbb34b224")
        self.assertEqual(len(plan["files"]), 18)
        self.assertEqual(len({f["from"] for f in plan["files"]}), 18)
        for entry in plan["files"]:
            with self.subTest(path=entry["to"]):
                self.assertEqual(hashlib.sha256((ROOT / entry["to"]).read_bytes()).hexdigest(), entry["sha256"])

    def test_superseded_routes_are_preserved_under_their_source_skills(self):
        plan = json.loads((HERE / "fixtures/editorial-routing-history.json").read_text())
        self.assertEqual(plan["source"], "1fb510d333c7a6cdf22e5820103c255babf1fbe1")
        for item in plan["passages"]:
            with self.subTest(path=item["path"], start=item["start"]):
                archive = (ROOT / item["archive"]).read_text(encoding="utf-8")
                key = f"## {item['path']} · lines {item['start']}–{item['end']}\n"
                self.assertEqual(archive.count(key), 1)
                self.assertIn(plan["source"], archive)
                original = archive.split(key, 1)[1].split("~~~~text\n", 1)[1].split("\n~~~~\n", 1)[0] + "\n"
                self.assertEqual(hashlib.sha256(original.encode()).hexdigest(), item["sha256"])
        snapshot = plan["fullSnapshot"]
        self.assertEqual(hashlib.sha256((ROOT / snapshot["destination"]).read_bytes()).hexdigest(), snapshot["sha256"])

    def test_explicit_research_discovery_and_quality_prompt_do_not_load_the_archive(self):
        self.assertIn('allow_implicit_invocation: false', (STYLE / "agents/openai.yaml").read_text())
        router = (ROOT / "skills/synthesis-skill-router/SKILL.md").read_text()
        routes = [line for line in router.splitlines() if "../synthesis-model-writing-patterns/SKILL.md" in line]
        self.assertEqual(len(routes), 1)
        self.assertIn("explicit", routes[0].lower())
        registry = json.loads((ROOT / ".muse-plugin/plugin.json").read_text())
        self.assertIn({"id": STYLE.name, "path": f"skills/{STYLE.name}/SKILL.md"}, registry["capabilities"]["skills"])
        for n in ("manifest.md", "prompt-template.md"):
            guide = (ROOT / "tools/slop-detection" / n).read_text()
            self.assertIn("editorial-rubric-v1.json", guide)
            self.assertNotIn("Strong human", guide)
            self.assertNotIn("synthesis-skills/main/", guide)
        self.assertIn("evidence.reader", (QUALITY / "references/coverage-map.md").read_text())
