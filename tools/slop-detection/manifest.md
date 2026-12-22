# SlopCheck editorial review materials

A writer can give a chatbot the article, the assignment and an optional reporting record. The review explains what to revise, what to preserve and which facts still need checking. The reviewer looks for evidence in the words and in the supplied reporting.

| Material | When to use it |
| --- | --- |
| [Editorial rubric 1.1.0](../../skills/synthesis-content-quality/assets/editorial-rubric-v1.json) | Supply this compact JSON file to the reviewer. It holds the five named dimensions, word and point bands, scoring rules and passage requirements. |
| [File digest](../../skills/synthesis-content-quality/assets/editorial-rubric-v1.sha256) | Match the SHA-256 to the exact rubric bytes before adoption. Keep this file and the JSON alongside a recorded review. |
| [Chat instructions](prompt-template.md) | Start an editorial review by pasting or attaching the rubric, the article and the evidence. |
| [Editorial method](../../skills/synthesis-content-quality/references/editorial-method.md) | Prepare a local review file or interpret an assessment. |

A new rubric receives a new version. A repeatable evaluation records its reviewer and settings and keeps the rubric bytes identified by the recorded digest. This version's SHA-256 is `6f9e38aa2d160d1a776d03df3ebfb9f954aca51a6a03fc31a49a0e51bb68857c`. To replay a review recorded under version 1.0.0, use the kept [1.0.0 rubric](../../skills/synthesis-content-quality/assets/archive/1.0.0/editorial-rubric-v1.json) and its [digest](../../skills/synthesis-content-quality/assets/archive/1.0.0/editorial-rubric-v1.sha256), SHA-256 `c20cdb5df7947c1a27c5e78a2fdb9ca7916eb20574a633b292d2888dcd279ed1`. These materials run without fetching catalogs during a review. The operator decides which service, if any, receives the article.

An explicit study of stylistic differences between model-produced and human texts uses [model writing patterns](../../skills/synthesis-model-writing-patterns/SKILL.md). Questions about an issuer's watermark or an authenticated editing record belong to [text provenance](../../skills/synthesis-text-provenance/SKILL.md). Neither supplies a writing score.

The previous [manifest](archive/manifest-1.1.md) and [May 2026 template](archive/prompt-template-2026-05-19.md) retain the wording of that historical method, including its authorship verdicts and earlier product descriptions. The current editorial path uses the resources above.
