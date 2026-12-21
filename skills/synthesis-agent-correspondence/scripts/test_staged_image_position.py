# SPDX-License-Identifier: Apache-2.0
"""Run the published read-only layout check in an isolated browser on invented drafts."""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest


GUIDE = Path(__file__).resolve().parents[1] / "references" / "gates-and-sending.md"
FIRST = '<p>The <b>west</b> path is open.</p>'
IMAGE = '<img alt="West path on a map">'
LAST = '<p>See the <a href="https://example.invalid/map">map</a>.</p>'
REVIEW = [["p", "The west path is open.", []], ["img", "West path on a map"],
          ["p", "See the map.", [["map", "https://example.invalid/map"]]]]


def chromium():
    configured = os.environ.get("SYNTHESIS_TEST_CHROMIUM")
    if configured:
        assert os.access(configured, os.X_OK), "configured Chromium is unavailable"
        return configured
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "synthesis/browsers"
    paths = sorted(cache.glob("chrome-headless-shell/*/chrome-headless-shell-*/chrome-headless-shell"))
    browser = shutil.which("chrome-headless-shell") or next((str(p) for p in reversed(paths) if os.access(p, os.X_OK)), None)
    if browser:
        return browser
    if os.environ.get("SYNTHESIS_REQUIRE_CHROMIUM") == "1":
        pytest.fail("required Chromium is unavailable")
    pytest.skip("set SYNTHESIS_TEST_CHROMIUM or install Chrome's headless shell")


def test_published_check_reads_the_staged_draft_without_submitting_or_altering_it(headless_shell_flags):
    functions = re.findall(r"```javascript\n(function stagedImageLayout\(.*?\n})\n```", GUIDE.read_text(), re.S)
    assert len(functions) == 1, "the installed reference must include the exact read-only check"
    browser = chromium()
    normal = FIRST + IMAGE + LAST
    cases = {
        "saved chart": (normal, "LAYOUT_MATCH"),
        "image in its own paragraph": (FIRST + "<p>" + IMAGE + "</p>" + LAST, "LAYOUT_MATCH"),
        "links changed": (normal.replace('invalid/map"', 'invalid/elsewhere"'), "LAYOUT_CHANGED"),
        "paragraph changed": (normal.replace("path is open", "path is closed"), "LAYOUT_CHANGED"),
        "moved chart": (FIRST + LAST + IMAGE, "LAYOUT_CHANGED"),
        "duplicate chart": (FIRST + IMAGE * 2 + LAST, "LAYOUT_CHANGED"),
        "missing chart": (FIRST + LAST, "LAYOUT_CHANGED"),
        "changed description": (normal.replace("on a map", "on a sign"), "LAYOUT_CHANGED"),
        "missing description": (normal.replace(' alt="West path on a map"', ""), "LAYOUT_UNVERIFIED"),
        "mixed image and prose": (FIRST.replace("</p>", IMAGE + "</p>") + LAST, "LAYOUT_UNVERIFIED"),
        "text outside paragraphs": (FIRST + "Unreviewed text" + IMAGE + LAST, "LAYOUT_UNVERIFIED"),
        "link on the chart": (FIRST + '<a href="#map">' + IMAGE + "</a>" + LAST, "LAYOUT_UNVERIFIED"),
        "extra paragraph": (FIRST + IMAGE + FIRST + LAST, "LAYOUT_CHANGED"),
    }
    bodies = "".join('<article class="draft">' + body + "</article>" for body, _ in cases.values())
    longer = []
    reviewed = []
    for number in range(1, 11):
        label = f"Marker {number}"
        href = f"https://example.invalid/route/{number}"
        longer.append(f'<p><a href="{href}">{label}</a></p>' if number <= 6 else f"<p>{label}</p>")
        reviewed.append(["p", label, [[label, href]] if number <= 6 else []])
        if number == 4:
            longer.append(IMAGE)
            reviewed.append(REVIEW[1])
    # The synthetic renderer exposes restricted DOM reads, as happened in the original interrupted call.
    # A separate visible draft resembles the intended draft. A selector matching both must be refused.
    driver = """
Node.prototype.compareDocumentPosition = undefined;
let submits = 0;
document.addEventListener('submit', () => { submits += 1; });
const drafts = [...document.querySelectorAll('.draft')];
const original = drafts.map(body => body.outerHTML);
const longBody = document.getElementById('long-draft');
const longOriginal = longBody.outerHTML;
let interruptedBeforeSubmit = false;
try {
  longBody.querySelector('p').compareDocumentPosition(longBody.querySelector('img'));
} catch (error) {
  interruptedBeforeSubmit = error instanceof TypeError && submits === 0;
}
const answers = drafts.map(body => stagedImageLayout([body], approved));
answers.push(stagedImageLayout([], approved), stagedImageLayout(drafts, approved));
answers.push(stagedImageLayout([drafts[0]], []));
document.getElementById('result').textContent = JSON.stringify({
  answers, interruptedBeforeSubmit, recovered: stagedImageLayout([longBody], longReview),
  unchanged: longBody.outerHTML === longOriginal && drafts.every((body, i) => body.outerHTML === original[i]), submits,
});
"""
    page = ('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" '
            'content="default-src \'none\'; script-src \'unsafe-inline\'"><form>' + bodies
            + '<article id="long-draft">' + "".join(longer) + '</article></form><pre id="result"></pre>'
            + "<script>" + functions[0] + "\nconst approved = " + json.dumps(REVIEW)
            + ";\nconst longReview = " + json.dumps(reviewed) + ";\n" + driver + "</script>")
    with tempfile.TemporaryDirectory(prefix="draft-layout-", dir="/tmp") as temp:
        work = Path(temp)
        fixture = work / "draft.html"
        fixture.write_text(page, encoding="utf-8")
        done = subprocess.run([browser, "--headless", *headless_shell_flags, "--disable-gpu", "--no-first-run", "--disable-extensions",
                               "--disable-background-networking", f"--user-data-dir={work / 'profile'}",
                               "--dump-dom", fixture.as_uri()], capture_output=True, text=True, timeout=45,
                              env=dict(os.environ, TMPDIR=temp))
    assert done.returncode == 0, done.stderr[-1500:]
    result = re.search(r'<pre id="result">(.*?)</pre>', done.stdout, re.S)
    assert result and result[1], "the browser did not finish the read-only comparison"
    actual = json.loads(html.unescape(result[1]))
    assert actual["answers"] == [status for _, status in cases.values()] + ["LAYOUT_UNVERIFIED"] * 3
    assert actual["interruptedBeforeSubmit"] and actual["recovered"] == "LAYOUT_MATCH"
    assert actual["unchanged"] and actual["submits"] == 0
