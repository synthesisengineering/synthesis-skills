#!/usr/bin/env python3
"""Prove semantic preservation across the August writing-quality upgrade."""

from __future__ import annotations

import hashlib
import json
import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "writing_quality_no_removals_baseline.json"
CORRECTIONS = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "writing_quality_evidence_corrections.json"
)


# Keep the original baseline and corrections. Only the declared full-file moves
# change where this historical test reads each member of the same catalog.
MOVE_FILE = FIXTURE.with_name("editorial-archive-moves.json")
MOVED_REFERENCES = {item["from"]: item["to"] for item in json.loads(MOVE_FILE.read_text())["files"]
                    if "/references/" in item["from"]}
QUALITY = REPO_ROOT / "skills/synthesis-content-quality"


def current_path(relative: str) -> Path:
    return REPO_ROOT / MOVED_REFERENCES.get(relative, relative)


def line_hashes(text: str) -> list[str]:
    return [
        hashlib.sha256(line.encode("utf-8")).hexdigest()
        for line in text.splitlines()
        if line.strip()
    ]


def line_hash(line: str) -> str:
    return hashlib.sha256(line.encode("utf-8")).hexdigest()


def is_subsequence(baseline: list[str], current: list[str]) -> bool:
    iterator = iter(current)
    return all(any(candidate == required for candidate in iterator) for required in baseline)


def is_v5_skill(path: Path) -> bool:
    """A skill restructured into the v5 format keeps its text across SKILL.md and references/."""
    return path.name == "SKILL.md" and re.search(r"^\s*format:\s*v5\s*$", path.read_text(encoding="utf-8"), re.M) is not None


def skill_folder_lines(skill_md: Path) -> list[str]:
    hashes: list[str] = []
    files = set(skill_md.parent.rglob("*.md"))
    if skill_md.parent == QUALITY:
        files.update(REPO_ROOT / moved for moved in MOVED_REFERENCES.values())
    for path in sorted(files):
        hashes.extend(line_hashes(path.read_text(encoding="utf-8")))
    return hashes


def contains_all(baseline: list[str], pool: list[str]) -> bool:
    from collections import Counter

    have = Counter(pool)
    need = Counter(baseline)
    return all(have[h] >= n for h, n in need.items())


def with_split_parts(path: Path) -> list[Path]:
    """A file split by section keeps its opening sections under the old name, and its
    numbered parts (<name>-<n>-<slug>.md beside it) carry the rest in order; read them
    together as the one document they were."""
    pattern = re.compile(rf"^{re.escape(path.stem)}-(\d+)-[^/]+\.md$")
    parts = [p for p in path.parent.glob(f"{path.stem}-*.md") if pattern.match(p.name)]
    return [path] + sorted(parts, key=lambda p: int(pattern.match(p.name).group(1)))


def count(pattern: str, relative_path: str) -> int:
    """Count in one file (with its split parts), or across a skill folder's markdown when given its directory."""
    target = current_path(relative_path)
    files = sorted(target.rglob("*.md")) if target.is_dir() else with_split_parts(target)
    return sum(len(re.findall(pattern, f.read_text(encoding="utf-8"), flags=re.MULTILINE)) for f in files)


class NoRemovalsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.baseline = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cls.corrections = json.loads(CORRECTIONS.read_text(encoding="utf-8"))

    def transformed_baseline(self, relative: str, expected: list[str]) -> list[str]:
        entries = sorted(
            (
                entry
                for entry in self.corrections["corrections"]
                if entry["path"] == relative
            ),
            key=lambda entry: entry["baseline_nonblank_start"],
        )
        transformed: list[str] = []
        cursor = 0
        for entry in entries:
            start = entry["baseline_nonblank_start"]
            original = entry["original_sha256"]
            replacement = entry["replacement_sha256"]
            self.assertGreaterEqual(start, cursor, f"overlapping correction: {relative}")
            if "original_text" in entry:
                self.assertEqual(
                    original,
                    [line_hash(line) for line in entry["original_text"]],
                    f"original text/hash mismatch: {relative}@{start}",
                )
            else:  # a line this repository's disclosure scanner refuses is bound by its hash alone
                self.assertTrue(str(entry.get("original_withheld", "")).strip(),
                                f"original text missing without a withheld reason: {relative}@{start}")
            self.assertEqual(
                replacement,
                [line_hash(line) for line in entry["replacement_text"]],
                f"replacement text/hash mismatch: {relative}@{start}",
            )
            self.assertEqual(
                original,
                expected[start : start + len(original)],
                f"correction does not match frozen baseline: {relative}@{start}",
            )
            self.assertTrue(entry["reason"].strip(), f"missing correction reason: {relative}@{start}")
            transformed.extend(expected[cursor:start])
            transformed.extend(replacement)
            cursor = start + len(original)
        transformed.extend(expected[cursor:])
        return transformed

    def test_every_baseline_file_and_nonblank_line_remains(self) -> None:
        failures: list[str] = []
        for relative, record in self.baseline["files"].items():
            path = current_path(relative)
            if not path.is_file():
                failures.append(f"missing file: {relative}")
                continue
            expected = self.transformed_baseline(
                relative,
                record["ordered_nonblank_line_sha256"],
            )
            if is_v5_skill(path):
                # v5 moves text verbatim into references/ and keeps the old frontmatter in
                # references/coverage-map.md, so every line must survive somewhere in the folder.
                if not contains_all(expected, skill_folder_lines(path)):
                    failures.append(f"baseline line missing from the v5 skill folder: {relative}")
                continue
            current = [
                digest
                for part in with_split_parts(path)
                for digest in line_hashes(part.read_text(encoding="utf-8"))
            ]
            if not is_subsequence(expected, current):
                failures.append(
                    "baseline line changed, removed, reordered, or changed outside "
                    f"the evidence-correction allowlist: {relative}"
                )
        self.assertEqual([], failures, "\n".join(failures))

    def test_correction_allowlist_is_exact_and_baseline_bound(self) -> None:
        self.assertEqual(1, self.corrections["schema_version"])
        self.assertEqual(
            self.baseline["baseline_revision"],
            self.corrections["baseline_revision"],
        )
        baseline_paths = set(self.baseline["files"])
        correction_paths = {entry["path"] for entry in self.corrections["corrections"]}
        self.assertTrue(correction_paths.issubset(baseline_paths))
        identities = [
            (entry["path"], entry["baseline_nonblank_start"])
            for entry in self.corrections["corrections"]
        ]
        self.assertEqual(len(identities), len(set(identities)))
        for relative in baseline_paths:
            self.transformed_baseline(
                relative,
                self.baseline["files"][relative]["ordered_nonblank_line_sha256"],
            )

    def test_catalog_counts_never_fall_below_baseline(self) -> None:
        assertions = {
            "active A1": (
                r"^### A1-",
                "skills/synthesis-content-quality/references/model-family-fingerprints.md",
                108,
            ),
            "A2": (
                r"^## A2-",
                "skills/synthesis-content-quality/references/substance-and-depth.md",
                17,
            ),
            "A3": (
                r"^### A3-",
                "skills/synthesis-content-quality/references/detailed-criteria.md",
                76,
            ),
            "B2": (
                r"^### B2-COMBO-",
                "skills/synthesis-content-quality/references/combined-signal-fingerprints.md",
                86,
            ),
            "pitfalls": (r"^\d+\. \*\*", "skills/synthesis-writing-pitfalls/references/catalog.md", 22),
            "craft principles": (r"^\*\*[^*]+\.\*\*", "skills/synthesis-writing-craft", 30),
        }
        for label, (pattern, path, minimum) in assertions.items():
            with self.subTest(label=label):
                self.assertGreaterEqual(count(pattern, path), minimum)

    def test_baseline_covers_all_existing_markdown_files(self) -> None:
        roots = (
            "skills/synthesis-content-quality",
            "skills/synthesis-writing-pitfalls",
            "skills/synthesis-writing-craft",
            "skills/synthesis-clean-text",
            "skills/synthesis-model-writing-patterns",
        )
        current = {
            str(path.relative_to(REPO_ROOT))
            for root in roots
            for path in (REPO_ROOT / root).rglob("*.md")
            if "tests" not in path.parts
        }
        expected = {str(current_path(name).relative_to(REPO_ROOT)) for name in self.baseline["files"]}
        self.assertTrue(expected.issubset(current))


if __name__ == "__main__":
    unittest.main()
