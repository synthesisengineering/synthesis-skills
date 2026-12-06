# Earlier editorial routing instructions

These excerpts preserve the previous wording for historical comparison. Apply the current skill and its active references when reviewing a draft.

Source revision: `1fb510d333c7a6cdf22e5820103c255babf1fbe1` in `synthesisengineering/synthesis-skills`.

## skills/synthesis-clean-text/SKILL.md · lines 8–8

Source file SHA-256: `041279b024cdb3adcf70954b76c4d078fcfb25d96c5c9dd84beea466ca7abb5d`.

~~~~text
  author: "Rajiv Pant"
~~~~

## skills/synthesis-clean-text/SKILL.md · lines 82–86

Source file SHA-256: `041279b024cdb3adcf70954b76c4d078fcfb25d96c5c9dd84beea466ca7abb5d`.

~~~~text
This skill enforces a watermark-free, fingerprint-free output policy and audits the parts of that policy that are technically inspectable. For detecting model-shaped patterns in finished prose, see the companion [`synthesis-content-quality`](../synthesis-content-quality/SKILL.md). That skill is zone-aware: wrapper-zone patterns apply to chat-log analysis, while body-persistent patterns apply to artifact-only editorial review. Neither skill may claim that ordinary prose revision verified removal of an unknown statistical mark.

The preceding sentence states the intended output standard, not a universal detection guarantee. Use [`synthesis-text-provenance`](../synthesis-text-provenance/SKILL.md) for auditable model choice, immutable source/output hashes, non-mutating text-integrity inspection, and bounded capability claims.

For per-LLM-family hallucination signatures and fact-checking, see [`synthesis-fact-checking`](../synthesis-fact-checking/SKILL.md) v2.0.
~~~~
