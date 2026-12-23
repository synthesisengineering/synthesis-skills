# Reading a passage with the editorial rubric

Start with what the article promises its audience. Read the whole submission before selecting evidence. For each rated dimension identify the exact words, why they work or fail here, and a reporting question or an edit the writer can choose. If a scene works, explain what the article would lose by cutting it. A small sample may support a reading of specificity while leaving an article's overall structure unassessable.

The [rubric](../assets/editorial-rubric-v1.json) contains the five questions, word-band bounds and evidence rules. The five axes have stable IDs. A word rating explains the band. A point score expresses a judgment within that band. Report the mean only for five assessed points, give every tied lowest dimension and lead with an actionable passage. A score measures the editorial reading under this rubric.

## Check the source separately

“When the dock reopens on Thursday” is useful service information if the signed order opens it on Thursday. If the schedule lists only a Thursday inspection, ask which record confirms reopening and keep the inspection date. The draft can be clear in both cases while the factual finding changes. Avoid silently supplying the missing order in a suggested rewrite.

When a short brief says six of eight interviewees took cards, keep the interview count and time window in the wording. A market-wide claim needs evidence about the other stalls. When a forwarded note says “these findings,” ask whether its recipients have been given the findings. A preceding sentence that names them answers that question.

## Use the portable contract

From the skill directory, run `python3 scripts/editorial_prompt.py < article.json`. The input is a JSON object with a nonempty `draft`. Optional fields are `assignment`, `genre`, a boolean `excerpt` and a `source` object containing `name` and `text`. The program reads its bundled rubric, verifies the SHA-256 digest, and writes a prompt to standard output. It sends no request. For private reporting, give the resulting prompt only to an approved reviewer.

Article wording is preserved, including attributed references to writing tools within a story. Separate authorship declarations, a writer or generator identifier, detector output, a study's expected result and other extra fields are omitted from the reviewer input. Freestanding author labels in the assignment are removed. Prepare a blind brief when author identity is woven into its instructions. A source document or byline that names the author remains visible if supplied as prose.

A software consumer can vendor these exact JSON bytes. Record their type, version and SHA-256 with the result and use them during replay. Superseded versions are kept byte for byte under [`assets/archive/<version>/`](../assets/archive/), each with its digest file. A change to an axis, evidence rule, escape, line ending or other byte requires a new versioned asset and digest. Compare a proposed wording change using cleared, held-out articles, independent editors and both misses and unwarranted objections.
