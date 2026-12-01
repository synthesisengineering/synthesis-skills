"""R10 (2026-11-27): only a plain approval in the principal's own words grants.

In Codex the principal asked for a review before giving an email approval and named the already-displayed code in the
question; the prompt hook granted the send, and only the agent's reading of the question kept it from going. The parser
read every `approve <codes>` list wherever it stood. A list now counts only on a line that is a plain approval: nothing
before its first approve in that sentence but yes, ok, please and the like, a list's mark or markup; no quotation open
around it and no quoted line; and nowhere in its paragraph a question mark or a word that makes it conditional, changes
it or puts it off. Several codes after one approve, several approvals on a line, and a code typed into a question
card's answer still count, and the record's check at the spend reads a prompt the same way.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from synthesis import approvals

ROOT = Path(__file__).resolve().parents[1]
SID = "0a1b2c3d-0000-4000-8000-000000000a10"
A, B, C = "3a1b2c", "4d5e6f", "7a8b9c"


def _hook(event: str, payload: dict) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "synthesis" / "hook.py"), event], input=json.dumps(payload),
                          capture_output=True, text=True)


def _claude(text: str, when: float) -> dict:
    """A prompt the principal typed, as Claude Code records it."""
    stamp = datetime.fromtimestamp(when, timezone.utc).isoformat().replace("+00:00", "Z")
    return {"type": "user", "timestamp": stamp, "origin": {"kind": "human"}, "sessionId": SID,
            "message": {"role": "user", "content": text}}


@pytest.mark.parametrize("prompt", [
    "Before I approve {c}, can you show me the whole email for review?",
    "Before I approve {c} I have two questions:",          # the shape of the report's own question
    "Should I approve {c}?",
    "approve {c}?",
    "Can I approve {c} from my phone",
    "Why did you ask me to approve {c}",
    "Is the date right? approve {c}",                       # a question earlier in its paragraph holds it
    "why not? approve {c}",
    "approve {c}\nIs Pat on the thread too?",
    "approve {c} ？",
])
def test_a_question_that_names_a_code_grants_nothing(prompt):
    assert approvals.typed_codes(prompt.format(c=A)) == []


@pytest.mark.parametrize("prompt", [
    "approve {c} if the date is right",
    "If the date is right, approve {c}",
    "If the date is right,\napprove {c}",                   # the condition on the line before
    "approve {c} once you fix the subject",
    "approve {c} after you check the recipient",
    "approve {c} unless she already replied",
    "approve {c} when the build is green",
    "approve {c} but drop the last line",                   # a change makes it another call
    "approve {c} but with one change: say Hi Pat",
    "approve {c}\nbut first show me the text",
    "approve {c}; check the date first",
    "Fix the typo, then approve {c}",
    "I'll approve {c} later",
    "I will approve {c} tomorrow",
    "remind me to approve {c}",
    "Type approve {c}",                                     # the agent's instruction, pasted back
    "approve {c}, then hold the second one",
    "approve {c} provided the total is right",
])
def test_a_conditional_changed_or_deferred_approval_grants_nothing(prompt):
    assert approvals.typed_codes(prompt.format(c=A)) == []


@pytest.mark.parametrize("prompt", [
    'You wrote "approve {c}" in the card',
    '"approve {c}"',
    "> approve {c}",
    "  > approve {c}",
    "‘approve {c}’",
    "“approve {c}”",
    "« approve {c} »",
    'She said "Yes. approve {c}" yesterday',               # a quotation opened before a sentence's end
    "'approve {c}'",
])
def test_a_quoted_mention_grants_nothing(prompt):
    assert approvals.typed_codes(prompt.format(c=A)) == []


@pytest.mark.parametrize("prompt", [
    "approve {c}",
    "Approve {c}.",
    "APPROVE {c}!",
    "yes, approve {c}",
    "Yes. approve {c}",
    "ok approve {c}",
    "Okay - approve {c}",
    "please approve {c}",
    "go ahead: approve {c}",
    "Looks good, approve {c}",
    "thank you, approve {c}",
    "I approve {c}",
    "No, approve {c}",
    "**`approve {c}`**",                                     # copied with the agent's markup
    "`approve {c}`",
    "1. approve {c}",
    "- approve {c}",
    "approve {c} and send the notes too",
    "approve {c}\n\nAlso, what is next?",                   # a question in another paragraph
    "Not that one.\napprove {c}",
    "I do not object: approve {c}",
    "approve {c} — Pat’s entry stays as it is",
])
def test_a_plain_approval_still_grants(prompt):
    assert approvals.typed_codes(prompt.format(c=A)) == [A]


@pytest.mark.parametrize("prompt", [
    "approve {a} {b} {c}",
    "approve {a}, {b} and {c}",
    "approve {a} approve {b} approve {c}",
    "approve {a} and approve {b} and approve {c}",
    "approve {a}\napprove {b}\napprove {c}",
    "approve {a} / approve {b} / approve {c}",
    "`approve {a}` for Slack, `approve {b}` for email and `approve {c}` for the invite.",
    "yes: approve {a} {b}\t{c}\nthanks",
])
def test_intentional_approvals_of_several_codes_still_grant_each(prompt):
    assert approvals.typed_codes(prompt.format(a=A, b=B, c=C)) == [A, B, C]


def test_each_paragraph_is_judged_by_itself():
    prompt = f"approve {A}\n\nShould I approve {B}?\n\napprove {C}"
    assert approvals.typed_codes(prompt) == [A, C]


@pytest.mark.parametrize("prompt, read", [
    # Numbered answers to several questions, as the principal writes them: each item answers its own question.
    ("1. approve {a}\n2. Should we copy Pat?\n3. ok, ship the fix", ["{a}"]),
    ("1. Done\n2. Is the room booked? I am on my way.\n3. approve {a}\n4. approve {b}\n5. Fine.", ["{a}", "{b}"]),
    ("- approve {a}\n- would Tuesday work instead?", ["{a}"]),
    # An item's own lines, and the lines before the list, bear on each item.
    ("1. approve {a}\n   but only after the fix\n2. approve {b}", ["{b}"]),
    ("If these look right:\n1. approve {a}\n2. approve {b}", []),
    ("Two more questions?\n1. approve {a}", []),
])
def test_a_list_items_approval_is_judged_by_its_item_and_the_lines_before_the_list(prompt, read):
    """A question in one item of a list leaves another item's approval alone (two of the principal's recorded messages
    on 2026-12-01 answered several questions this way); a condition in the item itself, or before the list, holds it."""
    assert approvals.typed_codes(prompt.format(a=A, b=B)) == [r.format(a=A, b=B) for r in read]


def test_a_negated_approval_on_a_line_holds_the_lines_later_approvals_too():
    """A line that says no to one code is no plain approval of another; a negation after a plain approval holds only
    the code it stands before."""
    assert approvals.typed_codes(f"don't approve {A}, approve {B}") == []
    assert approvals.typed_codes(f"approve {A}, don't approve {B}") == [A]


def test_a_question_card_answer_is_read_by_the_same_rule():
    """A card's answer is the principal's typing, read as a line of a prompt is (5.27.1)."""
    assert approvals.typed_codes(f"approve {A}") == [A]
    assert approvals.typed_codes(f"approve {A}?") == []
    assert approvals.typed_codes(f"approve {A} if the date is right") == []


def test_the_prompt_hook_names_a_code_a_question_held_and_grants_it_once_typed_plainly(isolated_home):
    """The report's case at the prompt hook: the question grants nothing, and says why; the plain approval then grants."""
    code = approvals.request("send", {"to": "pat@example.com"}, "email to pat@example.com")
    out = _hook("user-prompt-submit", {"prompt": f"Before I approve {code}, can you show me the whole email for review?"}).stdout
    assert "Approved by the principal" not in out and f"the pending code {code} is in the message" in out
    assert "question" in out and code in approvals.pending()
    out = _hook("user-prompt-submit", {"prompt": f"approve {code}"}).stdout
    assert "Approved by the principal: email to pat@example.com" in out and approvals.pending() == []


def test_the_record_check_at_the_spend_reads_a_prompt_by_the_same_rule(tmp_path):
    """A grant that a question carried (one an older hook made, or a prompt fed to the hook) is not backed by the
    record: the transcript check reads the principal's prompt as the prompt hook now does."""
    transcript = tmp_path / "transcript.jsonl"
    now = time.time()
    transcript.write_text(json.dumps(_claude(f"Before I approve {A}, can you show me the email?", now)) + "\n"
                          + json.dumps(_claude(f"approve {B}", now)) + "\n", encoding="utf-8")
    assert not approvals.typed(str(transcript), A, now - 1, SID)
    assert approvals.typed(str(transcript), B, now - 1, SID)


@pytest.mark.parametrize("prompt", [
    "approve 3a1b2c. " * 20_000,
    "approve 3a1b2c\n" * 20_000 + "?",
    "1. approve 3a1b2c\n" * 20_000 + "?",
    ("1. approve 3a1b2c\n" + "   one more line\n" * 5) * 5_000,
    "yes " * 60_000 + "approve 3a1b2c",
    ("approve 3a1b2c " + "if " * 10) * 5_000,
    "“" * 100_000 + " approve 3a1b2c",
])
def test_judging_each_line_stays_within_the_hooks_time(prompt, pace):
    began = time.perf_counter()
    approvals.typed_codes(prompt)
    assert time.perf_counter() - began < 0.5 * pace
