# Procedure: engagement to close

The six steps of a run. They moved word for word from SKILL.md's Procedure section
in 4.2.0, to make room there for binding rule 14. Helpers run as
`python3 -S "$AP" <command>`, with `$AP` as SKILL.md's Procedure section sets it.

1. **Engage.** Tell the user in one line: mode plus plan path. Anchor with synthesis-checkpoint, read the board and inbox, and claim what the run will write.
2. **Plan.** Write the plan in the project from the template, then `engage --plan <path>`. If the horizon passes this turn, set up and record the continuation and backstop now, and put the plan path and next item in CONTEXT.md's current-state block so compaction brings them back.
3. **Phase loop.** Re-read the plan and board; work with anti-shortcut discipline; decide by class; dispatch by the fan-out rules; record the wake with `cycle --advanced` or `--waiting-on`; update the plan; move cited scratch into the project; refresh CONTEXT.md and the session log.
4. **Wait or block honestly.** Nothing ready: `Status: waiting` with `Waiting on:`. Only the principal can unblock: record the blocker (with a probe for any missing capability), run `alert --kind blocked --count N`, note the outcome on the blocker, set `Status: blocked`, and keep the report in the plan.
5. **Verify.** Run synthesis-implementation-integrity or the domain's equivalent and fix what it finds.
6. **Close.** Delete every scheduled job and read the deletion back; `close --done`, or `--incomplete "<reason>"`; release claims; write the completion report; `alert --kind done`.

For software, use [software delivery](https://github.com/synthesisengineering/synthesis-skills/blob/v5.86.0/skills/synthesis-thinking-framework/references/delivery.md) before step 2 and at each cut. At step 3 refresh [all ready groups](plan-file.md#ready-work) against the board, live candidate and acceptance results. Compare the proposed IDs and tree with the project backlog using `candidate` before each full build. Work critical fixes and prerequisites first. Advance independent checks during a wait. At step 5 check each result against its own promise.

## When the list is stopped

A run is held to its project's finish line (synthesis-project-management,
`references/finish-line.md`), and in a standing project, which has none, to its own
checklist. Three days with no item closed and nothing shipped stop it, and so does
its date. `engage` then starts no run, `cycle --advanced` records no advance, and
the turn-end check asks for one message instead of the next item. Hours of work
stop nothing: each two and a half that closed nothing send the run back to its list
([plan-file.md](plan-file.md#the-list-is-closed)).

1. Run `synthesis finish <project, or the plan's path>`. It reads what the public
   address shows, and something newly shipped lifts the stop by itself.
2. If it is stopped still, end the reply with one message: what people can use now,
   what is in the way, the shortest way to ship, and the question in the program's
   words, as a paragraph of its own: "Ship that, extend it, or end it?" Record it
   under `## Blockers` with its alert (`alert --kind blocked --count 1`) and set
   `Status: blocked`. Do nothing else. The run's scheduled wakes start no turn while
   the question is with the principal.
3. The principal answers in their own typed words:
   - **ship**: take what they dropped off the list, and finish what ships it;
   - **extend**: write the new date on the `**Due:**` line (`Due:` in a standing
     project's plan);
   - **end**: close the run with their words as the reason
     (`close --incomplete "<reason>"` or `--cancelled "<reason>"`).

   To go on, run `synthesis finish <project, or the plan's path> --said "<their
   words>"`. It looks for those words among what they typed in this project's chats on
   this Mac, and refuses words it does not find. Check the blocker with their answer
   and set `Status: running`. Never answer for them.
