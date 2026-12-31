---
name: synthesis-agent-correspondence
description: "Prepare email, chat, support forms and approval previews for a principal. Review the exact message as its recipient before showing or sending it."
license: "Apache-2.0"
depends_on: []
metadata:
  author: "Rajiv Pant"
  version: "4.11.0"
  source_repo: "github.com/synthesisengineering/synthesis-skills"
  source_type: "public"
  format: v5
  category: chief-of-staff
---

# Agent Correspondence

How an agent drafts and sends correspondence for a principal honestly: which lane a message belongs in, who narrates it, what its signature discloses, and the gates it passes before it leaves.

> **Disclosure should answer the one question the recipient actually cares about: whose words are these? Everything else — how the sausage was made, what approval workflow ran — is internal governance, not disclosure.**

## Binding rules

1. **Every message sits in one lane.** Principal-direct carries no marker; the assistant lane (the principal's words, the agent's hands) carries one authorship signature; the bot lane (the principal's direction, the agent's words) carries the persona's own signature.
2. **The assistant lane requires exact-text ownership.** Words the principal has not made their own go in the bot lane: no signature can honestly say both "these are my words" and "I did not review these words."
3. **The archetype binds the narrator.** An assistant persona writes in the principal's first person; a bot persona says "I" for itself and names the principal in the third person, early. One narrator per message.
4. **Sincerity classes route up.** Appreciation, kudos, condolences and relationship messages need the principal's voice: would it sound right coming from a staff assistant? If not, route up.
5. **Hard content limits at `standing_direction` and deeper:** never opinions, commitments, sensitive relationships or criticism. Add limits; never subtract these.
6. **When in doubt, claim less.** Approval doubt routes toward more review; authorship doubt routes to the bot lane. A false assistant-lane signature cannot be walked back.
7. **Personas live in a private registry.** Branding is absolute, and a persona's emoji never appears on another persona's message.
8. **Channel disclosure is a fact, not a preference.** Verify each channel's current behavior; Slack stamps agent-performed sends whatever the signature says.
9. **Signature links render natively per channel,** as [references/signature-links.md](references/signature-links.md) sets out.
10. **Pass the three gates.** Read the whole thread and prior correspondence before composing; load the voice and anti-slop rules before drafting; re-read the live thread and re-verify every claim at send time. The verdict is send, revise or withdraw. Before first presentation, filing or a return to a saved draft, apply the [recipient read](references/gates-and-sending.md#recipient-read) to the exact text and audience. A reader new to the context (a new post or email, or a person new to the thread) needs an opening that says, before any worked example, why the sender writes now and why these readers and, when it introduces something, what it is in plain words and how it helps them; a request, an answer or a thank-you needs only its reasons. Define each unfamiliar name where they first meet it. Those answers come from the opening alone: a forwarding line, an event inside the example, a secondary feature, a link, an attachment or the sender's notes never answers those questions.
11. **Get the exact call approved, then verify it.** Load `synthesis-message-guard` for construction and the principal's approval of the exact call. Preview the final call without sending. Ask once with its text, both consequences, your recommendation and why, and both choices for the same code. Read the draft or sent message back through the transport after an approved draft or send.
12. **Call people by the name they go by.** In prose and greetings, use a person's preferred name where one is known: from the principal's preferred-names map, then a chat display name that differs from their real name, then the name they sign or use in their own messages. With none known, use the name they use in their own messages. Mention syntax stays what the platform requires.
13. **Deliver first, then reply.** A message that tells its reader of something made, changed or fixed for them, or of a change they asked for that is still to come, goes out once they can use it in the place they would go for it. Finish the work, bring the principal the release and this exact reply together, check the work there after the release, then send. A test on someone else's machine, a ticket, a named owner or a date gives the reader only words. Four kinds go first and say what is still open, while the work stays on its list: a warning that something is down, a question the work needs answered, a confirmation that can't wait, and what the principal asked to share early. The steps are in [work done for the reader](references/gates-and-sending.md#work-done-for-the-reader). Whether to build what a colleague asks for is the principal's to say first: [a colleague's request](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.0/skills/synthesis-project-management/references/coordination.md#a-colleagues-request).

## Contents

- [references/lanes-and-voice.md](references/lanes-and-voice.md): the core principle, the three lanes, the voice axis and bot-voice composition rules, and review depth with its content limits and routing rules. Read it before choosing a lane or writing in a persona's voice.
- [references/gates-and-sending.md](references/gates-and-sending.md): channel disclosure, the three gates in full, work done for the reader, email construction and verification, staging attachments in the outbox, related skills. Read it before composing any message and again at send time.
- [references/linkedin-and-messenger.md](references/linkedin-and-messenger.md): answering a LinkedIn or Facebook Messenger message, from the open conversation to the read back, one reply or several on one code. Read it before answering on either site.
- [references/personas-and-adoption.md](references/personas-and-adoption.md): the persona registry schema, archetype binding with example signatures, adoption steps, and migration from v1 and v2. Read it when configuring personas or writing a signature.
- [references/persona-registry.example.yaml](references/persona-registry.example.yaml): a commented registry template. Read it when creating a registry.
- [references/preferred-names.md](references/preferred-names.md): where a preferred name comes from, what stays as the platform requires, keeping the principal's map, the editor pass and the send guard's name check. Read it before greeting or naming anyone in a draft.
- [references/coverage-map.md](references/coverage-map.md): where each part of the 3.1.2 text now lives, what moved in 4.8.0, and what 4.9.0 and 4.11.0 added.
- [references/preserved.md](references/preserved.md): sentences replaced in 4.0.1 because they named send-guard machinery v5 removed, and the first-reader paragraph 4.8.0 replaced, verbatim. Read only to review the change.
- [references/signature-links.md](references/signature-links.md): the persona's name as a named link on each channel, email's HTML anchor, the plain fallback, notation versus wire format, and the send path as part of the channel. Read it before writing a signature.
