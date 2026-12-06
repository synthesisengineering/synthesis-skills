# First use: introduce what this reader has not seen

Binding rule 6 in full. The stranger-read pass in [audit-and-precondition.md](audit-and-precondition.md) applies this check to a public article; this file applies it to every draft written for a reader: articles, internal email, Slack messages and approved prose adapted for a new audience, with or without a briefing file. The cases at the end are invented illustrations.

Contents:
- Why the writer cannot see the gap
- Read as the recipient
- A term the reader already knows
- When the sequence carries the argument
- When only one idea matters
- Adapting approved prose for a new audience
- Close on the real next step, and ask only a real question
- Worked cases: an archive's three checks, a term readers already know, a targeted question, a privately shared outline

## Why the writer cannot see the gap

Access to a source gives the writer knowledge the reader was never given. A colleague may know every product mentioned and still have no way to know a numbered outline someone sent the writer privately, a meeting they missed, or a decision recorded in a thread they never joined. A precise reference can still be unintelligible: the exact name of a step means nothing to a reader who never saw the list. Rereading the draft does not show the writer this, because the writer's own notes fill every gap.

## Read as the recipient

Read the draft with the source notes, the conversation and earlier installments closed, as the person who will receive it. At the first reference to a person, event, framework, acronym or proposal, ask what this reader can reasonably recognize and what they need to understand the next sentence. Introduce the unfamiliar thing there, where it first matters, with the smallest explanation that does the work: a role for a person, what happened and when for an event, the words behind an acronym, what a framework or proposal does. A link is useful for depth once the necessary context is on the page; it does not replace that context.

## Short messages

Before showing someone a fresh draft or bringing back a saved one, read the exact message each recipient will get. Keep links, images and attachments closed. An earlier exchange counts when that recipient actually received it and can see it in this thread. A forwarded excerpt or a new participant may have less context.

Answer three questions from those words. What prompted the sender to write now? Why did this particular person receive it? What would they think they should do? Point to the wording or to a specific earlier message they can see. Check what the recipient believes is true today. If the sender is preparing for a possible change, preserve the condition. A heads-up can be complete without asking for work. If feedback is optional, the recipient should be able to tell.

| What the recipient sees | Editorial decision |
| --- | --- |
| In a new thread a librarian writes “Here’s the map. Comments welcome.” | The map’s title cannot explain why it arrived. If the recipient asked yesterday about the new returns desk, say so. Check with the sender if the occasion is unknown. |
| A scene painter gets “The stage lights change Tuesday. Please pick a replacement blue.” The lighting designer owns that choice. | The timing is clear. Remove the assignment the sender never gave the painter. |
| A rehearsal note says “Use Studio B while the roof is repaired.” Repairs have only been proposed and the company still rehearses in Studio A. | Say what applies today and under what condition the venue would change. A warmer tone leaves the original implication intact. |
| “The kiln is booked for cleaning Monday. Your Tuesday firing slot is unchanged. This is just a heads-up.” | The potter can identify the event and the effect on their slot. No reply is called for. Keep it short. |
| “Yesterday you asked how we label donated prints. Here’s the card we use. If a label seems unclear, I’d welcome a note.” | The occasion and the invitation are both in the message. Feedback is optional. |
| In a thread visible to both people, a buyer asks “Which crate holds the brass hinges?” The reply reads “The short crate by the loading door.” | The question already establishes the occasion and reason for the reply. A forwarded answer would need to identify the hinges. |

When a saved original fails the read, keep it verbatim and label the proposed revision separately. Repeat the read for the proposed wording before presenting it as ready. A different audience or a change in visible thread context also requires a fresh read.

### Prepare and check the exact draft

Use the core command with a private working copy before returning a new or saved draft. Put the exact text in `body`. In `recipients`, map each addressed identifier to the earlier messages visible to that person in this thread. Use an empty list for a new thread. Optional fields are `subject`, `attachment_names`, `channel`, `account` and `thread`. Keep sender notes in the private brief.

    synthesis sends reader-view current.json --reader sam@example.com

Give one independent reader just the returned `view`. Ask what prompted the message (`trigger`), why this person received it (`recipient`), what they would do (`action`) and what is established or conditional (`event_status`). For each, record an `answer` and an exact `quote` from the body, subject or their visible conversation. For `action` and `event_status`, a null quote can accompany a finding such as “no action requested.” Compare the reading with the sender’s intent before marking it ready.

Keep the returned `draft_sha256` at the top of a private JSON object. Its `readings` maps each addressed identifier to that reader’s `view_sha256`, four answers under `reading`, and a `verdict` of `ready` or `revise`. A saved draft can reuse a passing reading when the content, audience and relevant thread match. Refresh each recipient’s current view when bringing it back.

    synthesis sends checked-draft current.json --readings readings.json

For a revision with facts to retain, add `revision` to the private working copy. Store the earlier `original` and the author's `request`. Under `retain`, map a short exact passage from the original to the phrases that carry its meaning in the new text or the audience's prior conversation. An empty list records that a fact still needs an explanation. Choose phrases that establish the relationship. Two names or links alone leave that relationship open.

Give the reader only their `view`. Ask what the people, tools and decisions in it have to do with each other and what action follows. Compare the reader's answer with the original. In that person's reading, `retained_facts` maps each source passage to the reader's `answer` and an exact `quote` they could see. The quotation must include one of the phrases that establishes the fact. If a reader knows two names mean the same thing but cites two web addresses, ask which visible sentence tells them that. When the answer comes from the recipient's own earlier exchange, the new message can stay short. The original, edit request and expected facts stay private to the editor.

Use the returned body for presentation or filing. A failed check returns no body. Keep the saved original intact and prepare any proposed revision separately. The command validates the recorded findings against the supplied current view. The reader and editor still make the judgment about what the words mean. None of the commands transmits correspondence.

## A term the reader already knows

Leave it alone. The test is what this reader has seen, not what a stranger would need. Glossing a term the audience uses every day pads the message and talks down to its readers ([`synthesis-writing-pitfalls`](../../synthesis-writing-pitfalls/SKILL.md) pattern 15). The same term may need an introduction for one audience and none for another.

## When the sequence carries the argument

If the argument depends on a sequence (a process, a set of checks, a numbered plan), recover its stages from the source. Give them in order, and say who does what, what each stage produces and where a decision changes hands. Where the source does not establish a stage, say that it is unknown; never fill it in.

## When only one idea matters

Explain that idea directly and drop the unexplained reference to the larger framework. A reader asked to keep "step three of the framework" in mind is holding a structure they never saw; the one idea, stated plainly, is what they can use.

## Adapting approved prose for a new audience

Start from the version whose substance the author approved. Keep its central purpose, scope, cases, qualifications, and the distinctions between proposed, agreed and completed work. Change what the new reader needs to know and what they can use: a specialist audience may need more detail about the work or the decisions it owns. An example can illustrate the main purpose without displacing it. Name everyone's relationship to the work accurately: if the author leads several disciplines, wording that identifies the author with just one can place the others outside the group. Then check the adaptation against the approved version, as [`synthesis-writing-craft`](../../synthesis-writing-craft/SKILL.md) binding rule 11 says.

## Close on the real next step, and ask only a real question

End an update with the actual next step, its owner, or the decision it waits on. Ask readers a question only when the writer needs a specific answer and these readers can give it. A generic invitation to comment turns a straightforward update into a request nobody was meant to answer.

## Worked cases

Invented for illustration.

**1. The archive's three checks.** A public article says: "Only after the archive's three checks could the photograph go on the wall." A first-time visitor cannot tell what held up the exhibition. If the records establish the checks, write: "Before displaying the photograph, the volunteer identified the donor, checked the date against the accession log and confirmed the family had granted display permission." The wait and its reason are now intelligible. If the records establish only two of the checks, name those two and say the third is not recorded; never supply it.

**2. A term readers already know.** An update to the engineering team says the change "ships behind a feature flag on Tuesday". Every reader uses the term daily, so it stays as written; a gloss would talk down to them. The same news for the library's volunteer board becomes "the new screen is built and stays switched off until Tuesday", because that audience never needed the term.

**3. A targeted question with a real decision.** An update ends: "Thoughts? Would love everyone's input!" Nothing is pending, so the line invites replies nobody needs. Where a decision really is open, ask for it: "Before Thursday's vote I need one answer from the branch managers: can each branch staff Saturdays from 10 to 2 on the current schedule? If any can't, I'll propose two branches instead of three." The question has a specific answer, the people asked can give it, and the writer says what they will do with it.

**4. A privately shared outline.** A team update says: "We'll follow Maya's five steps for the migration." Maya sent the outline to the writer alone; nobody else on the team has seen it. If the plan depends on the order, give the stages from the outline: who does what, what each produces, and where the decision passes from one person to the next. If only the third step matters to this team ("edits pause for an hour while the data copies"), say that directly and drop the reference to five steps.

## Where the reader starts

A reader who searches for a question can arrive inside an FAQ. A colleague may receive one forwarded paragraph. Someone returning to a guide a month later may remember the task and have forgotten the example. Read the heading and the answer, the message that arrived, or the section the link opens. Brief that person with the few words they need to understand the decision.

**An answer from search.** A grading FAQ opens with “Keep the brass key.” Someone who asked why an article receives five ratings has to guess what a key has to do with scoring. Answer the question first. A strong ending can lift an average while the opening still misleads readers. Show what each rating lets an editor change or keep. Readers who want a worked story can follow a descriptive link.

**A forwarded instruction.** “Please use the second window” leaves a copy editor unable to choose a filing time if the hours appear only in the production lead's notes. Supply the verified hours in the instruction. In a continuous note whose first paragraph lists both windows, keep the short reference. If the hours are unknown, ask the writer which window they mean before adding a time.

**A specialist's starting point.** Readers of a survey methods journal can work with a confidence interval. The same readers cannot identify “the revised baseline” if only the study team knows which period it used. Ask the writer to name the comparison period. For passengers reading about a transit vote, a range from 47% to 57% matters because the survey leaves majority support uncertain. Give that practical meaning where it matters. If the publication or audience is unknown, make the advice conditional.

## Test the reading unit

| What reaches the reader | Decision a writer or editor can make |
| --- | --- |
| “What counts as timely reporting?” The answer profiles two reporters who filed memorable stories. | Identify the publication's actual standard for timeliness and whether either story meets it. If a reader cannot apply the answer to the next story, give the standard and use a story to illustrate it. Ask the assigning editor when the standard is unknown. |
| “When does the last ferry leave?” The answer gives “9:40 p.m. from East Pier on weekdays.” | A weekday passenger has the departure time and place. Keep the short answer. |
| A newspaper's shared chart reads “Up 18%.” Its two bars are labeled April and May. | The dates travel with the graphic. The reader still needs the measure. Check the underlying figures, then name what rose. If the axis already says “weeknight boardings,” credit the label. |
| A correction says the afternoon edition gave the concert time as 6 p.m. and that the correct time is 8 p.m. | The reader sees what changed and can act on the corrected time, even if the original edition is unavailable. |
| A feature opens with a child's name for a late ferry, explains it in the second paragraph and returns to that name in the closing scene. | Read the sequence as a feature. Keep the callback. If a publisher sends the closing line alone in a mobile alert, review the alert with its own headline. |
