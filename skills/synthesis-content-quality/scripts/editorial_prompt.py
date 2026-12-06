#!/usr/bin/env python3
"""Build a local, source-identified writing-review prompt from a JSON submission."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ASSET = Path(__file__).resolve().parents[1] / "assets/editorial-rubric-v1.json"
AUTHOR_LABEL = re.compile(
    r"\s*(?:authorship\s*:\s*(?:unknown|undeclared|not supplied)|(?:authorship\s*:\s*)?(?:(?:human|staff|model|ai)[ -]"
    r"(?:written|drafted|generated|authored|assisted)|(?:written|drafted|authored)\s+by\s+(?:a human|a model|ai)))"
    r"\s*[.!]?\s*", re.IGNORECASE,
)


def build_prompt(submission):
    if not isinstance(submission, dict) or not isinstance(submission.get("draft"), str) or not submission["draft"].strip():
        raise ValueError("Supply a JSON object containing the draft to review.")
    article = {"draft": submission["draft"]}
    assignment = submission.get("assignment")
    if assignment is not None:
        if not isinstance(assignment, str):
            raise ValueError("Supply the audience and assignment as text.")
        text = "\n".join(line for line in assignment.splitlines() if not AUTHOR_LABEL.fullmatch(line)).strip()
        if text:
            article["assignment"] = text
    if submission.get("genre") is not None:
        if not isinstance(submission["genre"], str):
            raise ValueError("Supply the article genre as text.")
        article["genre"] = submission["genre"]
    if "excerpt" in submission:
        if not isinstance(submission["excerpt"], bool):
            raise ValueError("Use true or false for excerpt.")
        article["excerpt"] = submission["excerpt"]
    source = submission.get("source")
    if source is not None:
        if not isinstance(source, dict) or not isinstance(source.get("text"), str) or not source["text"].strip():
            raise ValueError("A reporting record requires nonempty source text.")
        article["source"] = {"text": source["text"]}
        if "name" in source:
            if not isinstance(source["name"], str):
                raise ValueError("Supply the source name as text.")
            article["source"]["name"] = source["name"]

    rubric_bytes = ASSET.read_bytes()
    digest = hashlib.sha256(rubric_bytes).hexdigest()
    pin = ASSET.with_suffix(".sha256").read_text("utf-8").split()
    if pin != [digest, ASSET.name]:
        raise ValueError("The editorial rubric does not match its recorded digest.")
    return {
        "task": "Review the submitted article with these five criteria. Give the passage, reader effect and a usable editorial choice for each assessment. Report factual support, conflicts and open questions separately.",
        "rubricSha256": digest,
        "rubric": json.loads(rubric_bytes),
        "article": article,
    }


def main():
    parser = argparse.ArgumentParser(description=(
        "Read a JSON object with the draft, optional assignment and reporting source from standard input. "
        "Write the local editorial review prompt with its verified rubric to standard output."
    ))
    parser.parse_args()
    try:
        output = build_prompt(json.load(sys.stdin))
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
