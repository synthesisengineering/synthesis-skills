"""The backlog rules, read from where they live: the principal's rulings of 2026-11-16.

One ordered backlog per project, which must shrink; each item's origin, principal or self-generated; the count at
every checkpoint and the daily count of open principal items; finish, ship and install before anything new, and the
side-quest test. Source-structure checks only: they cannot establish what a session does with them.
"""

from __future__ import annotations

from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]


def flat(text: str) -> str:
    return " ".join(text.split())


def test_the_closed_list_the_stop_and_finishing_together_are_binding_rules():
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    rules = flat(skill.split("## Binding rules")[1].split("## Contents")[0])
    for words in ("One closed list per project", "what a person can do once it ships, where it ships, its date and the steps",
                  "Only the principal's own words add to either", "Three days or 6 work hours with no step closed and nothing shipped, or the date: stop",
                  "Ship that, extend it, or end it?", "gets one line to the project it belongs to, not work",
                  "stops a listed step, could lose data, exposes something private or breaks what people use",
                  "finish, ship and install", "Every item ends shipped, or not done with its reason"):
        assert words in rules, words
    contents = skill.split("## Contents")[1].split("\n## ")[0]
    assert "references/backlog.md" in contents and "references/finish-line.md" in contents


def test_the_checkpoint_procedure_names_the_listed_step_the_work_closed():
    """A checkpoint is where work that closes nothing is seen, so the checkpoint's own procedure asks."""
    checkpoint = (SKILL.parent / "synthesis-checkpoint" / "SKILL.md").read_text(encoding="utf-8")
    procedure = flat(checkpoint.split("\n## Procedure\n")[1])
    assert "](../synthesis-project-management/references/backlog.md#at-every-checkpoint)" in procedure
    assert "what a person will notice of it" in procedure and "go back to the list" in procedure
    assert "\n## At every checkpoint\n" in (SKILL / "references" / "backlog.md").read_text(encoding="utf-8")


def test_the_backlog_page_says_who_adds_an_item_how_each_ends_and_where_the_rest_goes():
    page = flat((SKILL / "references" / "backlog.md").read_text(encoding="utf-8"))
    for words in ("Only the principal's own words add an item", "adds none unless they named the new outcome", "is an offer, not an item",
                  "Each item ends one of two ways", "- [-] 3.", "A standing project never ends, and its list does",
                  "Anything else gets one line, not work", "synthesis msg --durable project:<id>", "Tests, commits, reviews and handoffs are not progress",
                  "Other work to fill the wait is how a project starts to feed itself", "finish, ship and install"):
        assert words in page, words


def test_the_count_by_labels_is_kept_with_its_reason_and_followed_nowhere():
    """The count rested on labels the agent wrote itself, and stopped no project in its six weeks (the principal's ruling of
    December 26, 2026)."""
    kept = flat((SKILL / "references" / "preserved.md").read_text(encoding="utf-8"))
    for words in ("the count stopped no project in its six weeks", "### Two kinds of item", "### The count at every checkpoint",
                  "### The daily count must fall", "It must fall day by day", "### The side-quest test", "Time-boxed instances of a standing role"):
        assert words in kept, words
    pages = [SKILL / "SKILL.md", *(SKILL / "references").glob("*.md"), *(SKILL.parent / "synthesis-adversarial-review").rglob("*.md"),
             *(SKILL.parent / "synthesis-checkpoint").rglob("*.md")]
    for page in pages:
        if not page.name.startswith(("preserved", "coverage-map")):
            said = flat(page.read_text(encoding="utf-8"))
            assert not [words for words in ("origin: self", "origin: principal", "self-generated", "Backlog count", "Origins and the count") if words in said], page
