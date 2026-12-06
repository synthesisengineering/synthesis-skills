# Ask for an editorial review in a chatbot

Attach or paste the [editorial rubric](../../skills/synthesis-content-quality/assets/editorial-rubric-v1.json) from the version used for the comparison. Supply the article, the intended audience and any reporting that the reviewer may see. Use a service authorized to receive that material. The rubric also works with a locally hosted model.

Copy this request and replace the bracketed fields.

```text
Review the article using the supplied five-axis editorial rubric. For each dimension, give the word rating, points where supported, an exact passage, its effect on the reader and a specific decision the writer could make. Show the mean only when all five dimensions have assessed points. Show the lowest assessed dimensions, including ties.

Keep factual checks separate. For a disputed or uncertain claim, quote the claim and the relevant reporting if available. Explain what the record supports or which question remains open. Finish with one edit worth considering and one passage worth keeping when the text supports each choice.

Audience and assignment: [Who will read this and what do they need?]
Article: [Paste the whole article or identify an excerpt.]
Reporting record: [Paste cleared material or say that no record was supplied.]
```

For a reproducible comparison, keep the same rubric bytes, reviewing model, settings and reporting across the drafts. The [manifest](manifest.md) identifies the version and SHA-256. A study of model styles has a [separate research method](../../skills/synthesis-model-writing-patterns/SKILL.md). Review any quoted passage against the original before editing.
