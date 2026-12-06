# Earlier editorial routing instructions

These excerpts preserve the previous wording for historical comparison. Apply the current skill and its active references when reviewing a draft.

Source revision: `1fb510d333c7a6cdf22e5820103c255babf1fbe1` in `synthesisengineering/synthesis-skills`.

## skills/synthesis-fact-checking/references/citation-laundering-detection.md · lines 148–148

Source file SHA-256: `b00102f09ff784f89c96a0b316d673c0bccf250c28cd4057ae4b64abfcbcdccc`.

~~~~text
| **AI-CONTENT-FARM** | Site producing AI-generated content at volume, no editorial process, no traceable byline, AI markers in content | Very low (treat as not-a-source) |
~~~~

## skills/synthesis-fact-checking/references/citation-laundering-detection.md · lines 153–160

Source file SHA-256: `b00102f09ff784f89c96a0b316d673c0bccf250c28cd4057ae4b64abfcbcdccc`.

~~~~text
**Detection signals for AI-CONTENT-FARM upstream:**

- Domain registered within the past 18 months.
- No identifiable editorial team or contact information.
- High-volume publishing on niche topics with comprehensive coverage and uniform structure.
- Stylometric AI markers per synthesis-content-quality A1 patterns (saturated vocabulary, exhausted metaphors, conclusion-shaped paragraphs that do not conclude).
- No outgoing primary-document citations.
- Author bylines, if present, lead to LinkedIn pages with no traceable institutional affiliations.
~~~~

## skills/synthesis-fact-checking/references/citation-laundering-detection.md · lines 180–180

Source file SHA-256: `b00102f09ff784f89c96a0b316d673c0bccf250c28cd4057ae4b64abfcbcdccc`.

~~~~text
2. Drop from U any node classified as AI-CONTENT-FARM (it is not a source for fact-checking purposes).
~~~~

## skills/synthesis-fact-checking/references/citation-laundering-detection.md · lines 380–388

Source file SHA-256: `b00102f09ff784f89c96a0b316d673c0bccf250c28cd4057ae4b64abfcbcdccc`.

~~~~text
### 5.3 AI-content detection tools

For classifying intermediate or upstream nodes as AI-CONTENT-FARM, apply the synthesis-content-quality skill's A1 model-family fingerprints to the cited source text. Specifically:

- Score the source for saturated AI vocabulary (criteria from A3.1 in synthesis-content-quality v4.0).
- Apply the substance-and-depth tests (A2) to assess insight-to-word ratio and load-bearing claim count.
- Check for combined-signal fingerprints (B2) that indicate generated rather than authored content.

A source that scores high on stylistic AI markers and also has the institutional markers of a content farm (recent domain registration, no editorial team, no traceable bylines) is a strong AI-CONTENT-FARM classification.
~~~~

## skills/synthesis-fact-checking/references/detailed-protocols-sources.md · lines 329–336

Source file SHA-256: `b29989473a13028fcf6187e5e477e367bacae280e577a6024f40c5612924912b`.

~~~~text
### How to detect AI-generated synthetic sources

- Check whether the cited source itself appears AI-generated using the criteria in synthesis-content-quality.
- Look for recent publication dates combined with suspiciously comprehensive, well-structured content on niche topics.
- Check whether the cited source itself has citations: AI-generated pages often have no secondary citations or have their own hallucinated citations.
- Check whether the author of the cited source has other published work (institutional affiliation, academic profile).
- Check multiple AI generation detection signals against the cited source text.
- The target source will lack an author byline, lack primary evidence, and display high Verbal Tic Indexes (for example "In today's fast-paced digital world").
~~~~

## skills/synthesis-fact-checking/references/detailed-protocols-sources.md · lines 340–340

Source file SHA-256: `b29989473a13028fcf6187e5e477e367bacae280e577a6024f40c5612924912b`.

~~~~text
1. For any source that was found through AI-assisted search: retrieve it and apply the synthesis-content-quality detection protocol.
~~~~

## skills/synthesis-fact-checking/references/detailed-protocols-sources.md · lines 343–344

Source file SHA-256: `b29989473a13028fcf6187e5e477e367bacae280e577a6024f40c5612924912b`.

~~~~text
4. Search for independent non-AI sources that cite the same original claim.
5. If the claim exists only in AI-generated or AI-indexed sources: classify as unverifiable and do not cite.
~~~~

## skills/synthesis-fact-checking/references/detailed-protocols-sources.md · lines 348–348

Source file SHA-256: `b29989473a13028fcf6187e5e477e367bacae280e577a6024f40c5612924912b`.

~~~~text
9. Look up the cited work in CrossRef, Google Scholar, or legitimate databases. If absent, search the exact title on the web; examine the host site for AI markers.
~~~~

## skills/synthesis-fact-checking/references/detailed-protocols-sources.md · lines 350–350

Source file SHA-256: `b29989473a13028fcf6187e5e477e367bacae280e577a6024f40c5612924912b`.

~~~~text
11. Click through to the cited source. Evaluate the source domain for journalistic or academic integrity (look for contact info, editorial boards, and author histories). If the source cannot prove its own provenance or displays overwhelming AI stylometry, the citation is invalid.
~~~~
