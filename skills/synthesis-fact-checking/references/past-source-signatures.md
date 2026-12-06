# Prior source-signature claims

These complete passages preserve the historical language in the former factual checklist. For an ordinary review follow [the current source checks](error-patterns.md).

- **C1-POSSHIFT-001.** Position-shifting (framing drift). Source's stated position shifted toward more balanced framing than source held. Common with Claude-family due to constitutional-AI training toward balanced presentation.

- **C1-TOOLHALL-001.** Tool-specific hallucination patterns. Per-family signatures: Claude DOI fabrication, GPT URL fabrication, Gemini vague attribution, DeepSeek language-mixing, Llama long-context fabrication, Grok tweet fabrication. See section 6 below and [references/per-family-hallucination-signatures.md](per-family-hallucination-signatures.md).

## 6. Per-Family Hallucination Signatures (v2.0)

Different LLM families fabricate facts in distinctive ways. Knowing the source family (via the A1 stylistic detection in the companion synthesis-content-quality skill) lets fact-checkers apply the most-effective family-specific check rather than running every check on every piece.

### Family signature summary

- **Anthropic Claude.** Plausible-seeming DOIs (correctly formatted but resolving to a different paper or to nothing). Claude 3.7 hallucinated citation rate 15-20 percent per Buchanan/Hill/Shapoval Sage 2024 (cited; verification flagged). Check every DOI.
- **OpenAI GPT.** URLs on real domains that 404. GPT-3.5 30-55 percent of citations hallucinated (Walters and Wilder Sci Rep 2023, cited); GPT-4 18-29 percent; GPT-4o approximately 20 percent with 56 percent of those containing errors per Chelli JMIR 2024 (cited). Check every URL.
- **Google Gemini.** Vague attribution ("studies show," "research indicates") without specific source. Detect via the absence of named citations, not by checking citations that do not exist.
- **Meta Llama.** Above approximately 32K-token context, factual confabulation increases substantially per RIKER benchmark (cited; verification flagged). For long-context analysis, audit the factual claims for source independence.
- **xAI Grok.** Tweet/X-source bias; fabricated quotes attributed to social media; over-reliance on X corpus as authoritative. Verify any social-media-cited quote.
- **DeepSeek.** Language-mixing under reasoning load. Chinese characters appearing unexpectedly in English output. The `<think>` tag leakage in R1 outputs is itself diagnostic.
- **Mistral.** Less heavily documented. Note European-corpus citation bias and more direct refusal style (less hedge-wrapped fabrications).
- **Qwen.** Chinese-source bias; CJK-language sources cited but not English-translated; less hallucination on Chinese-language facts.

Full per-family detail with detection workflows, empirical anchors, and worked examples: [references/per-family-hallucination-signatures.md](per-family-hallucination-signatures.md).
