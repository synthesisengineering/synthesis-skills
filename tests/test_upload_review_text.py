"""A pending upload should identify the files and the places that will receive them."""

import pytest

from synthesis import approvals, guards, paths


def review_text(given):
    prompt = guards.check("mcp__catalog__upload_file", given, {})
    (code,) = approvals.pending()
    saved = paths.read_json(approvals._request_file(code))["summary"]
    return prompt, saved


@pytest.mark.parametrize("key", ["file_paths", "files"])
def test_two_collections_of_notes_and_their_destinations_are_named_in_full(tmp_path, key):
    catalog = tmp_path / ("seasonal-catalog-" * 8)
    notes = [catalog / wing / "reading list.txt" for wing in ("west", "east")]
    for note in notes:
        note.parent.mkdir(parents=True)
        note.write_text("A fictional catalog note.\n", encoding="utf-8")

    given = {
        key: [str(note) for note in notes],
        "folder_id": ["spring-shelf", "autumn-shelf"],
        "collection_id": "field-notes",
    }
    for display in review_text(given):
        for note in notes:
            assert str(note) in display
        for destination in ("folder_id spring-shelf", "folder_id autumn-shelf", "collection_id field-notes"):
            assert destination in display


def test_incidental_upload_text_stays_bounded_and_attachment_data_stays_out():
    caption = "Fictional catalog caption. " * 24
    given = {
        "image_caption": caption,
        "attachments": [{"content": "sample attachment contents"}],
        "folder_id": "reading-room",
    }
    for display in review_text(given):
        assert "Fictional catalog caption." in display
        assert caption not in display
        assert "sample attachment contents" not in display
        assert "folder_id reading-room" in display
